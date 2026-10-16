# Security Policy

## Reporting Security Vulnerabilities

The Hardware Gauntlet team takes security seriously. We welcome responsible disclosures from researchers and users to protect hardware integrity and user privacy.

If you believe you have discovered a security vulnerability in Hardware Gauntlet, please **do NOT report it publicly** via GitHub Issues.

### Reporting Process

1. Email your findings directly to the project security maintainers or open a [Private Vulnerability Advisory](https://github.com/Agulhaaq/Hardware-Gauntlet/security/advisories/new).
2. Include:
   - Clear description of the vulnerability.
   - Proof-of-concept (PoC) code or step-by-step reproduction instructions.
   - Affected platforms (Windows, macOS, Linux).
   - Any potential impact on system hardware or data security.

### Response Timelines

- **Initial Acknowledgment:** Within 48 hours.
- **Triage & Reproduction:** Within 5 business days.
- **Remediation & Patch Release:** Critical issues patched within 14 days.

### Core Security Guarantees

- **100% Local Execution:** Zero outbound telemetry or data collection.
- **Loopback Default Binding:** The embedded web server binds strictly to `127.0.0.1` by default.
- **PII Sanitization:** Built-in anonymization engine for hostnames, MAC addresses, and disk serial numbers.
- **Thermal Safeguards:** Automatic tripwire aborts hardware stress tests if sustained critical temperatures exceed 96°C.
