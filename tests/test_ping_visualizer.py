import csv
import os
import subprocess
import tempfile
import unittest
from unittest import mock

import ping_visualizer


class TestFilenameSanitization(unittest.TestCase):
    def test_sanitizes_spaces_and_special_characters(self):
        self.assertEqual(
            ping_visualizer.make_filename_safe("AS15169 Google LLC / US!"),
            "AS15169_Google_LLC_US",
        )

    def test_handles_none_and_empty(self):
        self.assertEqual(ping_visualizer.make_filename_safe(None), "unknown")
        self.assertEqual(ping_visualizer.make_filename_safe(""), "unknown")
        self.assertEqual(ping_visualizer.make_filename_safe("///...___"), "unknown")


class TestBuildPingCommand(unittest.TestCase):
    def test_windows_command(self):
        cmd = ping_visualizer.build_ping_command("example.com", count=3, timeout=4, platform="win32")
        self.assertEqual(cmd, ["ping", "-n", "3", "-w", "4000", "example.com"])

    def test_macos_command(self):
        cmd = ping_visualizer.build_ping_command("example.com", count=2, timeout=5, platform="darwin")
        self.assertEqual(cmd, ["ping", "-c", "2", "-t", "5", "example.com"])

    def test_linux_command(self):
        cmd = ping_visualizer.build_ping_command("example.com", count=2, timeout=5, platform="linux")
        self.assertEqual(cmd, ["ping", "-c", "2", "-W", "5", "example.com"])


class TestPing(unittest.TestCase):
    def test_ping_returns_parsed_average(self):
        sample_output = (
            "PING 1.1.1.1 (1.1.1.1): 56 data bytes\n"
            "64 bytes from 1.1.1.1: icmp_seq=0 ttl=57 time=10.500 ms\n"
            "64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=14.500 ms\n"
            "--- 1.1.1.1 ping statistics ---\n"
            "2 packets transmitted, 2 packets received, 0.0% packet loss\n"
            "round-trip min/avg/max/stddev = 10.500/12.500/14.500/2.000 ms\n"
        )
        completed = subprocess.CompletedProcess(args=["ping"], returncode=0, stdout=sample_output, stderr="")
        with mock.patch("ping_visualizer.subprocess.run", return_value=completed):
            self.assertAlmostEqual(ping_visualizer.ping("1.1.1.1", count=2, timeout=5), 12.5)

    def test_ping_returns_none_on_packet_loss(self):
        sample_output = (
            "PING 192.0.2.1 (192.0.2.1): 56 data bytes\n"
            "--- 192.0.2.1 ping statistics ---\n"
            "2 packets transmitted, 0 packets received, 100.0% packet loss\n"
        )
        completed = subprocess.CompletedProcess(args=["ping"], returncode=2, stdout=sample_output, stderr="")
        with mock.patch("ping_visualizer.subprocess.run", return_value=completed):
            self.assertIsNone(ping_visualizer.ping("192.0.2.1", count=2, timeout=2))

    def test_ping_returns_none_on_timeout(self):
        with mock.patch(
            "ping_visualizer.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["ping"], timeout=5),
        ):
            self.assertIsNone(ping_visualizer.ping("192.0.2.1", count=2, timeout=2))


class TestIpInfo(unittest.TestCase):
    def test_get_ip_info_success(self):
        response = mock.Mock()
        response.json.return_value = {"ip": "203.0.113.1", "org": "AS64500 Example ISP"}
        with mock.patch("ping_visualizer.requests.get", return_value=response) as mock_get:
            ip, hostname = ping_visualizer.get_ip_info(timeout=3)
            self.assertEqual((ip, hostname), ("203.0.113.1", "AS64500 Example ISP"))
            mock_get.assert_called_once_with("https://ipinfo.io/json", timeout=3)

    def test_get_ip_info_handles_network_error(self):
        with mock.patch("ping_visualizer.requests.get", side_effect=OSError("offline")):
            self.assertEqual(ping_visualizer.get_ip_info(), (None, None))


class TestStatsAndCsv(unittest.TestCase):
    def test_calculate_stats_with_packet_loss(self):
        stats = ping_visualizer.calculate_stats([10.0, None, 20.0, 30.0])
        self.assertAlmostEqual(stats["min"], 10.0)
        self.assertAlmostEqual(stats["max"], 30.0)
        self.assertAlmostEqual(stats["avg"], 20.0)
        self.assertAlmostEqual(stats["jitter"], 10.0)
        self.assertAlmostEqual(stats["last"], 30.0)
        self.assertAlmostEqual(stats["loss_pct"], 25.0)
        self.assertIn("Loss: 25.0%", ping_visualizer.format_stats_line(stats))

    def test_calculate_stats_all_timeouts(self):
        stats = ping_visualizer.calculate_stats([None, None])
        self.assertIsNone(stats["min"])
        self.assertAlmostEqual(stats["loss_pct"], 100.0)
        self.assertEqual(ping_visualizer.format_stats_line(stats), "No responses yet | Loss: 100.0%")

    def test_append_to_csv_handles_values_and_none(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "test.csv")
            ping_visualizer.append_to_csv(0.0, 12.34, csv_path)
            ping_visualizer.append_to_csv(1.5, None, csv_path)

            with open(csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))

            self.assertEqual(
                rows,
                [
                    {"time": "0.0", "latency": "12.34"},
                    {"time": "1.5", "latency": ""},
                ],
            )


class TestHeadlessAndCli(unittest.TestCase):
    def test_parser_accepts_width_height_and_aliases(self):
        parser = ping_visualizer.build_parser()
        args = parser.parse_args(
            [
                "google.com",
                "-i",
                "0.5",
                "-d",
                "10",
                "-c",
                "3",
                "-t",
                "4",
                "-w",
                "10",
                "-ht",
                "4.5",
                "--dark-mode",
                "--headless",
                "--no-ip-info",
                "-o",
                "custom_out",
            ]
        )
        self.assertEqual(args.host, "google.com")
        self.assertEqual(args.interval, 0.5)
        self.assertEqual(args.duration, 10.0)
        self.assertEqual(args.count, 3)
        self.assertEqual(args.timeout, 4)
        self.assertEqual(args.width, 10.0)
        self.assertEqual(args.height, 4.5)
        self.assertTrue(args.dark_mode)
        self.assertTrue(args.headless)
        self.assertTrue(args.no_ip_info)
        self.assertEqual(args.output_dir, "custom_out")

    def test_linux_without_display_falls_back_to_headless(self):
        with mock.patch.object(ping_visualizer.sys, "platform", "linux"):
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertTrue(ping_visualizer.should_use_headless(False))

    def test_visualize_ping_headless_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ping_values = iter([15.2, None, 22.8])
            with mock.patch("ping_visualizer.ping", side_effect=lambda *a, **kw: next(ping_values, 18.0)):
                with mock.patch("ping_visualizer.time.sleep", return_value=None):
                    clock = iter([0.0, 0.0, 0.1, 1.0, 1.1, 2.0, 2.5, 3.0])
                    with mock.patch("ping_visualizer.time.monotonic", side_effect=lambda: next(clock, 10.0)):
                        csv_path, img_path = ping_visualizer.visualize_ping(
                            host="example.com",
                            interval=1.0,
                            duration=2.2,
                            dark_mode=True,
                            fig_width=9.0,
                            fig_height=5.0,
                            output_dir=tmpdir,
                            headless=True,
                            skip_ip_info=True,
                        )

            self.assertTrue(os.path.isfile(csv_path))
            self.assertTrue(os.path.isfile(img_path))
            self.assertGreater(os.path.getsize(img_path), 1000)

            with open(csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[0]["latency"], "15.2")
            self.assertEqual(rows[1]["latency"], "")
            self.assertEqual(rows[2]["latency"], "22.8")


if __name__ == "__main__":
    unittest.main()
