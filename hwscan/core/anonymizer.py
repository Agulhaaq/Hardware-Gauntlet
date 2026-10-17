"""Data privacy and PII sanitization engine for Hardware Gauntlet reports."""

import copy
import re
from hwscan.core.models import HardwareReport


def mask_ip(ip: str) -> str:
    """Mask host octets of IPv4/IPv6 addresses while preserving network class."""
    if not ip or ip == "N/A":
        return ip
    if "." in ip:
        parts = ip.split(".")
        if len(parts) == 4:
            return f"{parts[0]}.{parts[1]}.X.X"
    if ":" in ip:
        return "XXXX:XXXX:XXXX::XXXX"
    return "X.X.X.X"


def mask_mac(mac: str) -> str:
    """Mask hardware MAC address."""
    if not mac or mac in ("N/A", "Unknown", ""):
        return "N/A"
    return "XX:XX:XX:XX:XX:XX"


def scrub_pii_text(text: str) -> str:
    """Scrub local filesystem usernames and private paths from string."""
    if not text:
        return text
    # Windows Users path: C:\Users\Username\... or C:/Users/Username/... -> <REDACTED>
    text = re.sub(r'([A-Za-z]:[/\\]Users[/\\])[^/\\]+', r'\1<REDACTED>', text, flags=re.IGNORECASE)
    # Unix /home/username/... -> /home/<REDACTED>/...
    text = re.sub(r'(/home/)[^/]+', r'\1<REDACTED>', text)
    # macOS /Users/username/... -> /Users/<REDACTED>/...
    text = re.sub(r'(/Users/)[^/]+', r'\1<REDACTED>', text)
    return text


def anonymize_report(report: HardwareReport) -> HardwareReport:
    """Create a deep copy of HardwareReport with all PII and sensitive identifiers sanitized."""
    anonymized_report = copy.deepcopy(report)

    # 1. System Info
    anonymized_report.system.hostname = "DESKTOP-ANONYMIZED"

    # 2. Motherboard
    anonymized_report.motherboard.serial_number = "SERIAL-REDACTED"

    # 3. Storage
    for disk in anonymized_report.storage.physical_disks:
        disk.serial_number = "SERIAL-REDACTED"
    for part in anonymized_report.storage.partitions:
        part.mountpoint = scrub_pii_text(part.mountpoint)

    # 4. Network
    anonymized_report.network.hostname = "DESKTOP-ANONYMIZED"
    anonymized_report.network.default_gateway = mask_ip(anonymized_report.network.default_gateway)
    for iface in anonymized_report.network.interfaces:
        iface.mac_address = mask_mac(iface.mac_address)
        iface.ipv4 = [mask_ip(ip) for ip in iface.ipv4]
        iface.ipv6 = [mask_ip(ip) for ip in iface.ipv6]

    # 5. Warnings
    for w in anonymized_report.warnings:
        w.title = scrub_pii_text(w.title)
        w.description = scrub_pii_text(w.description)

    return anonymized_report
