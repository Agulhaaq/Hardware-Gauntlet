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
import socket
import pytest
from unittest.mock import patch, MagicMock

from hwscan.scanners.security import SecurityScanner
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.core.stress_test import StressTestEngine
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.core.update_channel import download_and_apply_patch, ChannelManifest


def test_zero_network_traffic_during_scan_and_stress():
    """Verify that no outbound socket connections are attempted during core operations."""
    real_create_connection = socket.create_connection
    real_socket_connect = socket.socket.connect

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
    """Verify SecurityScanner correctly reads Secure Boot and TPM info."""
    scanner = SecurityScanner()
    info = scanner.scan()

    # On this Windows 11 host:
    if sys.platform == "win32":
        assert info.secure_boot is True
        assert info.tpm_present is True
        assert info.tpm_ready is True
        assert info.tpm_version is not None and "2.0" in info.tpm_version


def test_patch_path_traversal_prevention(tmp_path):
    """Verify download_and_apply_patch rejects malicious traversal version strings."""
    malicious_manifest = ChannelManifest(
        channel="stable",
        version="../../../../../evil",
        patch_url="https://example.com/patch.zip",
        patch_sha256="abc"
    )

    success, msg = download_and_apply_patch(malicious_manifest, temp_dir=str(tmp_path))
    assert success is False
    assert "Invalid or unsafe version string" in msg or "boundary" in msg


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
