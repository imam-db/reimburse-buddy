"""UI paket A (docs/specs/ui-paket-a-lepas-demo.md): home redirect, brand, "(fictional)" only in the data."""

import pytest
from conftest import install_test_users, login_as
from fastapi.testclient import TestClient

from reimburse_web import app as web
from reimburse_web import auth, plans

HERO = "CLM-2026-0110"


@pytest.fixture
def gate_client(tmp_path, monkeypatch):
    install_test_users()
    monkeypatch.setenv("REIMBURSE_DEMO_SESSION_KEY", "test-session-key-not-a-secret")
    monkeypatch.setenv("REIMBURSE_AUDIT_LOG", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("REIMBURSE_PLAN_STORE", str(tmp_path / "plans"))
    monkeypatch.delenv("APP_ENV", raising=False)
    web.reset_all()
    plans.STATE.clear()
    auth.reset_attempts()
    yield TestClient(web.app)
    auth.reset_attempts()
    plans.STATE.clear()


@pytest.fixture
def open_client(monkeypatch):
    monkeypatch.setenv("REIMBURSE_DEV_EMPLOYEE", "EMP-001")
    monkeypatch.delenv("EMPLOYEE_QA", raising=False)
    web.reset_all()
    yield TestClient(web.app)
    web.reset_all()


def test_signed_in_finance_is_sent_home_from_root(gate_client):
    login_as(gate_client, "EMP-102")
    r = gate_client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin"


def test_root_with_the_gate_off_stays_a_landing_page(open_client):
    r = open_client.get("/")
    assert r.status_code == 200 and "Reimburse Buddy" in r.text


def test_nav_brand_is_the_product_name_with_the_icon(open_client):
    html = open_client.get("/employee").text
    nav = html[html.index("<nav>"):html.index("</nav>")]
    assert "Reimburse Buddy</a>" in nav and ">reimburse-buddy<" not in nav
    assert '<img src="data:image/svg+xml' in nav and 'alt=""' in nav


def test_display_purpose_strips_one_trailing_fictional():
    assert web.display_purpose("Client visit (fictional)") == "Client visit"
    assert web.display_purpose("Client visit  (Fictional) ") == "Client visit"
    assert web.display_purpose("Client visit") == "Client visit"


def test_claim_pages_show_no_fictional(open_client):
    assert "(fictional)" not in open_client.get("/employee").text
    assert "(fictional)" not in open_client.get(f"/admin/claims/{HERO}").text
    assert "(fictional)" not in open_client.get(f"/employee/claims/{HERO}").text


def test_time_saved_box_is_hidden_in_production(open_client, monkeypatch):
    assert 'id="time-assumption"' in open_client.get("/admin").text
    monkeypatch.setattr(auth, "is_production", lambda: True)
    html = open_client.get("/admin").text
    assert 'id="time-assumption"' not in html and "Perkiraan waktu tersimpan" not in html
