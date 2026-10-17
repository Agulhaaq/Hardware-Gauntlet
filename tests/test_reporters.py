"""Unit tests for report generators in hwscan.reporters."""

import json
import os
import tempfile
import pytest
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters import JSONReporter, MarkdownReporter, HTMLReporter, ConsoleReporter, CSVReporter


@pytest.fixture(scope="module")
def sample_report():
    engine = HardwareScannerEngine()
    return engine.run_full_scan()


def test_json_reporter(sample_report):
    reporter = JSONReporter()
    json_str = reporter.to_json(sample_report)
    assert isinstance(json_str, str)
    data = json.loads(json_str)
    assert "system" in data
    assert "cpu" in data
    assert "memory" in data
    assert "health_score" in data

    # Test file writing
    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "report.json")
        reporter.write_file(sample_report, out_path)
        assert os.path.exists(out_path)
        with open(out_path, "r", encoding="utf-8") as f:
            saved_data = json.load(f)
            assert saved_data["health_score"] == sample_report.health_score


def test_markdown_reporter(sample_report):
    reporter = MarkdownReporter()
    md_str = reporter.to_markdown(sample_report)
    assert isinstance(md_str, str)
    assert "Hardware Gauntlet Diagnostic Report" in md_str
    assert "Processor (CPU)" in md_str
    assert "Memory (RAM)" in md_str

    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "report.md")
        reporter.write_file(sample_report, out_path)
        assert os.path.exists(out_path)
        with open(out_path, "r", encoding="utf-8") as f:
            content = f.read()
            assert "Hardware Gauntlet" in content


def test_html_reporter(sample_report):
    reporter = HTMLReporter()
    html_str = reporter.to_html(sample_report)
    assert isinstance(html_str, str)
    assert "<!DOCTYPE html>" in html_str
    assert "Hardware Gauntlet" in html_str
    assert "svg" in html_str.lower()
    assert str(sample_report.health_score) in html_str

    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "report.html")
        reporter.write_file(sample_report, out_path)
        assert os.path.exists(out_path)
        with open(out_path, "r", encoding="utf-8") as f:
            content = f.read()
            assert "report-data" in content


def test_html_reporter_anonymized(sample_report):
    reporter = HTMLReporter()
    html_str = reporter.to_html(sample_report, anonymize=True)
    assert "DESKTOP-ANONYMIZED" in html_str
    # Raw hostname should not appear if it differed from default
    if sample_report.system.hostname and sample_report.system.hostname != "DESKTOP-ANONYMIZED":
        assert sample_report.system.hostname not in html_str


def test_console_reporter(sample_report):
    reporter = ConsoleReporter()
    # Test summary and full renders do not raise
    reporter.render(sample_report, full=False)
    reporter.render(sample_report, full=True)


def test_csv_reporter(sample_report):
    reporter = CSVReporter()
    csv_str = reporter.to_csv(sample_report)
    assert isinstance(csv_str, str)
    assert "Category,Subsystem,Property,Value,Unit_or_Details" in csv_str
    assert "Operating System" in csv_str
    assert "Processor" in csv_str
    assert "Memory" in csv_str

    with tempfile.TemporaryDirectory() as tmpdir:
        out_path = os.path.join(tmpdir, "report.csv")
        reporter.write_file(sample_report, out_path)
        assert os.path.exists(out_path)
        with open(out_path, "r", encoding="utf-8") as f:
            content = f.read()
            assert "Category,Subsystem,Property,Value,Unit_or_Details" in content
            assert str(sample_report.health_score) in content


def test_html_reporter_script_tag_xss_sanitization(sample_report):
    reporter = HTMLReporter()
    # Inject hostile script breakout string into hostname
    original_hostname = sample_report.system.hostname
    try:
        sample_report.system.hostname = "HOST</script><script>alert('xss')</script>"
        html_str = reporter.to_html(sample_report, anonymize=False)
        # Inside the <script id="report-data"> tag, raw '</script>' must never occur
        data_script_block = html_str.split('<script id="report-data" type="application/json">')[1].split('</script>')[0]
        assert "</script>" not in data_script_block
        assert "<\\/script>" in data_script_block or "<\\u002fscript>" in data_script_block
    finally:
        sample_report.system.hostname = original_hostname

