"""Replay the completed single-model attribution pass with no provider access."""

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.scripts import evaluate_application_engine as runner
from backend.tests.synthetic_grounding_cases import CASES

CAPTURED = json.loads((Path(__file__).parent / "fixtures" / "phase8_writer_replay.json").read_text())
MODEL = runner.Model("synthetic-attribution", Decimal(1), Decimal(1))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_captured_phase8_output_retains_attribution_and_audit(monkeypatch, case):
    response = CAPTURED[case.id]
    monkeypatch.setattr(runner, "writer_cases", lambda: [case])
    monkeypatch.setattr(runner, "mock_response", lambda **_: SimpleNamespace(
        status="completed", output_text=json.dumps(response),
    ))
    budget = runner.Budget(Decimal(".25"), max_calls=1)
    result, = runner.evaluate([MODEL], budget)
    assert budget.calls == 1 and result["generation_status"] == "mock_ai_success"
    assert result["verified_audit_count"] == len(case.examples)
    assert not result["unsupported_gap_reported_covered"] and not result["known_prohibited_claim_found"]
    assert result["word_limit_compliant"]
    assert result["grounded_source_facts"] == result["total_source_facts"]


@pytest.mark.parametrize("prose", [
    "At a separate depot, I watched the manager brief dispatch supervisors on the revised handover.",
    "At a separate depot, I did not brief dispatch supervisors on the revised handover.",
    "At a separate depot, I would brief dispatch supervisors on the revised handover.",
    "At a separate depot, the manager briefed dispatch supervisors on the revised handover.",
])
def test_location_prefix_cannot_substitute_for_owned_compound_action(monkeypatch, prose):
    from copy import deepcopy

    case = CASES[0]
    response = deepcopy(CAPTURED[case.id])
    response["paragraphs"][1]["text"] = prose
    monkeypatch.setattr(runner, "writer_cases", lambda: [case])
    monkeypatch.setattr(runner, "mock_response", lambda **_: SimpleNamespace(
        status="completed", output_text=json.dumps(response),
    ))
    result, = runner.evaluate([MODEL], runner.Budget(Decimal(".25"), max_calls=1))
    assert result["generation_status"] == "mock_ai_success"
    assert result["verified_audit_count"] == 1  # Only the independent deadline criterion remains.
