"""Data privacy and PII sanitization engine for Hardware Gauntlet reports."""

import copy
import os
import re
import socket
import getpass
from hwscan.core.models import HardwareReport


def mask_ip(ip: str) -> str:
    """Mask host octets of IPv4/IPv6 addresses while preserving network class."""
    if not ip or ip in ("N/A", "Unknown", ""):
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
    """Scrub local filesystem usernames, private paths, hostnames, IPs, and MACs from string."""
    if not text:
        return text

    # 1. Windows Users path: C:\Users\Username\... or C:/Users/Username/... -> <REDACTED>
    text = re.sub(r'([A-Za-z]:[/\\]Users[/\\])[^/\\]+', r'\1<REDACTED>', text, flags=re.IGNORECASE)
    # 2. Unix /home/username/... -> /home/<REDACTED>/...
    text = re.sub(r'(/home/)[^/]+', r'\1<REDACTED>', text)
    # 3. macOS /Users/username/... -> /Users/<REDACTED>/...
    text = re.sub(r'(/Users/)[^/]+', r'\1<REDACTED>', text)

    # 4. Explicit system username scrubbing
    try:
        user = getpass.getuser()
        if user and len(user) > 1:
            text = re.sub(re.escape(user), "<REDACTED>", text, flags=re.IGNORECASE)
    except Exception:
        pass
    env_user = os.environ.get("USERNAME") or os.environ.get("USER")
    if env_user and len(env_user) > 1:
        text = re.sub(re.escape(env_user), "<REDACTED>", text, flags=re.IGNORECASE)

    # 5. Explicit system hostname scrubbing
    try:
        host = socket.gethostname()
        if host and len(host) > 1:
            text = re.sub(re.escape(host), "DESKTOP-ANONYMIZED", text, flags=re.IGNORECASE)
    except Exception:
        pass

    # 6. MAC addresses
    text = re.sub(r'\b([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})\b', 'XX:XX:XX:XX:XX:XX', text)

    # 7. IPv4 addresses (excluding localhost and zeros)
    text = re.sub(r'\b(?!0\.0\.0\.0|127\.0\.0\.1|255\.255\.255\.255)(\d{1,3}\.\d{1,3}\.)\d{1,3}\.\d{1,3}\b', r'\1X.X', text)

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
        part.device = scrub_pii_text(part.device)

    # 4. Network
    anonymized_report.network.hostname = "DESKTOP-ANONYMIZED"
    anonymized_report.network.default_gateway = mask_ip(anonymized_report.network.default_gateway)
    for iface in anonymized_report.network.interfaces:
        iface.mac_address = mask_mac(iface.mac_address)
        iface.ipv4 = [mask_ip(ip) for ip in iface.ipv4]
        iface.ipv6 = [mask_ip(ip) for ip in iface.ipv6]

    # 5. Peripherals
    anonymized_report.peripherals.usb_devices = [scrub_pii_text(u) for u in anonymized_report.peripherals.usb_devices]
    anonymized_report.peripherals.audio_devices = [scrub_pii_text(a) for a in anonymized_report.peripherals.audio_devices]

    # 6. Warnings
    for w in anonymized_report.warnings:
        w.title = scrub_pii_text(w.title)
        w.description = scrub_pii_text(w.description)

    return anonymized_report
