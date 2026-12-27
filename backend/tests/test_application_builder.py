from fastapi.testclient import TestClient

from backend.lib.application_ai import _fact_catalog, _hydrate_supporting_facts, _word_target
from backend.lib.application_draft import deterministic_draft
from backend.lib.application_grounding import validate_ai_paragraph
from backend.main import app
from backend.routes.application_builder import ApplicationEvidence, ApplicationRequirement

client = TestClient(app)
HEADERS = {"Authorization": "Bearer valid_token"}


def evidence_card() -> ApplicationEvidence:
    return ApplicationEvidence(
        id="ev-1",
        title="Operational review",
        task="I was responsible for assessing the available options and making a recommendation.",
        actions=[
            "I checked the available information and compared the operational risks.",
            "I consulted colleagues affected by the proposed change before making my recommendation.",
        ],
        outcome="The recommendation was accepted and the work was completed safely.",
        authority_context="I made the recommendation; final approval remained with the senior manager.",
    )


def test_word_target_uses_most_of_requested_budget_without_requiring_full_limit():
    assert _word_target(500) == (425, 475)
    assert _word_target(200) == (170, 190)
    assert _word_target(100) == (85, 95)


def test_application_builder_requires_authentication():
    response = client.post("/application-builder", json={"job": {"title": "Officer"}})
    assert response.status_code == 401


def test_fact_ids_resolve_to_exact_stored_evidence_before_validation():
    card = evidence_card()
    _, lookup = _fact_catalog({card.id: card}, {card.id})
    action_id = next(fact_id for fact_id, fact in lookup.items() if fact["field"] == "actions")
    authority_id = next(fact_id for fact_id, fact in lookup.items() if fact["field"] == "authority_context")
    raw = {
        "text": "I assessed the available information and made a recommendation while final approval remained with the senior manager.",
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_fact_ids": [action_id, authority_id],
    }
    hydrated = _hydrate_supporting_facts(raw, lookup)
    assert hydrated is not None
    assert hydrated["supporting_facts"][0]["text"] == lookup[action_id]["text"]
    assert validate_ai_paragraph(hydrated, {card.id: card}, 1) is not None


def test_unknown_fact_ids_are_not_accepted_as_grounding():
    raw = {
        "text": "Unsupported claim.",
        "requirement_indices": [0],
        "evidence_ids": ["ev-1"],
        "supporting_fact_ids": ["made-up-fact"],
    }
    assert _hydrate_supporting_facts(raw, {}) is None


def test_grounding_rejects_invented_numeric_claim():
    card = evidence_card()
    raw = {
        "text": "I reduced processing time by 40% after assessing the options.",
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": card.actions[0]}],
    }
    assert validate_ai_paragraph(raw, {card.id: card}, 1) is None


def test_grounding_rejects_authority_upgrade():
    card = evidence_card()
    raw = {
        "text": "I approved the final course of action after assessing the available options.",
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "authority_context", "text": card.authority_context}],
    }
    assert validate_ai_paragraph(raw, {card.id: card}, 1) is None


def test_deterministic_builder_uses_supported_evidence_and_reports_gap(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: (None, "openai_RateLimitError"))
    card = evidence_card()
    payload = {
        "job": {"title": "Operations Officer", "organisation": "Public Service Team"},
        "application_type": "statement_of_suitability",
        "word_limit": 500,
        "requirements": [
            {"text": "Make recommendations", "category": "essential", "match_strength": "strong", "evidence_ids": [card.id]},
            {"text": "Hold a specialist qualification", "category": "essential", "match_strength": "missing", "evidence_ids": []},
        ],
        "evidence_cards": [card.model_dump()],
    }
    response = client.post("/application-builder", headers=HEADERS, json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["can_generate"] is True
    assert data["provider"] == "deterministic-grounded-v2"
    assert data["fallback_reason"] == "openai_RateLimitError"
    assert any("not a submission-ready application" in warning for warning in data["warnings"])
    assert card.authority_context in data["draft"]
    assert card.outcome in data["draft"]
    assert data["coverage"][0]["status"] == "covered"
    assert data["coverage"][1]["status"] == "evidence-gap"
    assert any("specialist qualification" in warning for warning in data["warnings"])


def test_fallback_adds_sentence_boundaries_to_evidence_fragments():
    card = evidence_card().model_copy(update={
        "actions": ["I checked incident registers", "I explained the scheduling change"],
    })
    requirements = [
        ApplicationRequirement(text=text, match_strength="strong", evidence_ids=[card.id])
        for text in ("Experience checking incident registers", "Ability to explain the scheduling change")
    ]
    paragraphs = deterministic_draft(requirements, {card.id: card}, "Officer", 200)
    assert "I checked incident registers. I explained the scheduling change." in paragraphs[0]["text"]


def test_same_evidence_is_composed_once_for_multiple_requirements(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: (None, "no_api_key"))
    card = evidence_card()
    requirements = [
        {"text": text, "category": "essential", "match_strength": "strong", "evidence_ids": [card.id]}
        for text in [
            "Analyse complex information",
            "Assess operational risks",
            "Work with stakeholders",
            "Adapt to changing circumstances",
            "Explain recommendations clearly",
            "Work within appropriate authority",
        ]
    ]
    payload = {"job": {"title": "Operations Officer"}, "application_type": "statement_of_suitability", "word_limit": 500, "requirements": requirements, "evidence_cards": [card.model_dump()]}
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["provider"] == "deterministic-grounded-v2"
    assert data["fallback_reason"] == "no_api_key"
    assert len(data["paragraphs"]) == 1
    assert data["paragraphs"][0]["requirement_indices"] == list(range(6))
    assert data["word_count"] <= 500
    coverage_by_requirement = {item["requirement"]: item["status"] for item in data["coverage"]}
    assert coverage_by_requirement["Assess operational risks"] == "covered"
    assert coverage_by_requirement["Adapt to changing circumstances"] == "not-used"
    assert coverage_by_requirement["Work with stakeholders"] == "not-used"


def test_oversized_semantic_draft_falls_back_with_reason(monkeypatch):
    card = evidence_card()
    oversized = {"text": " ".join(["grounded"] * 700), "requirement_indices": [0], "evidence_ids": [card.id], "supporting_facts": [], "grounding_status": "grounded"}
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: ([oversized], "ok"))
    payload = {
        "job": {"title": "Operations Officer"},
        "word_limit": 500,
        "requirements": [{"text": "Make recommendations", "category": "essential", "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["provider"] == "deterministic-grounded-v2"
    assert data["fallback_reason"] == "semantic_over_word_limit"
    assert data["word_count"] <= 500
    assert not any("above the requested" in warning for warning in data["warnings"])


def test_successful_semantic_draft_has_no_fallback_reason(monkeypatch):
    card = evidence_card()
    paragraph = {
        "text": "I made the recommendation while final approval remained with the senior manager.",
        "requirement_indices": [0],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "authority_context", "text": card.authority_context}],
        "grounding_status": "grounded",
    }
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: ([paragraph], "ok"))
    payload = {
        "job": {"title": "Operations Officer"},
        "word_limit": 500,
        "requirements": [{"text": "Make recommendations", "category": "essential", "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["provider"] == "openai-grounded-v1"
    assert data["fallback_reason"] is None
    assert not any("not a submission-ready application" in warning for warning in data["warnings"])
    assert any("uses only" in warning for warning in data["warnings"])


def test_builder_does_not_generate_when_no_supported_evidence(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: (None, "no_supported_requirements"))
    payload = {
        "job": {"title": "Operations Officer"},
        "requirements": [{"text": "Advanced stakeholder negotiation", "category": "essential", "match_strength": "missing", "evidence_ids": []}],
        "evidence_cards": [],
    }
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["can_generate"] is False
    assert data["draft"] == ""
    assert data["coverage"][0]["status"] == "evidence-gap"


def test_cover_letter_fallback_respects_minimum_word_limit(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: (None, "no_api_key"))
    card = evidence_card().model_copy(
        update={
            "task": " ".join(["grounded"] * 120),
            "actions": [],
            "outcome": "The work was completed safely.",
        }
    )
    payload = {
        "job": {"title": "Operations Manager", "organisation": "Example Security"},
        "application_type": "cover_letter",
        "word_limit": 100,
        "requirements": [
            {
                "text": "Make recommendations",
                "category": "essential",
                "match_strength": "strong",
                "evidence_ids": [card.id],
            }
        ],
        "evidence_cards": [card.model_dump()],
    }
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["provider"] == "deterministic-grounded-cover-letter-v1"
    assert data["word_count"] <= 100
    assert not any("above the requested" in warning for warning in data["warnings"])


def test_cover_letter_fallback_has_cover_letter_framing(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *args, **kwargs: (None, "no_api_key"))
    card = evidence_card()
    payload = {
        "job": {"title": "Operations Manager", "organisation": "Example Security"},
        "application_type": "cover_letter",
        "word_limit": 500,
        "requirements": [
            {
                "text": "Make recommendations",
                "category": "essential",
                "match_strength": "strong",
                "evidence_ids": [card.id],
            }
        ],
        "evidence_cards": [card.model_dump()],
    }
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["application_type"] == "cover_letter"
    assert data["provider"] == "deterministic-grounded-cover-letter-v1"
    assert data["draft"].startswith("I am applying for the Operations Manager role at Example Security.")
    assert data["draft"].endswith("Thank you for considering my application.")
    assert card.authority_context in data["draft"]
    assert card.outcome in data["draft"]
    assert data["word_count"] <= 500


def test_partial_only_unrelated_evidence_cannot_turn_into_full_receptionist_cover_letter(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "no_api_key"))
    card = evidence_card().model_copy(update={"title": "High-risk freight examination and relocation decision"})
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Afternoon Receptionist", "organisation": "Bushey Meads School"},
        "application_type": "cover_letter",
        "word_limit": 600,
        "requirements": [
            {"text": "Excellent organisational skills", "category": "essential", "match_strength": "partial", "evidence_ids": [card.id]},
            {"text": "Administration experience", "category": "essential", "match_strength": "missing", "evidence_ids": []},
            {"text": "Outstanding telephone manner", "category": "essential", "match_strength": "weak", "evidence_ids": [card.id]},
            {"text": "Free gym membership to all employees across the Trust", "category": "essential", "match_strength": "missing", "evidence_ids": []},
            {"text": "Closing Date for applications: Tuesday 1st December 2026 (9am)", "category": "essential", "match_strength": "missing", "evidence_ids": []},
        ],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["can_generate"] is False
    assert data["draft"] == ""
    assert data["paragraphs"] == []
    assert data["provider"] == "evidence-readiness-guard-v2"
    assert data["fallback_reason"] == "no_strong_essential_evidence"
    assert not any("gym membership" in item["requirement"] for item in data["coverage"])
    assert not any("closing date" in item["requirement"].lower() for item in data["coverage"])


def test_fallback_warning_list_is_bounded_and_source_benefits_excluded(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "no_api_key"))
    card = evidence_card()
    requirements = [
        {"text": "Make recommendations", "category": "essential", "match_strength": "strong", "evidence_ids": [card.id]},
        *[
            {"text": f"Demonstrate specialist skill {i}", "category": "essential", "match_strength": "missing", "evidence_ids": []}
            for i in range(15)
        ],
        {"text": "Bike 2 work scheme", "category": "essential", "match_strength": "missing", "evidence_ids": []},
    ]
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Operations Officer"},
        "requirements": requirements,
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["can_generate"] is True
    assert len(data["warnings"]) <= 8
    assert any("additional essential requirements" in warning for warning in data["warnings"])
    assert len(data["coverage"]) == 16


def test_no_essential_section_still_allows_strongly_supported_desirable_fallback(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "no_api_key"))
    card = evidence_card()
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Operations Analyst"},
        "application_type": "cover_letter",
        "requirements": [
            {"text": "Experience comparing operational risks", "category": "desirable", "match_strength": "strong", "evidence_ids": [card.id]},
        ],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["can_generate"] is True
    assert data["provider"] == "deterministic-grounded-cover-letter-v1"
    assert "operational risks" in data["draft"]


def test_semantic_cover_letter_frames_and_cleans_internal_card_titles(monkeypatch):
    card = evidence_card().model_copy(update={"title": "Review of operational recommendations"})
    paragraph = {
        "text": "I checked the options (including operational risks) and consulted colleagues (Review of operational recommendations).",
        "requirement_indices": [0], "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": card.actions[0]}],
        "grounding_status": "grounded",
    }
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: ([paragraph], "ok"))
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Receptionist", "organisation": "Example School"},
        "application_type": "cover_letter", "word_limit": 100,
        "requirements": [
            {"text": "Assess operational risks", "match_strength": "strong", "evidence_ids": [card.id]},
            {"text": "Communicate effectively", "match_strength": "partial", "evidence_ids": [card.id]},
        ],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["provider"] == "openai-grounded-v1"
    assert data["draft"].startswith("I am applying for the Receptionist role at Example School.")
    assert data["draft"].endswith("Thank you for considering my application.")
    assert "(including operational risks)" in data["draft"]
    assert "(Review of operational recommendations)" not in data["draft"]
    assert data["paragraphs"][0]["supporting_facts"] == paragraph["supporting_facts"]
    assert data["coverage"][1]["status"] == "not-used"
    assert any("not included in this draft" in w and "Communicate effectively" in w for w in data["warnings"])
    assert data["word_count"] == len(data["draft"].split()) <= 100


def test_cover_letter_framing_preserves_existing_open_and_close_and_word_limit():
    from routes.application_builder import _frame_cover_letter
    original = "I am applying for this role. I reviewed records. Thank you for your time."
    assert _frame_cover_letter(original, "Intro.", "Close.", 100) == original
    assert _frame_cover_letter("I checked records.", "Intro.", "Close.", 3) == "I checked records."


def test_closing_only_semantic_result_is_replaced_by_labelled_evidence_excerpt(monkeypatch):
    card = evidence_card()
    closing = {"text": "I would welcome the opportunity to bring these skills to the reception team. Thank you for considering my application.",
               "requirement_indices": [0], "evidence_ids": [card.id],
               "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": card.actions[0]}],
               "grounding_status": "grounded"}
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: ([closing], "ok"))
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Receptionist", "organisation": "Example School"},
        "application_type": "cover_letter", "word_limit": 500,
        "requirements": [{"text": "Organise work", "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["fallback_reason"] == "semantic_no_substantive_body"
    assert data["provider"] == "deterministic-grounded-cover-letter-v1"
    assert card.actions[0] in data["draft"]
    assert closing["text"] not in data["draft"]
    assert any("drafting limitation" in warning for warning in data["warnings"])


def test_severely_incomplete_semantic_body_uses_labelled_fallback(monkeypatch):
    card = evidence_card()
    paragraph = {"text": card.actions[0], "requirement_indices": [0], "evidence_ids": [card.id],
                 "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": card.actions[0]}],
                 "grounding_status": "grounded"}
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: ([paragraph], "ok"))
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Operations Officer"}, "word_limit": 500,
        "requirements": [{"text": text, "match_strength": "strong", "evidence_ids": [card.id]}
                         for text in ["Assess risks", "Consult colleagues", "Make recommendations", "Review information"]],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["fallback_reason"] == "semantic_insufficient_strong_coverage"
    assert data["provider"] == "deterministic-grounded-v2"
    assert card.actions[1] in data["draft"]


def test_generic_close_cannot_add_criterion_coverage():
    from routes.application_builder import _framing_only, _semantic_quality_gate
    assert _framing_only("I would welcome the opportunity to bring my skills to your team. Thank you for your time.")
    assert not _framing_only("I checked the records and corrected the error. Thank you for your time.")
    assert _semantic_quality_gate([], [], {}) == "semantic_no_substantive_body"


def test_semantic_paragraph_requires_action_link_for_each_claimed_criterion(monkeypatch):
    import json
    from types import SimpleNamespace
    import openai
    from lib import application_ai

    first = evidence_card()
    second = ApplicationEvidence(id="ev-2", actions=["I maintained the staffing roster."])
    requirements = [
        ApplicationRequirement(text="Assess risks", match_strength="strong", evidence_ids=[first.id]),
        ApplicationRequirement(text="Maintain rosters", match_strength="strong", evidence_ids=[second.id]),
    ]
    monkeypatch.setattr(application_ai.settings, "OPENAI_API_KEY", "synthetic-test-key")
    def create(**kwargs):
        payload = {"paragraphs": [{
            "text": first.actions[0],
            "requirement_indices": [0, 1],
            "evidence_ids": [first.id, second.id],
            "supporting_fact_ids": [f"{first.id}:actions:0"],
        }]}
        return SimpleNamespace(status="completed", output_text=json.dumps(payload))
    monkeypatch.setattr(openai, "OpenAI", lambda **kw: SimpleNamespace(
        responses=SimpleNamespace(create=create)))
    result, reason = application_ai.semantic_application_draft(
        requirements, {first.id: first, second.id: second}, "Officer", "", "cover_letter", 500)
    assert result is None
    assert reason == "no_validated_paragraphs_missing_requirement_action_fact"


def test_closing_only_fallback_is_not_an_application(monkeypatch):
    monkeypatch.setattr(
        "routes.application_builder.semantic_application_draft",
        lambda *args, **kwargs: (None, "synthetic_offline"),
    )
    response = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Records Assistant"},
        "application_type": "cover_letter",
        "requirements": [{
            "text": "Administrative experience", "category": "essential",
            "match_strength": "strong", "evidence_ids": ["closing"],
        }],
        "evidence_cards": [{
            "id": "closing",
            "actions": ["I would welcome the opportunity to join the team."],
            "outcome": "Thank you for considering my application.",
        }],
    })
    assert response.status_code == 200
    result = response.json()
    assert result["can_generate"] is False
    assert result["draft"] == ""
    assert result["coverage"][0]["status"] == "not-used"


def test_omitted_action_cannot_make_a_criterion_covered(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "offline"))
    precise_action = "I verified inventory records by " + "reviewing each signed shipment document " * 25
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Dispatch Assistant"}, "word_limit": 100,
        "requirements": [
            {"text": "Telephone manner", "match_strength": "strong", "evidence_ids": ["dispatch"]},
            {"text": "Verify inventory records", "match_strength": "strong", "evidence_ids": ["dispatch"]},
        ],
        "evidence_cards": [{
            "id": "dispatch", "task": "I needed to verify inventory records and keep the dispatch desk running.",
            "actions": ["I answered incoming telephone enquiries.", precise_action],
            "outcome": "Callers received their dispatch updates.",
        }],
    }).json()
    assert data["can_generate"]
    assert "answered incoming telephone enquiries" in data["draft"]
    assert "verified inventory records" not in data["draft"]
    assert [row["status"] for row in data["coverage"]] == ["covered", "not-used"]
    assert all(fact["text"] != precise_action.strip() for fact in data["paragraphs"][0]["supporting_facts"])


def test_semantic_metadata_does_not_cover_uncited_substance_in_prose(monkeypatch):
    card = evidence_card().model_copy(update={"actions": [
        "I assessed operational risks before the shift changed.",
        "I briefed delivery drivers about alternative loading bays.",
    ]})
    paragraph = {
        "text": card.actions[0],
        "requirement_indices": [0, 1],
        "evidence_ids": [card.id],
        "supporting_facts": [{"evidence_id": card.id, "field": "actions", "text": text}
                             for text in card.actions],
        "grounding_status": "grounded",
    }
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: ([paragraph], "ok"))
    data = client.post("/application-builder", headers=HEADERS, json={
        "job": {"title": "Dispatch Assistant"},
        "requirements": [
            {"text": "Assess operational risks", "match_strength": "strong", "evidence_ids": [card.id]},
            {"text": "Brief delivery drivers", "match_strength": "strong", "evidence_ids": [card.id]},
        ],
        "evidence_cards": [card.model_dump()],
    }).json()
    assert data["provider"] == "openai-grounded-v1"
    assert [row["status"] for row in data["coverage"]] == ["covered", "not-used"]
    assert "delivery drivers" not in data["draft"]


def test_pilot_statement_replay_keeps_grounded_short_prose_and_requests_supported_depth(monkeypatch):
    import json
    from pathlib import Path
    from types import SimpleNamespace

    import openai
    from lib import application_ai

    case = json.loads((Path(__file__).parent / "fixtures/pilot_statement_replay.json").read_text())
    cards = {row["id"]: ApplicationEvidence(**row) for row in case["evidence_cards"]}
    requirements = [ApplicationRequirement(text=text, match_strength="strong", evidence_ids=[card_id])
                    for text, card_id in zip(case["criteria"], cards)]
    requirements.append(ApplicationRequirement(text=case["criteria"][-1], match_strength="missing", evidence_ids=[]))
    baseline = case["draft"].split("\n\n")

    def replay(**request):
        payload = json.loads(request["input"])
        assert payload["target_word_range"] == {"minimum": 300, "maximum": 500}
        assert "plan the whole argument for suitability" in request["instructions"]
        assert "paragraph text alone" in request["instructions"]
        assert payload["requirements"][-1]["may_draft"] is False
        paragraphs = [
            {"text": text, "evidence_ids": [card["id"]], "requirement_indices": [index],
             "supporting_fact_ids": [fact["fact_id"] for fact in card["facts"]]}
            for index, (text, card) in enumerate(zip(baseline, payload["evidence_cards"]))
        ]
        return SimpleNamespace(status="completed", output_text=json.dumps({"paragraphs": paragraphs}))

    monkeypatch.setattr(application_ai.settings, "OPENAI_API_KEY", "synthetic")
    monkeypatch.setattr(openai, "OpenAI", lambda **_: SimpleNamespace(responses=SimpleNamespace(create=replay)))
    paragraphs, reason = application_ai.semantic_application_draft(
        requirements, cards, "Casework Officer", "Example Department", case["format"], case["word_limit"],
    )
    assert paragraphs, reason
    assert [p["text"] for p in paragraphs] == baseline


def test_imported_editor_notes_are_not_applicant_prose(monkeypatch):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft",
                        lambda *args, **kwargs: (None, "no_api_key"))
    card = evidence_card().model_copy(update={
        "authority_context": (
            "I made the recommendation; final approval remained with the senior manager. "
            "This card does not claim final authority over the decision. "
            "The source account does not establish quantified hours saved."
        ),
        "outcome": "The recommendation was accepted. A specific measurable outcome has not yet been recorded.",
    })
    payload = {
        "job": {"title": "Operational Team Leader"},
        "application_type": "statement_of_suitability",
        "requirements": [
            {"text": "Make recommendations", "category": "essential",
             "match_strength": "strong", "evidence_ids": [card.id]},
        ],
        "evidence_cards": [card.model_dump()],
    }
    data = client.post("/application-builder", headers=HEADERS, json=payload).json()
    assert data["can_generate"]
    assert "I made the recommendation; final approval remained with the senior manager." in data["draft"]
    assert "The recommendation was accepted." in data["draft"]
    assert "This card" not in data["draft"]
    assert "source account" not in data["draft"]
    assert "specific measurable outcome" not in data["draft"]
    assert data["provider"] == "deterministic-grounded-v2"
    assert any("not a submission-ready application" in warning for warning in data["warnings"])


def test_editor_note_cleanup_preserves_genuine_limits():
    from routes.application_builder import _clean_meta_commentary

    text = (
        "I covered the depot supervisor role; this card describes responsibilities I carried out during temporary cover. "
        "I did not approve the final decision. "
        "I have not claimed expenses. "
        "Spreadsheet proficiency has been mentioned separately but is not treated as demonstrated by this example."
    )
    assert _clean_meta_commentary(text) == (
        "I covered the depot supervisor role. I did not approve the final decision. I have not claimed expenses."
    )


def test_lead_question_is_forwarded_only_for_statement_drafting(monkeypatch):
    captured = []
    def fake_draft(*args, **kwargs):
        captured.append(kwargs.get("lead_question"))
        return None, "offline"
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", fake_draft)
    card = evidence_card()
    question = "How did you lead your team through a change?"
    payload = {
        "job": {"title": "Operations Officer"},
        "application_type": "statement_of_suitability",
        "word_limit": 500,
        "lead_question": question,
        "requirements": [{"text": "Make recommendations", "category": "essential", "match_strength": "strong", "evidence_ids": [card.id]}],
        "evidence_cards": [card.model_dump()],
    }
    for application_type in ("statement_of_suitability", "criteria_response"):
        payload["application_type"] = application_type
        response = client.post("/application-builder", headers=HEADERS, json=payload)
        assert response.status_code == 200
    assert captured == [question, None]
