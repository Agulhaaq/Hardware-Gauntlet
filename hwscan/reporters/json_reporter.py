"""JSON Exporter for Hardware Gauntlet."""

import os
import json
from hwscan.core.models import HardwareReport


class JSONReporter:
    """Exports HardwareReport as structured JSON."""

    def to_json(self, report: HardwareReport, indent: int = 2, anonymize: bool = False) -> str:
        if anonymize:
            from hwscan.core.anonymizer import anonymize_report
            report = anonymize_report(report)
        return json.dumps(report.to_dict(), indent=indent, default=str)

    def write_file(self, report: HardwareReport, filepath: str, anonymize: bool = False) -> None:
        parent = os.path.dirname(os.path.abspath(filepath))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(self.to_json(report, anonymize=anonymize))
