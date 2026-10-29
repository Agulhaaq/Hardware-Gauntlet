"""Agent-generated characterization test: Unicode and special-character file export paths."""

import os
import tempfile
import pytest
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters.json_reporter import JSONReporter
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.markdown import MarkdownReporter
from hwscan.reporters.csv_reporter import CSVReporter
from hwscan.reporters.bundle import DiagnosticBundleReporter


@pytest.fixture(scope="module")
def sample_report():
    engine = HardwareScannerEngine()
    return engine.run_full_scan(ttl_seconds=60.0)


def test_unicode_and_special_char_exports(sample_report):
    with tempfile.TemporaryDirectory() as tmpdir:
        subfolder = os.path.join(tmpdir, "Папка с пробелами & symbols!")
        os.makedirs(subfolder, exist_ok=True)

        base_name = os.path.join(subfolder, "диагностика_日本語_éèç_#42")

        # 1. JSON
        json_path = base_name + ".json"
        JSONReporter().write_file(sample_report, json_path)
        assert os.path.exists(json_path)
        assert os.path.getsize(json_path) > 100

        # 2. HTML
        html_path = base_name + ".html"
        HTMLReporter().write_file(sample_report, html_path)
        assert os.path.exists(html_path)
        assert os.path.getsize(html_path) > 500

        # 3. Markdown
        md_path = base_name + ".md"
        MarkdownReporter().write_file(sample_report, md_path)
        assert os.path.exists(md_path)
        assert os.path.getsize(md_path) > 100

        # 4. CSV
        csv_path = base_name + ".csv"
        CSVReporter().write_file(sample_report, csv_path)
        assert os.path.exists(csv_path)
        assert os.path.getsize(csv_path) > 50

        # 5. Diagnostic Bundle ZIP
        zip_path = base_name + ".zip"
        bundle_out = DiagnosticBundleReporter().create_bundle(sample_report, output_zip=zip_path)
        assert os.path.exists(bundle_out)
        assert os.path.getsize(bundle_out) > 500
