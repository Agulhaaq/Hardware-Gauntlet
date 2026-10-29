"""Agent-generated tests: SensorFlightRecorder background telemetry recording lifecycle.

Covers:
- Background sampling thread start and graceful stop
- CSV header format and column counts
- Telemetry row validity (ISO timestamps, float elapsed times, CPU & memory stats)
- Double-start and double-stop idempotency
"""

import os
import csv
import time
import tempfile
import pytest
from hwscan.core.sensor_logger import SensorFlightRecorder
from hwscan.core.governance import set_runtime_override, clear_runtime_overrides


def test_flight_recorder_lifecycle_and_csv_output():
    set_runtime_override("allow_flight_recorder", True)
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = os.path.join(tmpdir, "telemetry_test.csv")
            recorder = SensorFlightRecorder()

            assert not recorder.is_recording

            recorder.start(csv_path, interval_seconds=0.05)
            assert recorder.is_recording

            # Calling start again while running should be safely ignored
            recorder.start(csv_path, interval_seconds=0.05)
            assert recorder.is_recording

            # Allow at least 3 samples
            time.sleep(0.3)

            stats = recorder.stop()
            assert not recorder.is_recording
            assert stats["filepath"] == csv_path
            assert stats["samples"] >= 2
            assert stats["duration_seconds"] > 0
            assert stats["max_cpu_percent"] >= 0.0
            assert stats["max_memory_percent"] >= 0.0

            # Second stop when already stopped returns cleanly
            stats2 = recorder.stop()
            assert stats2["duration_seconds"] == 0.0

            # Verify CSV contents on disk
            assert os.path.exists(csv_path)
            with open(csv_path, "r", encoding="utf-8") as f:
                reader = list(csv.reader(f))
                assert len(reader) >= 3  # Header + at least 2 rows
                assert reader[0] == SensorFlightRecorder.CSV_HEADERS

                for row in reader[1:]:
                    assert len(row) == len(SensorFlightRecorder.CSV_HEADERS)
                    # Verify ISO timestamp
                    assert "T" in row[0] and "Z" in row[0]
                    # Verify numeric parsing
                    elapsed = float(row[1])
                    assert elapsed >= 0.0
                    cpu_pct = float(row[2])
                    assert 0.0 <= cpu_pct <= 100.0
                    mem_pct = float(row[4])
                    assert 0.0 <= mem_pct <= 100.0
    finally:
        clear_runtime_overrides()
