# ⚡ Hardware Gauntlet

> **Universal Cross-Platform Hardware Scanner & Diagnostic Suite for Windows, macOS, and Linux.**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-brightgreen.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey.svg)]()
[![Build & Release](https://github.com/Agulhaaq/Hardware-Gauntlet/actions/workflows/build-and-release.yml/badge.svg)](https://github.com/Agulhaaq/Hardware-Gauntlet/actions)

Hardware Gauntlet is a high-performance system hardware audit and diagnostic suite that runs as an **instant, dedicated single-instance desktop application** across Windows, macOS, and Linux without external web servers or localhost dependencies.

---

## ⚡ Dedicated Single-Instance Execution

Hardware Gauntlet is engineered strictly for **single-instance standalone execution**:
- **Strict Single-Instance Guard**: Only **1 instance** of Hardware Gauntlet is allowed to run at a time. If an attempt is made to launch another instance, the active window is automatically restored from minimized state and brought directly to the foreground.
- **Zero Installation Required**: Pure in-memory standalone operation. Leaves zero temporary files, requires no registry entries, and modifies no operating system directories.
- **100% Offline & Private**: Zero background network requests, zero telemetry, and pure local diagnostic performance.

| Mode | Windows | Linux / macOS | What Happens |
| :--- | :--- | :--- | :--- |
| **🚀 Standalone Portable GUI** | Double-click `HardwareGauntlet.exe`<br>or `Run-Portable.bat` | `./run-portable.sh` | Opens the standalone desktop UI. If already running, focuses the existing instance. |
| **🎛️ Terminal Launcher** | Double-click `Run-HardwareGauntlet.bat` | `./run-portable.sh` | Interactive prompt to launch the single GUI instance or run terminal CLI diagnostics. |

---

### ⚡ Pure Standalone & Portable Architecture

Hardware Gauntlet is 100% portable and requires zero installation:
- **Zero Registry Bloat**: Does not register uninstaller entries or modify system registry hives.
- **Self-Contained Executable**: Single standalone `.exe` with all dependencies, assets, and diagnostic engines bundled in-memory.
- **Single-Instance Enforcement**: Re-launching `HardwareGauntlet.exe` automatically detects the active instance and brings it directly to the foreground.

---

## 🚀 Instant 1-Command CLI Run Per Operating System

Run directly in your terminal without manual cloning or configuration:

### 🪟 Windows (PowerShell)
```powershell
irm https://raw.githubusercontent.com/Agulhaaq/Hardware-Gauntlet/main/distribution/install.ps1 | iex
```

### 🍎 macOS (Apple Silicon & Intel)
```bash
curl -fsSL https://raw.githubusercontent.com/Agulhaaq/Hardware-Gauntlet/main/distribution/install.sh | bash
```

### 🐧 Linux (Ubuntu, Debian, Fedora, Arch, RHEL)
```bash
curl -fsSL https://raw.githubusercontent.com/Agulhaaq/Hardware-Gauntlet/main/distribution/install.sh | bash
```

### 🐍 Standard Python / Pip
```bash
pip install hwscan
hwscan
```

---

## 🌟 Key Capabilities

- **🔒 Strict Single-Instance Enforcement**: Named Win32 Mutex ensures only 1 application instance runs at a time. Launching a second instance automatically activates, un-minimizes, and focuses the running window.
- **⚡ On-Demand Manual Scan**: Complete user control — scans never auto-fire on launch; the application opens in a clean standby state ready for your explicit `▶ Run Full Scan` trigger.
- **🔥 Hardware Stress & Thermal Stability Engine**:
  - **Multi-Core CPU Torture**: Full load on all logical cores with floating-point calculations and SHA-256 iterations.
  - **RAM Bit-Flip Integrity**: Allocates test pattern buffers (`0xAA`, `0x55`, `0x00`, `0xFF`) and verifies against memory cell decay and bit corruption.
  - **GPU VRAM Torture Subsystem**: OpenCL physical video RAM allocation, bit pattern stress (`0xAA`, `0x55`), and memory bandwidth integrity testing.
  - **Disk Sequential I/O**: Measures sustained sequential Write and Read speeds in MB/s.
  - **Thermal & Throttling Monitor**: Live GPU temperatures (`nvidia-smi`), clock frequency throttling, and stability verdicts (`PASSED` vs `FAILED`).
  - **Windows Benchmark Shortcuts**: 1-click execution for `mdsched.exe` (Windows Memory Diagnostic), `perfmon.exe /report`, `winsat.exe`, and `dxdiag.exe`.
- **⚡ Zero Installation Required**: 100% portable standalone executable. Leaves zero temporary residue, creates no registry keys, requires no installation, and runs directly from anywhere (USB drive, Desktop, Downloads).
- **🧠 Deep CPU Telemetry**: Cores (physical/logical), base & max frequencies, L1/L2/L3 cache sizes, architecture, instruction sets (AVX, AVX2, SSE4.2, AES-NI), and real-time utilization.
- **📊 Motherboard & BIOS Audit**: Manufacturer, board model, revision, serial number, BIOS vendor, version, release date, and chassis form factor.
- **💾 Memory (RAM) & DIMM Slots**: Total & used RAM, swap/pagefile, individual DIMM slot labels, module capacity, speed (MHz), memory technology (DDR4, DDR5, LPDDR5), manufacturer, and part numbers.
- **🎮 Dedicated & Integrated GPUs**: GPU model, vendor, dedicated VRAM, driver version, display resolutions, and refresh rates (including NVIDIA `nvidia-smi` integration).
- **💽 Physical Disks & NVMe Health**: Physical drive model, bus type (NVMe, SATA, USB), media type (SSD/HDD), serial numbers, SMART status, and partition filesystem usage with visual bars.
- **🌐 Network Adapters**: MAC addresses, IPv4 & IPv6 addresses, interface status, link speed (Mbps), and Wi-Fi identification.
- **🔒 Hardware Security Checks**: UEFI Secure Boot state, TPM 2.0 presence and firmware version, and Hardware Virtualization (VT-x / AMD-V) status.
- **🔋 Battery & Power Diagnostics**: Laptop battery percentage, AC adapter status, charge cycle counts, and capacity degradation.
- **🎯 Intelligent Health Score (0-100)**: Evaluates overall hardware health, flags mismatched memory speeds, asymmetrical RAM capacity, critical disk usage, or disabled firmware security.
- **🍱 Bento-Box Modular Studio (Concept 3 Layout)**:
  - Ergonomic modular card grid displaying thermal & clock dynamics, real-time wave telemetries, memory allocation bars, SSD wear, and actionable audit findings.
  - 8-tab studio suite: `Overview`, `Stress Test`, `CPU & Board`, `Memory`, `Graphics`, `Storage`, `Security`, and `Utilities`.
- **⚡ In-Place Update Channel & Hot-Patch Engine**:
  - Push and pull in-place upgrades without replacing your standalone executable or installer.
  - Channels supported: `Stable`, `Beta`, and `Nightly` with remote JSON manifests and SHA-256 integrity checks.
  - Atomic zip patch extraction with live dynamic module reloading into Python's runtime path.
  - 1-click rollback back to factory binary state.
- **🧹 OS Deep Storage Hygiene & Toolchains**:
  - Cleans Windows Component Store (WinSxS), stale driver backup stores, volume shadow copies, and hibernation file overhead.
  - Detects and clears multi-gigabyte developer caches: `.pip`, `.npm`, `.cargo`, `.nuget`, `.m2`, `Docker`, and `yarn`.
- **🩺 Hardware Health & Physical Maintenance Guides**:
  - Real-time NVMe & SSD lifetime write endurance calculations (TBW).
  - Physical dust, thermal paste degradation, fan airflow clearance, and port contact cleaning checklists.
- **⚡ Startup & Background Service Tuner**:
  - Audits registry run keys, startup folders, and background Windows services.
  - Measures system boot impact and optimizes high-overhead background processes.
- **🎨 QK Brand Identity & Dual Theme Support**:
  - Stark brutalist monochrome cyber aesthetic with razor-sharp contrast.
  - Instant toggling between `🌙 Dark Mode` (obsidian void `#08080a`, slate `#25252e`, pure white `#ffffff`) and `☀️ Light Mode` (paper `#f5f5f7`, pure black `#09090b`).
  - Persistent user preferences (Theme & active tab saved across sessions with zero registry bloat).
- **📄 Multi-Format Reporting**:
  - Interactive styled terminal dashboard (`rich` + auto ASCII fallback)
  - Standalone single-file HTML audit report (interactive with print/PDF export and embedded logo)
  - Tabular CSV diagnostic report (`--csv`) for spreadsheets & IT asset fleet management
  - Machine-readable JSON (`--json`)
  - GitHub-flavored Markdown (`--markdown`)
- **🌐 Built-in Web Server & Download Portal**: Run `hwscan --web` to launch a browser dashboard that detects client OS and serves custom downloads.

---

## 🖥️ Command-Line Interface (CLI)

```bash
# Standard styled terminal scan
hwscan

# Detailed scan including peripherals and all network adapters
hwscan --full

# Generate an interactive HTML report
hwscan --html my-report.html

# Export machine-readable JSON (or to stdout with -)
hwscan --json hardware-report.json
hwscan --json -

# Export GitHub Markdown report
hwscan --markdown system-specs.md

# Quick health check (exit code 0 if healthy, 1 if critical warnings)
hwscan --health

# Launch embedded Web Portal & Multi-OS Download Center
hwscan --web --port 8080
```

---

## 🌐 Embedded Web Portal & Download Center

Start the local server:
```bash
hwscan --web --port 8080
```
Open [http://localhost:8080](http://localhost:8080) in any browser to:
1. Automatically detect the visiting device's operating system.
2. Download operating-system-tailored executables and install scripts.
3. Inspect live real-time hardware gauges and system health.
4. Export offline HTML and JSON reports on the fly.

---

## 📦 Project Architecture

```
Hardware-Gauntlet/
├── assets/                   # Multi-resolution icons & brand assets
│   ├── app.ico               # Windows multi-resolution PE icon (16..256px)
│   ├── app.png               # High-res obsidian squircle app badge
│   ├── logo_white_*.png      # White monochrome monogram variants
│   └── logo_black_*.png      # Black monochrome monogram variants
├── hwscan/
│   ├── __init__.py           # Package version & metadata
│   ├── __main__.py           # python -m hwscan entrypoint
│   ├── cli.py                # Command-line argument parsing
│   ├── gui.py                # Bento-Box Studio Tkinter GUI & theme engine
│   ├── assets_data.py        # In-memory base64 logo fallbacks
│   ├── core/
│   │   ├── models.py         # Hardware dataclasses & JSON serializers
│   │   ├── system_info.py    # Master engine & health scoring
│   │   ├── stress_test.py    # Multi-core CPU, RAM pattern, GPU VRAM, and disk throughput engine
│   │   ├── instance_guard.py # Single-instance mutex and foreground window manager
│   │   ├── update_channel.py # In-place update channel & hot-patch engine
│   │   ├── user_settings.py  # Portable persistent preferences engine
│   │   ├── cleanup.py        # Basic temp, memory, and DNS resolver cleanup
│   │   ├── deep_cleanup.py   # WinSxS, driver store, and developer cache hygiene
│   │   ├── hardware_health.py # SSD TBW endurance & thermal stress analytics
│   │   ├── physical_maintenance.py # Dust, thermal paste, and cleaning checklists
│   │   ├── startup_service_tuner.py # Startup run keys & background services
│   │   └── utils.py          # Cross-platform subprocess & formatters
│   ├── scanners/
│   │   ├── base.py           # BaseScanner interface
│   │   ├── system.py         # OS, kernel, uptime, boot mode
│   │   ├── cpu.py            # Processor specs & features
│   │   ├── memory.py         # RAM, DIMM slots, swap
│   │   ├── motherboard.py    # Motherboard & BIOS
│   │   ├── gpu.py            # GPU adapters, VRAM, drivers
│   │   ├── storage.py        # Physical drives (NVMe/SSD) & partitions
│   │   ├── network.py        # Network adapters, MACs, IPs
│   │   ├── battery.py        # Battery health & cycle count
│   │   ├── peripherals.py    # USB, audio controllers, bluetooth
│   │   └── security.py       # Secure Boot, TPM 2.0, virtualization
│   ├── reporters/
│   │   ├── console.py        # Rich terminal UI & ASCII fallback
│   │   ├── json_reporter.py  # Structured JSON exporter
│   │   ├── markdown.py       # Markdown exporter
│   │   ├── html_reporter.py  # Standalone interactive HTML report
│   │   └── csv_reporter.py   # Tabular CSV diagnostic exporter
│   └── web/
│       └── server.py         # HTTP server & Multi-OS download portal
├── distribution/
│   ├── install.ps1           # 1-liner portable Windows runner (zero install)
│   ├── install.sh            # 1-liner portable Unix runner (zero install)
│   └── download_page.html    # Standalone static download landing page
├── scripts/
│   ├── build_branding_assets.py      # Multi-resolution brand asset generator
│   ├── capture_current_ui.py         # Automated headless UI capture harness
│   ├── push_update.py                # Hot-patch builder & update channel release script
│   ├── verify_ui_stability.py        # 3-cycle automated live UI stability verification
│   ├── verify_single_instance_3x.py  # 3-cycle single-instance mutex verification harness
│   └── run_full_system_verification_3x.py # 3-cycle full-spectrum system verification runner
├── tests/                            # 194 comprehensive automated pytest tests
├── .github/workflows/
│   ├── ci.yml                        # Multi-OS test & build verification
│   └── build-and-release.yml         # Multi-OS CI/CD build matrix and GitHub Releases template
├── controls.json              # Plain-text governance configuration & kill switch
├── HardwareGauntlet.spec     # Windows PyInstaller UPX spec
├── build.py                  # Standalone PyInstaller compiler script
├── pyproject.toml            # PEP 518/621 build configuration
├── setup.py                  # Setuptools configuration
├── requirements.txt          # Core dependencies
└── README.md                 # Documentation
```

---

## 🛠️ Compiling Standalone Executables Locally

To compile a single-file executable for your current OS:

```bash
python build.py
```

The compiled binary will be placed in the `dist/` directory:
- **Windows**: `dist/hwscan-windows-x64.exe`
- **macOS**: `dist/hwscan-macos-universal`
- **Linux**: `dist/hwscan-linux-x64`

---

## 🤖 GitHub CI/CD Multi-OS Matrix

The repository includes a ready-to-use GitHub Actions workflow (`.github/workflows/build-and-release.yml`).

When you push a git tag (e.g., `v1.0.0`):
1. Runs three parallel builders on `windows-latest`, `ubuntu-latest`, and `macos-latest`.
2. Packages standalone self-contained binaries for each platform.
3. Automatically publishes a GitHub Release with all three executables attached for direct download!

---

## ⚡ Developer Quickstart (< 10 Minutes)

Get a complete local development environment running and launch the application in under 10 minutes.

### 1. Prerequisites
- **Python**: Version 3.8 to 3.13 (Python 3.10+ recommended)
- **Git**: Installed and available in PATH
- **Linux only**: Install Tkinter support if running the GUI:
  ```bash
  sudo apt install python3-tk  # Ubuntu/Debian
  sudo dnf install python3-tkinter  # Fedora
  ```

### 2. Clone & Setup Virtual Environment
```bash
# 1. Clone the repository
git clone https://github.com/Agulhaaq/Hardware-Gauntlet.git
cd Hardware-Gauntlet

# 2. Create and activate a clean virtual environment
python -m venv .venv

# On Windows (PowerShell / Command Prompt):
.venv\Scripts\activate

# On macOS / Linux:
source .venv/bin/activate

# 3. Install dependencies in editable mode (including dev tooling)
pip install -e ".[dev]"
# Alternatively: pip install -r requirements.txt && pip install pytest
```

### 3. Launching the Application
Hardware Gauntlet supports three launch targets depending on your workflow:

```bash
# Target A: Standalone Desktop Bento Studio GUI (Default)
python -m hwscan

# Target B: Interactive Terminal Console Dashboard
python -m hwscan --cli
python -m hwscan --full      # Extended telemetry with network/peripherals

# Target C: Embedded Web Dashboard & Multi-OS Download Portal
python -m hwscan --web --port 8080
# Open http://localhost:8080 in your browser
```

### 4. Running the Automated Test Suite
The project includes a 194-test regression and health verification suite:

```bash
# Run the complete test suite:
pytest -v

# Run only the audit & adversarial regression tests:
pytest tests/test_audit_and_adversarial_regressions.py -v
```

### 5. Compiling Standalone Executables
To build a single-file portable binary for your operating system:

```bash
python build.py
```
Compiled standalone binaries are emitted directly into the `dist/` directory.

### 6. Developer Troubleshooting & Tips
- **Windows UTF-8 Encoding**: If running in Command Prompt (`cmd.exe`), run `chcp 65001` to enable UTF-8 character rendering.
- **PowerShell Execution Policy**: If `.venv\Scripts\activate` is blocked by PowerShell execution policy, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the current terminal session.
- **Zero Disk Footprint**: Run `python -m hwscan --ephemeral` during development to prevent writing any local `channel_config.json` state.

---

## 🔒 Privacy, Security & Compliance

Hardware Gauntlet is engineered strictly for **privacy and zero data footprint**:
- **100% Local Execution**: Operates with zero network calls, tracking pixels, or cloud analytics.
- **GDPR / CCPA / POPIA Compliant**: Does not store or process personal identification data.
- **PII Anonymization**: The `--anonymize` flag and UI toggle mask hostnames, MAC addresses, drive serials, and private user paths.
- **Right to Erasure**: Run `hwscan --purge-data` to instantly purge all stored preferences, crash logs, and patch manifests.
- **Ephemeral Mode**: Run `hwscan --ephemeral` for 100% in-memory execution with zero disk writes.
- **Loopback Web Security**: Embedded portal binds strictly to `127.0.0.1` with rate limiting, CSP, frame denial, and optional `--token` bearer auth.

---

## 🎛️ Manual Controls & Emergency Kill Switch

Hardware Gauntlet provides strict, deterministic **manual governance** over all automated, background, network-exposed, and data-modifying behaviors. Nothing runs autonomously without an explicit manual override or opt-in.

### 🛑 Emergency Master Kill Switch

If any automated behavior, stress worker, background telemetry thread, or network server misbehaves, you can halt everything immediately without restarting the application:

```bash
# Instant kill switch from any terminal:
python -m hwscan --kill-switch

# Or using the standalone script (zero dependencies, works if AI/GUI is stopped):
python scripts/manual_control.py kill
```

**GUI Kill Switch**: Click the **`🛑 KILL SWITCH`** button in the top-right header or in **Tools > Card 07**.

**What the Kill Switch Does**:
1. Instantly halts all background telemetry recording threads.
2. Immediately terminates all CPU/GPU multiprocessing stress workers.
3. Shuts down the embedded HTTP server and responds `503 Service Unavailable` to incoming requests.
4. Prevents all disk write operations (settings, crash dumps, ReTRIM).
5. Retains in-memory diagnostic scan data so no work is lost.

To restore normal operation after inspecting the system:
```bash
python -m hwscan --resume-controls
# or:
python scripts/manual_control.py resume
```

---

### Manual Control Configuration (`controls.json`)

All safety and automation toggles live in a single plain-text file in the application directory: **`controls.json`**. You can edit this file directly with any text editor (Notepad, VS Code, vim), or toggle settings via the CLI.

#### Current Governance Table

| Feature / Behavior | Toggle Key in `controls.json` | CLI Toggle Command | Default | Manual Override Method |
| :--- | :--- | :--- | :---: | :--- |
| **Master Kill Switch** | `master_kill_switch` | `hwscan --kill-switch` / `--resume-controls` | `false` | `python scripts/manual_control.py kill` |
| **CPU/GPU Stress Engine** | `allow_stress_engine` | `hwscan --control allow_stress_engine=on` | `false` | Run single-core calculation or external tool |
| **Sensor Flight Recorder** | `allow_flight_recorder` | `hwscan --control allow_flight_recorder=on` | `false` | On-demand manual diagnostic scans via CLI/GUI |
| **Embedded Web Server** | `allow_embedded_web_server` | `hwscan --control allow_embedded_web_server=on` | `false` | Export static `--html` or `--json` report to disk |
| **SSD ReTRIM Dispatch** | `allow_ssd_retrim_dispatch` | `hwscan --control allow_ssd_retrim_dispatch=on` | `false` | Run `Optimize-Volume -ReTrim` manually in terminal |
| **Cleanup Dry-Run Preview**| `require_cleanup_dry_run` | `hwscan --control require_cleanup_dry_run=off` | `true` | Pass `--cleanup-confirm` to execute real deletion |
| **Hot-Patch Auto-Loader** | `allow_patch_auto_loader` | `hwscan --control allow_patch_auto_loader=on` | `false` | Manually pass `--apply-patch <file> --patch-sha256 <hash>` |
| **Crash Dump Auto-Writing**| `allow_crash_auto_dump` | `hwscan --control allow_crash_auto_dump=on` | `false` | Tracebacks print to `stderr`; pipe via `2> error.log` |
| **Thermal Auto-Abort** | `allow_thermal_auto_abort` | `hwscan --control allow_thermal_auto_abort=off` | `true` | Monitor temps manually; stop via GUI / Esc key |
| **Settings Disk Save** | `allow_settings_disk_save` | `hwscan --control allow_settings_disk_save=off` | `true` | Run `--ephemeral` for 100% in-memory preferences |
| **Single-Instance Mutex** | `allow_single_instance_lock` | `hwscan --control allow_single_instance_lock=off` | `true` | Launch with `--multi-instance` to bypass lock |

#### Inspecting Governance Status

```bash
# Check status via Hardware Gauntlet CLI:
python -m hwscan --controls-status

# Check status via standalone script:
python scripts/manual_control.py status
```

#### Fail-Safe Guarantees
- **Missing or Corrupt Config**: If `controls.json` is missing or invalid, all automated, background, and network features **default to OFF**, and an explicit warning is printed to `stderr`.
- **Manual Settings Persist**: Automated routines can never flip a disabled setting back on.
- **Audit Logging**: Every control modification is recorded with an ISO-8601 timestamp and source attribution in `governance_audit.log`.

---

## 📄 License

MIT License. Free to use, modify, and distribute for personal and commercial purposes.

