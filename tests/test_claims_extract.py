import json

from app.agents import claims


def _fake(payload):
    return lambda prompt, system=None: json.dumps(payload)


def test_extract_keeps_only_dictionary_items_and_at_most_four(monkeypatch):
    items = ["junk"] + [{"passage": "P1", "measures": "m", "quote": "q"} for _ in range(6)]
    monkeypatch.setattr(claims, "generate", _fake({"asked_about": "company", "items": items}))
    out = claims.extract_items("q", [], [{"id": "P1", "chunk_id": "c", "section": "7", "text": "t"}])
    assert len(out["items"]) == 4 and all(isinstance(i, dict) for i in out["items"])


def test_extract_fails_cleanly_when_items_is_not_a_list(monkeypatch):
    monkeypatch.setattr(claims, "generate", _fake({"asked_about": "company", "items": "nope"}))
    assert claims.extract_items("q", [], []) is None
