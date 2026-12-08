"""HEAD is answered like the same GET, without a body (uptime monitors probe with HEAD)."""
import pytest
from conftest import install_test_users
from fastapi.testclient import TestClient

from reimburse_web import app as web
from reimburse_web import auth


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("REIMBURSE_DEMO_SESSION_KEY", "test-session-key-not-a-secret")
    monkeypatch.delenv("APP_ENV", raising=False)
    install_test_users()  # login gate on
    auth.reset_attempts()
    yield TestClient(web.app)
    auth.reset_attempts()


@pytest.mark.parametrize("path", ["/login", "/healthz"])
def test_head_matches_get_without_a_body(client, path):
    get = client.get(path)
    head = client.head(path)
    assert get.status_code == 200
    assert head.status_code == 200
    assert head.content == b""
    assert head.headers["content-type"] == get.headers["content-type"]
    assert head.headers["content-length"] == get.headers["content-length"]


def test_head_on_a_protected_page_gets_the_same_redirect_as_get(client):
    get = client.get("/admin", follow_redirects=False)
    head = client.head("/admin", follow_redirects=False)
    assert head.status_code == get.status_code == 303
    assert head.headers["location"] == get.headers["location"]


def test_head_keeps_the_security_headers(client):
    head = client.head("/login")
    assert head.headers["x-frame-options"] == "DENY"
    assert "content-security-policy-report-only" in head.headers


def test_head_on_a_post_only_route_answers_like_get(client):
    # /admin/reset takes POST only: HEAD must get exactly what a GET gets (the gate's redirect, or 405), never run it.
    get = client.get("/admin/reset", follow_redirects=False)
    head = client.head("/admin/reset", follow_redirects=False)
    assert head.status_code == get.status_code
    assert head.status_code != 200


def test_get_and_post_are_untouched(client):
    assert client.get("/healthz").text.strip() == "ok"
    assert client.post("/login", data={"email": "", "password": ""}).status_code in (200, 401)
