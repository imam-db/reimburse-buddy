"""client_ip() and the per-visitor login throttle (ADR 0016)."""

import pytest
from conftest import TEST_ACCOUNTS, TEST_PASSWORD, install_test_users
from fastapi.testclient import TestClient
from starlette.requests import Request

from reimburse_web import app as web
from reimburse_web import auth

FLAG = "REIMBURSE_TRUST_CF_CONNECTING_IP"


def make_request(headers: dict[str, str], peer: str = "10.0.0.1") -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "query_string": b"",
                    "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
                    "client": (peer, 1234)})


def test_flag_off_ignores_the_header(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)
    assert web.client_ip(make_request({"CF-Connecting-IP": "203.0.113.7"})) == "10.0.0.1"


@pytest.mark.parametrize("value", ["0", "true", ""])
def test_flag_must_be_exactly_one(monkeypatch, value):
    monkeypatch.setenv(FLAG, value)
    assert web.client_ip(make_request({"CF-Connecting-IP": "203.0.113.7"})) == "10.0.0.1"


@pytest.mark.parametrize("value", ["203.0.113.7", "2001:db8::1", "  198.51.100.9  "])
def test_flag_on_uses_a_valid_address(monkeypatch, value):
    monkeypatch.setenv(FLAG, "1")
    assert web.client_ip(make_request({"CF-Connecting-IP": value})) == value.strip()


@pytest.mark.parametrize("headers", [{"CF-Connecting-IP": "not-an-ip"}, {"CF-Connecting-IP": ""}, {}])
def test_flag_on_falls_back_on_garbage_or_missing(monkeypatch, headers):
    monkeypatch.setenv(FLAG, "1")
    assert web.client_ip(make_request(headers)) == "10.0.0.1"


@pytest.mark.parametrize("flag", [None, "1"])
def test_x_forwarded_for_is_never_used(monkeypatch, flag):
    if flag:
        monkeypatch.setenv(FLAG, flag)
    else:
        monkeypatch.delenv(FLAG, raising=False)
    assert web.client_ip(make_request({"X-Forwarded-For": "203.0.113.7"})) == "10.0.0.1"


def test_failures_from_one_address_do_not_throttle_another(monkeypatch, tmp_path):
    monkeypatch.setenv(FLAG, "1")
    monkeypatch.setenv("REIMBURSE_DEMO_SESSION_KEY", "test-session-key-not-a-secret")
    monkeypatch.setenv("REIMBURSE_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.delenv("APP_ENV", raising=False)
    install_test_users()
    auth.reset_attempts()
    try:
        client = TestClient(web.app)

        def attempt(ip: str, email: str):
            return client.post("/login", data={"email": email, "password": "wrong", "next": "/"},
                               headers={"CF-Connecting-IP": ip}, follow_redirects=False)

        # Distinct accounts, so only the per-address bucket can trip.
        for i in range(auth.MAX_FAILS_PER_MINUTE):
            assert "Terlalu banyak percobaan" not in attempt("203.0.113.7", f"user{i}@x.example").text
        assert "Terlalu banyak percobaan" in attempt("203.0.113.7", "user99@x.example").text
        other = attempt("198.51.100.9", "someone@x.example")
        assert other.status_code == 401 and "Terlalu banyak percobaan" not in other.text
    finally:
        auth.reset_attempts()
