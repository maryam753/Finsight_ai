from app.agents import answer

SQL = {"columns": ["ticker", "fiscal_year", "revenue_usd"],
       "rows": [["AMZN", 2023, 574785000000.0], ["AMZN", 2024, 637959000000.0]]}
CALCS = [{"name": "change_in_revenue_usd", "ticker": "AMZN", "metric": "revenue_usd",
          "from_year": 2023, "to_year": 2024, "from_value": 574785000000.0,
          "to_value": 637959000000.0, "absolute_change": 63174000000.0, "percent_change": 10.99}]
PASSAGES = [{"id": "P1", "chunk_id": "AMZN_2024_7_000", "section": "Item 7", "text": "text"}]


def _reply(monkeypatch, text):
    monkeypatch.setattr(answer, "generate", lambda prompt, system=None: text)


def test_facts_are_labelled_and_formatted():
    facts = answer.build_facts(SQL, CALCS)
    assert [f["id"] for f in facts] == ["F1", "F2", "F3"]
    assert "574,785,000,000" in facts[0]["text"]
    assert "+10.99%" in facts[2]["text"]


def test_default_ticker_fills_a_missing_ticker_column():
    sql = {"columns": ["fiscal_year", "revenue_usd"], "rows": [[2024, 637959000000.0]]}
    assert answer.build_facts(sql, [], default_ticker="AMZN")[0]["text"].startswith("AMZN")


def test_valid_reply_is_parsed(monkeypatch):
    _reply(monkeypatch, '{"can_answer": true, "answer": "Revenue grew 10.99% [F3]."}')
    out = answer.write_answer("q", answer.build_facts(SQL, CALCS), PASSAGES, [])
    assert out["can_answer"] is True
    assert out["cited"] == ["F3"]
    assert out["unknown_ids"] == []


def test_unknown_evidence_id_is_reported(monkeypatch):
    _reply(monkeypatch, '{"can_answer": true, "answer": "Revenue grew [F9] and [P1]."}')
    out = answer.write_answer("q", answer.build_facts(SQL, CALCS), PASSAGES, [])
    assert out["unknown_ids"] == ["F9"]
    assert out["cited"] == ["P1"]


def test_unusable_reply_returns_none(monkeypatch):
    _reply(monkeypatch, "I think revenue grew.")
    assert answer.write_answer("q", [], [], []) is None


def test_model_failure_returns_none(monkeypatch):
    def fail(prompt, system=None):
        raise RuntimeError("rate limit")

    monkeypatch.setattr(answer, "generate", fail)
    assert answer.write_answer("q", [], [], []) is None