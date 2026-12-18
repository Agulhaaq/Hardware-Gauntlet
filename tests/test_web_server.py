"""Unit and integration tests for secure embedded web server."""

import time
import socket
import threading
import urllib.request
import urllib.error
import json
import secrets
import pytest

from hwscan.web.server import HardwareServerHandler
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


def test_web_portal_exports_use_fetch_bearer_and_no_token_urls(running_server):
    """Export controls must use fetch + Authorization Bearer header and never embed ?token= or token in any URL."""
    import re
    from urllib.parse import quote

    special_token = "tok+a/b=c"
    encoded_token = quote(special_token, safe="")
    prev_token = HardwareServerHandler.auth_token
    HardwareServerHandler.auth_token = special_token
    try:
        for auth_mode in ("bearer", "query"):
            if auth_mode == "bearer":
                req = urllib.request.Request(f"{running_server}/")
                req.add_header("Authorization", f"Bearer {special_token}")
            else:
                req = urllib.request.Request(f"{running_server}/?token={encoded_token}")
            req.add_header("Host", "custom-host:9999")

            with urllib.request.urlopen(req) as resp:
                assert resp.status == 200
                html = resp.read().decode("utf-8")

            # No URL or query string anywhere in the served HTML may contain ?token= or the token itself
            assert "?token=" not in html, f"Found ?token= query parameter in served HTML ({auth_mode})"
            url_attr_values = re.findall(r'(?:href|src|action)=["\']([^"\']*)["\']', html, flags=re.IGNORECASE)
            raw_urls = re.findall(r'https?://[^\s"\'<>]+', html, flags=re.IGNORECASE)
            for candidate_url in url_attr_values + raw_urls:
                assert special_token not in candidate_url, f"Raw token found in URL: {candidate_url}"
                assert encoded_token not in candidate_url, f"Encoded token found in URL: {candidate_url}"

            # Export triggers must download via fetch() + Authorization: Bearer + Blob save
            assert "downloadExport('/export/html'" in html
            assert "downloadExport('/export/json'" in html
            assert "fetch(" in html
            assert "Authorization" in html
            assert "Bearer " in html
            assert "createObjectURL" in html
            assert ".download" in html

            # Direct export endpoints must reject unauthenticated calls and succeed with Bearer header
            for endpoint, expected_ext in (("/export/html", ".html"), ("/export/json", ".json")):
                with pytest.raises(urllib.error.HTTPError) as unauth_exc:
                    urllib.request.urlopen(f"{running_server}{endpoint}")
                assert unauth_exc.value.code == 401

                bearer_req = urllib.request.Request(f"{running_server}{endpoint}")
                bearer_req.add_header("Authorization", f"Bearer {special_token}")
                with urllib.request.urlopen(bearer_req) as exp_resp:
                    assert exp_resp.status == 200
                    disp = exp_resp.headers.get("Content-Disposition", "")
                    assert "attachment;" in disp
                    assert expected_ext in disp
                    body = exp_resp.read().decode("utf-8")
                    assert len(body) > 0

            # Host-derived curl|bash and irm|iex install commands must remain removed
            assert "| iex" not in html
            assert "| bash" not in html
            assert "curl -fsSL" not in html
            assert "irm " not in html
            assert "custom-host:9999" not in html
            assert 'href="/install.ps1"' in html
            assert 'href="/install.sh"' in html
    finally:
        HardwareServerHandler.auth_token = prev_token


def test_start_server_warns_only_on_non_loopback_host(monkeypatch, capsys):
    import hwscan.web.server as srv

    class DummyServer:
        server_port = 8080

        def __init__(self, addr, handler_cls):
            self.addr = addr

        def serve_forever(self):
            return None

        def shutdown(self):
            return None

        def server_close(self):
            return None

    monkeypatch.setattr(srv, "ThreadedHTTPServer", DummyServer)
    monkeypatch.setattr(srv, "register_killable_worker", lambda fn: None, raising=False)

    assert srv.is_loopback_host("127.0.0.1") is True
    assert srv.is_loopback_host("localhost") is True
    assert srv.is_loopback_host("::1") is True
    assert srv.is_loopback_host("[::1]") is True
    assert srv.is_loopback_host("0.0.0.0") is False
    assert srv.is_loopback_host("::") is False
    assert srv.is_loopback_host("192.168.1.25") is False
    assert srv.is_loopback_host("") is False

    prev_token = HardwareServerHandler.auth_token
    try:
        for safe_host in ("127.0.0.1", "localhost", "::1"):
            capsys.readouterr()
            srv.start_server(host=safe_host, port=8080, auth_token=TEST_TOKEN)
            cap_safe = capsys.readouterr()
            combined_safe = (cap_safe.out + cap_safe.err).lower()
            assert "unencrypted" not in combined_safe
            assert "warning" not in combined_safe

        capsys.readouterr()
        srv.start_server(host="0.0.0.0", port=8080, auth_token=TEST_TOKEN)
        cap_warn = capsys.readouterr()
        combined = (cap_warn.out + cap_warn.err).lower()
        assert "warning" in combined
        assert "unencrypted" in combined
        assert "token" in combined
    finally:
        HardwareServerHandler.auth_token = prev_token


def test_start_server_shuts_down_when_kill_switch_activates_externally(tmp_path, monkeypatch):
    """Web portal must periodically check controls/kill switch and shut down when active on disk."""
    import hwscan.web.server as srv
    from hwscan.core import governance

    cfg = tmp_path / "controls.json"
    cfg.write_text(
        json.dumps({"allow_embedded_web_server": True, "master_kill_switch": False}),
        encoding="utf-8",
    )
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance._KILL_SWITCH_ACTIVE.clear()

    port = get_free_port()
    prev_token = HardwareServerHandler.auth_token
    srv_thread = threading.Thread(
        target=srv.start_server,
        kwargs={
            "host": "127.0.0.1",
            "port": port,
            "auth_token": TEST_TOKEN,
            "kill_check_interval": 0.05,
        },
        daemon=True,
    )
    srv_thread.start()

    try:
        # Wait until live server accepts authenticated connections
        ready = False
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            try:
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/scan")
                req.add_header("Authorization", f"Bearer {TEST_TOKEN}")
                with urllib.request.urlopen(req, timeout=0.5) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.05)
        assert ready, "Web portal did not become ready in time"

        # Simulate external CLI process toggling master_kill_switch on disk without in-memory flag
        cfg.write_text(
            json.dumps({"allow_embedded_web_server": True, "master_kill_switch": True}),
            encoding="utf-8",
        )

        srv_thread.join(timeout=2.5)
        assert not srv_thread.is_alive(), "Web portal did not shut down after external kill switch activation"
    finally:
        cfg.write_text(
            json.dumps({"allow_embedded_web_server": True, "master_kill_switch": False}),
            encoding="utf-8",
        )
        governance._KILL_SWITCH_ACTIVE.clear()
        HardwareServerHandler.auth_token = prev_token


