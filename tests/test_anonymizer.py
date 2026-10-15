"""Unit tests for PII sanitization and report anonymization."""

import json
from hwscan.core.anonymizer import mask_ip, mask_mac, scrub_pii_text, anonymize_report
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters.json_reporter import JSONReporter
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.markdown import MarkdownReporter
from hwscan.reporters.csv_reporter import CSVReporter
from hwscan.reporters.bundle import DiagnosticBundleReporter


def test_mask_ip():
    assert mask_ip("192.168.1.100") == "192.168.X.X"
    assert mask_ip("10.0.4.15") == "10.0.X.X"
    assert mask_ip("fe80::1ff:fe23:4567:890a") == "XXXX:XXXX:XXXX::XXXX"
    assert mask_ip("N/A") == "N/A"
    assert mask_ip("") == ""


def test_mask_mac():
    assert mask_mac("00:1A:2B:3C:4D:5E") == "XX:XX:XX:XX:XX:XX"
    assert mask_mac("N/A") == "N/A"
    assert mask_mac("") == "N/A"


def test_scrub_pii_text():
    win_path = r"Error writing C:\Users\JohnDoe\AppData\Local\Temp\dump.txt"
    scrubbed_win = scrub_pii_text(win_path)
    assert "JohnDoe" not in scrubbed_win
    assert r"C:\Users\<REDACTED>\AppData" in scrubbed_win

    unix_path = "Log file at /home/johndoe/.config/app.conf"
    scrubbed_unix = scrub_pii_text(unix_path)
    assert "johndoe" not in scrubbed_unix
    assert "/home/<REDACTED>/.config" in scrubbed_unix


def test_anonymize_report_structure():
    engine = HardwareScannerEngine()
    report = engine.run_full_scan()

    anon = anonymize_report(report)
    assert anon.system.hostname == "DESKTOP-ANONYMIZED"
    assert anon.motherboard.serial_number == "SERIAL-REDACTED"
    assert anon.network.hostname == "DESKTOP-ANONYMIZED"

    for iface in anon.network.interfaces:
        if iface.mac_address != "N/A":
            assert iface.mac_address == "XX:XX:XX:XX:XX:XX"
        for ip in iface.ipv4:
            assert ".X.X" in ip or ip == "X.X.X.X"


def test_reporters_anonymize_flag():
    engine = HardwareScannerEngine()
    report = engine.run_full_scan()

    # JSON
    json_rep = JSONReporter()
    raw_json = json_rep.to_json(report, anonymize=True)
    data = json.loads(raw_json)
    assert data["system"]["hostname"] == "DESKTOP-ANONYMIZED"

    # HTML
    html_rep = HTMLReporter()
    html_str = html_rep.to_html(report, anonymize=True)
    assert "DESKTOP-ANONYMIZED" in html_str

    # Markdown
    md_rep = MarkdownReporter()
    md_str = md_rep.to_markdown(report, anonymize=True)
    assert "DESKTOP-ANONYMIZED" in md_str

    # CSV
    csv_rep = CSVReporter()
    csv_str = csv_rep.to_csv(report, anonymize=True)
    assert "DESKTOP-ANONYMIZED" in csv_str
