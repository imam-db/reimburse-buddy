"""Which spend ledger backend `spend.ledger()` picks: Postgres whenever a DSN is set, else JSONL."""
from __future__ import annotations

import pytest

from reimburse_web import spend


class _FakePostgres:
    def __init__(self, dsn, budget_usd):
        self.dsn = dsn
        self.budget_usd = budget_usd


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "1.00")
    monkeypatch.setenv("LLM_PRICE_INPUT_MISS_PER_MTOK", "0.30")
    monkeypatch.setenv("LLM_PRICE_INPUT_HIT_PER_MTOK", "0.03")
    monkeypatch.setenv("LLM_PRICE_OUTPUT_PER_MTOK", "1.20")
    monkeypatch.setenv("REIMBURSE_LLM_SPEND_LEDGER", str(tmp_path / "llm_spend.jsonl"))
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("REIMBURSE_AUDIT_DATABASE_URL", raising=False)
    monkeypatch.setattr(spend, "PostgresSpendLedger", _FakePostgres)
    spend.reset()
    yield monkeypatch
    spend.reset()


def test_dsn_without_app_env_uses_postgres(env):
    env.setenv("REIMBURSE_AUDIT_DATABASE_URL", "postgresql://user@db.example:5432/reimburse")
    led = spend.ledger()
    assert isinstance(led, _FakePostgres)
    assert led.dsn == "postgresql://user@db.example:5432/reimburse"


def test_no_dsn_uses_jsonl(env):
    assert isinstance(spend.ledger(), spend.JsonlSpendLedger)
