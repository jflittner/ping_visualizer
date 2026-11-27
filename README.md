# Ping Visualizer

Ping Visualizer is a Python script that monitors and plots ping latency over time. It tracks min/max/average latency, jitter, and packet loss, saves the raw measurements to a CSV file, and exports a PNG image of the plot.

![Ping Plot](/examples/ping_plot_20230423_102651.png)

## Installation

### System Prerequisites (Linux / Raspberry Pi)

On Debian-based Linux distributions and Raspberry Pi OS, `matplotlib` and its underlying `numpy` / `Pillow` dependencies require native system libraries that may not be installed by default:

```bash
sudo apt update
sudo apt install -y libopenblas-dev libopenjp2-7
```

If you want to display the live interactive plot window on Linux / Raspberry Pi (instead of using `--headless`), also install Tkinter:

```bash
sudo apt install -y python3-tk
```

### Python Setup

1. Clone the repository to your local machine:

```bash
git clone https://github.com/jflittner/ping_visualizer.git
```

2. Navigate to the project directory and create a virtual environment (optional):

```bash
cd ping_visualizer
python3 -m venv venv
```

3. Activate the virtual environment (optional):

```bash
source venv/bin/activate # For Linux and macOS
venv\Scripts\activate.bat # For Windows
```

4. Install the required Python dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run the script with the target host:

```bash
python ping_visualizer.py --dark_mode <host>
```

### Optional Arguments

| Flag | Description |
| --- | --- |
| `-i`, `--interval` | Interval between ping samples in seconds (default: `1`) |
| `-d`, `--duration` | Total duration of the test in seconds (default: `60`) |
| `-c`, `--count` | Number of echo requests per sample (default: `2`) |
| `-t`, `--timeout` | Timeout per ping sample in seconds (default: `5`) |
| `-m`, `--dark_mode`, `--dark-mode` | Enable dark mode |
| `-w`, `--width` | Width of the plot in inches (default: `8`) |
| `-ht`, `--height` | Height of the plot in inches (default: `6`) |
| `-o`, `--output-dir` | Directory for saved CSV and PNG files (default: `output`) |
| `--headless` | Run without opening a GUI window (ideal for SSH / headless Raspberry Pi) |
| `--no-ip-info` | Skip external IP/ISP lookup via `ipinfo.io` |

### Examples

Interactive plot in dark mode:

```bash
python ping_visualizer.py google.com -i 2 -d 120 -w 7 -ht 5 --dark_mode
```

This monitors ping latency to `google.com` with a 2-second interval for 120 seconds, a 7x5 inch dark-mode plot, and saves outputs to `output/`.

Headless logging (e.g., on a Raspberry Pi over SSH):

```bash
python ping_visualizer.py 1.1.1.1 -i 5 -d 300 --headless --dark_mode
```

> **Note:** On Linux systems with no `DISPLAY` / `WAYLAND_DISPLAY` environment variable set, Ping Visualizer automatically falls back to headless mode.

## Output

The script creates the output directory (default: `output/`) if it does not exist and writes:

- CSV data: `output/ping_data_<isp_or_host>_<timestamp>.csv`
- PNG plot: `output/ping_plot_<isp_or_host>_<timestamp>.png`

Failed/timed-out pings are recorded with an empty latency cell in the CSV, marked with dashed red vertical lines on the plot, and summarized as packet loss percentage in the plot title.

## Dependencies

- Python 3.8+
- `matplotlib`
- `pingparsing`
- `requests`
- Linux / Raspberry Pi system libraries: `libopenblas-dev`, `libopenjp2-7` (and `python3-tk` for GUI display)

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
