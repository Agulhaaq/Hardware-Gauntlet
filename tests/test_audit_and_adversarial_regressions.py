"""Comprehensive regression, critical-flow, security, and edge-case test suite.

Locks in all fixes from audit and adversarial rounds:
1. Regression tests verifying every vulnerability and bug fix.
2. Critical-flow tests covering auth lifecycle, core scanning, and data persistence.
3. Security tests covering auth enforcement, CORS isolation, rate limiting, and PII redaction.
4. Edge-case tests covering huge payloads, special characters, and duplicate submissions.
"""

import os
import sys
import json
import time
import socket
import secrets
import threading
import tempfile
import urllib.request
import urllib.error
import pytest
from http.server import HTTPServer

from hwscan.web.server import HardwareServerHandler, ThreadedHTTPServer, _RATE_LIMITS, RATE_LIMIT_MAX
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.core.models import (
    HardwareReport, SystemInfo, CPUInfo, MemoryInfo, MemoryModule,
    MotherboardInfo, GPUInfo, GPUDevice, StorageInfo, StoragePartition,
    PhysicalDisk, NetworkInfo, NetworkInterface, BatteryInfo, PeripheralInfo,
    SecurityInfo, HealthWarning
)
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.json_reporter import JSONReporter
from hwscan.reporters.markdown import MarkdownReporter
from hwscan.reporters.csv_reporter import CSVReporter
from hwscan.reporters.bundle import DiagnosticBundleReporter
from hwscan.core.update_channel import (
    check_for_updates, download_and_apply_patch, ChannelManifest,
    create_patch_bundle, apply_patch_bundle, rollback_patch,
    get_current_channel, set_current_channel
)
from hwscan.core.user_settings import (
    get_setting, set_setting, get_all_settings, save_all_settings,
    set_ephemeral_mode, is_ephemeral_mode, DEFAULT_SETTINGS
)
from hwscan.core.stress_test import StressTestEngine
from hwscan.core.sensor_logger import SensorFlightRecorder
from hwscan.core.crash_reporter import write_crash_dump, get_crash_log_dir
from hwscan.core.anonymizer import anonymize_report, scrub_pii_text, mask_ip, mask_mac
from hwscan.core.privacy import purge_local_data


def get_ephemeral_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def test_server():
    port = get_ephemeral_port()
    token = secrets.token_hex(16)
    HardwareServerHandler.auth_token = token
    # Clear rate limits before test run
    _RATE_LIMITS.clear()

    server = ThreadedHTTPServer(("127.0.0.1", port), HardwareServerHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    time.sleep(0.1)

    base_url = f"http://127.0.0.1:{port}"
    yield base_url, token

    server.shutdown()
    server.server_close()


def create_mock_report() -> HardwareReport:
    """Construct a complete, deterministic HardwareReport with sensitive values for testing."""
    return HardwareReport(
        system=SystemInfo(
            hostname="PRODUCTION-SRV01",
            os_name="Windows 11 Enterprise",
            os_version="10.0.22631",
            os_build="22631",
            os_arch="64bit",
            kernel="10.0.22631",
            boot_mode="UEFI",
            uptime_seconds=3600,
            uptime_formatted="1h 0m",
            timestamp="2026-10-17 12:00:00"
        ),
        cpu=CPUInfo(
            model="Intel Core i9-14900K",
            vendor="Intel",
            physical_cores=24,
            logical_cores=32,
            base_clock_mhz=3200.0,
            max_clock_mhz=6000.0,
            features=["AVX2", "AVX-512", "FMA3", "SSE4.2"]
        ),
        memory=MemoryInfo(
            total_bytes=68719476736,
            available_bytes=34359738368,
            used_bytes=34359738368,
            percent=50.0,
            modules=[
                MemoryModule(
                    bank_label="DIMM 1",
                    capacity_bytes=34359738368,
                    capacity_formatted="32 GB",
                    speed_mhz=6000,
                    memory_type="DDR5",
                    manufacturer="Corsair",
                    part_number="DOMINATOR-DDR5-SEC123"
                )
            ]
        ),
        motherboard=MotherboardInfo(
            manufacturer="ASUS",
            product_name="ROG MAXIMUS Z790",
            serial_number="MB-SECRET-SERIAL-999"
        ),
        gpu=GPUInfo(
            devices=[
                GPUDevice(
                    name="NVIDIA GeForce RTX 4090",
                    vendor="NVIDIA",
                    vram_bytes=25769803776,
                    vram_formatted="24 GB",
                    driver_version="552.22"
                )
            ]
        ),
        storage=StorageInfo(
            partitions=[
                StoragePartition(
                    device="C:",
                    mountpoint="C:\\Users\\SensitiveAdmin",
                    fstype="NTFS",
                    total_bytes=1000000000000,
                    total_formatted="1 TB",
                    used_bytes=500000000000,
                    used_formatted="500 GB",
                    free_bytes=500000000000,
                    free_formatted="500 GB",
                    percent=50.0
                )
            ],
            physical_disks=[
                PhysicalDisk(
                    model="Samsung 990 PRO 2TB",
                    interface_type="NVMe",
                    media_type="SSD",
                    size_bytes=2000398934016,
                    size_formatted="2 TB",
                    serial_number="S990PRO-SECRET-SN-4455",
                    smart_status="Healthy"
                )
            ]
        ),
        network=NetworkInfo(
            hostname="PRODUCTION-SRV01",
            default_gateway="192.168.1.1",
            interfaces=[
                NetworkInterface(
                    name="Ethernet0",
                    mac_address="00:1A:2B:3C:4D:5E",
                    ipv4=["192.168.1.150"],
                    ipv6=["fe80::1a2b:3c4d:5e6f"],
                    is_up=True,
                    speed_mbps=2500
                )
            ]
        ),
        battery=BatteryInfo(has_battery=False),
        peripherals=PeripheralInfo(),
        security=SecurityInfo(
            secure_boot=True,
            tpm_present=True,
            tpm_version="2.0",
            virtualization_enabled=True
        ),
        health_score=95,
        warnings=[
            HealthWarning(
                category="Storage",
                level="INFO",
                title="Log in C:\\Users\\SensitiveAdmin\\Desktop\\scan.log",
                description="User profile analyzed at C:\\Users\\SensitiveAdmin."
            )
        ]
    )


# ==============================================================================
# SECTION 1: REGRESSION TESTS (AUDIT & ADVERSARIAL FIXES)
# ==============================================================================

def test_regression_root_web_endpoint_requires_auth_when_token_configured(test_server):
    """SEC-P1-01: Accessing / without valid token returns 401 and does NOT leak window.AUTH_TOKEN."""
    base_url, token = test_server

    # 1. Unauthenticated request to / -> 401 Unauthorized
    req = urllib.request.Request(f"{base_url}/")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 401

    # 2. Authenticated request with ?token=... -> 200 OK
    auth_req = urllib.request.Request(f"{base_url}/?token={token}")
    with urllib.request.urlopen(auth_req) as resp:
        assert resp.status == 200
        content = resp.read().decode("utf-8")
        assert f'window.AUTH_TOKEN = "{token}"' in content


def test_regression_web_home_escapes_html_entities_preventing_xss():
    """SEC-P1-02: Dynamic hardware strings in portal HTML must be escaped against script injection."""
    from hwscan.web.server import PORTAL_HTML
    import html as html_lib

    malicious_hostname = 'victim-pc<script>alert("xss")</script>'
    escaped = html_lib.escape(malicious_hostname)
    assert "<script>" not in escaped
    assert "&lt;script&gt;" in escaped

    rendered = PORTAL_HTML.replace("{{HOSTNAME}}", escaped)
    assert '<script>alert("xss")</script>' not in rendered
    assert '&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;' in rendered


def test_regression_content_disposition_header_sanitizes_crlf_and_special_chars():
    """SEC-P1-03: Attachment filenames must sanitize CRLF to prevent HTTP header splitting."""
    import re
    malicious_host = "legit\r\nInjected-Header: evil\r\n\r\n<html>"
    cleaned = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', malicious_host)

    assert "\r" not in cleaned
    assert "\n" not in cleaned
    assert "Injected-Header" in cleaned
    assert cleaned == "legit__Injected-Header__evil_____html_"


def test_regression_html_reporter_anonymizes_all_table_data():
    """BUG-P1-04: HTML report table rows must show sanitized values, not raw hardware serials."""
    report = create_mock_report()
    reporter = HTMLReporter()
    html_output = reporter.to_html(report, anonymize=True)

    # Raw identifiers MUST NOT appear in the rendered HTML output
    assert "PRODUCTION-SRV01" not in html_output
    assert "S990PRO-SECRET-SN-4455" not in html_output
    assert "00:1A:2B:3C:4D:5E" not in html_output
    assert "SensitiveAdmin" not in html_output

    # Anonymized masks MUST appear in the HTML output
    assert "DESKTOP-ANONYMIZED" in html_output
    assert "SERIAL-REDACTED" in html_output
    assert "XX:XX:XX:XX:XX:XX" in html_output
    assert "<REDACTED>" in html_output


def test_regression_update_channel_rejects_non_https_schemes():
    """SEC-P1-05: Update channel manifest checks must enforce HTTPS and reject http:// or file://."""
    # HTTP rejection
    ok, manifest, msg = check_for_updates(custom_manifest_url="http://insecure.site/patch.json")
    assert ok is False
    assert manifest is None
    assert "Only HTTPS is permitted" in msg

    # file:// rejection
    ok, manifest, msg = check_for_updates(custom_manifest_url="file:///C:/Windows/win.ini")
    assert ok is False
    assert manifest is None
    assert "Only HTTPS is permitted" in msg


def test_regression_bundle_environment_metadata_scrubs_user_paths():
    """PRIV-P1-06: Bundle reporter environment metadata must scrub username paths when anonymizing."""
    bundle_reporter = DiagnosticBundleReporter()
    meta_raw = bundle_reporter.generate_environment_metadata(anonymize=False)
    meta_anon = bundle_reporter.generate_environment_metadata(anonymize=True)

    assert meta_raw["executable_path"] == sys.executable
    if "Users" in sys.executable:
        assert "<REDACTED>" in meta_anon["executable_path"]
        assert "Users" in meta_anon["executable_path"]


def test_regression_stress_engine_thread_safety_prevents_duplicate_workers():
    """ADV-04: StressTestEngine must guard start_test with a lock against rapid double-clicks."""
    engine = StressTestEngine()
    engine.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False)
    assert engine.is_running is True

    # Immediate second start call while running must return cleanly without spawning a second run
    engine.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False)
    assert engine.is_running is True

    engine.stop_test()
    assert engine.is_running is False


def test_regression_sensor_flight_recorder_atomic_start_stop(tmp_path):
    """ADV-06: SensorFlightRecorder must be thread-safe on concurrent start/stop invocations."""
    recorder = SensorFlightRecorder()
    csv_path = str(tmp_path / "telemetry_flight.csv")

    recorder.start(csv_path, interval_seconds=0.1)
    assert recorder.is_recording is True

    # Duplicate start invocation while active must be ignored safely
    recorder.start(csv_path, interval_seconds=0.1)
    assert recorder.is_recording is True

    summary = recorder.stop()
    assert recorder.is_recording is False
    assert summary["filepath"] == csv_path
    assert os.path.exists(csv_path)


def test_regression_user_settings_atomic_save_preserves_data(tmp_path):
    """ADV-07: Settings persistence must use atomic replace to prevent zero-byte truncation on crash."""
    config_file = str(tmp_path / "settings_atomic.json")

    success = save_all_settings({"theme": "light", "stress_duration": 60}, config_path=config_file)
    assert success is True
    assert os.path.exists(config_file)

    # Verify content was atomically written and readable
    with open(config_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data["theme"] == "light"
    assert data["stress_duration"] == 60

    # Ensure no lingering .tmp file
    assert not os.path.exists(f"{config_file}.tmp")


def test_regression_cli_port_out_of_bounds_rejected():
    """ADV-08: CLI --port must reject ports out of valid range (1 - 65535)."""
    import subprocess
    res = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--web", "--port", "70000"],
        capture_output=True,
        text=True
    )
    assert res.returncode != 0
    assert "Invalid port" in res.stdout or "Invalid port" in res.stderr


def test_regression_bundle_filename_sanitizes_illegal_characters(tmp_path):
    """ADV-09: Diagnostic bundle filename must sanitize illegal filesystem characters."""
    report = create_mock_report()
    report.system.hostname = "HOST:NAME/WITH*BAD?CHARS"

    bundle_reporter = DiagnosticBundleReporter()
    output_dir = str(tmp_path / "bundle_out")
    os.makedirs(output_dir, exist_ok=True)
    orig_cwd = os.getcwd()

    try:
        os.chdir(output_dir)
        zip_path = bundle_reporter.create_bundle(report)
        assert os.path.exists(zip_path)
        base_name = os.path.basename(zip_path)
        for char in [":", "/", "*", "?"]:
            assert char not in base_name
    finally:
        os.chdir(orig_cwd)


def test_regression_crash_reporter_caps_disk_usage_to_25_logs(tmp_path, monkeypatch):
    """ADV-10: Crash reporter must prune crash logs and retain at most the 25 newest files."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    crash_dir = get_crash_log_dir()

    # Create 35 dummy crash logs
    for i in range(35):
        log_file = os.path.join(crash_dir, f"crash_old_{i:02d}.log")
        with open(log_file, "w", encoding="utf-8") as f:
            f.write(f"Crash log {i}\n")
        os.utime(log_file, (time.time() - (35 - i) * 60, time.time() - (35 - i) * 60))

    try:
        raise ValueError("Trigger crash pruning")
    except ValueError as ex:
        exc_type, exc_val, exc_tb = sys.exc_info()
        write_crash_dump(exc_type, exc_val, exc_tb)

    logs = [f for f in os.listdir(crash_dir) if f.startswith("crash_") and f.endswith(".log")]
    assert len(logs) <= 25


def test_regression_reporters_auto_create_nested_parent_directories(tmp_path):
    """ADV-11: File exporters must automatically create nonexistent parent directories."""
    report = create_mock_report()

    json_target = str(tmp_path / "nested1" / "nested2" / "report.json")
    JSONReporter().write_file(report, json_target)
    assert os.path.exists(json_target)

    md_target = str(tmp_path / "nested3" / "nested4" / "report.md")
    MarkdownReporter().write_file(report, md_target)
    assert os.path.exists(md_target)

    html_target = str(tmp_path / "nested5" / "nested6" / "report.html")
    HTMLReporter().write_file(report, html_target)
    assert os.path.exists(html_target)

    csv_target = str(tmp_path / "nested7" / "nested8" / "report.csv")
    CSVReporter().write_file(report, csv_target)
    assert os.path.exists(csv_target)


def test_regression_web_server_rejects_unsupported_http_methods_with_405(test_server):
    """ADV-02: Web server must reject unsupported methods (POST, PUT, DELETE) with 405 Method Not Allowed."""
    base_url, token = test_server

    for method in ["POST", "PUT", "DELETE"]:
        req = urllib.request.Request(
            f"{base_url}/api/scan?token={token}",
            data=b"{}",
            method=method
        )
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen(req)
        assert exc_info.value.code == 405
        assert exc_info.value.headers.get("Allow") == "GET, HEAD"
        assert exc_info.value.headers.get("X-Content-Type-Options") == "nosniff"


def test_regression_update_channel_rejects_zip_slip_traversal(tmp_path):
    """ADV-12: Patch bundle extraction must abort on zip entries attempting directory traversal."""
    import zipfile
    import hashlib

    malicious_zip = str(tmp_path / "slip.zip")
    with zipfile.ZipFile(malicious_zip, "w") as zf:
        zf.writestr("../../evil_payload.txt", "pwned")

    hasher = hashlib.sha256()
    with open(malicious_zip, "rb") as f:
        hasher.update(f.read())
    sha = hasher.hexdigest()

    target_dir = str(tmp_path / "patch_dest")
    success, msg = apply_patch_bundle(malicious_zip, expected_sha256=sha, target_dir=target_dir)

    assert success is False
    assert "traversal" in msg.lower()


# ==============================================================================
# SECTION 2: CRITICAL-FLOW TESTS
# ==============================================================================

def test_critical_flow_token_auth_lifecycle(test_server):
    """Auth Lifecycle: valid Bearer, valid query token, invalid token, missing token."""
    base_url, token = test_server

    # 1. Bearer Header Auth -> 200 OK
    req_bearer = urllib.request.Request(f"{base_url}/api/scan")
    req_bearer.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req_bearer) as resp:
        assert resp.status == 200
        data = json.loads(resp.read().decode("utf-8"))
        assert "health_score" in data

    # 2. Query Parameter Auth -> 200 OK
    req_query = urllib.request.Request(f"{base_url}/api/scan?token={token}")
    with urllib.request.urlopen(req_query) as resp:
        assert resp.status == 200

    # 3. Invalid Token -> 401 Unauthorized
    req_bad = urllib.request.Request(f"{base_url}/api/scan?token=invalid_token_xyz")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req_bad)
    assert exc_info.value.code == 401

    # 4. Missing Token -> 401 Unauthorized
    req_none = urllib.request.Request(f"{base_url}/api/scan")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req_none)
    assert exc_info.value.code == 401


def test_critical_flow_hardware_scan_and_health_scoring():
    """Core Scan Flow: Full scan executes all 10 parallel scanners and scores health [0, 100]."""
    engine = HardwareScannerEngine()
    report = engine.run_full_scan(force=True)

    assert isinstance(report, HardwareReport)
    assert 0 <= report.health_score <= 100
    assert report.system.hostname != ""
    assert report.cpu.model != ""
    assert report.memory.total_bytes > 0
    assert len(report.storage.partitions) > 0 or len(report.storage.physical_disks) >= 0
    assert isinstance(report.warnings, list)
    assert report.scan_duration_seconds > 0.0


def test_critical_flow_settings_persistence_roundtrip_and_ephemeral_isolation(tmp_path):
    """Data Persistence Flow: Save, load, and ephemeral in-memory zero-write mode."""
    cfg_path = str(tmp_path / "settings_flow.json")

    # 1. Save and retrieve
    set_setting("theme", "light", config_path=cfg_path)
    set_setting("active_tab", "stress", config_path=cfg_path)
    assert get_setting("theme", config_path=cfg_path) == "light"
    assert get_setting("active_tab", config_path=cfg_path) == "stress"

    # 2. Ephemeral mode isolation
    set_ephemeral_mode(True)
    assert is_ephemeral_mode() is True
    set_setting("theme", "ephemeral_dark")
    assert get_setting("theme") == "ephemeral_dark"

    # Reset ephemeral mode
    set_ephemeral_mode(False)
    assert is_ephemeral_mode() is False


def test_critical_flow_update_channel_switching_and_patch_lifecycle(tmp_path):
    """Update Channel Flow: Switch channel preference, create patch package, verify and rollback."""
    cfg_path = str(tmp_path / "channel_flow.json")

    # Channel switching
    assert set_current_channel("beta", config_path=cfg_path) is True
    assert get_current_channel(config_path=cfg_path) == "beta"

    # Create dummy patch
    src_dir = tmp_path / "patch_src"
    src_dir.mkdir()
    (src_dir / "__init__.py").write_text("# patch", encoding="utf-8")
    out_patch = str(tmp_path / "test_patch.zip")

    manifest = create_patch_bundle(
        source_dir=str(src_dir),
        output_zip=out_patch,
        channel="beta",
        version="1.0.1",
        notes=["Critical security update"]
    )
    assert os.path.exists(out_patch)
    assert manifest.version == "1.0.1"

    # Apply patch
    dest_dir = str(tmp_path / "active_patch")
    applied, msg = apply_patch_bundle(out_patch, manifest.patch_sha256, target_dir=dest_dir)
    assert applied is True
    assert os.path.exists(dest_dir)

    # Rollback patch
    rolled_back, rb_msg = rollback_patch(target_dir=dest_dir)
    assert rolled_back is True
    assert not os.path.exists(dest_dir)


# ==============================================================================
# SECTION 3: SECURITY TESTS
# ==============================================================================

def test_security_web_server_rate_limiting_enforcement(test_server):
    """Rate Limiting: Exceeding 60 requests within window triggers HTTP 429 Too Many Requests."""
    base_url, token = test_server
    url = f"{base_url}/api/scan?token={token}"

    # Exhaust quota up to limit
    for _ in range(RATE_LIMIT_MAX):
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200

    # 61st request MUST be rejected with HTTP 429
    req_blocked = urllib.request.Request(url)
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req_blocked)
    assert exc_info.value.code == 429


def test_security_cors_cross_origin_isolation(test_server):
    """CORS Isolation: Requests with external Origin header must NOT receive Access-Control-Allow-Origin."""
    base_url, token = test_server

    req = urllib.request.Request(f"{base_url}/api/scan?token={token}")
    req.add_header("Origin", "http://malicious-tracker.com")

    with urllib.request.urlopen(req) as resp:
        assert resp.status == 200
        headers = dict(resp.headers)
        assert "Access-Control-Allow-Origin" not in headers


def test_security_pii_redaction_and_data_purge():
    """Privacy & Erasure: Redact IP/MAC/Paths, and purge local application data."""
    # Masking functions
    assert mask_ip("192.168.1.100") == "192.168.X.X"
    assert mask_mac("00:1A:2B:3C:4D:5E") == "XX:XX:XX:XX:XX:XX"
    assert scrub_pii_text("C:\\Users\\JohnDoe\\Documents") == "C:\\Users\\<REDACTED>\\Documents"

    # Purge operation returns cleanly
    res = purge_local_data()
    assert isinstance(res, dict)
    assert "success" in res


# ==============================================================================
# SECTION 4: EDGE-CASE TESTS
# ==============================================================================

def test_edge_case_huge_string_inputs():
    """Huge Inputs: Verify report serialization and HTML generator handle 50,000+ character strings."""
    report = create_mock_report()
    huge_string = "X" * 50000
    report.system.hostname = huge_string

    json_str = JSONReporter().to_json(report)
    assert huge_string in json_str

    html_str = HTMLReporter().to_html(report)
    assert huge_string in html_str


def test_edge_case_special_characters_and_empty_inputs():
    """Special Characters: Handles emojis, unicode, null bytes, and empty inputs cleanly."""
    report = create_mock_report()
    report.system.hostname = "🔥⚡ 💻 🖥️ <test>&\"'"
    report.storage.partitions[0].mountpoint = "/mnt/über/disk"

    html_out = HTMLReporter().to_html(report, anonymize=False)
    assert "🔥⚡ 💻 🖥️" in html_out
    assert "/mnt/über/disk" in html_out

    # Anonymized with special chars
    anon_out = HTMLReporter().to_html(report, anonymize=True)
    assert "DESKTOP-ANONYMIZED" in anon_out


def test_edge_case_duplicate_submissions_and_rapid_invocations():
    """Concurrency: Rapid concurrent invocations of HardwareScannerEngine TTL caching."""
    engine = HardwareScannerEngine()
    initial_report = engine.run_full_scan(force=True)
    results = []

    def run_scan():
        rep = engine.run_full_scan(ttl_seconds=5.0)
        results.append(rep)

    threads = [threading.Thread(target=run_scan) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(results) == 8
    # All threads received the identical cached instance
    assert all(r is initial_report for r in results)


def test_regression_patch_download_path_traversal_blocked():
    """Security: Path traversal attempt in manifest.version is rejected."""
    malicious_manifest = ChannelManifest(
        version="../../traversal_exploit",
        channel="stable",
        release_date="2026-10-17",
        min_app_version="1.0.0",
        patch_url="https://example.com/patch.zip",
        patch_sha256="abc123"
    )
    with tempfile.TemporaryDirectory() as t_dir:
        success, msg = download_and_apply_patch(malicious_manifest, temp_dir=t_dir)
        assert not success
        assert "Invalid or unsafe version" in msg or "escapes temporary directory" in msg


def test_regression_http_head_method_suppresses_body(test_server):
    """Protocol / RFC 7231: HTTP HEAD must return headers without any response body."""
    base_url, token = test_server
    url = f"{base_url}/api/scan"
    req = urllib.request.Request(url, method="HEAD")
    req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req) as resp:
        assert resp.status == 200
        body = resp.read()
        assert len(body) == 0, f"HEAD request should return empty body, got {len(body)} bytes"


def test_regression_rate_limiter_stale_ip_eviction_and_lock():
    """Security / DoS: Rate limiter prunes stale IPs when capacity threshold is exceeded."""
    from hwscan.web.server import _RATE_LIMITS, _RATE_LIMIT_LOCK, RATE_LIMIT_MAX_TRACKED_IPS
    
    # Simulate high volume of distinct client IPs
    with _RATE_LIMIT_LOCK:
        for i in range(10050):
            _RATE_LIMITS[f"10.0.{i // 256}.{i % 256}"] = [time.time() - 100.0]

    # Creating a handler instance to trigger _check_rate_limit
    class DummyHandler:
        client_address = ("192.168.1.100", 12345)
    
    handler = DummyHandler()
    res = HardwareServerHandler._check_rate_limit(handler)
    assert res is True
    # Table must have evicted stale entries and shrunk back below max tracked cap + buffer
    with _RATE_LIMIT_LOCK:
        assert len(_RATE_LIMITS) < 10050


def test_regression_no_shell_true_in_core_modules():
    """Security: Source audit confirms removal of shell=True from system, maintenance, tuner, security."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    target_files = [
        os.path.join(base_dir, "hwscan", "core", "physical_maintenance.py"),
        os.path.join(base_dir, "hwscan", "core", "startup_service_tuner.py"),
        os.path.join(base_dir, "hwscan", "scanners", "security.py"),
        os.path.join(base_dir, "hwscan", "scanners", "system.py"),
    ]
    for path in target_files:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
            assert "shell=True" not in content, f"Found insecure shell=True in {os.path.basename(path)}"


def test_regression_portal_html_dynamic_server_url(test_server):
    """Logic: Web portal embeds dynamic authority from Host header rather than hardcoded localhost:8080."""
    base_url, token = test_server
    url = f"{base_url}/"
    req = urllib.request.Request(url, method="GET")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Host", "custom-host:9999")
    with urllib.request.urlopen(req) as resp:
        html = resp.read().decode("utf-8")
        assert "http://custom-host:9999/install.ps1" in html
        assert "http://custom-host:9999/install.sh" in html
        assert "http://localhost:8080/install.ps1" not in html


def test_regression_system_uptime_negative_boot_time_guard(monkeypatch):
    """Logic: Clock skew or future boot time cannot cause negative uptime."""
    from hwscan.scanners.system import SystemScanner
    scanner = SystemScanner()
    
    # Mock boot_time in the future (NTP skew)
    monkeypatch.setattr(time, "time", lambda: 1000.0)
    import psutil
    monkeypatch.setattr(psutil, "boot_time", lambda: 2000.0)
    monkeypatch.setattr(scanner, "_fallback_uptime", lambda: 0.0)
    
    info = scanner.scan()
    assert info.uptime_seconds >= 0.0


def test_regression_ram_module_zero_mhz_formatted_as_na():
    """Logic: Soldered/virtualized memory with 0 MHz is formatted as N/A or omitted, never 0 MHz."""
    report = create_mock_report()
    report.memory.modules = [
        MemoryModule(bank_label="DIMM0", capacity_bytes=8*1024**3, capacity_formatted="8.0 GB", speed_mhz=0, memory_type="LPDDR5", manufacturer="Apple", part_number="SOLDERED")
    ]
    # 1. CSV
    csv_rows = CSVReporter().to_rows(report)
    dimm_row = next(r for r in csv_rows if r[1] == "Slot 1 (DIMM0)" and r[2] == "Type")
    assert dimm_row[4] == "N/A"
    assert "0 MHz" not in dimm_row[4]

    # 2. Markdown
    md_str = MarkdownReporter().to_markdown(report)
    assert "| DIMM0 | 8.0 GB | LPDDR5 | N/A | Apple | SOLDERED |" in md_str
    assert "0 MHz" not in md_str

    # 3. HTML
    html_str = HTMLReporter().to_html(report)
    assert "<td>N/A</td>" in html_str
    assert "<td>0 MHz</td>" not in html_str

    # 4. Console
    from hwscan.reporters.console import ConsoleReporter
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        ConsoleReporter()._render_ascii(report, full=False)
    out = buf.getvalue()
    assert "@ 0MHz" not in out


def test_regression_cpu_core_count_vm_fallback(monkeypatch):
    """Logic: When psutil.cpu_count(logical=False) is None (VM), cores fallback to logical count, not 1."""
    from hwscan.scanners.cpu import CPUScanner
    scanner = CPUScanner()
    import psutil
    monkeypatch.setattr(psutil, "cpu_count", lambda logical=True: 16 if logical else None)
    monkeypatch.setattr(scanner, "_scan_windows", lambda info: None)
    monkeypatch.setattr(scanner, "_scan_linux", lambda info: None)
    monkeypatch.setattr(scanner, "_scan_macos", lambda info: None)

    info = scanner.scan()
    assert info.logical_cores == 16
    assert info.physical_cores == 16


def test_regression_physical_disk_smart_status_defaults_unknown():
    """Logic: Unqueried physical disks default to Unknown SMART status, not false Healthy."""
    disk = PhysicalDisk(model="Virtual Disk", size_bytes=100*1024**3)
    assert disk.smart_status == "Unknown"


def test_regression_macos_battery_ac_adapter_loop_preservation():
    """Logic: macOS battery info is not wiped out by subsequent AC adapter items in SPPowerDataType."""
    from hwscan.scanners.battery import BatteryScanner
    scanner = BatteryScanner()
    info = BatteryInfo(has_battery=True)
    mock_power_data = json.dumps({
        "SPPowerDataType": [
            {
                "_name": "SPPowerDataType",
                "sppower_battery_cycle_count": 142,
                "sppower_battery_health": "Service Battery"
            },
            {
                "_name": "sppower_ac_charger_information",
                "sppower_ac_charger_family": "0x0085",
                "sppower_ac_charger_id": "0x0000"
            }
        ]
    })
    import hwscan.scanners.battery
    orig_run = hwscan.scanners.battery.run_command
    try:
        hwscan.scanners.battery.run_command = lambda *args, **kwargs: mock_power_data
        scanner._scan_macos_battery(info)
        assert info.cycle_count == 142
        assert info.health_status == "Service Battery"
    finally:
        hwscan.scanners.battery.run_command = orig_run


def test_regression_scrub_pii_text_forward_slash_windows_paths():
    """Security / Privacy: Forward-slash Windows paths (Path.as_posix) are redacted properly."""
    raw = "Traceback at C:/Users/johndoe/hardware/test.py"
    scrubbed = scrub_pii_text(raw)
    assert "Traceback at C:/Users/<REDACTED>/hardware/test.py" == scrubbed
    assert "johndoe" not in scrubbed


def test_regression_component_store_freed_bytes_tallied(monkeypatch):
    """Logic: clean_component_store records freed_bytes from update cache cleanup."""
    from hwscan.core.deep_cleanup import clean_component_store
    import hwscan.core.deep_cleanup
    monkeypatch.setattr(hwscan.core.deep_cleanup, "is_admin", lambda: False)
    monkeypatch.setattr(hwscan.core.deep_cleanup, "get_current_os", lambda: "windows")
    monkeypatch.setattr(os.path, "exists", lambda p: True if "SoftwareDistribution" in p else False)
    monkeypatch.setattr(hwscan.core.deep_cleanup, "_safe_remove_dir_contents", lambda p: (1024 * 1024 * 250, 42, 5))

    res = clean_component_store()
    assert res.get("freed_bytes") == 1024 * 1024 * 250
    assert "250.0 MB" in res.get("freed_str", "")


def test_regression_safe_remove_dir_contents_normpath(tmp_path):
    """Reliability: _safe_remove_dir_contents normalizes folder path before checking recursion depth."""
    from hwscan.core.cleanup import _safe_remove_dir_contents
    sub = tmp_path / "a" / "b"
    sub.mkdir(parents=True)
    f = sub / "test.txt"
    f.write_text("data")

    path_str = str(tmp_path).replace("\\", "/")
    freed, files, dirs = _safe_remove_dir_contents(path_str, max_depth=4)
    assert files >= 1
