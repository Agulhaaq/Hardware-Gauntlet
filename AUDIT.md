# Architecture & Upgrade Audit (AUDIT.md)

**Project:** Hardware Gauntlet  
**Branch:** `upgrade/audit-2026-10-18`  
**Date:** 2026-10-18  
**Baseline Test Status:** 169 passed in 75.41s  
**Baseline Build Status:** Standalone executable build verified (`HardwareGauntlet.exe`)  

---

## 1. Prioritized Audit Matrix

| Item # | Priority | Area | Finding | Recommendation | Effort | Risk | Files Affected | Status |
| :---: | :--- | :--- | :--- | :--- | :---: | :---: | :--- | :---: |
| **1** | **Critical** | Security | **[Confirmed] Unescaped JSON in HTML report script tag allows DOM XSS.** In `hwscan/reporters/html_reporter.py:517-519`, `report_json` is interpolated directly into `<script id="report-data" type="application/json">{report_json}</script>`. Unescaped `</script>` sequences in scanned hardware properties (e.g. malicious USB volume label, peripheral name) allow HTML/JavaScript injection. | Replace `</` with `<\u002f` in `report_json` before embedding into `<script>` tags. | **S** | Very Low | [`hwscan/reporters/html_reporter.py:517-519`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/reporters/html_reporter.py#L517-L519) | Completed |
| **2** | **Critical** | Security | **[Confirmed] Unsigned hot-patch execution allows arbitrary code loading.** In `hwscan/core/update_channel.py:242-244` and `hwscan/cli.py:212`, `apply_patch_bundle()` accepts `expected_sha256=""` and skips checksum verification when `--apply-patch` is invoked, extracting arbitrary ZIPs directly into `patches/` and prepending to `sys.path`. | Enforce mandatory SHA-256 verification and introduce digital signature / hash validation for all applied patches. Reject empty hashes. | **M** | Low | [`hwscan/core/update_channel.py:242-244`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/core/update_channel.py#L242-L244), [`hwscan/cli.py:212`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/cli.py#L212) | Completed |
| **3** | **High** | Architecture | **[Confirmed] Agent concurrency flaw: CPU stress testing is throttled by the GIL.** In `hwscan/core/stress_test.py:191-200, 408-414`, `_cpu_worker()` runs Python bytecode in `threading.Thread`. Due to CPython's Global Interpreter Lock (GIL), threads cannot run concurrently across multiple physical CPU cores. Stress testing only loads ~1 core while contending for the GIL. | Refactor CPU stress test workers to use `multiprocessing.Process` so each worker runs in a separate process that bypasses the GIL and loads independent cores. | **M** | Low | [`hwscan/core/stress_test.py:191-200`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/core/stress_test.py#L191-L200) | Completed |
| **4** | **High** | Performance | **[Confirmed] Synchronous full hardware scan on every web request.** In `hwscan/web/server.py:507, 540, 548, 558`, every request to `/`, `/api/scan`, and `/export/*` synchronously triggers `self.engine.run_full_scan()`. Probing WMI, PowerShell CIM, and storage devices takes 1.2–2.5s, bottlenecking worker threads on concurrent requests. | Implement thread-safe scan memoization / caching with a configurable 5-second TTL in `HardwareScannerEngine`. | **S** | Very Low | [`hwscan/core/system_info.py:30-45`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/core/system_info.py), [`hwscan/web/server.py:507`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/web/server.py#L507) | Completed |
| **5** | **High** | Security | **[Confirmed] Unix single-instance lock file collision across multi-user environments.** In `hwscan/core/instance_guard.py:117`, non-Windows systems place the lock file at `/tmp/hardware_gauntlet_instance.lock`. In multi-user Linux/macOS environments, User B crashes with `PermissionError` if User A created the lock with `0644`. | Append user UID to lockfile path: `f"hardware_gauntlet_{os.getuid()}.lock"`. | **S** | Very Low | [`hwscan/core/instance_guard.py:117`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/core/instance_guard.py#L117) | Completed |
| **6** | **High** | Reliability | **[Confirmed] Destructive global cache deletion in cleanup.** In `hwscan/core/cleanup.py:172-178, 191-197`, storage optimization indiscriminately purges all of `~/.cache` on Linux and `~/Library/Caches` on macOS, destroying active application sockets, font caches, and IDE runtime state. | Restrict cleanup targets to safe application cache directories (e.g. `~/.cache/pip`, `~/.cache/thumbnails`, `~/.cache/mesa_shader_cache`). | **S** | Low | [`hwscan/core/cleanup.py:172-197`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/core/cleanup.py#L172-L197) | Completed |
| **7** | **Medium** | Runtime | **[Confirmed] EOL Python runtime target declared.** In `pyproject.toml:13`, `requires-python = ">=3.8"`. Python 3.8 and 3.9 are officially End-of-Life. CI only tests 3.10+. | Update `requires-python = ">=3.10"` to align with active security support and CI test matrix. | **S** | Very Low | [`pyproject.toml:13`](file:///C:/Gemini/Project/Hardware%20Gautlet/pyproject.toml#L13) | Completed |
| **8** | **Medium** | Security | **[Confirmed] Web portal token exposure in query parameters.** In `hwscan/web/server.py:439-442`, tokens are accepted in URL query parameters (`?token=...`), risking leakage in browser history and proxy logs. | Deprecate query token; issue warning in logs and encourage `Authorization: Bearer <token>` header. | **S** | Low | [`hwscan/web/server.py:439-442`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/web/server.py#L439-L442) | Completed |
| **9** | **Medium** | DevOps | **[Confirmed] CI builds Windows executable only.** In `.github/workflows/ci.yml:42-68`, standalone binary compilation is only configured for Windows. Linux and macOS standalone builds are missing from CI. | Add Linux binary and macOS universal build jobs to GitHub Actions. | **M** | Low | [`.github/workflows/ci.yml:42-68`](file:///C:/Gemini/Project/Hardware%20Gautlet/.github/workflows/ci.yml#L42-L68) | Completed |
| **10** | **Low** | Code Quality | **[Confirmed] Redundant legacy packaging config.** `setup.py:1-18` duplicates packaging metadata already declared in `pyproject.toml:1-41`. | Deprecate/clean `setup.py` and rely on PEP 517/621 `pyproject.toml`. | **S** | Very Low | [`setup.py:1-18`](file:///C:/Gemini/Project/Hardware%20Gautlet/setup.py#L1-L18) | Completed |
| **11** | **Low** | UX | **[Confirmed] High-DPI scaling not explicitly declared in Tkinter GUI.** In `hwscan/gui.py:74-76`, `SetProcessDpiAwareness` is not initialized, risking blurred rendering on 150%+ display scaling on Windows. | Explicitly invoke `ctypes.windll.shcore.SetProcessDpiAwareness(1)` at startup. | **S** | Very Low | [`hwscan/gui.py:74`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/gui.py#L74) | Completed |
| **12** | **Medium** | Architecture | **[Confirmed] Monolithic `gui.py` file (2,719 lines).** Widgets, layout, controllers, and OS hooks are tightly coupled in one giant file. | Break into modular subpackages (`components/`, `views/`, `themes/`). *(Deferred to human review due to size & scope).* | **L** | Medium | [`hwscan/gui.py`](file:///C:/Gemini/Project/Hardware%20Gautlet/hwscan/gui.py) | **Deferred** |

---

## 2. Categorization & Auto-Triage Summary

* **To Implement in Current Run (Phase 4):**
  * Item #1 (Critical): HTML XSS Patch in `html_reporter.py`
  * Item #2 (Critical): Enforce Checksum Verification on Hot-Patches in `update_channel.py` & `cli.py`
  * Item #3 (High): CPU Stress Engine Multiprocessing in `stress_test.py`
  * Item #4 (High): 5-Second Scan Cache in `system_info.py`
  * Item #5 (High): User-Scoped Unix Lockfile in `instance_guard.py`
  * Item #6 (High): Safe Cache Directory Cleanup in `cleanup.py`
  * Item #7 (Medium): Python >=3.10 Runtime Target in `pyproject.toml`
  * Item #8 (Medium): Web Auth Token Deprecation Warning in `server.py`
  * Item #9 (Medium): Cross-Platform CI Matrix Expansion in `ci.yml`
  * Item #10 (Low): Clean Legacy `setup.py` Redundancy
  * Item #11 (Low): Windows High-DPI Scaling Initialization in `gui.py`

* **Deferred:**
  * Item #12 (Monolithic `gui.py` full refactor): Refactoring 2,719 lines into 8 separate component files carries high regression risk for UI layout bindings without human visual review.
