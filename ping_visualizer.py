#!/usr/bin/env python3
"""Ping Visualizer: monitor and plot ping latency over time."""

import argparse
import csv
from datetime import datetime
import math
import os
import re
import subprocess
import sys
import time
from typing import Dict, List, Optional, Tuple

import pingparsing
import requests


def make_filename_safe(filename: Optional[str]) -> str:
    """Remove or replace unsafe characters from a filename component."""
    if not filename:
        return "unknown"
    safe = re.sub(r"[^\w\-_. ]", "", str(filename))
    safe = safe.strip().replace(" ", "_")
    safe = re.sub(r"_+", "_", safe).strip("._")
    return safe or "unknown"


def build_ping_command(host: str, count: int = 2, timeout: int = 5, platform: Optional[str] = None) -> List[str]:
    """Build a cross-platform ping command."""
    plat = platform or sys.platform
    if plat == "win32":
        return ["ping", "-n", str(count), "-w", str(int(timeout * 1000)), host]
    if plat == "darwin":
        return ["ping", "-c", str(count), "-t", str(max(1, int(timeout))), host]
    return ["ping", "-c", str(count), "-W", str(max(1, int(timeout))), host]


def ping(host: str, count: int = 2, timeout: int = 5) -> Optional[float]:
    """Ping a host and return the average RTT in milliseconds, or None on failure."""
    cmd = build_ping_command(host, count=count, timeout=timeout)
    subprocess_timeout = max(timeout + 2, count * max(1, timeout) + 2)
    try:
        output = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=subprocess_timeout,
        )
        ping_parser = pingparsing.PingParsing()
        result = ping_parser.parse(output.stdout)
        rtt_avg = result.rtt_avg
        if isinstance(rtt_avg, (int, float)) and not math.isnan(rtt_avg):
            return float(rtt_avg)
        return None
    except subprocess.TimeoutExpired:
        print(f"Ping to {host} timed out.")
        return None
    except FileNotFoundError:
        print("Error: 'ping' command not found on this system.")
        raise
    except OSError as exc:
        print(f"Error executing ping: {exc}")
        return None


def get_ip_info(timeout: int = 5) -> Tuple[Optional[str], Optional[str]]:
    """Fetch public IP and ISP/hostname metadata from ipinfo.io."""
    try:
        response = requests.get("https://ipinfo.io/json", timeout=timeout)
        response.raise_for_status()
        data = response.json()

        ip = data.get("ip")
        hostname = data.get("org") or data.get("hostname") or ip

        if ip and hostname:
            return ip, hostname
        print("Warning: IP or ISP information not found in ipinfo.io response.")
        return None, None
    except Exception as exc:
        print(f"Warning: Could not fetch IP/ISP information: {exc}")
        return None, None


def append_to_csv(elapsed_time: float, latency: Optional[float], filename: str) -> None:
    """Append a single ping measurement to the CSV output file."""
    file_exists = os.path.isfile(filename)
    with open(filename, "a", newline="", encoding="utf-8") as csvfile:
        fieldnames = ["time", "latency"]
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

        if not file_exists:
            writer.writeheader()
        writer.writerow(
            {
                "time": elapsed_time,
                "latency": "" if latency is None else latency,
            }
        )


def calculate_stats(latencies: List[Optional[float]]) -> Dict[str, Optional[float]]:
    """Compute latency summary statistics and packet loss percentage."""
    total = len(latencies)
    valid = [value for value in latencies if value is not None]
    failed = total - len(valid)
    loss_pct = (failed / total * 100.0) if total > 0 else 0.0

    if not valid:
        return {
            "min": None,
            "max": None,
            "avg": None,
            "jitter": None,
            "last": None,
            "loss_pct": loss_pct,
            "count": float(total),
            "valid_count": 0.0,
        }

    jitter = (
        sum(abs(valid[i] - valid[i - 1]) for i in range(1, len(valid))) / (len(valid) - 1)
        if len(valid) > 1
        else 0.0
    )
    return {
        "min": min(valid),
        "max": max(valid),
        "avg": sum(valid) / len(valid),
        "jitter": jitter,
        "last": valid[-1],
        "loss_pct": loss_pct,
        "count": float(total),
        "valid_count": float(len(valid)),
    }


def format_stats_line(stats: Dict[str, Optional[float]]) -> str:
    """Format summary statistics for the plot title."""
    loss_pct = stats["loss_pct"] or 0.0
    if stats["min"] is None:
        return f"No responses yet | Loss: {loss_pct:.1f}%"

    line = (
        f"Min: {stats['min']:.2f} ms, Max: {stats['max']:.2f} ms, "
        f"Avg: {stats['avg']:.2f} ms, Jitter: {stats['jitter']:.2f} ms, "
        f"Last: {stats['last']:.2f} ms"
    )
    if loss_pct > 0:
        line += f", Loss: {loss_pct:.1f}%"
    return line


def should_use_headless(headless: bool) -> bool:
    """Determine whether matplotlib should run in headless Agg mode."""
    if headless:
        return True
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        print("No graphical display detected (DISPLAY/WAYLAND_DISPLAY unset). Falling back to headless mode.")
        return True
    return False


def _import_pyplot(headless: bool):
    """Import matplotlib.pyplot after selecting the appropriate backend."""
    import matplotlib

    if headless:
        matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    return plt


def set_dark_mode(plt) -> None:
    """Apply dark theme styling to matplotlib."""
    plt.style.use("dark_background")
    plt.rcParams["axes.edgecolor"] = "gray"
    plt.rcParams["xtick.color"] = "white"
    plt.rcParams["ytick.color"] = "white"
    plt.rcParams["grid.color"] = "gray"
    plt.rcParams["figure.facecolor"] = "black"


def visualize_ping(
    host: str,
    interval: float = 1.0,
    duration: float = 60.0,
    dark_mode: bool = False,
    fig_width: float = 8.0,
    fig_height: float = 6.0,
    count: int = 2,
    timeout: int = 5,
    output_dir: str = "output",
    headless: bool = False,
    skip_ip_info: bool = False,
) -> Tuple[str, str]:
    """Run ping monitoring, live visualization (unless headless), and export CSV + PNG."""
    use_headless = should_use_headless(headless)
    plt = _import_pyplot(use_headless)

    if use_headless:
        print(f"Running in headless mode against {host}. Press Ctrl-C to stop.")
    else:
        print(f"Running against {host}. Use Ctrl-C or close the plot window to exit.")

    if dark_mode:
        set_dark_mode(plt)
    else:
        plt.style.use("default")

    latencies: List[Optional[float]] = []
    times: List[float] = []
    window_closed = False

    def on_close(_event) -> None:
        nonlocal window_closed
        window_closed = True
        print("Plot window closed. Stopping...")

    if not use_headless:
        plt.ion()

    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    if not use_headless:
        fig.canvas.mpl_connect("close_event", on_close)

    if skip_ip_info:
        hostname = None
    else:
        _, hostname = get_ip_info()

    label_for_filename = make_filename_safe(hostname or host)
    isp_display = hostname or "Unknown"

    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    csv_filename = os.path.join(output_dir, f"ping_data_{label_for_filename}_{timestamp}.csv")
    img_filename = os.path.join(output_dir, f"ping_plot_{label_for_filename}_{timestamp}.png")

    start_time = time.monotonic()
    samples_recorded = 0

    try:
        while not window_closed:
            elapsed = time.monotonic() - start_time
            if elapsed >= duration and samples_recorded > 0:
                break

            latency = ping(host, count=count, timeout=timeout)
            latencies.append(latency)
            times.append(elapsed)
            samples_recorded += 1

            append_to_csv(elapsed, latency, csv_filename)

            stats = calculate_stats(latencies)
            current_datetime = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            title_lines = [f"Ping Latency: {host} - {current_datetime}"]
            if not skip_ip_info:
                title_lines.append(f"ISP: {isp_display}")
            title_lines.append(format_stats_line(stats))

            ax.clear()
            plot_values = [float("nan") if val is None else val for val in latencies]
            ax.plot(times, plot_values, linewidth=1.5)

            timeout_times = [t for t, val in zip(times, latencies) if val is None]
            for t in timeout_times:
                ax.axvline(x=t, color="red", linestyle="--", alpha=0.5, linewidth=1.0)

            ax.set_xlabel("Time (s)")
            ax.set_ylabel("Latency (ms)")
            ax.grid(True, alpha=0.25)
            ax.set_title("\n".join(title_lines), fontsize=10)
            fig.tight_layout()
            fig.savefig(img_filename, bbox_inches="tight")

            if use_headless:
                status = f"{latency:.2f} ms" if latency is not None else "TIMEOUT"
                print(f"[{elapsed:6.1f}s] {host}: {status}")

            remaining = duration - (time.monotonic() - start_time)
            if remaining <= 0:
                break

            sleep_time = min(interval, remaining)
            if use_headless:
                time.sleep(sleep_time)
            else:
                plt.pause(sleep_time)
                if not plt.fignum_exists(fig.number):
                    window_closed = True

        if not use_headless and not window_closed and plt.fignum_exists(fig.number):
            print("Test complete. Close the plot window to exit.")
            plt.ioff()
            plt.show()

    except KeyboardInterrupt:
        print("\nProgram interrupted by user. Exiting...")

    finally:
        plt.close(fig)
        if samples_recorded > 0:
            print(f"Finished! Plot saved to {img_filename} and data saved to {csv_filename}")
        else:
            print("Finished without recording any ping samples.")

    return csv_filename, img_filename


def _positive_float(value: str) -> float:
    parsed = float(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be greater than 0")
    return parsed


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(description="Visualize ping latency over time.")
    parser.add_argument("host", help="Target host (e.g., google.com)")
    parser.add_argument(
        "-i",
        "--interval",
        type=_positive_float,
        default=1.0,
        help="Interval between pings in seconds (default: 1)",
    )
    parser.add_argument(
        "-d",
        "--duration",
        type=_positive_float,
        default=60.0,
        help="Duration of the test in seconds (default: 60)",
    )
    parser.add_argument(
        "-c",
        "--count",
        type=_positive_int,
        default=2,
        help="Number of echo requests per sample (default: 2)",
    )
    parser.add_argument(
        "-t",
        "--timeout",
        type=_positive_int,
        default=5,
        help="Timeout per ping sample in seconds (default: 5)",
    )
    parser.add_argument(
        "-m",
        "--dark_mode",
        "--dark-mode",
        dest="dark_mode",
        action="store_true",
        help="Enable dark mode",
    )
    parser.add_argument(
        "-w",
        "--width",
        type=_positive_float,
        default=8.0,
        help="Width of the plot in inches (default: 8)",
    )
    parser.add_argument(
        "-ht",
        "--height",
        type=_positive_float,
        default=6.0,
        help="Height of the plot in inches (default: 6)",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        default="output",
        help="Directory for saved CSV and PNG files (default: output)",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without opening a plot window (saves CSV and PNG only; ideal for SSH/Raspberry Pi)",
    )
    parser.add_argument(
        "--no-ip-info",
        action="store_true",
        help="Skip external IP/ISP lookup via ipinfo.io",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    visualize_ping(
        host=args.host,
        interval=args.interval,
        duration=args.duration,
        dark_mode=args.dark_mode,
        fig_width=args.width,
        fig_height=args.height,
        count=args.count,
        timeout=args.timeout,
        output_dir=args.output_dir,
        headless=args.headless,
        skip_ip_info=args.no_ip_info,
    )


if __name__ == "__main__":
    main()
