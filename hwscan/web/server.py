"""Embedded Web Server and Multi-OS Download Portal for Hardware Gauntlet."""

import socketserver
import time
import secrets
import html as html_lib
import ipaddress
import re
import threading
import logging
from collections import defaultdict
from typing import Optional, Dict, List
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

logger = logging.getLogger(__name__)

from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.json_reporter import JSONReporter

PORTAL_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Hardware Gauntlet - Universal Hardware Diagnostic Suite</title>
    <style>
        :root {
            --bg: #0b0f19;
            --surface: #111827;
            --surface-hover: #1e293b;
            --border: #1f2937;
            --primary: #38bdf8;
            --accent: #818cf8;
            --text: #f8fafc;
            --text-dim: #94a3b8;
            --green: #10b981;
            --yellow: #f59e0b;
            --red: #ef4444;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }
        body { background-color: var(--bg); color: var(--text); line-height: 1.6; }
        
        .hero {
            text-align: center;
            padding: 60px 20px 40px;
            background: radial-gradient(circle at 50% 20%, rgba(56, 189, 248, 0.15) 0%, transparent 60%);
            border-bottom: 1px solid var(--border);
        }
        .hero h1 { font-size: 2.8rem; font-weight: 800; background: linear-gradient(90deg, #38bdf8, #818cf8); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
        .hero p { color: var(--text-dim); font-size: 1.15rem; max-width: 680px; margin: 12px auto 24px; }
        .detected-banner {
            display: inline-flex;
            align-items: center;
            gap: 10px;
            background: rgba(56, 189, 248, 0.1);
            border: 1px solid rgba(56, 189, 248, 0.3);
            padding: 8px 18px;
            border-radius: 30px;
            font-size: 0.95rem;
            color: #7dd3fc;
            margin-bottom: 20px;
        }

        .container { max-width: 1100px; margin: 0 auto; padding: 32px 20px; }
        
        .section-title { font-size: 1.6rem; font-weight: 700; margin-bottom: 20px; color: #fff; text-align: center; }
        .os-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
            gap: 24px;
            margin-bottom: 48px;
        }
        .os-card {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 28px;
            display: flex;
            flex-direction: column;
            position: relative;
            transition: transform 0.2s, border-color 0.2s;
        }
        .os-card:hover { transform: translateY(-4px); border-color: var(--primary); }
        .os-card.recommended {
            border-color: #38bdf8;
            box-shadow: 0 0 25px rgba(56, 189, 248, 0.2);
        }
        .os-card.recommended::before {
            content: 'YOUR DETECTED OS';
            position: absolute;
            top: -12px;
            left: 24px;
            background: linear-gradient(90deg, #0284c7, #2563eb);
            color: #fff;
            font-size: 0.75rem;
            font-weight: 800;
            padding: 3px 10px;
            border-radius: 20px;
            letter-spacing: 0.5px;
        }
        .os-header { display: flex; align-items: center; gap: 14px; margin-bottom: 16px; }
        .os-icon { font-size: 2.2rem; }
        .os-header h3 { font-size: 1.4rem; font-weight: 700; }
        .os-sub { color: var(--text-dim); font-size: 0.85rem; }
        .os-features { list-style: none; margin: 16px 0 24px; flex-grow: 1; }
        .os-features li { margin-bottom: 8px; color: #cbd5e1; font-size: 0.9rem; display: flex; align-items: center; gap: 8px; }
        .os-features li::before { content: '✓'; color: var(--green); font-weight: bold; }

        .btn-download {
            background: linear-gradient(135deg, #0284c7, #2563eb);
            color: #fff;
            text-decoration: none;
            padding: 12px 20px;
            border-radius: 10px;
            font-weight: 700;
            text-align: center;
            display: block;
            margin-bottom: 12px;
            transition: opacity 0.2s;
        }
        .btn-download:hover { opacity: 0.9; }

        .cmd-box {
            background: #090d16;
            border: 1px solid #1e293b;
            border-radius: 8px;
            padding: 10px 14px;
            position: relative;
            font-family: monospace;
            font-size: 0.82rem;
            color: #38bdf8;
            overflow-x: auto;
            white-space: nowrap;
        }
        .copy-btn {
            position: absolute;
            right: 6px;
            top: 6px;
            background: #1e293b;
            color: #fff;
            border: 1px solid #334155;
            padding: 3px 8px;
            border-radius: 4px;
            font-size: 0.7rem;
            cursor: pointer;
        }
        .copy-btn:hover { background: #334155; }

        /* Live Machine Preview */
        .live-preview {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 16px;
            padding: 32px;
            margin-top: 32px;
        }
        .live-preview-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 24px;
            flex-wrap: wrap;
            gap: 16px;
        }
        .live-preview-header h2 { font-size: 1.5rem; font-weight: 700; }
        .btn-group { display: flex; gap: 10px; }
        .btn-action {
            background: #1e293b;
            color: #fff;
            text-decoration: none;
            padding: 8px 16px;
            border-radius: 8px;
            font-size: 0.9rem;
            font-weight: 600;
            border: 1px solid #334155;
            transition: all 0.2s;
        }
        .btn-action:hover { background: #334155; }

        .spec-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
        }
        .spec-item {
            background: #090d16;
            border: 1px solid #1e293b;
            padding: 16px;
            border-radius: 10px;
        }
        .spec-lbl { color: var(--text-dim); font-size: 0.8rem; text-transform: uppercase; margin-bottom: 4px; }
        .spec-val { font-size: 1.05rem; font-weight: 600; color: #fff; }

        footer { text-align: center; color: var(--text-dim); font-size: 0.85rem; padding: 40px 0; border-top: 1px solid var(--border); }
    </style>
</head>
<body>
    <div class="hero">
        <h1>⚡ Hardware Gauntlet</h1>
        <p>The universal hardware scanning and diagnostic suite for Windows, macOS, and Linux. Zero configuration, deep telemetry, and instant health scoring.</p>
        <div id="detected-banner" class="detected-banner">
            <span>🔍 Detecting your device OS...</span>
        </div>
    </div>

    <div class="container">
        <h2 class="section-title">Download For Any Operating System</h2>

        <div class="os-grid">
            <!-- Windows Card -->
            <div id="card-windows" class="os-card">
                <div class="os-header">
                    <div class="os-icon">🪟</div>
                    <div>
                        <h3>Windows</h3>
                        <div class="os-sub">Windows 10, 11 & Server (x64 / ARM64)</div>
                    </div>
                </div>
                <ul class="os-features">
                    <li>Single standalone .exe (no Python required)</li>
                    <li>WMI & CIM deep hardware extraction</li>
                    <li>Secure Boot, TPM 2.0 & RAM DIMM audit</li>
                    <li>NVIDIA / AMD / Intel GPU telemetry</li>
                </ul>
                <a href="/install.ps1" download="install.ps1" class="btn-download">Download Windows Script</a>
            </div>

            <!-- macOS Card -->
            <div id="card-macos" class="os-card">
                <div class="os-header">
                    <div class="os-icon">🍎</div>
                    <div>
                        <h3>macOS</h3>
                        <div class="os-sub">Apple Silicon (M1-M4) & Intel Macs</div>
                    </div>
                </div>
                <ul class="os-features">
                    <li>Universal binary for ARM64 & x86_64</li>
                    <li>system_profiler & IOKit hardware engine</li>
                    <li>Unified memory & Apple Neural Engine specs</li>
                    <li>Battery cycle & health condition audit</li>
                </ul>
                <a href="/install.sh" download="install.sh" class="btn-download">Download macOS Script</a>
            </div>

            <!-- Linux Card -->
            <div id="card-linux" class="os-card">
                <div class="os-header">
                    <div class="os-icon">🐧</div>
                    <div>
                        <h3>Linux</h3>
                        <div class="os-sub">Ubuntu, Debian, Fedora, Arch, RHEL</div>
                    </div>
                </div>
                <ul class="os-features">
                    <li>Compatible with all major distributions</li>
                    <li>/proc, /sys, lsblk, lspci & dmidecode</li>
                    <li>Lightweight, zero GUI dependency required</li>
                    <li>Server & Desktop hardware audit</li>
                </ul>
                <a href="/install.sh" download="install.sh" class="btn-download">Download Linux Script</a>
            </div>
        </div>

        <!-- Live Machine Section -->
        <div class="live-preview">
            <div class="live-preview-header">
                <div>
                    <h2>🖥️ Live Machine Hardware Monitor</h2>
                    <p style="color: var(--text-dim); font-size: 0.9rem;">Real-time scan from host: <strong>{{HOSTNAME}}</strong></p>
                </div>
                <div class="btn-group">
                    <button type="button" onclick="downloadExport('/export/html', 'hardware-report.html')" class="btn-action" style="cursor: pointer;">📄 Full HTML Report</button>
                    <button type="button" onclick="downloadExport('/export/json', 'hardware-report.json')" class="btn-action" style="cursor: pointer;">💾 JSON API</button>
                    <button onclick="refreshScan()" class="btn-action" style="cursor: pointer;">🔄 Refresh</button>
                </div>
            </div>

            <div class="spec-grid">
                <div class="spec-item">
                    <div class="spec-lbl">Host & OS</div>
                    <div class="spec-val">{{OS_NAME}}</div>
                </div>
                <div class="spec-item">
                    <div class="spec-lbl">Processor (CPU)</div>
                    <div class="spec-val">{{CPU_MODEL}}</div>
                </div>
                <div class="spec-item">
                    <div class="spec-lbl">Memory (RAM)</div>
                    <div class="spec-val">{{RAM_INFO}}</div>
                </div>
                <div class="spec-item">
                    <div class="spec-lbl">Graphics (GPU)</div>
                    <div class="spec-val">{{GPU_INFO}}</div>
                </div>
                <div class="spec-item">
                    <div class="spec-lbl">Health Score</div>
                    <div class="spec-val" style="color: var(--green);">{{HEALTH_SCORE}} / 100</div>
                </div>
                <div class="spec-item">
                    <div class="spec-lbl">Security</div>
                    <div class="spec-val">{{SECURITY_INFO}}</div>
                </div>
            </div>
        </div>
    </div>

    <footer>
        Hardware Gauntlet • Open Source Cross-Platform Hardware Diagnostic Suite
    </footer>

    <script>
        // Detect OS and highlight recommended card
        (function() {
            const ua = window.navigator.userAgent.toLowerCase();
            const platform = window.navigator.platform ? window.navigator.platform.toLowerCase() : '';
            let detected = "Unknown";
            let targetCard = null;

            if (ua.includes("win") || platform.includes("win")) {
                detected = "Windows";
                targetCard = document.getElementById("card-windows");
            } else if (ua.includes("mac") || platform.includes("mac")) {
                detected = "macOS";
                targetCard = document.getElementById("card-macos");
            } else if (ua.includes("linux") || platform.includes("linux")) {
                detected = "Linux";
                targetCard = document.getElementById("card-linux");
            }

            const banner = document.getElementById("detected-banner");
            if (targetCard) {
                targetCard.classList.add("recommended");
                banner.innerHTML = `<span>💻 Detected: <strong>${detected}</strong> — Recommended download highlighted below!</span>`;
            } else {
                banner.innerHTML = `<span>🌐 Select your operating system below</span>`;
            }
        })();

        async function downloadExport(endpoint, fallbackFilename) {
            const headers = {};
            if (window.AUTH_TOKEN) {
                headers["Authorization"] = "Bearer " + window.AUTH_TOKEN;
            }
            const response = await fetch(endpoint, { method: "GET", headers });
            if (!response.ok) {
                alert("Export download failed (HTTP " + response.status + ")");
                return;
            }
            const blob = await response.blob();
            let filename = fallbackFilename;
            const disposition = response.headers.get("Content-Disposition") || "";
            const match = disposition.match(/filename="?([^";]+)"?/i);
            if (match && match[1]) {
                filename = match[1];
            }
            const blobUrl = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = blobUrl;
            link.download = filename;
            link.style.display = "none";
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
        }

        function refreshScan() {
            const url = new URL(window.location.href);
            url.searchParams.set("refresh", "1");
            window.location.href = url.toString();
        }
    </script>
</body>
</html>
"""


# IP-based sliding window rate limiter: client_ip -> list of timestamps
_RATE_LIMITS: Dict[str, List[float]] = defaultdict(list)
_RATE_LIMIT_LOCK = threading.Lock()
RATE_LIMIT_WINDOW = 60.0  # seconds
RATE_LIMIT_MAX = 60       # requests per window
RATE_LIMIT_MAX_TRACKED_IPS = 10000  # Cap table size against memory exhaustion DoS


class ThreadedHTTPServer(socketserver.ThreadingMixIn, HTTPServer):
    """Multi-threaded HTTP Server ensuring slow or concurrent clients do not block other connections."""
    daemon_threads = True


class HardwareServerHandler(BaseHTTPRequestHandler):
    """Secure HTTP Request Handler for Hardware Gauntlet Web UI & API."""

    timeout = 10.0  # 10s socket timeout prevents Slowloris DoS attacks
    engine = HardwareScannerEngine()
    html_reporter = HTMLReporter()
    json_reporter = JSONReporter()
    auth_token: Optional[str] = None

    def _write_body(self, data: bytes):
        """Send response body only if method is not HEAD (RFC 7231 compliance)."""
        if self.command != "HEAD":
            self.wfile.write(data)

    def _check_rate_limit(self) -> bool:
        client_ip = self.client_address[0]
        now = time.time()
        with _RATE_LIMIT_LOCK:
            # Memory exhaustion protection: if table grows large, evict dead IP entries
            if len(_RATE_LIMITS) > RATE_LIMIT_MAX_TRACKED_IPS:
                stale_ips = [ip for ip, ts in _RATE_LIMITS.items() if not ts or (now - ts[-1] >= RATE_LIMIT_WINDOW)]
                for ip in stale_ips:
                    _RATE_LIMITS.pop(ip, None)

            timestamps = _RATE_LIMITS[client_ip]
            # Prune old timestamps
            pruned = [t for t in timestamps if now - t < RATE_LIMIT_WINDOW]
            if len(pruned) >= RATE_LIMIT_MAX:
                _RATE_LIMITS[client_ip] = pruned
                return False
            pruned.append(now)
            _RATE_LIMITS[client_ip] = pruned
            return True

    def _send_security_headers(self, content_type: str = "text/html; charset=utf-8"):
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; img-src 'self' data:;")
        self.send_header("Referrer-Policy", "no-referrer")
        if getattr(self, "_used_query_token", False):
            self.send_header("Warning", '299 - "Query token authentication is deprecated; use Authorization: Bearer <token>"')
        
        # Safe CORS: only allow matching loopback origins
        origin = self.headers.get("Origin", "")
        server_port = getattr(self.server, "server_port", 8080)
        allowed = (
            f"http://127.0.0.1:{server_port}",
            f"http://localhost:{server_port}",
        )
        if origin in allowed:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def _is_authorized(self, parsed_url) -> bool:
        if not self.auth_token:
            return True
        # Use secrets.compare_digest for constant-time comparison to prevent side-channel timing attacks
        auth_hdr = self.headers.get("Authorization", "")
        if auth_hdr.startswith("Bearer "):
            token = auth_hdr[7:].strip()
            if secrets.compare_digest(token, self.auth_token):
                return True
        # Check query parameter ?token=<token>
        query = parse_qs(parsed_url.query)
        q_token = query.get("token", [""])[0]
        if q_token and secrets.compare_digest(q_token, self.auth_token):
            self._used_query_token = True
            logger.warning(
                "Authentication via ?token= query parameter is deprecated and risks credential leakage in logs; "
                "use Authorization: Bearer <token> instead."
            )
            return True
        return False

    def do_GET(self):
        try:
            from hwscan.core.governance import is_kill_switch_active
            if is_kill_switch_active():
                self.send_response(503)
                self._send_security_headers("application/json; charset=utf-8")
                self.end_headers()
                self._write_body(b'{"error": "Service Unavailable - Master Kill Switch Active"}')
                return
        except Exception:
            self.send_response(503)
            self._send_security_headers("application/json; charset=utf-8")
            self.end_headers()
            self._write_body(b'{"error": "Service Unavailable - Governance Check Failed"}')
            return

        if not self._check_rate_limit():
            self.send_response(429)
            self._send_security_headers("application/json; charset=utf-8")
            self.end_headers()
            self._write_body(b'{"error": "Too Many Requests - Rate limit exceeded"}')
            return

        parsed = urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            if not self._is_authorized(parsed):
                self.send_response(401)
                self._send_security_headers("text/html; charset=utf-8")
                self.end_headers()
                self._write_body(b"<!DOCTYPE html><html><body><h1>401 Unauthorized</h1><p>Authentication token required. Provide ?token=... or Authorization: Bearer ... header.</p></body></html>")
                return
            self._handle_home(parsed)
        elif path in ("/api/scan", "/export/html", "/export/json"):
            if not self._is_authorized(parsed):
                self.send_response(401)
                self._send_security_headers("application/json; charset=utf-8")
                self.end_headers()
                self._write_body(b'{"error": "Unauthorized. Provide valid Authorization header or ?token=..."}')
                return
            if path == "/api/scan":
                self._handle_api_scan()
            elif path == "/export/html":
                self._handle_export_html()
            elif path == "/export/json":
                self._handle_export_json()
        elif path == "/install.ps1":
            self._handle_install_ps1()
        elif path == "/install.sh":
            self._handle_install_sh()
        else:
            self.send_response(404)
            self._send_security_headers("application/json; charset=utf-8")
            self.end_headers()
            self._write_body(b'{"error": "Endpoint Not Found"}')

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        self._send_method_not_allowed()

    def do_PUT(self):
        self._send_method_not_allowed()

    def do_DELETE(self):
        self._send_method_not_allowed()

    def _drain_request_body(self):
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length > 0:
                self.rfile.read(min(content_length, 65536))
        except Exception:
            pass

    def _send_method_not_allowed(self):
        self._drain_request_body()
        self.send_response(405)
        self._send_security_headers("application/json; charset=utf-8")
        self.send_header("Allow", "GET, HEAD")
        self.end_headers()
        self._write_body(b'{"error": "Method Not Allowed. Only GET and HEAD requests are supported."}')

    def _handle_home(self, parsed_url):
        query = parse_qs(parsed_url.query)
        force_refresh = query.get("refresh", [""])[0] in ("1", "true")
        report = self.engine.run_full_scan(force=force_refresh, ttl_seconds=5.0)
        html = PORTAL_HTML

        html = html.replace("{{HOSTNAME}}", html_lib.escape(report.system.hostname))
        html = html.replace("{{OS_NAME}}", html_lib.escape(f"{report.system.os_name} ({report.system.os_arch})"))
        html = html.replace("{{CPU_MODEL}}", html_lib.escape(report.cpu.model))
        html = html.replace("{{RAM_INFO}}", html_lib.escape(f"{report.memory.percent}% used of {report.memory.total_bytes // (1024**3)} GB"))
        gpu_str = report.gpu.devices[0].name if report.gpu.devices else "Integrated Graphics"
        html = html.replace("{{GPU_INFO}}", html_lib.escape(gpu_str))
        html = html.replace("{{HEALTH_SCORE}}", str(report.health_score))
        sec_str = "Secure Boot OK" if report.security.secure_boot else "Standard"
        html = html.replace("{{SECURITY_INFO}}", html_lib.escape(sec_str))

        # Token pass-through if configured
        if self.auth_token:
            token_script = f'<script>window.AUTH_TOKEN = "{html_lib.escape(self.auth_token)}";</script>'
            html = html.replace("</head>", f"{token_script}\n</head>")

        self.send_response(200)
        self._send_security_headers("text/html; charset=utf-8")
        self.end_headers()
        self._write_body(html.encode("utf-8"))

    def _handle_api_scan(self):
        report = self.engine.run_full_scan(ttl_seconds=5.0)
        data = self.json_reporter.to_json(report)
        self.send_response(200)
        self._send_security_headers("application/json; charset=utf-8")
        self.end_headers()
        self._write_body(data.encode("utf-8"))

    def _handle_export_html(self):
        report = self.engine.run_full_scan(ttl_seconds=5.0)
        html = self.html_reporter.to_html(report)
        clean_host = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', report.system.hostname)
        self.send_response(200)
        self._send_security_headers("text/html; charset=utf-8")
        self.send_header("Content-Disposition", f"attachment; filename=hardware-report-{clean_host}.html")
        self.end_headers()
        self._write_body(html.encode("utf-8"))

    def _handle_export_json(self):
        report = self.engine.run_full_scan(ttl_seconds=5.0)
        data = self.json_reporter.to_json(report)
        clean_host = re.sub(r'[^a-zA-Z0-9_\-\.]', '_', report.system.hostname)
        self.send_response(200)
        self._send_security_headers("application/json; charset=utf-8")
        self.send_header("Content-Disposition", f"attachment; filename=hardware-report-{clean_host}.json")
        self.end_headers()
        self._write_body(data.encode("utf-8"))

    def _handle_install_ps1(self):
        script = """# Hardware Gauntlet Standalone Portable Windows Runner (Zero Installation)
Write-Host "Starting Standalone Portable Hardware Gauntlet..." -ForegroundColor Cyan
if (Get-Command python -ErrorAction SilentlyContinue) {
    python -m pip install psutil rich --quiet
    python -m hwscan
} else {
    Write-Host "Python not found. Running native PowerShell hardware scanner..." -ForegroundColor Yellow
    Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors | Format-List
    Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity, Speed, Manufacturer | Format-List
    Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion | Format-List
}
"""
        self.send_response(200)
        self._send_security_headers("text/plain; charset=utf-8")
        self.end_headers()
        self._write_body(script.encode("utf-8"))

    def _handle_install_sh(self):
        script = """#!/usr/bin/env bash
# Hardware Gauntlet Standalone Portable Unix Runner (Zero Installation)
echo "=== Starting Standalone Portable Hardware Gauntlet ==="
if command -v python3 >/dev/null 2>&1; then
    python3 -m pip install psutil rich --quiet 2>/dev/null || true
    python3 -m hwscan
else
    echo "Python 3 not found. Printing core hardware telemetry..."
    uname -a
    lscpu 2>/dev/null || sysctl -a machdep.cpu 2>/dev/null
fi
"""
        self.send_response(200)
        self._send_security_headers("text/plain; charset=utf-8")
        self.end_headers()
        self._write_body(script.encode("utf-8"))


def is_loopback_host(host: str) -> bool:
    """Return True only if *host* resolves syntactically to a loopback address."""
    if not host:
        return False
    candidate = host.strip()
    if candidate.startswith("[") and candidate.endswith("]"):
        candidate = candidate[1:-1]
    candidate = candidate.split("%", 1)[0].strip()
    if not candidate:
        return False
    if candidate.rstrip(".").lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(candidate).is_loopback
    except ValueError:
        return False


def start_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    auth_token: Optional[str] = None,
    require_auth: bool = False,
    kill_check_interval: float = 1.0,
) -> None:
    """Start the Hardware Gauntlet web portal and API server."""
    try:
        from hwscan.core.governance import (
            is_feature_allowed,
            is_kill_switch_active,
            register_killable_worker,
            unregister_killable_worker,
        )
        if is_kill_switch_active() or not is_feature_allowed("allow_embedded_web_server"):
            print("[!] GOVERNANCE: Embedded web server is disabled by manual governance policy (allow_embedded_web_server=False or kill switch active).")
            print("[!] To enable, edit controls.json or run: python scripts/manual_control.py set allow_embedded_web_server on")
            return
    except Exception as ex:
        print(f"[!] GOVERNANCE: Refusing to start web server because governance check failed ({ex}).")
        return

    if require_auth and not auth_token:
        auth_token = secrets.token_hex(16)

    HardwareServerHandler.auth_token = auth_token

    if not is_loopback_host(host):
        warn_msg = (
            f"[!] WARNING: Binding web portal to non-loopback host '{host}' over unencrypted HTTP. "
            "Authentication tokens and hardware reports would travel unencrypted over the network; "
            "use SSH port forwarding or a TLS reverse proxy instead."
        )
        logger.warning(warn_msg)
        print(warn_msg)

    server = ThreadedHTTPServer((host, port), HardwareServerHandler)
    try:
        register_killable_worker(server.shutdown)
    except Exception:
        pass
    token_url_suffix = f"?token={auth_token}" if auth_token else ""
    print(f"[*] Hardware Gauntlet Web Portal running at http://{host}:{port}/{token_url_suffix}")
    if auth_token:
        print(f"[*] Security Token: {auth_token}")
    print("[*] View live dashboard and OS downloads in your browser.")

    stop_watch = threading.Event()
    interval = max(0.01, float(kill_check_interval))

    def _watch_kill_switch() -> None:
        while not stop_watch.wait(timeout=interval):
            killed = False
            try:
                if is_kill_switch_active() or not is_feature_allowed("allow_embedded_web_server"):
                    killed = True
            except Exception:
                # Fail closed if governance controls become unreadable while serving
                killed = True
            if killed:
                print("\n[!] GOVERNANCE: Kill switch active or web portal disabled; shutting down server.")
                try:
                    server.shutdown()
                except Exception:
                    pass
                break

    watch_thread = threading.Thread(target=_watch_kill_switch, daemon=True)
    try:
        try:
            should_abort = is_kill_switch_active() or not is_feature_allowed("allow_embedded_web_server")
        except Exception:
            should_abort = True
        if should_abort:
            print("[!] GOVERNANCE: Embedded web server aborted because kill switch activated before startup.")
            return
        watch_thread.start()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Server stopped.")
    finally:
        stop_watch.set()
        if watch_thread.is_alive():
            watch_thread.join(timeout=1.0)
        try:
            unregister_killable_worker(server.shutdown)
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass
