"""Unit and integration tests for secure embedded web server."""

import time
import socket
import threading
import urllib.request
import urllib.error
import json
import secrets
import pytest

from hwscan.web.server import HardwareServerHandler, start_server
from http.server import HTTPServer

TEST_TOKEN = secrets.token_hex(16)


def get_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture
def running_server():
    port = get_free_port()
    HardwareServerHandler.auth_token = TEST_TOKEN
    server = HTTPServer(("127.0.0.1", port), HardwareServerHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.shutdown()
    server.server_close()


def test_web_server_security_headers(running_server):
    # Without token on root -> 401 Unauthorized
    req_unauth = urllib.request.Request(f"{running_server}/")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req_unauth)
    assert exc_info.value.code == 401

    # With valid token -> 200 and headers present
    req = urllib.request.Request(f"{running_server}/?token={TEST_TOKEN}")
    with urllib.request.urlopen(req) as resp:
        headers = dict(resp.headers)
        assert resp.status == 200
        assert headers.get("X-Content-Type-Options") == "nosniff"
        assert headers.get("X-Frame-Options") == "DENY"
        assert "default-src" in headers.get("Content-Security-Policy", "")
        assert headers.get("Referrer-Policy") == "no-referrer"


def test_web_server_api_requires_auth(running_server):
    # Without token -> 401 Unauthorized
    req = urllib.request.Request(f"{running_server}/api/scan")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 401


def test_web_server_api_authorized_bearer(running_server):
    # With valid Bearer token -> 200 OK
    req = urllib.request.Request(f"{running_server}/api/scan")
    req.add_header("Authorization", f"Bearer {TEST_TOKEN}")
    with urllib.request.urlopen(req) as resp:
        assert resp.status == 200
        headers = dict(resp.headers)
        assert "Warning" not in headers
        data = json.loads(resp.read().decode("utf-8"))
        assert "system" in data
        assert "cpu" in data


def test_web_server_api_authorized_query_param(running_server):
    # With query parameter ?token=... -> 200 OK with deprecation warning header
    req = urllib.request.Request(f"{running_server}/api/scan?token={TEST_TOKEN}")
    with urllib.request.urlopen(req) as resp:
        assert resp.status == 200
        headers = dict(resp.headers)
        assert "Warning" in headers
        assert "Query token authentication is deprecated" in headers["Warning"]
        data = json.loads(resp.read().decode("utf-8"))
        assert "health_score" in data


def test_web_server_method_not_allowed(running_server):
    # POST to GET-only endpoint returns 405 Method Not Allowed
    req = urllib.request.Request(f"{running_server}/api/scan?token={TEST_TOKEN}", data=b"{}", method="POST")
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urllib.request.urlopen(req)
    assert exc_info.value.code == 405
    assert exc_info.value.headers.get("Allow") == "GET, HEAD"
    assert exc_info.value.headers.get("X-Content-Type-Options") == "nosniff"
