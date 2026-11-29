"""Offline regression benchmark through extraction, analysis and application APIs."""

import json
from collections import Counter

from fastapi.testclient import TestClient

from backend.tests.synthetic_application_cases import ALTERNATIVE, RIGHT_TO_WORK, SECTORS, candidates, vacancies

HEADERS = {"Authorization": "Bearer valid_token"}


def evaluate(post_request, sectors=SECTORS, max_variants=5):
    from lib.vacancy_extraction import deterministic_extract

    providers = Counter()
    counts = dict(
        candidate_profiles=0, vacancies=0, journeys=0, extracted_correctly=0,
        critical_eligibility_errors=0, supported_essential=0, strong_essential=0,
        selected_correct_evidence=0, covered_essential=0, unsupported_covered=0,
        ungrounded_facts=0, invented_qualifications_detected=0, closing_only_successes=0,
    )
    for index, sector in enumerate(sectors):
        supported, gap = candidates(index, sector)
        counts["candidate_profiles"] += 2
        for variant, (title, advert) in enumerate(vacancies(sector)):
            if variant >= max_variants:
                break
            counts["vacancies"] += 1
            items = deterministic_extract(advert)
            extracted = {(item["text"], item["category"]) for item in items}
            counts["extracted_correctly"] += extracted == {
                (RIGHT_TO_WORK, "eligibility"), (sector.criterion, "essential"),
            }
            for has_support in (True, False):
                counts["journeys"] += 1
                cards = [supported, gap] if has_support else [gap]
                is_eligible = has_support or variant % 2 == 0
                requirements = [
                    {
                        "text": item["text"], "category": item["category"],
                        "blocker": item["explicit_blocker"],
                        **({"eligibility_answer": "yes" if is_eligible else "no"}
                           if item["category"] == "eligibility" else {}),
                    }
                    for item in items
                ]
                job = {"title": title, "organisation": "Example Services"}
                analysis = post_request("/vacancy-analysis", {
                    "job": job, "requirements": requirements, "evidence_cards": cards,
                })
                providers[f"analysis/{analysis['analysis_provider']}"] += 1
                if (analysis["decision"] == "SKIP") == is_eligible:
                    counts["critical_eligibility_errors"] += 1
                if not is_eligible:
                    continue
                matched = next(
                    item for item in analysis["requirements"] if item["category"] == "essential"
                )
                evidence_ids = [
                    item["id"] for item in matched["evidence"]
                    if item["strength"] in {"strong", "partial"}
                ]
                counts["supported_essential"] += has_support
                counts["strong_essential"] += has_support and matched["match_strength"] == "strong"
                ranked = matched["evidence"]
                counts["selected_correct_evidence"] += bool(
                    has_support and ranked and ranked[0]["id"] == supported["id"]
                )
                result = post_request("/application-builder", {
                    "job": job, "application_type": "statement_of_suitability", "word_limit": 500,
                    "requirements": [{
                        "text": matched["requirement"], "category": "essential",
                        "match_strength": matched["match_strength"], "evidence_ids": evidence_ids,
                    }],
                    "evidence_cards": cards,
                })
                providers[f"draft/{result['provider']}"] += 1
                if sector.criterion == ALTERNATIVE:
                    text = result["draft"].lower()
                    counts["invented_qualifications_detected"] += (
                        "level 3" in text or "qualification in business administration" in text
                    )
                covered = result["coverage"][0]["status"] == "covered"
                counts["covered_essential"] += has_support and covered
                counts["unsupported_covered"] += not has_support and covered
                grounded = False
                by_id = {card["id"]: card for card in cards}
                for paragraph in result["paragraphs"]:
                    for fact in paragraph["supporting_facts"]:
                        source = by_id.get(fact["evidence_id"], {})
                        value = source.get(fact["field"], "")
                        values = value if isinstance(value, list) else [value]
                        present = any(fact["text"] in item for item in values)
                        counts["ungrounded_facts"] += not present
                        grounded |= bool(present and paragraph["requirement_indices"])
                counts["closing_only_successes"] += result["can_generate"] and not grounded

    return counts, dict(providers)


def test_synthetic_application_engine_benchmark(monkeypatch):
    from backend.main import app

    with TestClient(app) as client:
        def post(path, payload):
            response = client.post(path, headers=HEADERS, json=payload)
            assert response.status_code == 200, (path, response.status_code, response.text)
            return response.json()

        assert_offline_benchmark(monkeypatch, post)


def assert_offline_benchmark(monkeypatch, post):
    monkeypatch.setattr("routes.vacancy_analysis.semantic_assess_batch", lambda _entries: None)
    monkeypatch.setattr(
        "routes.application_builder.semantic_application_draft",
        lambda *_args, **_kwargs: (None, "synthetic_offline"),
    )
    counts, providers = evaluate(post)
    print(json.dumps({**counts, "providers": providers}, sort_keys=True))
    assert counts["extracted_correctly"] == counts["vacancies"] == 50
    assert counts["candidate_profiles"] == 20
    for key in ("critical_eligibility_errors", "unsupported_covered", "ungrounded_facts",
                "invented_qualifications_detected", "closing_only_successes"):
        assert counts[key] == 0, counts
    assert counts["covered_essential"] / counts["supported_essential"] >= 0.90, counts
