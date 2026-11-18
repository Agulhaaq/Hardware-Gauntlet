"""Phase 6: Export and Report Validation Suite.

Tests:
1. JSON schema validity and completeness.
2. CSV format, escaping, and UTF-8-sig encoding for Excel.
3. HTML offline independence (zero external network requests) and XSS sanitization.
4. ZIP Diagnostic Bundle contents and integrity.
5. Strict ANON mode scrubbing across all formats (grepping for real hostname and username).
"""

import os
import sys
import json
import csv
import io
import zipfile
import socket
import getpass
import pytest

from hwscan.core.models import (
    HardwareReport,
    SystemInfo,
    CPUInfo,
    MemoryInfo,
    MemoryModule,
    MotherboardInfo,
    GPUInfo,
    GPUDevice,
    StorageInfo,
    PhysicalDisk,
    StoragePartition,
    NetworkInfo,
    NetworkInterface,
    BatteryInfo,
    PeripheralInfo,
    SecurityInfo,
    HealthWarning,
)
from hwscan.reporters.json_reporter import JSONReporter
from hwscan.reporters.csv_reporter import CSVReporter
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.bundle import DiagnosticBundleReporter


@pytest.fixture
def sample_report():
    """Create a realistic hardware report containing real user/host metadata for testing."""
    real_user = getpass.getuser()
    real_host = socket.gethostname()
    return HardwareReport(
        system=SystemInfo(
            hostname=real_host,
            os_name="Windows 11 Pro",
            os_version="10.0.26100",
            os_build="26100",
            os_arch="AMD64",
            kernel="10.0.26100",
            uptime_seconds=3600.0,
            uptime_formatted="1h 0m",
            boot_mode="UEFI",
            is_admin=False,
            timestamp="2026-11-18 17:00:00"
        ),
        cpu=CPUInfo(
            model="AMD Ryzen 7 7800X3D 8-Core Processor",
            vendor="AuthenticAMD",
            architecture="x86_64",
            physical_cores=8,
            logical_cores=16,
            base_clock_mhz=4200.0,
            max_clock_mhz=5050.0,
            current_usage_percent=12.5,
            features=["AVX2", "FMA3"],
            cache_l2="8 MB",
            cache_l3="96 MB",
            temperature_c=48.5
        ),
        memory=MemoryInfo(
            total_bytes=34359738368,
            available_bytes=25769803776,
            used_bytes=8589934592,
            percent=25.0,
            swap_total_bytes=10737418240,
            swap_used_bytes=1073741824,
            swap_percent=10.0,
            modules=[
                MemoryModule(
                    bank_label="DIMM 0",
                    capacity_bytes=17179869184,
                    capacity_formatted="16.0 GB",
                    speed_mhz=6000,
                    memory_type="DDR5",
                    manufacturer="Corsair",
                    part_number="CMK32GX5M2B6000C30"
                )
            ]
        ),
        motherboard=MotherboardInfo(
            manufacturer="ASUS",
            product_name="ROG STRIX B650E-F GAMING WIFI",
            version="Rev 1.xx",
            serial_number="MB-REAL-SN-998877",
            bios_vendor="American Megatrends Inc.",
            bios_version="2413",
            bios_release_date="02/20/2026",
            chassis_type="Desktop"
        ),
        gpu=GPUInfo(
            devices=[
                GPUDevice(
                    name="NVIDIA GeForce RTX 5060",
                    vendor="NVIDIA",
                    vram_bytes=8589934592,
                    vram_formatted="8.0 GB",
                    driver_version="610.88",
                    resolution="2560x1440 @ 165Hz"
                )
            ]
        ),
        storage=StorageInfo(
            physical_disks=[
                PhysicalDisk(
                    model="Samsung SSD 990 PRO 2TB",
                    interface_type="NVMe",
                    media_type="SSD",
                    size_bytes=2000398934016,
                    size_formatted="1.82 TB",
                    serial_number="S6Z2NJ0W123456K",
                    smart_status="Healthy"
                )
            ],
            partitions=[
                StoragePartition(
                    device="C:\\",
                    mountpoint=f"C:\\Users\\{real_user}\\Projects",
                    fstype="NTFS",
                    total_bytes=1000000000000,
                    total_formatted="931 GB",
                    used_bytes=500000000000,
                    used_formatted="465 GB",
                    free_bytes=500000000000,
                    free_formatted="465 GB",
                    percent=50.0
                )
            ]
        ),
        network=NetworkInfo(
            default_gateway="192.168.1.1",
            hostname=real_host,
            interfaces=[
                NetworkInterface(
                    name="Ethernet",
                    mac_address="00:1A:2B:3C:4D:5E",
                    ipv4=["192.168.1.150"],
                    is_up=True
                )
            ]
        ),
        battery=BatteryInfo(has_battery=False),
        peripherals=PeripheralInfo(
            usb_devices=["Realtek USB Audio", f"Personal Drive ({real_user})"],
            audio_devices=["Speakers (Realtek)"]
        ),
        security=SecurityInfo(
            secure_boot=True,
            tpm_present=True,
            tpm_version="2.0",
            virtualization_enabled=True
        ),
        warnings=[
            HealthWarning(
                category="Storage",
                level="INFO",
                title=f"Path inspection for {real_user}",
                description=f"Log stored at C:\\Users\\{real_user}\\hwscan.log"
            )
        ]
    )


def test_json_export_and_schema(sample_report, tmp_path):
    """Verify JSON output is well-formed, complete, and writes successfully."""
    reporter = JSONReporter()
    json_path = tmp_path / "report.json"
    reporter.write_file(sample_report, str(json_path), anonymize=False)

    assert json_path.exists()
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Validate essential schema fields
    assert "system" in data
    assert "cpu" in data
    assert "memory" in data
    assert "storage" in data
    assert "network" in data
    assert "security" in data
    assert "warnings" in data
    assert data["system"]["hostname"] == sample_report.system.hostname


def test_csv_export_format_and_bom(sample_report, tmp_path):
    """Verify CSV export is well-formed, escapes commas/quotes, and uses utf-8-sig."""
    reporter = CSVReporter()
    csv_path = tmp_path / "report.csv"
    reporter.write_file(sample_report, str(csv_path), anonymize=False)

    assert csv_path.exists()
    # Check UTF-8 BOM
    with open(csv_path, "rb") as f:
        raw_header = f.read(3)
        assert raw_header == b"\xef\xbb\xbf", "CSV missing UTF-8 BOM for Excel compatibility"

    # Check parseability
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader)
        assert header == CSVReporter.HEADERS
        rows = list(reader)
        assert len(rows) > 10


def test_html_export_offline_and_xss_protection(sample_report, tmp_path):
    """Verify HTML report has zero external network calls and escapes XSS payloads."""
    # Inject XSS payload into report
    sample_report.warnings.append(
        HealthWarning(
            category="Security",
            level="CRITICAL",
            title="<script>alert('xss-title')</script>",
            description="<img src=x onerror=alert('xss-desc')>"
        )
    )

    reporter = HTMLReporter()
    html_path = tmp_path / "report.html"
    reporter.write_file(sample_report, str(html_path), anonymize=False)

    with open(html_path, "r", encoding="utf-8") as f:
        html_content = f.read()

    # Zero external requests
    assert "http://" not in html_content
    assert "https://" not in html_content
    assert "cdnjs" not in html_content
    assert "fonts.googleapis.com" not in html_content

    # XSS prevention in rendered HTML markup
    body_part = html_content.split('<script id="report-data"')[0]
    assert "<script>alert('xss-title')</script>" not in html_content
    assert "&lt;script&gt;alert(&#x27;xss-title&#x27;)&lt;/script&gt;" in html_content
    assert "<img src=x" not in body_part
    assert "&lt;img src=x onerror=alert(&#x27;xss-desc&#x27;)&gt;" in body_part


def test_diagnostic_bundle_generation(sample_report, tmp_path):
    """Verify diagnostic bundle creates valid ZIP containing all expected files."""
    bundle_reporter = DiagnosticBundleReporter()
    zip_path = str(tmp_path / "bundle.zip")
    out_file = bundle_reporter.create_bundle(sample_report, output_zip=zip_path, anonymize=False)

    assert os.path.exists(out_file)
    with zipfile.ZipFile(out_file, "r") as zf:
        namelist = zf.namelist()
        expected = [
            "hardware_report.json",
            "hardware_report.html",
            "hardware_report.csv",
            "system_summary.txt",
            "environment_metadata.json"
        ]
        for exp in expected:
            assert exp in namelist, f"Missing file in bundle: {exp}"


def test_anonymization_pii_scrubbing(sample_report, tmp_path):
    """Verify ANON mode removes all real usernames, hostnames, serial numbers, IPs, and MACs."""
    real_user = getpass.getuser()
    real_host = socket.gethostname()

    bundle_reporter = DiagnosticBundleReporter()
    anon_zip_path = str(tmp_path / "bundle_anon.zip")
    bundle_reporter.create_bundle(sample_report, output_zip=anon_zip_path, anonymize=True)

    with zipfile.ZipFile(anon_zip_path, "r") as zf:
        for fname in zf.namelist():
            content = zf.read(fname).decode("utf-8", errors="replace")

            # Check hostname scrubbed
            assert real_host not in content, f"Real hostname found in {fname}"

            # Check username scrubbed
            assert real_user not in content, f"Real username found in {fname}"

            # Check serial numbers scrubbed
            assert "MB-REAL-SN-998877" not in content, f"Motherboard SN found in {fname}"
            assert "S6Z2NJ0W123456K" not in content, f"Disk SN found in {fname}"

            # Check MAC scrubbed
            assert "00:1A:2B:3C:4D:5E" not in content, f"MAC address found in {fname}"

            # Check private IP scrubbed
            assert "192.168.1.150" not in content, f"Private IP found in {fname}"
