"""Hardware Security Scanner (Secure Boot, TPM, Virtualization)."""

import os
import platform
from typing import Any

from hwscan.scanners.base import BaseScanner
from hwscan.core.models import SecurityInfo
from hwscan.core.utils import run_command


class SecurityScanner(BaseScanner):
    """Scans hardware-level security attributes: Secure Boot, TPM 2.0, Virtualization."""

    def scan(self) -> SecurityInfo:
        info = SecurityInfo()
        current_system = platform.system().lower()

        if current_system == "windows":
            self._scan_windows(info)
        elif current_system == "linux":
            self._scan_linux(info)
        elif current_system == "darwin":
            self._scan_macos(info)

        return info

    def _scan_windows(self, info: SecurityInfo) -> None:
        # 1. Fast Secure Boot via direct Windows Registry (~0.0001s)
        try:
            import winreg
            winreg_api: Any = winreg
            with winreg_api.OpenKey(winreg_api.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\SecureBoot\State") as k:
                val, _ = winreg_api.QueryValueEx(k, "UEFISecureBootEnabled")
                info.secure_boot = bool(val == 1)
        except Exception:
            pass

        # 2. Fast TPM detection via Registry (~0.0001s)
        try:
            import winreg
            winreg_api = winreg
            with winreg_api.OpenKey(winreg_api.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\TPM\WMI") as k:
                ready_storage, _ = winreg_api.QueryValueEx(k, "TaskReadyForStorage")
                try:
                    fw_ver, _ = winreg_api.QueryValueEx(k, "FirmwareVersionAtLastProvision")
                except Exception:
                    fw_ver = None
                info.tpm_present = True
                info.tpm_ready = bool(ready_storage == 1)
                info.tpm_version = f"2.0 (FW {fw_ver})" if fw_ver else "2.0 (Detected)"
        except Exception:
            try:
                import winreg
                winreg_api = winreg
                with winreg_api.OpenKey(winreg_api.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\TPM") as k:
                    info.tpm_present = True
                    info.tpm_ready = True
                    info.tpm_version = "2.0 (Detected)"
            except Exception:
                pass

        # 3. Virtualization detection via VBS, hypervisor registry, and WMI
        try:
            import winreg
            winreg_api = winreg
            with winreg_api.OpenKey(winreg_api.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\DeviceGuard") as k:
                vbs, _ = winreg_api.QueryValueEx(k, "EnableVirtualizationBasedSecurity")
                if vbs == 1:
                    info.virtualization_enabled = True
        except Exception:
            pass

        if info.virtualization_enabled is None:
            try:
                import winreg
                winreg_api = winreg
                with winreg_api.OpenKey(winreg_api.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Virtualization") as k:
                    info.virtualization_enabled = True
            except Exception:
                pass

        if info.virtualization_enabled is None:
            # Fallback fast powershell query with short timeout (max 2s)
            try:
                virt = run_command(
                    ["powershell.exe", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor | Select-Object -First 1).VirtualizationFirmwareEnabled"],
                    timeout=2,
                    shell=False
                ).strip()
                if virt.lower() == "true":
                    info.virtualization_enabled = True
                elif virt.lower() == "false":
                    info.virtualization_enabled = False
            except Exception:
                info.virtualization_enabled = None

    def _scan_linux(self, info: SecurityInfo) -> None:
        mok = run_command(["mokutil", "--sb-state"])
        if "SecureBoot enabled" in mok:
            info.secure_boot = True
        elif "SecureBoot disabled" in mok:
            info.secure_boot = False
        else:
            sb_file = "/sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c"
            if os.path.exists(sb_file):
                try:
                    with open(sb_file, "rb") as f:
                        data = f.read()
                        # UEFI efivars payload header stores 4-byte attribute flags; byte index 4 contains the 1-byte boolean state
                        info.secure_boot = bool(len(data) >= 5 and data[4] == 1)
                except Exception:
                    pass

        if os.path.exists("/dev/tpm0") or os.path.exists("/sys/class/tpm/tpm0"):
            info.tpm_present = True
            info.tpm_ready = True
            if os.path.exists("/sys/class/tpm/tpm0/tpm_version_major"):
                try:
                    with open("/sys/class/tpm/tpm0/tpm_version_major", "r") as f:
                        info.tpm_version = f"{f.read().strip()}.0"
                except Exception:
                    info.tpm_version = "Unknown"

        cpuinfo = run_command(["grep", "-E", "(vmx|svm)", "/proc/cpuinfo"])
        info.virtualization_enabled = bool(cpuinfo)

    def _scan_macos(self, info: SecurityInfo) -> None:
        if "arm" in platform.machine().lower():
            info.secure_boot = True
            info.tpm_present = True
            info.tpm_version = "Apple Secure Enclave"
            info.virtualization_enabled = True
        else:
            csr = run_command(["csrutil", "status"])
            info.secure_boot = "enabled" in csr.lower()
            info.virtualization_enabled = True
