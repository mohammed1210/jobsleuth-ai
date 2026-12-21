import json
from pathlib import Path
from types import SimpleNamespace

import openai
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from lib import application_ai


@pytest.mark.parametrize("variant", ["captured_short_draft", "developed_paragraphs"])
def test_pilot_statement_structure_through_builder(monkeypatch, variant):
    fixtures = Path(__file__).parent / "fixtures"
    case = json.loads((fixtures / "pilot_statement_replay.json").read_text())
    samples = json.loads((fixtures / "pilot_statement_structure.json").read_text())[variant]
    if variant == "captured_short_draft":
        samples = [{"text": text, "criteria": [index]}
                   for index, text in enumerate(samples.split("\n\n"))]
    cards = case["evidence_cards"]
    requirements = [
        {"text": text, "match_strength": "strong", "evidence_ids": [card["id"]]}
        for text, card in zip(case["criteria"], cards)
    ]
    requirements.append({"text": case["criteria"][-1], "match_strength": "missing", "evidence_ids": []})
    requests = []

    def replay(**request):
        requests.append(request)
        payload = json.loads(request["input"])
        assert payload["target_word_range"] == {"minimum": 300, "maximum": 500}
        assert "plan the whole argument for suitability" in request["instructions"]
        assert "paragraph text alone" in request["instructions"]
        assert "If no duty is stated, connect the example to a supported criterion" in request["instructions"]
        assert payload["requirements"][-1]["may_draft"] is False
        facts = {card["id"]: card["facts"] for card in payload["evidence_cards"]}
        paragraphs = []
        for sample in samples:
            evidence_ids = [cards[index]["id"] for index in sample["criteria"]]
            paragraphs.append({
                "text": sample["text"],
                "evidence_ids": evidence_ids,
                "requirement_indices": sample["criteria"],
                "supporting_fact_ids": [fact["fact_id"] for eid in evidence_ids for fact in facts[eid]],
            })
        return SimpleNamespace(status="completed", output_text=json.dumps({"paragraphs": paragraphs}))

    monkeypatch.setattr(application_ai.settings, "OPENAI_API_KEY", "synthetic")
    monkeypatch.setattr(openai, "OpenAI", lambda **_: SimpleNamespace(responses=SimpleNamespace(create=replay)))
    response = TestClient(app).post("/application-builder", headers={"Authorization": "Bearer valid_token"}, json={
        "job": {"title": "Casework Officer", "organisation": "Example Department for Licensing"},
        "application_type": case["format"], "word_limit": case["word_limit"],
        "evidence_cards": cards, "requirements": requirements,
    })
    assert response.status_code == 200
    result = response.json()
    assert len(requests) == 1
    assert result["provider"] == "openai-grounded-v1", result
    assert [p["text"] for p in result["paragraphs"]] == [sample["text"] for sample in samples], result
    assert [row["status"] for row in result["coverage"]][:6] == ["covered"] * 6
    assert result["coverage"][-1]["status"] == "evidence-gap"
    assert "appeals" not in result["draft"].casefold()
    if variant == "developed_paragraphs":
        assert 300 <= result["word_count"] <= 500
    else:
        assert result["word_count"] == 192
        assert any("Draft uses only 192" in warning for warning in result["warnings"])


@pytest.mark.parametrize("invent_authority", [False, True])
def test_thin_statement_preserves_supported_detail_without_padding(monkeypatch, invent_authority):
    action = "I compared supplier quotations against the specification and logged the price differences."
    outcome = "The procurement manager approved the purchase."
    grounded_text = f"{action} {outcome}"
    model_text = f"{action} I personally approved the purchase." if invent_authority else grounded_text
    calls = []

    def replay(**request):
        calls.append(request)
        payload = json.loads(request["input"])
        assert payload["target_word_range"] == {"minimum": 300, "maximum": 500}
        assert "if the evidence cannot genuinely support that length, write a shorter answer" in request["instructions"]
        assert payload["requirements"][1]["may_draft"] is False
        card, = payload["evidence_cards"]
        return SimpleNamespace(status="completed", output_text=json.dumps({"paragraphs": [{
            "text": model_text,
            "evidence_ids": [card["id"]],
            "requirement_indices": [0],
            "supporting_fact_ids": [fact["fact_id"] for fact in card["facts"]],
        }]}))

    monkeypatch.setattr(application_ai.settings, "OPENAI_API_KEY", "synthetic")
    monkeypatch.setattr(openai, "OpenAI", lambda **_: SimpleNamespace(responses=SimpleNamespace(create=replay)))
    response = TestClient(app).post("/application-builder", headers={"Authorization": "Bearer valid_token"}, json={
        "job": {"title": "Procurement Assistant"},
        "application_type": "statement_of_suitability",
        "word_limit": 500,
        "evidence_cards": [{"id": "quote-a", "title": "Supplier quotations", "actions": [action], "outcome": outcome}],
        "requirements": [
            {"text": "Ability to compare supplier quotations", "match_strength": "strong", "evidence_ids": ["quote-a"]},
            {"text": "Previous experience chairing formal appeals", "match_strength": "missing", "evidence_ids": []},
        ],
    })
    assert response.status_code == 200
    result = response.json()
    assert len(calls) == 1
    assert result["can_generate"] and result["word_count"] < 300
    assert [row["status"] for row in result["coverage"]] == ["covered", "evidence-gap"]
    assert "appeals" not in result["draft"].casefold()
    assert "I personally approved" not in result["draft"]
    if invent_authority:
        assert result["provider"] == "deterministic-grounded-v2"
        assert result["fallback_reason"] == "no_validated_paragraphs_authority_upgrade"
    else:
        assert result["provider"] == "openai-grounded-v1"
        assert result["draft"] == grounded_text
        assert any("Draft uses only" in warning for warning in result["warnings"])
