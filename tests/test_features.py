"""Unit tests for Phase 6 features: SensorFlightRecorder and HardwareErrorMonitor."""

import os
import time
import tempfile
import unittest
from hwscan.core.sensor_logger import SensorFlightRecorder
from hwscan.core.hardware_events import HardwareErrorMonitor, HardwareErrorEvent


class TestFeatures(unittest.TestCase):
    def test_sensor_flight_recorder(self):
        recorder = SensorFlightRecorder()
        self.assertFalse(recorder.is_recording)

        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "telemetry_test.csv")
            recorder.start(csv_path, interval_seconds=0.1)
            self.assertTrue(recorder.is_recording)

            time.sleep(0.35)
            summary = recorder.stop()

            self.assertFalse(recorder.is_recording)
            self.assertEqual(summary["filepath"], csv_path)
            self.assertGreaterEqual(summary["samples"], 1)
            self.assertTrue(os.path.exists(csv_path))

            with open(csv_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
                self.assertGreaterEqual(len(lines), 2)  # Header + at least 1 row
                self.assertIn("timestamp_iso", lines[0])
                self.assertIn("cpu_percent", lines[0])

    def test_hardware_error_monitor(self):
        events = HardwareErrorMonitor.get_recent_hardware_errors(max_events=5)
        self.assertIsInstance(events, list)
        for ev in events:
            self.assertIsInstance(ev, HardwareErrorEvent)
            self.assertTrue(len(ev.source) > 0)


if __name__ == "__main__":
    unittest.main()
