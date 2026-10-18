# Architectural Decision Record (DECISIONS.md)

This log records autonomous decisions made during the execution of the upgrade audit on branch `upgrade/audit-2026-10-18`.

---

## ADR-001: Safe HTML Script Tag Escaping (Item #1)
* **Decision:** Replace all occurrences of `</` with `<\u002f` when serializing `report_json` into `<script>` tags in `hwscan/reporters/html_reporter.py`.
* **Reasoning:** JSON standard allows unicode escaping of slashes. Browsers parsing `<script>` tags terminate the script execution context upon encountering `</script>` regardless of string quotes. By escaping forward slashes as `\u002f`, valid JSON parsing is completely preserved while rendering script tag breakouts syntactically impossible.

## ADR-002: Mandatory SHA-256 for Hot-Patches (Item #2)
* **Decision:** Require a non-empty `expected_sha256` hash in `apply_patch_bundle()` and reject any patch attempt without verification. In the CLI `--apply-patch <file>`, require either a `--sha256 <hash>` flag or a matching `.sha256` file next to the patch bundle.
* **Reasoning:** In-place hot patching modifies Python module import paths via `sys.path.insert(0, patch_dir)`. Allowing unverified ZIP files permits arbitrary code execution if an attacker drops a malicious ZIP. Enforcing hash checks prevents untrusted payload execution.

## ADR-003: Process-Based CPU Stress Testing (Item #3)
* **Decision:** Transition `_cpu_worker` from `threading.Thread` to `multiprocessing.Process` with `freeze_support()` enabled.
* **Reasoning:** In CPython, Python threads share the Global Interpreter Lock (GIL). A multi-threaded CPU stress loop in Python code only executes on one core at a time, failing to stress multi-core hardware. Processes have independent GIL instances and memory spaces, enabling full 100% saturation across all cores.

## ADR-004: In-Memory TTL Scan Caching (Item #4)
* **Decision:** Implement a 5-second in-memory memoization cache in `HardwareScannerEngine.run_full_scan(max_age_seconds=5.0)`.
* **Reasoning:** Full hardware queries (WMI, CIM, storage geometry) take 1.2–2.5 seconds. The embedded web portal calls this function on every HTTP request. A 5-second cache prevents resource exhaustion under concurrent requests while preserving freshness for interactive users.

## ADR-005: User-Scoped Unix Single-Instance Lockfile (Item #5)
* **Decision:** Append `os.getuid()` to the Unix lock file path: `f"hardware_gauntlet_{os.getuid()}.lock"`.
* **Reasoning:** On shared multi-user Unix systems, placing a lockfile at a static path `/tmp/hardware_gauntlet_instance.lock` causes permission conflicts between users or enables local denial-of-service. User-scoping the lock file isolates instances per user session while retaining single-instance semantics per user.

## ADR-006: Safe Targeted Cache Cleanup (Item #6)
* **Decision:** On Linux and macOS, replace the recursive purge of `~/.cache` and `~/Library/Caches` with targeted safe subdirectories (e.g. `pip`, `thumbnails`, `mesa_shader_cache`).
* **Reasoning:** Indiscriminately deleting `~/.cache` breaks active desktop environments, fontconfig caches, active browser sessions, and IDE sockets.

## ADR-007: Upgrading Minimum Runtime to Python 3.10 (Item #7)
* **Decision:** Bump `requires-python = ">=3.10"` in `pyproject.toml`.
* **Reasoning:** Python 3.8 reached End-of-Life in October 2024. The CI matrix only tests 3.10+. Aligning the packaging metadata eliminates false compatibility claims.

## ADR-008: Deferring Monolithic `gui.py` Refactor (Item #12)
* **Decision:** Defer splitting `gui.py` (2,719 lines) into multiple sub-modules to a future dedicated phase.
* **Reasoning:** The Tkinter GUI relies heavily on custom canvas bindings, geometry calculations, and supersampling math. While splitting it into 8 smaller modules is architecturally desirable, performing it autonomously without visual human-in-the-loop review risks subtle UI layout regressions.

## ADR-009: Web Portal Token Deprecation Warning (Item #8)
* **Decision:** In `hwscan/web/server.py`, accept `?token=` with an explicit deprecation `Warning` header (RFC 7234 code 299) and log a warning recommending `Authorization: Bearer <token>`.
* **Reasoning:** Eliminates security risks associated with URL token transmission in server logs and browser history, while retaining backward compatibility with existing automated query-based integrations.

## ADR-010: Standalone Matrix CI Expansion (Item #9)
* **Decision:** Expand the `build-standalone` job in `.github/workflows/ci.yml` across `windows-latest`, `ubuntu-latest`, and `macos-latest`.
* **Reasoning:** `build.py` already supports cross-platform builds. Validating binaries across all three major platforms in CI ensures zero distribution surprises for cross-platform releases.

## ADR-011: Packaging Modernization (Item #10)
* **Decision:** Simplify `setup.py` to a thin stub delegating to `pyproject.toml` (PEP 517/621) with modern SPDX license declaration `license = "MIT"`.
* **Reasoning:** Prevents configuration drift and metadata divergence across packaging files while eliminating setuptools deprecation warnings.

## ADR-012: Explicit Windows High-DPI Scaling Initialization (Item #11)
* **Decision:** Ensure `enable_high_dpi_awareness()` is invoked early at `launch_gui` with cascaded fallbacks (Per-Monitor V2, Per-Monitor V1, System DPI, SetProcessDPIAware).
* **Reasoning:** Prevents blurry font rendering and UI scaling distortions on high-resolution displays (4K/150%+ display scaling).

