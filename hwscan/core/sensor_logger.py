"""Continuous Hardware Sensor Flight Recorder for Hardware Gauntlet.

Records time-series hardware telemetry (CPU frequency, CPU load, memory utilization,
disk I/O rates, and package temperatures) into an append-only CSV log.
"""

import csv
import os
import threading
import time
from contextlib import ExitStack
from typing import Any, ClassVar, Dict, List, Optional

try:
    import psutil
except ImportError:
    psutil = None


class SensorFlightRecorder:
    """Records real-time hardware telemetry samples to a CSV file."""

    CSV_HEADERS: ClassVar[List[str]] = [
        "timestamp_iso",
        "elapsed_seconds",
        "cpu_percent",
        "cpu_freq_mhz",
        "memory_percent",
        "memory_used_mb",
        "disk_read_kb_s",
        "disk_write_kb_s",
    ]

    def __init__(self):
        self._is_recording = False
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._filepath: Optional[str] = None
        self._start_time: float = 0.0
        self._sample_count: int = 0
        self._max_cpu: float = 0.0
        self._max_mem: float = 0.0

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._is_recording

    def start(self, filepath: str, interval_seconds: float = 1.0) -> None:
        """Start background flight recording to specified CSV filepath."""
        try:
            from hwscan.core.governance import is_feature_allowed, register_killable_worker, is_kill_switch_active
            if is_kill_switch_active() or not is_feature_allowed("allow_flight_recorder"):
                return
        except Exception:
            return

        with self._lock:
            if self._is_recording:
                return

            os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
            self._filepath = filepath
            self._stop_event.clear()
            self._start_time = time.time()
            self._sample_count = 0
            self._max_cpu = 0.0
            self._max_mem = 0.0
            self._is_recording = True

            try:
                register_killable_worker(self.stop)
            except Exception:
                pass

            # Write header
            with open(filepath, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(self.CSV_HEADERS)

            self._thread = threading.Thread(
                target=self._record_loop,
                args=(interval_seconds,),
                daemon=True
            )
            self._thread.start()

    def _record_loop(self, interval: float) -> None:
        def _fallback_kill_check(config_path: Optional[str] = None) -> bool:
            return True

        try:
            from hwscan.core.governance import is_kill_switch_active
            kill_check = is_kill_switch_active
        except Exception:
            kill_check = _fallback_kill_check
        prev_disk = psutil.disk_io_counters() if psutil else None
        prev_time = time.time()

        with ExitStack() as stack:
            f = None
            writer = None
            if self._filepath:
                try:
                    f = stack.enter_context(open(self._filepath, "a", newline="", encoding="utf-8"))
                    writer = csv.writer(f)
                except Exception:
                    f = None
                    writer = None

            while not self._stop_event.is_set():
                if kill_check():
                    break
                now = time.time()
                elapsed = round(now - self._start_time, 2)
                iso_time = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))

                cpu_pct = 0.0
                cpu_freq = 0.0
                mem_pct = 0.0
                mem_used_mb = 0.0
                read_kb_s = 0.0
                write_kb_s = 0.0

                if psutil:
                    try:
                        cpu_pct = psutil.cpu_percent(interval=None)
                        freq_info = psutil.cpu_freq()
                        if freq_info:
                            cpu_freq = round(freq_info.current, 1)

                        mem = psutil.virtual_memory()
                        mem_pct = mem.percent
                        mem_used_mb = round(mem.used / (1024 * 1024), 1)

                        curr_disk = psutil.disk_io_counters()
                        # Calculate throughput delta; enforce minimum 1ms denominator to guard against zero-division
                        dt = max(0.001, now - prev_time)
                        if prev_disk and curr_disk:
                            read_bytes = curr_disk.read_bytes - prev_disk.read_bytes
                            write_bytes = curr_disk.write_bytes - prev_disk.write_bytes
                            read_kb_s = round(read_bytes / (1024 * dt), 1)
                            write_kb_s = round(write_bytes / (1024 * dt), 1)
                        prev_disk = curr_disk
                        prev_time = now
                    except Exception:
                        pass

                self._max_cpu = max(self._max_cpu, cpu_pct)
                self._max_mem = max(self._max_mem, mem_pct)

                row = [
                    iso_time,
                    elapsed,
                    cpu_pct,
                    cpu_freq,
                    mem_pct,
                    mem_used_mb,
                    read_kb_s,
                    write_kb_s,
                ]

                try:
                    if writer and f:
                        writer.writerow(row)
                        f.flush()
                    self._sample_count += 1
                except Exception:
                    pass

                self._stop_event.wait(interval)

    def stop(self) -> Dict[str, Any]:
        """Stop background flight recording and return summary statistics."""
        with self._lock:
            if not self._is_recording:
                return {
                    "filepath": self._filepath,
                    "samples": self._sample_count,
                    "duration_seconds": 0.0,
                    "max_cpu_percent": self._max_cpu,
                    "max_memory_percent": self._max_mem,
                }

            self._stop_event.set()
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=2.0)

            duration = round(time.time() - self._start_time, 2)
            self._is_recording = False

            try:
                from hwscan.core.governance import unregister_killable_worker
                unregister_killable_worker(self.stop)
            except Exception:
                pass

            return {
                "filepath": self._filepath,
                "samples": self._sample_count,
                "duration_seconds": duration,
                "max_cpu_percent": self._max_cpu,
                "max_memory_percent": self._max_mem,
            }
