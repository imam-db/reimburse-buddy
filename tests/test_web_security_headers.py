"""Security headers on every response (ADR 0017)."""
import pytest
from conftest import install_test_users
from fastapi.responses import PlainTextResponse
from fastapi.testclient import TestClient

from reimburse_web import app as web
from reimburse_web import auth
from reimburse_web.security_headers import SECURITY_HEADERS

EXPECTED = {
    "Strict-Transport-Security": "max-age=15552000",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Content-Security-Policy-Report-Only": (
        "default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"),
}


def assert_headers(response):
    for name, value in EXPECTED.items():
        assert response.headers.get(name) == value, name
    assert "content-security-policy" not in response.headers  # report-only, never enforced


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("REIMBURSE_DEMO_SESSION_KEY", "test-session-key-not-a-secret")
    monkeypatch.delenv("APP_ENV", raising=False)
    install_test_users()  # login gate on
    auth.reset_attempts()
    yield TestClient(web.app)
    auth.reset_attempts()


def test_table_matches_the_adr():
    assert SECURITY_HEADERS == EXPECTED


@pytest.mark.parametrize("path,status", [("/login", 200), ("/healthz", 200), ("/static/app.css", 200),
                                         ("/static/nope.css", 404)])
def test_public_paths_carry_all_headers(client, path, status):
    r = client.get(path)
    assert r.status_code == status
    assert_headers(r)


def test_404_page_carries_headers(client):
    r = client.get("/static/missing", headers={"accept": "text/html"}, follow_redirects=False)
    assert_headers(r)


def test_gate_redirect_and_401_carry_headers(client):
    """The headers middleware wraps the login gate, so the gate's own answers get them too."""
    r = client.get("/admin", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login")
    assert_headers(r)
    r = client.post("/admin/anything", follow_redirects=False)
    assert r.status_code == 401
    assert_headers(r)


def test_logout_redirect_carries_headers(client):
    r = client.get("/logout", follow_redirects=False)
    assert r.status_code in (302, 303, 307)
    assert_headers(r)


def test_existing_header_is_kept():
    auth.set_store(None)  # gate off, so the test route is reachable
    path = "/__test_header_override"

    @web.app.get(path)
    def override():
        return PlainTextResponse("x", headers={"X-Frame-Options": "SAMEORIGIN"})

    try:
        r = TestClient(web.app).get(path)
    finally:
        web.app.router.routes[:] = [rt for rt in web.app.router.routes if getattr(rt, "path", None) != path]
    assert r.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
