from decimal import Decimal

from backend.scripts.evaluate_application_engine import Budget, Model
from backend.scripts.evaluate_application_journey import SPLIT_CRITERION, evaluate_journey


def test_end_to_end_rehearsal_keeps_distributed_compound_gap_visible():
    model = Model("synthetic", Decimal(1), Decimal(1))
    report = evaluate_journey(model, model, Budget(Decimal(".25"), max_calls=3))
    assert report["calls"] == 3
    assert report["mode"] == "offline-mock"
    assert report["generation_status"] == "mock_ai_success"
    assert report["word_limit_compliant"]
    assert report["extraction_missing_essentials"] == []
    assert report["extraction_extra_essentials"] == []
    assert all(item["status"] == "met" for item in report["eligibility"])
    assert {key: len(value) for key, value in report["requests"].items()} == {
        "extraction": 1, "matching": 1, "writing": 1,
    }
    assert sum(report["prose_markers"].values()) == 2
    assert next(item for item in report["audit"] if item["requirement"] == SPLIT_CRITERION)["status"] == "not-used"
    assert "I ran the service" not in report["draft"]
