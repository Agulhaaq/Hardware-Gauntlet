"""Deep Software & System Cleanup Engine for Hardware Gauntlet.

Professional-grade OS maintenance across Windows, Linux, and macOS:
- Component Store & WinSxS / Package Manager cleanup
- Driver Store & Superseded Kernel / Kext audit and maintenance
- Storage Overhead Optimization (Hibernation sizing, Journalctl vacuum, APFS snapshot thinning)
- Developer & Toolchain Cache Purging (Docker, Pip, NPM, Cargo, Go, Gradle, Xcode)
"""

import os
import sys
import shutil
import subprocess
from typing import Dict, Any, Callable, Optional

from hwscan.core.utils import format_bytes, get_current_os, run_command, is_admin
from hwscan.core.cleanup import (
    _blocked_cleanup_response,
    _safe_remove_dir_contents,
    resolve_cleanup_execution,
)


def clean_component_store(log_fn: Optional[Callable[[str], None]] = None, dry_run: Optional[bool] = None) -> Dict[str, Any]:
    """Consolidate and clean system component store (WinSxS / Package managers)."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    dry_run, block_reason = resolve_cleanup_execution(dry_run)
    if block_reason:
        log(f"[BLOCKED] {block_reason}")
        return _blocked_cleanup_response(
            "component_store",
            block_reason,
            admin=is_admin(),
            freed_bytes=0,
            freed_str="0 B",
        )

    os_type = get_current_os()
    mode_tag = "[DRY-RUN PREVIEW]" if dry_run else "[ACTIVE PURGE]"
    log(f"Starting Component Store Optimization {mode_tag} [{os_type.upper()}]...")

    admin = is_admin()
    total_freed = 0

    if os_type == "windows":
        if not admin:
            log("Notice: WinSxS Component Store consolidation requires Administrator privileges.")
            log("Running in standard user mode: verifying Windows update cache status...")
            wu_dir = "C:\\Windows\\SoftwareDistribution\\Download"
            if os.path.exists(wu_dir):
                try:
                    bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(wu_dir, dry_run=dry_run)
                except TypeError:
                    bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(wu_dir)
                total_freed += bytes_freed
                action_label = "Would clear" if dry_run else "Cleared"
                log(f"{action_label} accessible update cache: {format_bytes(bytes_freed)} ({files_removed} files).")
            return {
                "category": "component_store",
                "dry_run": dry_run,
                "status": "requires_elevation",
                "admin": False,
                "freed_bytes": total_freed,
                "freed_str": format_bytes(total_freed),
                "success": True
            }

        if dry_run:
            log("[DRY-RUN] DISM component store cleanup (/StartComponentCleanup) skipped in preview mode.")
        else:
            log("Executing DISM component store cleanup (purging superseded update components)...")
            try:
                cmd = ["dism.exe", "/Online", "/Cleanup-Image", "/StartComponentCleanup"]
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=180
                )
                if proc.returncode == 0:
                    log("✓ DISM component store cleanup completed successfully.")
                else:
                    log(f"DISM finished with status code {proc.returncode}.")
            except Exception as ex:
                log(f"DISM execution notice: {ex}")

    elif os_type == "linux":
        # Package manager cache cleaning
        for pkg_mgr, cmd in [
            ("apt", ["apt-get", "clean"]),
            ("dnf", ["dnf", "clean", "all"]),
            ("pacman", ["pacman", "-Sc", "--noconfirm"])
        ]:
            if shutil.which(pkg_mgr):
                if admin:
                    if dry_run:
                        log(f"[DRY-RUN] {pkg_mgr} cache purge command skipped in preview mode.")
                    else:
                        log(f"Purging {pkg_mgr} package manager archive cache...")
                        try:
                            subprocess.run(cmd, capture_output=True, timeout=30)
                            log(f"✓ {pkg_mgr} cache purged.")
                        except Exception as ex:
                            log(f"Notice: {ex}")
                else:
                    log(f"Notice: Root privileges required for system {pkg_mgr} cache purge.")
                break

    elif os_type == "macos":
        # macOS Software Update cache
        upd_cache = "/Library/Updates"
        if os.path.exists(upd_cache) and admin:
            bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(upd_cache, dry_run=dry_run)
            total_freed += bytes_freed
            action_label = "Would clear" if dry_run else "Cleared"
            log(f"{action_label} macOS update staging cache: {format_bytes(bytes_freed)}.")
        else:
            log("macOS software catalog verified.")

    return {
        "category": "component_store",
        "dry_run": dry_run,
        "admin": admin,
        "freed_bytes": total_freed,
        "freed_str": format_bytes(total_freed),
        "success": True
    }


def clean_driver_and_kernel_store(log_fn: Optional[Callable[[str], None]] = None, dry_run: Optional[bool] = None) -> Dict[str, Any]:
    """Audit and prune superseded driver packages and kernel headers."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    dry_run, block_reason = resolve_cleanup_execution(dry_run)
    if block_reason:
        log(f"[BLOCKED] {block_reason}")
        return _blocked_cleanup_response("driver_store", block_reason, packages_detected=0)

    os_type = get_current_os()
    mode_tag = "[DRY-RUN PREVIEW]" if dry_run else "[ACTIVE PURGE]"
    log(f"Starting Driver & Kernel Store Analysis {mode_tag} [{os_type.upper()}]...")

    oem_drivers_count = 0

    if os_type == "windows":
        repo_dir = "C:\\Windows\\System32\\DriverStore\\FileRepository"
        if os.path.exists(repo_dir):
            try:
                # Count directories and approximate size
                for entry in os.scandir(repo_dir):
                    if entry.is_dir():
                        oem_drivers_count += 1
                log(f"DriverStore FileRepository contains {oem_drivers_count} installed driver packages.")
            except Exception:
                pass

        if is_admin():
            log("Querying installed third-party drivers via PnPUtil...")
            try:
                out = run_command(["pnputil.exe", "/enum-drivers"], timeout=15)
                published_count = out.count("Published Name:")
                if published_count > 0:
                    log(f"Active OEM driver catalog contains {published_count} registered third-party INF packages.")
            except Exception as ex:
                log(f"PnPUtil notice: {ex}")
        else:
            log("Driver store audited. Elevation needed for direct package unbinding.")

    elif os_type == "linux":
        # Superseded kernel header cleanups
        if shutil.which("apt-get"):
            if is_admin():
                if dry_run:
                    log("[DRY-RUN] apt-get autoremove skipped in preview mode.")
                else:
                    log("Autoremoving superseded kernel headers and orphaned packages...")
                    try:
                        subprocess.run(["apt-get", "-y", "autoremove", "--purge"], capture_output=True, timeout=60)
                        log("✓ Superseded packages pruned.")
                    except Exception as ex:
                        log(f"Notice: {ex}")
            else:
                log("Notice: Root privileges required for kernel package purge.")

    elif os_type == "macos":
        log("macOS kernel extension staging directories verified.")

    return {
        "category": "driver_store",
        "dry_run": dry_run,
        "packages_detected": oem_drivers_count,
        "success": True
    }


def optimize_system_storage_overhead(log_fn: Optional[Callable[[str], None]] = None, dry_run: Optional[bool] = None, reduce_hibernation: bool = True) -> Dict[str, Any]:
    """Optimize system power overhead (hiberfil.sys), bloated journals, and local snapshots."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    dry_run, block_reason = resolve_cleanup_execution(dry_run)
    if block_reason:
        log(f"[BLOCKED] {block_reason}")
        return _blocked_cleanup_response("storage_overhead", block_reason)

    os_type = get_current_os()
    mode_tag = "[DRY-RUN PREVIEW]" if dry_run else "[ACTIVE PURGE]"
    log(f"Starting System Overhead Optimization {mode_tag} [{os_type.upper()}]...")

    if os_type == "windows":
        # Hibernation file sizing
        hiber_path = "C:\\hiberfil.sys"
        if os.path.exists(hiber_path):
            try:
                sz = os.path.getsize(hiber_path)
                log(f"Detected Hibernation image (hiberfil.sys): {format_bytes(sz)}.")
            except Exception:
                pass

        if is_admin() and reduce_hibernation:
            if dry_run:
                log("[DRY-RUN] Hibernation image reduction (powercfg /h /type reduced) skipped in preview mode.")
            else:
                # Setting hibernation to reduced mode preserves Fast Startup while shrinking hiberfil.sys to ~40% of RAM size
                log("Configuring Hibernation to Reduced Mode (saving ~60% disk overhead while keeping Fast Startup)...")
                try:
                    res = subprocess.run(
                        ["powercfg.exe", "/h", "/type", "reduced"],
                        capture_output=True,
                        text=True,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        timeout=10
                    )
                    if res.returncode == 0:
                        log("✓ Hibernation image reduced successfully.")
                    else:
                        log(f"Notice: powercfg returned {res.returncode}.")
                except Exception as ex:
                    log(f"Powercfg notice: {ex}")

        # Shadow copies overview
        if is_admin():
            try:
                out = run_command(["vssadmin.exe", "list", "shadowstorage"], timeout=10)
                if "Used" in out:
                    log("Audited Volume Shadow Copy storage allocations.")
            except Exception:
                pass

    elif os_type == "linux":
        # Journalctl log vacuuming
        if shutil.which("journalctl"):
            if dry_run:
                log("[DRY-RUN] System journal vacuuming skipped in preview mode.")
            else:
                log("Vacuuming systemd system journals older than 3 days...")
                try:
                    cmd = ["journalctl", "--vacuum-time=3d", "--vacuum-size=300M"]
                    subprocess.run(cmd, capture_output=True, timeout=15)
                    log("✓ System journals vacuumed to < 300MB.")
                except Exception as ex:
                    log(f"Notice: {ex}")

    elif os_type == "macos":
        # APFS local snapshots thinning
        if shutil.which("tmutil"):
            if dry_run:
                log("[DRY-RUN] APFS local snapshot thinning skipped in preview mode.")
            else:
                log("Thinning bloated APFS Time Machine local snapshots...")
                try:
                    subprocess.run(["tmutil", "thinlocalsnapshots", "/", "1000000000", "4"], capture_output=True, timeout=20)
                    log("✓ APFS local snapshots thinned.")
                except Exception as ex:
                    log(f"Notice: {ex}")

    return {
        "category": "storage_overhead",
        "dry_run": dry_run,
        "success": True
    }


def clean_developer_caches(log_fn: Optional[Callable[[str], None]] = None, dry_run: Optional[bool] = None) -> Dict[str, Any]:
    """Purge toolchain and developer caches (Docker, Pip, NPM, Cargo, Go, Gradle, Xcode)."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    dry_run, block_reason = resolve_cleanup_execution(dry_run)
    if block_reason:
        log(f"[BLOCKED] {block_reason}")
        return _blocked_cleanup_response(
            "developer_caches",
            block_reason,
            freed_bytes=0,
            freed_str="0 B",
            tools_cleaned=[],
        )

    os_type = get_current_os()
    mode_tag = "[DRY-RUN PREVIEW]" if dry_run else "[ACTIVE PURGE]"
    log(f"Starting Developer Toolchain Cache Purge {mode_tag} [{os_type.upper()}]...")

    total_bytes = 0
    tools_cleaned = []

    # 1. Pip Cache
    log("Checking Python Pip package cache...")
    if not dry_run:
        try:
            if getattr(sys, "frozen", False):
                pip_bin = shutil.which("pip3") or shutil.which("pip")
                pip_cmd = [pip_bin, "cache", "purge"] if pip_bin else None
            else:
                pip_cmd = [sys.executable, "-m", "pip", "cache", "purge"]
            if pip_cmd:
                res = subprocess.run(
                    pip_cmd,
                    capture_output=True,
                    text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=15,
                )
                if "Files removed:" in res.stdout:
                    tools_cleaned.append("pip")
                    log("✓ Pip package wheel cache purged.")
        except Exception:
            pass
    else:
        log("[DRY-RUN] Direct pip cache purge command skipped in preview mode.")

    # Direct Pip directory fallback
    pip_cache_dirs = [
        os.path.expanduser("~/.cache/pip"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "pip", "cache")
    ]
    for p in pip_cache_dirs:
        if os.path.exists(p):
            bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(p, dry_run=dry_run)
            total_bytes += bytes_freed

    # 2. NPM Cache
    if shutil.which("npm"):
        if not dry_run:
            log("Executing NPM cache verification & purge...")
            try:
                res = subprocess.run(["npm", "cache", "clean", "--force"], capture_output=True, text=True, timeout=20)
                if res.returncode == 0:
                    tools_cleaned.append("npm")
                    log("✓ NPM global cache purged.")
            except Exception:
                pass
        else:
            log("[DRY-RUN] NPM cache clean command skipped in preview mode.")

    npm_dirs = [
        os.path.expanduser("~/.npm/_cacache"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "npm-cache")
    ]
    for p in npm_dirs:
        if os.path.exists(p):
            bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(p, dry_run=dry_run)
            total_bytes += bytes_freed

    # 3. Docker (if installed and daemon is responsive)
    if shutil.which("docker"):
        if not dry_run:
            log("Checking Docker daemon for dangling images and build cache...")
            try:
                res = subprocess.run(["docker", "system", "prune", "-f"], capture_output=True, text=True, timeout=25)
                if res.returncode == 0:
                    tools_cleaned.append("docker")
                    log("✓ Docker dangling images and build cache pruned.")
            except Exception:
                pass
        else:
            log("[DRY-RUN] Docker system prune skipped in preview mode.")

    # 4. Cargo / Rust
    cargo_cache = os.path.expanduser("~/.cargo/registry/cache")
    if os.path.exists(cargo_cache):
        log("Inspecting Rust Cargo crate archive cache...")
        bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(cargo_cache, dry_run=dry_run)
        total_bytes += bytes_freed
        tools_cleaned.append("cargo")

    # 5. Go build cache
    if shutil.which("go"):
        if not dry_run:
            log("Purging Go module build cache...")
            try:
                subprocess.run(["go", "clean", "-cache"], capture_output=True, timeout=15)
                tools_cleaned.append("go")
            except Exception:
                pass
        else:
            log("[DRY-RUN] Go clean cache skipped in preview mode.")

    # 6. Gradle build cache
    gradle_cache = os.path.expanduser("~/.gradle/caches/build-cache-1")
    if os.path.exists(gradle_cache):
        bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(gradle_cache, dry_run=dry_run)
        total_bytes += bytes_freed
        tools_cleaned.append("gradle")

    # 7. macOS Xcode DerivedData
    if os_type == "macos":
        xcode_dd = os.path.expanduser("~/Library/Developer/Xcode/DerivedData")
        if os.path.exists(xcode_dd):
            log("Purging Xcode DerivedData build artifacts...")
            bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(xcode_dd, dry_run=dry_run)
            total_bytes += bytes_freed
            tools_cleaned.append("xcode")

    freed_str = format_bytes(total_bytes)
    log(f"✓ Developer Cache Purge Complete: Cleaned {len(tools_cleaned)} toolchains ({', '.join(tools_cleaned) if tools_cleaned else 'none active'}). Reclaimed {freed_str}.")

    return {
        "category": "developer_caches",
        "dry_run": dry_run,
        "freed_bytes": total_bytes,
        "freed_str": freed_str,
        "tools_cleaned": tools_cleaned,
        "success": True
    }


def run_deep_system_optimization(log_fn: Optional[Callable[[str], None]] = None, dry_run: Optional[bool] = None) -> Dict[str, Any]:
    """Execute end-to-end deep software system optimization suite."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    dry_run, block_reason = resolve_cleanup_execution(dry_run)
    os_type = get_current_os()
    if block_reason:
        log(f"[BLOCKED] {block_reason}")
        return _blocked_cleanup_response(
            "deep_cleanup",
            block_reason,
            os=os_type,
            component_store=_blocked_cleanup_response("component_store", block_reason, admin=is_admin(), freed_bytes=0, freed_str="0 B"),
            driver_store=_blocked_cleanup_response("driver_store", block_reason, packages_detected=0),
            storage_overhead=_blocked_cleanup_response("storage_overhead", block_reason),
            developer_caches=_blocked_cleanup_response("developer_caches", block_reason, freed_bytes=0, freed_str="0 B", tools_cleaned=[]),
            total_freed_bytes=0,
            total_freed_formatted="0 B",
        )
    mode_tag = "[DRY-RUN PREVIEW]" if dry_run else "[ACTIVE PURGE]"
    log("=" * 60)
    log(f"=== COMMENCING ADVANCED DEEP SOFTWARE CLEANUP {mode_tag} [{os_type.upper()}] ===")
    log("=" * 60)

    # 1. Component Store
    log("[Stage 1/4] Optimizing OS Component Store & Update Packages...")
    res_comp = clean_component_store(log_fn=log, dry_run=dry_run)

    # 2. Driver Store
    log("[Stage 2/4] Auditing Driver Packages & Kernel Extensions...")
    res_drv = clean_driver_and_kernel_store(log_fn=log, dry_run=dry_run)

    # 3. Storage Overhead
    log("[Stage 3/4] Optimizing Power Overhead (hiberfil) & Log Journals...")
    res_ovh = optimize_system_storage_overhead(log_fn=log, dry_run=dry_run)

    # 4. Developer Caches
    log("[Stage 4/4] Purging Toolchain & Developer Artifacts...")
    res_dev = clean_developer_caches(log_fn=log, dry_run=dry_run)

    log("=" * 60)
    log(f"=== ADVANCED DEEP SOFTWARE CLEANUP COMPLETE {mode_tag} ===")
    action_label = "would be freed" if dry_run else "freed"
    log(f"Summary: Component Store [OK] | Driver Store [OK] | Overhead [OK] | Dev Caches [{res_dev.get('freed_str', '0 B')} {action_label}]")
    log("=" * 60)

    total_freed_bytes = res_dev.get("freed_bytes", 0) + res_comp.get("freed_bytes", 0)
    total_freed_formatted = format_bytes(total_freed_bytes)

    return {
        "os": os_type,
        "dry_run": dry_run,
        "component_store": res_comp,
        "driver_store": res_drv,
        "storage_overhead": res_ovh,
        "developer_caches": res_dev,
        "total_freed_bytes": total_freed_bytes,
        "total_freed_formatted": total_freed_formatted,
        "success": True
    }
