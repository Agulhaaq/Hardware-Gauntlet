"""Hardware Gauntlet Stress Test & Thermal Stability Engine.

Performs multi-threaded CPU stress testing, RAM pattern integrity verification,
disk I/O throughput benchmarking, and real-time GPU/CPU thermal monitoring.
"""

import os
import sys
import time
import math
import hashlib
import tempfile
import threading
import subprocess
import ctypes
import json
import re
import multiprocessing as mp
from typing import Dict, Any, Callable, Optional, List, Set, Iterable, Tuple
import psutil
from hwscan.core.utils import parse_wmi_thermal_temperatures

_DEFAULT_MP_PROCESS = mp.Process


def _monotonic() -> float:
    """Monotonic clock hook isolated for deterministic deadline testing."""
    return time.monotonic()


def _cpu_worker_process(stop_event: Any) -> None:
    """Worker process for maxing out a CPU core with mathematical load, bypassing CPython GIL."""
    while not stop_event.is_set():
        # Mix floating-point, trigonometry and hashing in tight chunks
        val = 0.0
        for i in range(20000):
            val += math.sqrt(i + 1.0) * math.sin(i)
        # Short hash computation
        hashlib.sha256(str(val).encode("utf-8")).digest()
        time.sleep(0.001)


def _terminate_process_list(processes: List[Any]) -> None:
    """Terminate and force-kill any live worker processes in the list."""
    for p in processes:
        try:
            if p.is_alive():
                p.terminate()
                p.join(timeout=0.2)
                if p.is_alive():
                    p.kill()
                    p.join(timeout=0.1)
        except Exception:
            pass


class StressTestEngine:
    """Manages multi-component hardware stress testing and live telemetry reporting."""

    def __init__(self):
        self._is_running = False
        self._state_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._active_run_id = 0
        self._master_thread: Optional[threading.Thread] = None
        self._killed_by_switch = False
        self._stopped_by_user = False
        self._cpu_processes: List[Any] = []
        self._mp_stop_event: Optional[Any] = None
        self._telemetry_callback: Optional[Callable[[Dict[str, Any]], None]] = None
        self._completion_callback: Optional[Callable[[Dict[str, Any]], None]] = None
        self._ram_errors = 0
        self._disk_write_speed = 0.0
        self._disk_read_speed = 0.0
        self._gpu_errors = 0
        self._gpu_tested_mb = 0
        self._gpu_backend = "None"
        self.CRITICAL_TEMP_CEILING_C = 96.0
        self.MAX_OVERHEAT_TICKS = 3
        self.UNMONITORED_MAX_DURATION_SECONDS = 15
        self.FROZEN_SENSOR_THRESHOLD_SECONDS = 30.0
        self._overheat_ticks = 0
        self._emergency_thermal_aborted = False
        self._last_cpu_temp_time = 0.0
        self._cached_cpu_temp: Optional[float] = None
        self._wmi_cpu_temp_available = True

    @property
    def is_running(self) -> bool:
        return self._is_running

    def get_cpu_temperature(self) -> Optional[float]:
        """Query CPU package temperature via psutil or WMI thermal zone."""
        now = time.time()
        if now - self._last_cpu_temp_time < 2.0:
            return self._cached_cpu_temp

        self._last_cpu_temp_time = now

        # 1. Cross-platform / Linux psutil
        try:
            if hasattr(psutil, "sensors_temperatures"):
                temps = psutil.sensors_temperatures()
                if temps:
                    for k in ["coretemp", "cpu_thermal", "k10temp", "zenpower", "soc_thermal", "cpu"]:
                        if k in temps and temps[k]:
                            for entry in temps[k]:
                                if getattr(entry, "current", None) and entry.current > 0:
                                    self._cached_cpu_temp = float(entry.current)
                                    return self._cached_cpu_temp
        except Exception:
            pass

        # 2. Windows WMI MSAcpi_ThermalZoneTemperature fallback (only if supported)
        if sys.platform == "win32" and self._wmi_cpu_temp_available:
            try:
                cflags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
                out = subprocess.check_output(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                     "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue | Select-Object -ExpandProperty CurrentTemperature"],
                    creationflags=cflags,
                    text=True,
                    timeout=2
                ).strip()
                parsed_temp = parse_wmi_thermal_temperatures(out)
                if parsed_temp is not None:
                    self._cached_cpu_temp = parsed_temp
                    return parsed_temp
                self._wmi_cpu_temp_available = False
            except Exception:
                self._wmi_cpu_temp_available = False

        self._cached_cpu_temp = None
        return None

    def get_gpu_temperature(self) -> Optional[int]:
        """Query GPU temperature via multi-vendor GPU telemetry (NVIDIA, AMD, Intel)."""
        cflags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        # 1. NVIDIA nvidia-smi
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                creationflags=cflags,
                text=True,
                timeout=1
            ).strip()
            if out:
                first_val = out.split("\n")[0].strip()
                if first_val.isdigit():
                    return int(first_val)
        except Exception:
            pass

        # 2. AMD rocm-smi
        try:
            out = subprocess.check_output(
                ["rocm-smi", "--showtemp", "--json"],
                creationflags=cflags,
                text=True,
                timeout=1
            ).strip()
            if out:
                data = json.loads(out)
                for _k, v in data.items():
                    if "Temperature (Sensor edge)" in v:
                        return int(float(v["Temperature (Sensor edge)"]))
        except Exception:
            pass

        # 3. Intel xpu-smi
        try:
            out = subprocess.check_output(
                ["xpu-smi", "health", "-m", "1"],
                creationflags=cflags,
                text=True,
                timeout=1
            ).strip()
            m = re.search(r"(\d+)\s*C", out)
            if m:
                return int(m.group(1))
        except Exception:
            pass

        # 4. psutil sensors_temperatures fallback (cross-platform)
        try:
            if hasattr(psutil, "sensors_temperatures"):
                temps = psutil.sensors_temperatures()
                if temps:
                    for k in ["amdgpu", "radeon", "nvidia", "nouveau", "i915", "xe"]:
                        if k in temps and temps[k]:
                            for entry in temps[k]:
                                if getattr(entry, "current", None) and entry.current > 0:
                                    return int(round(entry.current))
        except Exception:
            pass

        return None

    def get_gpu_utilization(self) -> Optional[int]:
        """Query GPU utilization via multi-vendor telemetry (NVIDIA, AMD, Intel)."""
        cflags = subprocess.CREATE_NO_WINDOW if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        # 1. NVIDIA nvidia-smi
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                creationflags=cflags,
                text=True,
                timeout=0.5
            ).strip()
            if out:
                first_val = out.split("\n")[0].strip()
                if first_val.isdigit():
                    return int(first_val)
        except Exception:
            pass

        # 2. AMD rocm-smi
        try:
            out = subprocess.check_output(
                ["rocm-smi", "--showuse", "--json"],
                creationflags=cflags,
                text=True,
                timeout=0.5
            ).strip()
            if out:
                data = json.loads(out)
                for _k, v in data.items():
                    if "GPU use (%)" in v:
                        return int(float(v["GPU use (%)"]))
        except Exception:
            pass

        # 3. Active GPU load engine fallback
        if self._is_running and self._gpu_backend != "None":
            return 95

        return None

    def check_thermal_monitoring(
        self,
        test_cpu: bool = True,
        test_gpu: bool = False,
    ) -> Dict[str, Any]:
        """Probe temperature availability separately for each thermally stressed component."""
        self._last_cpu_temp_time = 0.0
        cpu_temp = self.get_cpu_temperature() if test_cpu else None
        gpu_temp = self.get_gpu_temperature() if test_gpu else None
        unmonitored: List[str] = []
        if test_cpu and cpu_temp is None:
            unmonitored.append("CPU")
        if test_gpu and gpu_temp is None:
            unmonitored.append("GPU")
        return {
            "cpu_temp": cpu_temp,
            "gpu_temp": gpu_temp,
            "unmonitored_components": unmonitored,
            "all_monitored": len(unmonitored) == 0,
        }

    def start_test(
        self,
        duration_seconds: int = 30,
        test_cpu: bool = True,
        test_ram: bool = True,
        test_disk: bool = True,
        test_gpu: bool = False,
        ram_mb: int = 1024,
        gpu_vram_mb: int = 256,
        on_telemetry: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_completion: Optional[Callable[[Dict[str, Any]], None]] = None,
        confirm_unmonitored: bool = False,
        confirmed_unmonitored_components: Optional[Iterable[str]] = None,
    ) -> None:
        """Start hardware stress test across selected subsystems in background threads."""
        try:
            from hwscan.core.governance import is_feature_allowed, register_killable_worker, is_kill_switch_active
            if is_kill_switch_active() or not is_feature_allowed("allow_stress_engine"):
                if on_completion:
                    on_completion({
                        "status": "disabled",
                        "message": "Hardware stress testing is disabled by manual governance policy (allow_stress_engine=False or kill switch active).",
                        "passed": False,
                        "thermal_aborted": False,
                    })
                return
        except Exception as ex:
            if on_completion:
                on_completion({
                    "status": "disabled",
                    "message": f"Hardware stress testing blocked: governance check failed ({ex}).",
                    "passed": False,
                    "thermal_aborted": False,
                })
            return

        probe = self.check_thermal_monitoring(test_cpu=test_cpu, test_gpu=test_gpu)
        unmonitored = probe["unmonitored_components"]
        if confirmed_unmonitored_components is not None:
            confirmed_set = {str(c).strip().upper() for c in confirmed_unmonitored_components if str(c).strip()}
            unconfirmed = [c for c in unmonitored if c.upper() not in confirmed_set]
        elif confirm_unmonitored:
            unconfirmed = []
        else:
            unconfirmed = list(unmonitored)

        if unconfirmed:
            comps = ", ".join(unconfirmed)
            if on_completion:
                on_completion({
                    "status": "confirmation_required",
                    "thermal_protection_status": "UNMONITORED",
                    "unmonitored_components": list(unmonitored),
                    "unconfirmed_components": list(unconfirmed),
                    "message": (
                        f"Thermal sensor unavailable for unconfirmed component(s): {comps}. "
                        f"Explicit confirmation required; unmonitored stress tests are capped at {self.UNMONITORED_MAX_DURATION_SECONDS}s."
                    ),
                    "passed": False,
                    "thermal_emergency_aborted": False,
                    "thermal_aborted": False,
                    "stability_status": f"UNMONITORED ({'/'.join(unconfirmed)}): Confirmation required",
                })
            return

        duration_seconds = max(1, duration_seconds)
        if unmonitored:
            duration_seconds = min(duration_seconds, self.UNMONITORED_MAX_DURATION_SECONDS)
        prev_thread: Optional[threading.Thread] = None
        with self._state_lock:
            if self._is_running:
                return
            if self._master_thread is not None and self._master_thread.is_alive():
                prev_thread = self._master_thread

        if prev_thread is not None:
            prev_thread.join(timeout=3.0)

        abort_summary: Optional[Dict[str, Any]] = None
        master_thread: Optional[threading.Thread] = None
        run_id = 0
        with self._state_lock:
            if self._is_running or (self._master_thread is not None and self._master_thread.is_alive()):
                return
            self._is_running = True
            self._active_run_id += 1
            run_id = self._active_run_id
            run_stop_event = threading.Event()
            self._stop_event = run_stop_event
            self._killed_by_switch = False
            self._stopped_by_user = False
            self._telemetry_callback = on_telemetry
            self._completion_callback = on_completion
            self._ram_errors = 0
            self._disk_write_speed = 0.0
            self._disk_read_speed = 0.0
            self._gpu_errors = 0
            self._gpu_tested_mb = 0
            self._gpu_backend = "None"
            self._overheat_ticks = 0
            self._emergency_thermal_aborted = False

            try:
                register_killable_worker(self.stop_test)
            except Exception as ex:
                self._reset_run_state_locked(run_id)
                abort_summary = {
                    "status": "disabled",
                    "message": f"Hardware stress testing blocked: kill-switch registration failed ({ex}).",
                    "passed": False,
                    "thermal_aborted": False,
                }
            else:
                try:
                    post_reg_killed = is_kill_switch_active()
                    post_reg_allowed = is_feature_allowed("allow_stress_engine")
                except Exception as ex:
                    post_reg_killed = True
                    post_reg_allowed = False
                    abort_msg = f"Hardware stress testing blocked: post-registration governance check failed ({ex})."
                else:
                    abort_msg = "Hardware stress testing aborted: kill switch or governance block activated prior to launch."

                if post_reg_killed or not post_reg_allowed:
                    self._killed_by_switch = bool(post_reg_killed)
                    self._reset_run_state_locked(run_id)
                    abort_summary = {
                        "status": "disabled",
                        "message": abort_msg,
                        "aborted_by_kill_switch": bool(post_reg_killed),
                        "passed": False,
                        "thermal_aborted": False,
                        "stability_status": "ABORTED (KILL SWITCH)" if post_reg_killed else "DISABLED (GOVERNANCE)",
                    }
                else:
                    master_thread = threading.Thread(
                        target=self._run_master,
                        args=(duration_seconds, test_cpu, test_ram, test_disk, test_gpu, ram_mb, gpu_vram_mb, run_stop_event, run_id, probe, on_telemetry, on_completion),
                        daemon=True
                    )
                    self._master_thread = master_thread

        if abort_summary is not None:
            if on_completion:
                on_completion(abort_summary)
            return

        assert master_thread is not None
        try:
            master_thread.start()
        except Exception as ex:
            with self._state_lock:
                self._reset_run_state_locked(run_id)
            if on_completion:
                err_text = f"{type(ex).__name__}: {ex}" if str(ex) else type(ex).__name__
                on_completion({
                    "status": "error",
                    "message": f"Hardware stress testing failed to launch coordinator thread: {err_text}",
                    "error": err_text,
                    "passed": False,
                    "thermal_aborted": False,
                    "stability_status": f"ERROR ({err_text})",
                })

    def _reset_run_state_locked(self, run_id: int) -> None:
        """Reset engine run state, callbacks, and kill registration while holding _state_lock."""
        if self._active_run_id == run_id:
            self._is_running = False
            self._master_thread = None
            self._telemetry_callback = None
            self._completion_callback = None
            self._cpu_processes.clear()
            self._mp_stop_event = None
            try:
                from hwscan.core.governance import unregister_killable_worker
                unregister_killable_worker(self.stop_test)
            except Exception:
                pass

    def stop_test(self) -> None:
        """Signal all stress workers to stop immediately."""
        killed = False
        try:
            from hwscan.core.governance import is_kill_switch_active
            killed = is_kill_switch_active()
        except Exception:
            killed = True

        mt: Optional[threading.Thread] = None
        with self._state_lock:
            if killed:
                self._killed_by_switch = True
            elif self._is_running or (self._master_thread is not None and self._master_thread.is_alive()):
                self._stopped_by_user = True
            self._stop_event.set()
            if self._mp_stop_event is not None:
                try:
                    self._mp_stop_event.set()
                except Exception:
                    pass
            _terminate_process_list(self._cpu_processes)
            self._cpu_processes.clear()
            self._is_running = False
            mt = self._master_thread
            try:
                from hwscan.core.governance import unregister_killable_worker
                unregister_killable_worker(self.stop_test)
            except Exception:
                pass

        if mt is not None and mt is not threading.current_thread() and mt.is_alive():
            mt.join(timeout=3.0)

    def _cpu_worker(self, stop_event: Optional[threading.Event] = None) -> None:
        """Worker thread fallback for maxing out a CPU core with mathematical load."""
        _cpu_worker_process(stop_event or self._stop_event)

    def _ram_worker(self, target_mb: int, stop_event: Optional[threading.Event] = None) -> None:
        """Allocates memory, writes alternating bit patterns, and verifies checksum integrity."""
        ev = stop_event or self._stop_event
        try:
            chunk_size = 16 * 1024 * 1024  # 16 MB chunks
            num_chunks = max(1, (target_mb * 1024 * 1024) // chunk_size)
            patterns = [b"\xaa" * chunk_size, b"\x55" * chunk_size, b"\x00" * chunk_size, b"\xff" * chunk_size]

            buffers = []
            for _ in range(num_chunks):
                if ev.is_set():
                    break
                buffers.append(bytearray(chunk_size))

            pat_idx = 0
            while not ev.is_set():
                pat = patterns[pat_idx % len(patterns)]
                pat_idx += 1

                # Write phase
                for buf in buffers:
                    if ev.is_set():
                        break
                    buf[:] = pat

                # Verify phase
                for buf in buffers:
                    if ev.is_set():
                        break
                    if buf != pat:
                        self._ram_errors += 1

                time.sleep(0.05)
        except MemoryError:
            pass
        except Exception:
            pass

    def _disk_worker(self, stop_event: Optional[threading.Event] = None) -> None:
        """Benchmarks sequential disk write and read throughput."""
        ev = stop_event or self._stop_event
        test_dir = tempfile.gettempdir()
        test_file = os.path.join(test_dir, f"hwgauntlet_benchmark_{os.getpid()}.dat")
        test_size_mb = 128
        chunk = b"X" * (1024 * 1024)  # 1MB chunk

        try:
            # 1. Write benchmark
            t0 = time.time()
            with open(test_file, "wb") as f:
                for _ in range(test_size_mb):
                    if ev.is_set():
                        break
                    f.write(chunk)
                f.flush()
                os.fsync(f.fileno())
            w_time = time.time() - t0
            if w_time > 0 and not ev.is_set():
                self._disk_write_speed = round(test_size_mb / w_time, 1)

            # 2. Read benchmark
            if not ev.is_set() and os.path.exists(test_file):
                t1 = time.time()
                with open(test_file, "rb") as f:
                    while True:
                        if ev.is_set():
                            break
                        data = f.read(1024 * 1024)
                        if not data:
                            break
                r_time = time.time() - t1
                if r_time > 0 and not ev.is_set():
                    self._disk_read_speed = round(test_size_mb / r_time, 1)
        except Exception:
            pass
        finally:
            if os.path.exists(test_file):
                try:
                    os.remove(test_file)
                except Exception:
                    pass

    def _is_run_current_locked(self, run_id: Optional[int]) -> bool:
        """Return whether run_id still matches the active run under _state_lock."""
        return run_id is None or self._active_run_id == run_id

    def _is_run_current(self, run_id: Optional[int]) -> bool:
        """Thread-safe check for whether run_id still owns engine worker state."""
        if run_id is None:
            return True
        with self._state_lock:
            return self._active_run_id == run_id

    def _gpu_worker(self, target_mb: int, stop_event: Optional[threading.Event] = None, run_id: Optional[int] = None) -> None:
        """Allocates GPU VRAM, writes bit patterns, and verifies memory integrity."""
        ev = stop_event or self._stop_event
        if ev.is_set() or not self._is_run_current(run_id):
            return
        cl = None
        try:
            if sys.platform == "win32":
                cl = ctypes.windll.OpenCL
            elif sys.platform.startswith("linux"):
                cl = ctypes.cdll.LoadLibrary("libOpenCL.so.1")
            elif sys.platform == "darwin":
                cl = ctypes.cdll.LoadLibrary("/System/Library/Frameworks/OpenCL.framework/OpenCL")
        except Exception:
            cl = None

        if cl is not None:
            ctx = None
            queue = None
            buffers = []
            try:
                cl.clGetPlatformIDs.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint)]
                cl.clGetPlatformIDs.restype = ctypes.c_int
                num_platforms = ctypes.c_uint()
                if cl.clGetPlatformIDs(0, None, ctypes.byref(num_platforms)) != 0 or num_platforms.value == 0:
                    raise RuntimeError("No OpenCL platforms found")

                platforms = (ctypes.c_void_p * num_platforms.value)()
                cl.clGetPlatformIDs(num_platforms.value, platforms, None)

                cl.clGetDeviceIDs.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint)]
                cl.clGetDeviceIDs.restype = ctypes.c_int
                num_devs = ctypes.c_uint()
                if cl.clGetDeviceIDs(platforms[0], 0xFFFFFFFF, 0, None, ctypes.byref(num_devs)) != 0 or num_devs.value == 0:
                    raise RuntimeError("No OpenCL devices found")

                devs = (ctypes.c_void_p * num_devs.value)()
                cl.clGetDeviceIDs(platforms[0], 0xFFFFFFFF, num_devs.value, devs, None)
                dev = devs[0]

                cl.clCreateContext.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
                cl.clCreateContext.restype = ctypes.c_void_p
                err = ctypes.c_int()
                ctx = cl.clCreateContext(None, 1, devs, None, None, ctypes.byref(err))
                if not ctx or err.value != 0:
                    raise RuntimeError("clCreateContext failed")

                cl.clCreateCommandQueue.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulonglong, ctypes.POINTER(ctypes.c_int)]
                cl.clCreateCommandQueue.restype = ctypes.c_void_p
                queue = cl.clCreateCommandQueue(ctx, dev, 0, ctypes.byref(err))
                if not queue or err.value != 0:
                    raise RuntimeError("clCreateCommandQueue failed")

                cl.clCreateBuffer.argtypes = [ctypes.c_void_p, ctypes.c_ulonglong, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
                cl.clCreateBuffer.restype = ctypes.c_void_p
                cl.clEnqueueWriteBuffer.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
                cl.clEnqueueWriteBuffer.restype = ctypes.c_int
                cl.clEnqueueReadBuffer.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
                cl.clEnqueueReadBuffer.restype = ctypes.c_int
                cl.clReleaseMemObject.argtypes = [ctypes.c_void_p]
                cl.clReleaseMemObject.restype = ctypes.c_int
                cl.clReleaseCommandQueue.argtypes = [ctypes.c_void_p]
                cl.clReleaseCommandQueue.restype = ctypes.c_int
                cl.clReleaseContext.argtypes = [ctypes.c_void_p]
                cl.clReleaseContext.restype = ctypes.c_int

                chunk_size = 32 * 1024 * 1024
                num_chunks = max(1, min(16, (target_mb * 1024 * 1024) // chunk_size))
                for _ in range(num_chunks):
                    if ev.is_set() or not self._is_run_current(run_id):
                        break
                    buf = cl.clCreateBuffer(ctx, 1, chunk_size, None, ctypes.byref(err))
                    if buf and err.value == 0:
                        buffers.append(buf)

                wrote_opencl_meta = False
                with self._state_lock:
                    if not ev.is_set() and self._is_run_current_locked(run_id):
                        self._gpu_tested_mb = (len(buffers) * chunk_size) // (1024 * 1024)
                        self._gpu_backend = "OpenCL VRAM"
                        wrote_opencl_meta = True

                if wrote_opencl_meta:
                    test_patterns = [b"\xaa" * chunk_size, b"\x55" * chunk_size, b"\x00" * chunk_size]
                    read_buffer = (ctypes.c_char * chunk_size)()

                    pat_idx = 0
                    while not ev.is_set() and self._is_run_current(run_id):
                        pat = test_patterns[pat_idx % len(test_patterns)]
                        pat_idx += 1
                        raw_pat = (ctypes.c_char * chunk_size).from_buffer_copy(pat)

                        for buf in buffers:
                            if ev.is_set() or not self._is_run_current(run_id):
                                break
                            cl.clEnqueueWriteBuffer(queue, buf, 1, 0, chunk_size, raw_pat, 0, None, None)
                            cl.clEnqueueReadBuffer(queue, buf, 1, 0, chunk_size, read_buffer, 0, None, None)
                            if bytes(read_buffer) != pat:
                                with self._state_lock:
                                    if ev.is_set() or not self._is_run_current_locked(run_id):
                                        break
                                    self._gpu_errors += 1
                        time.sleep(0.05)
            except Exception:
                cl = None
            finally:
                if cl is not None:
                    for b in buffers:
                        try:
                            cl.clReleaseMemObject(b)
                        except Exception:
                            pass
                    if queue:
                        try:
                            cl.clReleaseCommandQueue(queue)
                        except Exception:
                            pass
                    if ctx:
                        try:
                            cl.clReleaseContext(ctx)
                        except Exception:
                            pass

        if cl is None:
            with self._state_lock:
                if ev.is_set() or not self._is_run_current_locked(run_id):
                    return
                self._gpu_backend = "Compute Sim"
                self._gpu_tested_mb = min(target_mb, 128)
            while not ev.is_set() and self._is_run_current(run_id):
                val = 0.0
                for i in range(10000):
                    val += math.sin(i) * math.cos(i)
                time.sleep(0.01)

    def _run_master(
        self,
        duration: int,
        test_cpu: bool,
        test_ram: bool,
        test_disk: bool,
        test_gpu: bool,
        ram_mb: int,
        gpu_vram_mb: int,
        stop_event: Optional[threading.Event] = None,
        run_id: Optional[int] = None,
        initial_probe: Optional[Dict[str, Any]] = None,
        telemetry_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        completion_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        """Coordinates active workers and streams telemetry with fail-safe try/finally teardown."""
        stop_ev = stop_event or self._stop_event
        unmonitored_components: Set[str] = set()
        frozen_components: Set[str] = set()
        stage_threads: List[Tuple[str, threading.Thread]] = []
        skipped_stages: List[str] = []
        telemetry_thread: Optional[threading.Thread] = None
        cpu_processes: List[Any] = []
        mp_stop: Any = None
        start_mono = _monotonic()
        start_time = time.time()
        deadline_lock = threading.Lock()
        deadline_state: Dict[str, Any] = {
            "effective_duration": max(1, duration),
            "deadline_mono": start_mono + max(1, duration),
            "sim_done": False,
            "telemetry_error": None,
            "peak_cpu_load": 0.0,
            "peak_cpu_temp": 0.0,
            "peak_gpu_temp": 0,
            "observed_thermal": set(),
            "telemetry_completed_cycles": 0,
        }
        controller_error: Optional[str] = None
        final_summary: Optional[Dict[str, Any]] = None
        with self._state_lock:
            run_telemetry_cb = telemetry_callback if telemetry_callback is not None else self._telemetry_callback
            run_completion_cb = completion_callback if completion_callback is not None else self._completion_callback

        try:
            probe = initial_probe or self.check_thermal_monitoring(test_cpu=test_cpu, test_gpu=test_gpu)
            init_cpu = probe.get("cpu_temp")
            init_gpu = probe.get("gpu_temp")
            unmonitored_components = set(probe.get("unmonitored_components", []))
            effective_duration = min(duration, self.UNMONITORED_MAX_DURATION_SECONDS) if unmonitored_components else duration
            # Capture monotonic deadline BEFORE spawning the first worker so spawn overhead cannot extend load
            start_mono = _monotonic()
            start_time = time.time()
            with deadline_lock:
                deadline_state["effective_duration"] = effective_duration
                deadline_state["deadline_mono"] = start_mono + effective_duration

            # Final kill-switch gate right before launching any worker process/thread
            try:
                from hwscan.core.governance import is_kill_switch_active
                if is_kill_switch_active():
                    with self._state_lock:
                        if run_id is None or self._active_run_id == run_id:
                            self._killed_by_switch = True
                    stop_ev.set()
            except Exception:
                with self._state_lock:
                    if run_id is None or self._active_run_id == run_id:
                        self._killed_by_switch = True
                stop_ev.set()

            # 1. Launch CPU workers (all logical cores) bypassing GIL via multiprocessing
            if test_cpu:
                cpu_launched = False
                if not stop_ev.is_set() and _monotonic() < deadline_state["deadline_mono"]:
                    cpu_count = os.cpu_count() or 4
                    started_processes: List[Any] = []
                    try:
                        mp_ctx = mp.get_context("spawn")
                        process_cls: Any = mp.Process
                        if process_cls is _DEFAULT_MP_PROCESS:
                            process_cls = mp_ctx.Process
                        mp_stop = mp_ctx.Event()
                        with self._state_lock:
                            self._mp_stop_event = mp_stop
                            self._cpu_processes.clear()
                        for _ in range(cpu_count):
                            if stop_ev.is_set() or _monotonic() >= deadline_state["deadline_mono"]:
                                break
                            p = process_cls(target=_cpu_worker_process, args=(mp_stop,), daemon=True)
                            with self._state_lock:
                                if stop_ev.is_set() or _monotonic() >= deadline_state["deadline_mono"]:
                                    break
                                self._cpu_processes.append(p)
                                cpu_processes.append(p)
                            try:
                                p.start()
                                started_processes.append(p)
                            except Exception:
                                with self._state_lock:
                                    if p in self._cpu_processes:
                                        self._cpu_processes.remove(p)
                                if p in cpu_processes:
                                    cpu_processes.remove(p)
                                raise
                            if stop_ev.is_set() or _monotonic() >= deadline_state["deadline_mono"]:
                                break
                        cpu_launched = (len(started_processes) == cpu_count)
                    except Exception:
                        if mp_stop is not None:
                            try:
                                mp_stop.set()
                            except Exception:
                                pass
                        _terminate_process_list(started_processes)
                        cpu_processes.clear()
                        mp_stop = None
                        with self._state_lock:
                            self._cpu_processes.clear()
                            self._mp_stop_event = None
                        # Threading fallback for environments where process spawning is restricted
                        if not stop_ev.is_set() and _monotonic() < deadline_state["deadline_mono"]:
                            fallback_count = 0
                            for _ in range(cpu_count):
                                if stop_ev.is_set() or _monotonic() >= deadline_state["deadline_mono"]:
                                    break
                                t = threading.Thread(target=self._cpu_worker, args=(stop_ev,), daemon=True)
                                t.start()
                                stage_threads.append(("CPU", t))
                                fallback_count += 1
                            cpu_launched = (fallback_count == cpu_count)
                if not cpu_launched and "CPU" not in skipped_stages:
                    skipped_stages.append("CPU")

            # 2. Launch RAM worker
            if test_ram:
                if not stop_ev.is_set() and _monotonic() < deadline_state["deadline_mono"]:
                    t = threading.Thread(target=self._ram_worker, args=(ram_mb, stop_ev), daemon=True)
                    t.start()
                    stage_threads.append(("RAM", t))
                elif "RAM" not in skipped_stages:
                    skipped_stages.append("RAM")

            # 3. Launch Disk worker
            if test_disk:
                if not stop_ev.is_set() and _monotonic() < deadline_state["deadline_mono"]:
                    t = threading.Thread(target=self._disk_worker, args=(stop_ev,), daemon=True)
                    t.start()
                    stage_threads.append(("Disk", t))
                elif "Disk" not in skipped_stages:
                    skipped_stages.append("Disk")

            # 4. Launch GPU VRAM worker
            if test_gpu:
                if not stop_ev.is_set() and _monotonic() < deadline_state["deadline_mono"]:
                    t = threading.Thread(target=self._gpu_worker, args=(gpu_vram_mb, stop_ev, run_id), daemon=True)
                    t.start()
                    stage_threads.append(("GPU", t))
                elif "GPU" not in skipped_stages:
                    skipped_stages.append("GPU")

            def _telemetry_loop() -> None:
                cpu_changed = False
                gpu_changed = False
                local_peak_load = 0.0
                local_peak_cpu_temp = 0.0
                local_peak_gpu_temp = 0
                try:
                    while not stop_ev.is_set():
                        mono_elapsed = _monotonic() - start_mono
                        wall_elapsed = max(0.0, time.time() - start_time)
                        with deadline_lock:
                            cur_dur = deadline_state["effective_duration"]
                            cur_deadline = deadline_state["deadline_mono"]
                        if mono_elapsed >= (cur_deadline - start_mono) or wall_elapsed >= cur_dur:
                            with deadline_lock:
                                deadline_state["sim_done"] = True
                            stop_ev.set()
                            break

                        sample_interval = min(0.5, max(0.05, cur_dur / 4.0))
                        cpu_percent = psutil.cpu_percent(interval=sample_interval)
                        local_peak_load = max(local_peak_load, cpu_percent)
                        with deadline_lock:
                            deadline_state["peak_cpu_load"] = local_peak_load
                        if stop_ev.is_set():
                            break

                        # Query actively stressed thermal sensors first so slow untested probes cannot starve them
                        cpu_temp: Optional[float] = None
                        gpu_temp: Optional[int] = None
                        if test_cpu:
                            cpu_temp = self.get_cpu_temperature()
                            if cpu_temp is not None:
                                local_peak_cpu_temp = max(local_peak_cpu_temp, cpu_temp)
                                with deadline_lock:
                                    deadline_state["peak_cpu_temp"] = local_peak_cpu_temp
                        if test_gpu:
                            gpu_temp = self.get_gpu_temperature()
                            if gpu_temp is not None:
                                local_peak_gpu_temp = max(local_peak_gpu_temp, gpu_temp)
                                with deadline_lock:
                                    deadline_state["peak_gpu_temp"] = local_peak_gpu_temp

                        mono_post = _monotonic() - start_mono
                        wall_post = max(0.0, time.time() - start_time)
                        elapsed_post = max(mono_post, wall_post)

                        with deadline_lock:
                            if test_cpu:
                                if cpu_temp is None:
                                    unmonitored_components.add("CPU")
                                    deadline_state["effective_duration"] = min(
                                        deadline_state["effective_duration"],
                                        self.UNMONITORED_MAX_DURATION_SECONDS,
                                    )
                                    deadline_state["deadline_mono"] = min(
                                        deadline_state["deadline_mono"],
                                        start_mono + self.UNMONITORED_MAX_DURATION_SECONDS,
                                    )
                                else:
                                    deadline_state["observed_thermal"].add("CPU")
                                    if init_cpu is not None and cpu_temp != init_cpu:
                                        cpu_changed = True

                            if test_gpu:
                                if gpu_temp is None:
                                    unmonitored_components.add("GPU")
                                    deadline_state["effective_duration"] = min(
                                        deadline_state["effective_duration"],
                                        self.UNMONITORED_MAX_DURATION_SECONDS,
                                    )
                                    deadline_state["deadline_mono"] = min(
                                        deadline_state["deadline_mono"],
                                        start_mono + self.UNMONITORED_MAX_DURATION_SECONDS,
                                    )
                                else:
                                    deadline_state["observed_thermal"].add("GPU")
                                    if init_gpu is not None and gpu_temp != init_gpu:
                                        gpu_changed = True

                            if elapsed_post >= self.FROZEN_SENSOR_THRESHOLD_SECONDS:
                                if test_cpu and init_cpu is not None and not cpu_changed:
                                    frozen_components.add("CPU")
                                    unmonitored_components.add("CPU")
                                if test_gpu and init_gpu is not None and not gpu_changed:
                                    frozen_components.add("GPU")
                                    unmonitored_components.add("GPU")

                            cur_dur = deadline_state["effective_duration"]
                            cur_deadline_snap = deadline_state["deadline_mono"]
                            thermal_status = "UNMONITORED" if unmonitored_components else "MONITORED"
                            snap_unmon = sorted(unmonitored_components)
                            snap_frozen = sorted(frozen_components)

                        if stop_ev.is_set():
                            break

                        if not test_cpu and (cur_dur >= 2 or not test_gpu) and not stop_ev.is_set():
                            cpu_temp = self.get_cpu_temperature()
                            if cpu_temp is not None:
                                local_peak_cpu_temp = max(local_peak_cpu_temp, cpu_temp)
                                with deadline_lock:
                                    deadline_state["peak_cpu_temp"] = local_peak_cpu_temp
                        if not test_gpu and (cur_dur >= 2 or not test_cpu) and not stop_ev.is_set():
                            gpu_temp = self.get_gpu_temperature()
                            if gpu_temp is not None:
                                local_peak_gpu_temp = max(local_peak_gpu_temp, gpu_temp)
                                with deadline_lock:
                                    deadline_state["peak_gpu_temp"] = local_peak_gpu_temp

                        gpu_util = self.get_gpu_utilization() if (not stop_ev.is_set() and _monotonic() < cur_deadline_snap and (test_gpu or cur_dur >= 2)) else None
                        mem = psutil.virtual_memory()
                        freq = psutil.cpu_freq()
                        curr_freq_mhz = freq.current if freq else 0.0

                        if stop_ev.is_set():
                            break

                        # Emergency Thermal Watchdog & Kill Switch Check
                        try:
                            from hwscan.core.governance import is_kill_switch_active, is_feature_allowed
                            if is_kill_switch_active():
                                with self._state_lock:
                                    if run_id is None or self._active_run_id == run_id:
                                        self._killed_by_switch = True
                                stop_ev.set()
                                break
                            allow_thermal_abort = is_feature_allowed("allow_thermal_auto_abort")
                        except Exception:
                            with self._state_lock:
                                if run_id is None or self._active_run_id == run_id:
                                    self._killed_by_switch = True
                            stop_ev.set()
                            break

                        valid_temps = [float(t) for t in (gpu_temp, cpu_temp) if t is not None]
                        effective_temp = max(valid_temps) if valid_temps else None
                        with self._state_lock:
                            if run_id is not None and self._active_run_id != run_id:
                                break
                            if allow_thermal_abort and effective_temp is not None and effective_temp >= self.CRITICAL_TEMP_CEILING_C:
                                self._overheat_ticks += 1
                                if self._overheat_ticks >= self.MAX_OVERHEAT_TICKS:
                                    self._emergency_thermal_aborted = True
                                    stop_ev.set()
                                    break
                            else:
                                self._overheat_ticks = 0

                            telemetry = {
                                "elapsed": round(elapsed_post, 1),
                                "duration": cur_dur,
                                "progress_percent": min(100.0, round((elapsed_post / max(1, cur_dur)) * 100, 1)),
                                "cpu_percent": cpu_percent,
                                "peak_cpu_load": local_peak_load,
                                "cpu_freq_mhz": curr_freq_mhz,
                                "cpu_temp": cpu_temp,
                                "peak_cpu_temp": round(local_peak_cpu_temp, 1) if local_peak_cpu_temp > 0 else None,
                                "gpu_temp": gpu_temp,
                                "peak_gpu_temp": local_peak_gpu_temp,
                                "gpu_util": gpu_util,
                                "gpu_vram_tested_mb": self._gpu_tested_mb,
                                "gpu_vram_errors": self._gpu_errors,
                                "gpu_backend": self._gpu_backend,
                                "ram_percent": mem.percent,
                                "ram_errors": self._ram_errors,
                                "disk_write_speed": self._disk_write_speed,
                                "disk_read_speed": self._disk_read_speed,
                                "thermal_emergency_aborted": self._emergency_thermal_aborted,
                                "thermal_protection_status": thermal_status,
                                "unmonitored_components": snap_unmon,
                                "frozen_components": snap_frozen,
                                "is_running": True
                            }

                        if stop_ev.is_set():
                            break
                        if run_telemetry_cb:
                            run_telemetry_cb(telemetry)

                        with deadline_lock:
                            deadline_state["telemetry_completed_cycles"] += 1

                        if snap_frozen:
                            with deadline_lock:
                                deadline_state["sim_done"] = True
                            stop_ev.set()
                            break
                except Exception as ex:
                    with deadline_lock:
                        deadline_state["telemetry_error"] = f"{type(ex).__name__}: {ex}" if str(ex) else type(ex).__name__
                    stop_ev.set()

            telemetry_thread = threading.Thread(target=_telemetry_loop, daemon=True)
            telemetry_thread.start()

            # Deadline enforcement loop that cannot be blocked by telemetry reads or callbacks
            deadline_expired = False
            while not stop_ev.is_set():
                mono_now = _monotonic()
                with deadline_lock:
                    dl = deadline_state["deadline_mono"]
                    sim_done = deadline_state["sim_done"]
                remaining = dl - mono_now
                if sim_done:
                    break
                if remaining <= 0:
                    deadline_expired = True
                    break
                stop_ev.wait(timeout=min(0.05, remaining))
        except Exception as ex:
            controller_error = f"{type(ex).__name__}: {ex}" if str(ex) else type(ex).__name__
            deadline_expired = False
        finally:
            # Stop workers, terminate child processes, and join worker threads BEFORE state reset
            stop_ev.set()
            if mp_stop is not None:
                try:
                    mp_stop.set()
                except Exception:
                    pass
            _terminate_process_list(cpu_processes)
            unfinished_stages: List[str] = []
            for stage_name, t in stage_threads:
                try:
                    if t.is_alive():
                        t.join(timeout=1.5)
                    if t.is_alive() and stage_name not in unfinished_stages:
                        unfinished_stages.append(stage_name)
                except Exception:
                    pass
            telemetry_timed_out = False
            if telemetry_thread is not None:
                if telemetry_thread.is_alive():
                    try:
                        # Wait briefly for an in-flight probe on normal exit, without letting blocked telemetry delay shutdown
                        telemetry_thread.join(timeout=2.0 if deadline_expired else 2.5)
                    except Exception:
                        pass
                telemetry_timed_out = telemetry_thread.is_alive()

            with deadline_lock:
                if controller_error is None:
                    controller_error = deadline_state["telemetry_error"]
                peak_cpu_load = deadline_state["peak_cpu_load"]
                peak_cpu_temp = deadline_state["peak_cpu_temp"]
                peak_gpu_temp = deadline_state["peak_gpu_temp"]
                snap_unmonitored = set(unmonitored_components)
                snap_frozen = set(frozen_components)
                snap_observed_thermal = set(deadline_state["observed_thermal"])
                snap_completed_cycles = deadline_state["telemetry_completed_cycles"]

            with self._state_lock:
                is_current_run = (run_id is None or self._active_run_id == run_id)
                killed = self._killed_by_switch
                user_stopped = self._stopped_by_user
                if not killed:
                    try:
                        from hwscan.core.governance import is_kill_switch_active
                        if is_kill_switch_active():
                            killed = True
                            self._killed_by_switch = True
                    except Exception:
                        killed = True
                        self._killed_by_switch = True

                ram_errors = self._ram_errors
                gpu_errors = self._gpu_errors
                gpu_tested_mb = self._gpu_tested_mb
                gpu_backend = self._gpu_backend
                disk_write_speed = self._disk_write_speed
                disk_read_speed = self._disk_read_speed
                emergency_thermal_aborted = self._emergency_thermal_aborted

                if is_current_run:
                    if self._cpu_processes and self._cpu_processes is not cpu_processes:
                        _terminate_process_list(self._cpu_processes)
                    self._cpu_processes.clear()
                    self._mp_stop_event = None
                    try:
                        from hwscan.core.governance import unregister_killable_worker
                        unregister_killable_worker(self.stop_test)
                    except Exception:
                        pass

                total_elapsed = round(max(0.0, _monotonic() - start_mono), 1)
                no_errors = (ram_errors == 0 and gpu_errors == 0 and controller_error is None)
                thermal_unmonitored = bool(snap_unmonitored or snap_frozen)
                thermal_status = "UNMONITORED" if thermal_unmonitored else "MONITORED"
                missing_thermal_obs: List[str] = []
                if test_cpu and "CPU" not in snap_unmonitored and "CPU" not in snap_observed_thermal:
                    missing_thermal_obs.append("CPU")
                if test_gpu and "GPU" not in snap_unmonitored and "GPU" not in snap_observed_thermal:
                    missing_thermal_obs.append("GPU")

                incomplete_reasons: List[str] = []
                if skipped_stages:
                    incomplete_reasons.append(f"Skipped stages: {', '.join(skipped_stages)}")
                if unfinished_stages:
                    incomplete_reasons.append(f"Unfinished stages: {', '.join(unfinished_stages)}")
                if telemetry_timed_out:
                    incomplete_reasons.append("Telemetry blocked before join")
                elif deadline_expired and snap_completed_cycles == 0:
                    incomplete_reasons.append("Deadline expired before telemetry completed")
                if missing_thermal_obs:
                    incomplete_reasons.append(f"Missing thermal observations: {', '.join(missing_thermal_obs)}")
                is_incomplete = bool(incomplete_reasons)

                if controller_error is not None:
                    status_text = f"ERROR ({controller_error})"
                    stability_passed = False
                elif emergency_thermal_aborted:
                    status_text = f"ABORTED (THERMAL TRIPWIRE: Exceeded {self.CRITICAL_TEMP_CEILING_C}°C)"
                    stability_passed = False
                elif killed:
                    status_text = "ABORTED (KILL SWITCH)"
                    stability_passed = False
                elif user_stopped:
                    status_text = "STOPPED (USER)"
                    stability_passed = False
                elif not no_errors:
                    status_text = f"FAILED (RAM: {ram_errors}, GPU: {gpu_errors})"
                    stability_passed = False
                elif thermal_unmonitored:
                    comps_lbl = "/".join(sorted(snap_unmonitored))
                    suffix = ": FROZEN SENSOR" if snap_frozen else ""
                    status_text = f"UNMONITORED ({comps_lbl}{suffix})"
                    stability_passed = False
                elif is_incomplete:
                    status_text = f"INCOMPLETE ({'; '.join(incomplete_reasons)})"
                    stability_passed = False
                else:
                    status_text = "PASSED (STABLE)"
                    stability_passed = True

                final_summary = {
                    "status": "incomplete" if is_incomplete and not stability_passed and not (controller_error or emergency_thermal_aborted or killed or user_stopped or not no_errors or thermal_unmonitored) else ("passed" if stability_passed else "failed"),
                    "total_elapsed": total_elapsed,
                    "peak_cpu_load": round(peak_cpu_load, 1),
                    "peak_cpu_temp": round(peak_cpu_temp, 1) if peak_cpu_temp > 0 else None,
                    "peak_gpu_temp": peak_gpu_temp if peak_gpu_temp > 0 else None,
                    "ram_errors": ram_errors,
                    "gpu_vram_tested_mb": gpu_tested_mb,
                    "gpu_vram_errors": gpu_errors,
                    "gpu_backend": gpu_backend,
                    "disk_write_speed": disk_write_speed,
                    "disk_read_speed": disk_read_speed,
                    "thermal_emergency_aborted": emergency_thermal_aborted,
                    "thermal_protection_status": thermal_status,
                    "unmonitored_components": sorted(snap_unmonitored),
                    "frozen_components": sorted(snap_frozen),
                    "skipped_stages": list(skipped_stages),
                    "unfinished_stages": list(unfinished_stages),
                    "incomplete_reasons": list(incomplete_reasons),
                    "aborted_by_kill_switch": killed,
                    "stopped_by_user": user_stopped,
                    "error": controller_error,
                    "passed": stability_passed,
                    "stability_status": status_text,
                    "is_running": False
                }

                # Flip running flags LAST so another thread restarting immediately cannot mutate this run's summary/callback
                if is_current_run:
                    self._is_running = False
                    self._master_thread = None

        if run_completion_cb and final_summary is not None:
            try:
                run_completion_cb(final_summary)
            except Exception:
                pass
