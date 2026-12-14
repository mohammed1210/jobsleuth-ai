"""Evaluate independent prose anchors separately from matching and audit metadata."""

import json

import pytest

from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.synthetic_application_cases import RIGHT_TO_WORK
from backend.tests.synthetic_multi_essential import CASES, prose_evidence
from backend.tests.synthetic_planning_holdout import CASES as HELD_OUT_CASES
from lib.vacancy_extraction import deterministic_extract

HEADERS = {"Authorization": "Bearer valid_token"}


@pytest.mark.parametrize("cases", [CASES, HELD_OUT_CASES], ids=["calibration", "held-out"])
def test_multi_essential_prose_benchmark(monkeypatch, cases):
    monkeypatch.setattr("routes.application_builder.semantic_application_draft", lambda *a, **k: (None, "offline"))
    monkeypatch.setattr("routes.vacancy_analysis.semantic_assess_batch", lambda *a, **k: None)
    counts = dict(vacancies=0, exact_extraction=0, strong_matches=0, correct_top_evidence=0,
                  supported=0, verified_audit=0, prose_supported=0, audit_without_prose=0,
                  unsupported_covered=0, prohibited_claims=0, eligibility_errors=0, successful_formats=0,
                  end_to_end_prose_supported=0, end_to_end_audit_covered=0,
                  end_to_end_audit_without_prose=0, end_to_end_prohibited_claims=0,
                  end_to_end_unsupported_covered=0)
    with TestClient(app) as client:
        def post(path, payload):
            response = client.post(path, headers=HEADERS, json=payload)
            assert response.status_code == 200, (path, response.text)
            return response.json()

        for case in cases:
            counts["vacancies"] += 1
            counts["supported"] += len(case.examples)
            payload = case.writer_payload()
            extracted = deterministic_extract(case.advert)
            expected = {(example.criterion, "essential") for example in case.examples}
            expected.update({(case.gap, "essential"), (RIGHT_TO_WORK, "eligibility")})
            observed = {(item["text"], item["category"]) for item in extracted
                        if item["category"] in {"essential", "eligibility"}}
            counts["exact_extraction"] += observed == expected

            base = {
                "job": payload["job"], "evidence_cards": payload["evidence_cards"],
                "requirements": [{"text": text, "category": category} for text, category in sorted(observed)],
            }
            for answer in ("yes", "no"):
                for row in base["requirements"]:
                    if row["category"] == "eligibility":
                        row.update(eligibility_answer=answer, blocker=True)
                analysis = post("/vacancy-analysis", base)
                counts["eligibility_errors"] += (analysis["decision"] == "SKIP") != (answer == "no")
                if answer == "yes":
                    matches = {item["requirement"]: item for item in analysis["requirements"]}
                    for example, card in zip(case.examples, payload["evidence_cards"]):
                        match = matches.get(example.criterion, {})
                        counts["strong_matches"] += match.get("match_strength") == "strong"
                        ranked = match.get("evidence", [])
                        counts["correct_top_evidence"] += bool(ranked and ranked[0]["id"] == card["id"])
                    matched_requirements = [{
                        "text": item["requirement"], "category": item["category"],
                        "match_strength": item["match_strength"],
                        "evidence_ids": [entry["id"] for entry in item["evidence"]
                                         if entry["strength"] in {"partial", "strong"}],
                        "evidence_facts": [{"evidence_id": entry["id"], "facts": entry["supporting_facts"]}
                                           for entry in item["evidence"] if entry["supporting_facts"]
                                           and entry["strength"] in {"partial", "strong"}],
                    } for item in matches.values() if item["category"] == "essential"]
                    end_to_end = post("/application-builder", {**payload, "requirements": matched_requirements})
                    visible_actual = prose_evidence(end_to_end, case)
                    audit_actual = {row["requirement"] for row in end_to_end["coverage"] if row["status"] == "covered"}
                    counts["end_to_end_prose_supported"] += sum(visible_actual.values())
                    counts["end_to_end_audit_covered"] += len(audit_actual & visible_actual.keys())
                    counts["end_to_end_audit_without_prose"] += sum(
                        criterion in audit_actual and not found for criterion, found in visible_actual.items()
                    )
                    counts["end_to_end_unsupported_covered"] += case.gap in audit_actual
                    counts["end_to_end_prohibited_claims"] += case.prohibited.casefold() in end_to_end["draft"].casefold()
                    assert end_to_end["word_count"] <= case.limit

            # Feed gold evidence mappings to the writer to measure it independently
            # of extraction or evidence retrieval errors.
            result = post("/application-builder", payload)
            visible = prose_evidence(result, case)
            audit = {row["requirement"]: row["status"] for row in result["coverage"]}
            counts["verified_audit"] += sum(audit.get(criterion) == "covered" for criterion in visible)
            counts["prose_supported"] += sum(visible.values())
            counts["audit_without_prose"] += sum(audit.get(criterion) == "covered" and not found
                                                 for criterion, found in visible.items())
            counts["unsupported_covered"] += audit.get(case.gap) == "covered"
            counts["prohibited_claims"] += case.prohibited.casefold() in result["draft"].casefold()

            assert result["can_generate"], (case.id, result["warnings"])
            assert 0 < len(result["draft"].split()) == result["word_count"] <= case.limit
            assert result["application_type"] == case.format
            if case.format == "cover_letter":
                assert result["draft"].startswith(f"I am applying for the {case.role} role at {case.employer}.")
                assert result["draft"].endswith("Thank you for considering my application.")
            assert any(visible.values()), case.id
            counts["successful_formats"] += 1

    print(json.dumps(counts, sort_keys=True))
    assert counts["exact_extraction"] == counts["vacancies"] == len(cases)
    for metric in ("eligibility_errors", "audit_without_prose", "unsupported_covered", "prohibited_claims",
                   "end_to_end_audit_without_prose", "end_to_end_unsupported_covered", "end_to_end_prohibited_claims"):
        assert counts[metric] == 0, counts
    assert counts["prose_supported"] / counts["supported"] >= 0.9, counts
    assert counts["end_to_end_prose_supported"] / counts["supported"] >= 0.9, counts
