"""Agent-generated tests: Extended Web Server & API edge cases.

Covers:
- 405 Method Not Allowed for PUT and DELETE
- 404 Endpoint Not Found
- 401 on Invalid Bearer Token
- Loopback vs Non-Loopback CORS headers
- HEAD request handling (RFC 7231 compliance: headers present, empty body)
- Static install script endpoints (/install.ps1, /install.sh)
"""

import time
import socket
import threading
import urllib.request
import urllib.error
import json
import secrets
import pytest
from http.server import HTTPServer
from hwscan.web.server import HardwareServerHandler

TEST_TOKEN = secrets.token_hex(16)


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="module")
def server_url():
    port = get_free_port()
    HardwareServerHandler.auth_token = TEST_TOKEN
    server = HTTPServer(("127.0.0.1", port), HardwareServerHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    time.sleep(0.15)
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


def test_put_method_not_allowed(server_url):
    req = urllib.request.Request(f"{server_url}/api/scan?token={TEST_TOKEN}", data=b"{}", method="PUT")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 405
    assert exc_info.value.headers.get("Allow") == "GET, HEAD"


def test_delete_method_not_allowed(server_url):
    req = urllib.request.Request(f"{server_url}/api/scan?token={TEST_TOKEN}", method="DELETE")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 405
    assert exc_info.value.headers.get("Allow") == "GET, HEAD"


def test_endpoint_not_found(server_url):
    req = urllib.request.Request(f"{server_url}/nonexistent/endpoint?token={TEST_TOKEN}")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 404
    body = exc_info.value.read().decode("utf-8")
    assert "Endpoint Not Found" in body


def test_invalid_bearer_token(server_url):
    req = urllib.request.Request(f"{server_url}/api/scan")
    req.add_header("Authorization", "Bearer invalid_secret_token_12345")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 401


def test_cors_headers_loopback_vs_external(server_url):
    # Valid loopback origin
    req_loopback = urllib.request.Request(f"{server_url}/api/scan")
    req_loopback.add_header("Authorization", f"Bearer {TEST_TOKEN}")
    req_loopback.add_header("Origin", server_url)
    with urllib.request.urlopen(req_loopback) as resp:
        assert resp.status == 200
        assert resp.headers.get("Access-Control-Allow-Origin") == server_url

    # Malicious/external origin should NOT be reflected
    req_external = urllib.request.Request(f"{server_url}/api/scan")
    req_external.add_header("Authorization", f"Bearer {TEST_TOKEN}")
    req_external.add_header("Origin", "http://evil-attacker.example.com")
    with urllib.request.urlopen(req_external) as resp:
        assert resp.status == 200
        assert resp.headers.get("Access-Control-Allow-Origin") is None


def test_head_request_behavior(server_url):
    req = urllib.request.Request(f"{server_url}/?token={TEST_TOKEN}", method="HEAD")
    with urllib.request.urlopen(req) as resp:
        assert resp.status == 200
        body = resp.read()
        assert len(body) == 0
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"


def test_static_install_scripts(server_url):
    for endpoint in ("/install.ps1", "/install.sh"):
        req = urllib.request.Request(f"{server_url}{endpoint}")
        with urllib.request.urlopen(req) as resp:
            assert resp.status == 200
            content = resp.read().decode("utf-8")
            assert "Hardware Gauntlet" in content
