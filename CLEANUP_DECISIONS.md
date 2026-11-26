# Hardware Gauntlet - Cleanup Decisions & Project Organization Record

**Version**: 1.0.0  
**Date**: November 26, 2026  
**Auditor**: Senior QA & Infrastructure Reviewer  
**Status**: Verified & Clean (Final Release Build)

---

## 1. Executive Summary

A comprehensive, safety-first cleanup and release verification was conducted across the codebase, build pipeline, and workspace. Before the initial cleanup, an external physical zip archive (`Hardware_Gauntlet_Backup_20261119.zip` at 144.51 MB) and a git safety branch (`backup/pre-cleanup-2026-11-19`) were secured.

All obsolete multi-OS clutter (`Hardware Gauntlet.command`, legacy October audit markdowns, unused `distribution/` web downloaders, unreferenced `.env.example`), redundant build outputs (`build/`, `dist/`, ad-hoc QA scripts), and stale binary builds were eliminated, and `HardwareGauntlet.exe` was freshly compiled and verified as a pure standalone executable targeting Windows and Linux desktops and laptops.

---

## 2. Inventory of Removed & Consolidated Items

### A. Non-Target Platform & Obsolete Files (Removed)
- `Hardware Gauntlet.command`: Removed macOS launcher (project focused exclusively on Windows and Linux).
- `distribution/` (`download_page.html`, `install.ps1`, `install.sh`): Removed unused web downloader artifacts not required by the offline standalone build.
- `.env.example`: Removed unreferenced environment template documenting unused variables.
- `AUDIT.md`, `DECISIONS.md`, `UPGRADE_REPORT.md`: Removed obsolete October audit records (`QA_REPORT.md` and `CLEANUP_DECISIONS.md` retained).

### B. Intermediate Build, Test Caches & Ad-Hoc Harnesses (Removed)
- `build/`, `dist/`, `hwscan.egg-info/`, `.coverage`, `.pytest_cache/`, `.ruff_cache/`, `governance_audit.log`, `scratch/`, `__pycache__/`: Purged cleanly.
- Ad-hoc QA runner scripts in `scripts/` (`capture_current_ui.py`, `run_full_system_verification_3x.py`, `test_all_utilities_3x.py`, `verify_single_instance_3x.py`, `verify_ui_stability.py`) removed; `scripts/` retains developer & CI tools (`build_branding_assets.py`, `manual_control.py`, `push_update.py`, `security_audit.py`).
- Root `HardwareGauntlet.exe`: Freshly compiled via PyInstaller (`python build.py`) as a standalone single-file binary.

---

## 3. Critical Bugs Resolved During Release Audit

1. **Rebuilt Stale `HardwareGauntlet.exe`**: Replaced stale October 18 executable with fresh standalone build incorporating all security, stress-watchdog, data-integrity, and governance fixes, plus hidden Explorer double-click console handling.
2. **Startup Metrics Priming Crash (`hwscan/gui.py`)**: Fixed `platform.uname()` `.release()` / `.machine()` `TypeError` swallowed at startup so standby host banner, memory bar, CPU label, SSD %, fan check, and purge calculation populate reliably.
3. **Background Scan Error Handler (`hwscan/gui.py`)**: Fixed `NameError` referencing undefined `ex` instead of `err_msg`.
4. **Stress Engine Governance UX (`hwscan/gui.py`)**: Fixed false `"PASSED"` verdict when stress testing is blocked by governance, added kill-switch/enable confirmation prompt, synced header & Utilities Card 07 kill-switch states, and initialized missing `controls.json` before opening editor.
5. **Frozen Binary Subprocess Safety (`hwscan/core/deep_cleanup.py`)**: Fixed frozen executable recursion bug where `[sys.executable, "-m", "pip", ...]` could re-launch `HardwareGauntlet.exe`.
6. **Linux Diagnostic & Laptop Enhancements (`hwscan/scanners/`, `hwscan/gui.py`)**: Replaced broken `||` shell strings in GUI OS tool shortcuts with `resolve_os_tool_command()`, added Linux `dmidecode` RAM capacity & SODIMM parsing, added Linux `/sys/class/power_supply` battery wear calculation, and added `/sys/class/thermal` CPU temperature fallback.
7. **Web Server & Type Safety (`hwscan/web/server.py`, `core/`)**: Drained request bodies before HTTP 405 responses to avoid Windows TCP RST resets, and resolved all `mypy` and `ruff` issues across `hwscan/`.
8. **Locale Bundling, Launcher & CI Hardening (`build.py`, `.github/workflows/ci.yml`, `pyproject.toml`, `Run-HardwareGauntlet.bat`, `run_linux.sh`, `run-portable.sh`, `tests/test_cli_and_executables.py`)**: Embedded `hwscan/locales/*.json` inside compiled standalone binaries and setuptools package data, fixed Windows launcher CLI option (`--cli`), added Linux `uname -m` architecture fallback (`x86_64`/`aarch64`/`x64`), fixed Linux CI glob expansion & `--health` exit-code handling, and handled pre-build CI source checkouts gracefully in executable existence tests.

---

## 4. Configuration & Launcher Hardening

### A. `.gitignore` Updated
Added explicit rules to guarantee local caches, coverage data, and scratch scripts are never tracked:
```gitignore
# Byte-compiled / optimized / DLL files
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
.ruff_cache/
.coverage
scratch/
```

### B. Windows Launcher Script Resilience
Updated `Run-HardwareGauntlet.bat` and `Run-Portable.bat` with dual-path resolution:
1. Checks for `%~dp0dist\HardwareGauntlet.exe`
2. Checks for `%~dp0HardwareGauntlet.exe`
3. Gracefully falls back to `pythonw -m hwscan.gui` or `python -m hwscan`

---

## 5. Verification & Test Metrics

| Metric | Baseline (Pre-Cleanup) | Final Deployment State | Status |
| :--- | :--- | :--- | :--- |
| **Automated Tests** | 225 / 225 Passing | **230 / 230 Passing** (121.99s) | **100% Pass** |
| **Standalone EXE E2E** | Stale Oct 18 build | **Verified Fresh Build** (`35,233,512` B, embedded `assets\app.ico` & `hwscan\locales\*.json`, isolated `--version`, `--controls-status`, `--health` 100/100, `--json -`, GUI) | **Pass** |
| **Type Check (`mypy`)** | 214 errors | **0 errors** (45 files checked) | **Pass** |
| **Static Check (`ruff`)** | 800+ findings | **0 bug/dead-code findings** | **Pass** |
| **Dependencies (`pip-audit`)** | Audited | **0 known vulnerabilities** | **Pass** |
| **Secret Scan (`security_audit.py`)** | Audited | **0 hardcoded secrets/tokens** | **Pass** |
| **Disk Footprint** | 150.25 MB | **38.74 MB** *(Workspace excl. `.git`: 34.74 MB; Source/Assets/Tests: 1.13 MB; EXE: 33.60 MB)* | **111.51 MB Reclaimed** |
| **Untracked Junk Files** | `.coverage`, `scratch/`, `dist/`, `build/` | **0 (Git status clean)** | **Pass** |
