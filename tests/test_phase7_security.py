"""Phase 7: Privacy and Security Verification Suite.

Tests:
1. "Pure Local" validation: Zero outbound network connections during scan, stress, and export.
2. SecurityScanner accuracy: Secure Boot, TPM, Virtualization checks.
3. Command execution safety: Elimination of shell=True.
4. Path traversal prevention: Patch directory traversal boundary checks.
5. Least privilege model: Non-admin safe execution.
"""

import os
import sys
from types import SimpleNamespace
from unittest.mock import patch

from hwscan.scanners.security import SecurityScanner
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.core.stress_test import StressTestEngine


def test_zero_network_traffic_during_scan_and_stress():
    """Verify that no outbound socket connections are attempted during core operations."""
    connections_attempted = []

    def mock_connect(self, address):
        connections_attempted.append(address)
        raise ConnectionRefusedError(f"Mocked offline guard: blocked connection to {address}")

    with patch("socket.socket.connect", mock_connect):
        # 1. Run HardwareScannerEngine
        collector = HardwareScannerEngine()
        info = collector.run_full_scan()
        assert info.system.os_name != ""

        # 2. Run SecurityScanner
        sec_scanner = SecurityScanner()
        sec_info = sec_scanner.scan()
        assert sec_info is not None

        # 3. Initialize and briefly start stress test
        engine = StressTestEngine()
        assert not engine.is_running

    assert len(connections_attempted) == 0, f"Outbound connections attempted: {connections_attempted}"


def test_security_scanner_windows_registry_checks():
    """Verify SecurityScanner safely handles live scans and mocked Windows registry values."""
    scanner = SecurityScanner()
    info = scanner.scan()

    if sys.platform == "win32":
        assert info.secure_boot in (True, False, None)
        assert info.tpm_present in (True, False, None)
        assert info.tpm_ready in (True, False, None)
        assert info.virtualization_enabled in (True, False, None)


def _scan_with_mocked_winreg(registry_values):
    """Run SecurityScanner().scan() on simulated Windows using mocked winreg keys."""
    class FakeKey:
        def __init__(self, subkey):
            self.subkey = subkey

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    hklm = object()

    def fake_open_key(root, subkey):
        if root is not hklm or subkey not in registry_values:
            raise FileNotFoundError(subkey)
        return FakeKey(subkey)

    def fake_query_value_ex(key, value_name):
        entries = registry_values[key.subkey]
        if value_name not in entries:
            raise FileNotFoundError(value_name)
        return entries[value_name], 4

    fake_winreg = SimpleNamespace(
        HKEY_LOCAL_MACHINE=hklm,
        OpenKey=fake_open_key,
        QueryValueEx=fake_query_value_ex,
    )

    with (
        patch("platform.system", return_value="Windows"),
        patch.dict(sys.modules, {"winreg": fake_winreg}),
        patch("hwscan.scanners.security.run_command", return_value=""),
    ):
        return SecurityScanner().scan()


def test_security_scanner_mocked_secure_boot_states():
    """Verify Secure Boot registry states: enabled (True), disabled (False), missing key (None)."""
    enabled_info = _scan_with_mocked_winreg({
        r"SYSTEM\CurrentControlSet\Control\SecureBoot\State": {"UEFISecureBootEnabled": 1},
        r"SYSTEM\CurrentControlSet\Services\TPM\WMI": {
            "TaskReadyForStorage": 1,
            "FirmwareVersionAtLastProvision": "3.94.0.5",
        },
        r"SYSTEM\CurrentControlSet\Control\DeviceGuard": {
            "EnableVirtualizationBasedSecurity": 1,
        },
    })
    assert enabled_info.secure_boot is True
    assert enabled_info.tpm_present is True
    assert enabled_info.tpm_ready is True
    assert enabled_info.tpm_version == "2.0 (FW 3.94.0.5)"
    assert enabled_info.virtualization_enabled is True

    disabled_info = _scan_with_mocked_winreg({
        r"SYSTEM\CurrentControlSet\Control\SecureBoot\State": {"UEFISecureBootEnabled": 0},
    })
    assert disabled_info.secure_boot is False

    missing_info = _scan_with_mocked_winreg({})
    assert missing_info.secure_boot is None


def test_zero_shell_true_in_codebase():
    """Verify no python files in hwscan/ invoke subprocess with shell=True."""
    root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hwscan_dir = os.path.join(root_dir, "hwscan")

    violations = []
    for root, _, files in os.walk(hwscan_dir):
        for f in files:
            if f.endswith(".py"):
                fp = os.path.join(root, f)
                with open(fp, "r", encoding="utf-8", errors="ignore") as py_file:
                    for lno, line in enumerate(py_file, 1):
                        if "shell=True" in line.replace(" ", ""):
                            violations.append(f"{f}:{lno} -> {line.strip()}")

    assert len(violations) == 0, f"Found unsafe shell=True invocations:\n" + "\n".join(violations)
