from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.scripts.evaluate_application_engine import (
    OUTPUT_TOKEN_LIMIT,
    Budget,
    InstrumentedResponses,
    parse_model,
)


def test_budget_prevents_dispatch_and_usage_is_reported_from_provider_metadata():
    model = parse_model("synthetic,1,2")
    budget = Budget(Decimal("0.01"))
    provider = Mock(return_value=SimpleNamespace(
        status="completed",
        usage=SimpleNamespace(
            input_tokens=120, output_tokens=80,
            input_tokens_details=SimpleNamespace(cached_tokens=20),
            output_tokens_details=SimpleNamespace(reasoning_tokens=30),
        ),
    ))
    adapter = InstrumentedResponses(model, budget, provider)
    adapter.create(model="production-default", max_output_tokens=5000, store=True, input="synthetic")
    provider.assert_called_once_with(model="synthetic", max_output_tokens=OUTPUT_TOKEN_LIMIT,
                                     store=False, input="synthetic")
    assert adapter.requests[0]["estimated_usd"] == "0.00028"
    assert adapter.requests[0]["reasoning_tokens"] == 30
    assert adapter.requests[0]["cached_input_tokens"] == 20

    with pytest.raises(RuntimeError, match="budget"):
        adapter.create(input="x" * 32_000)
    assert budget.calls == provider.call_count == 1


def test_six_request_cap_holds_even_with_large_budget():
    model = parse_model("synthetic,1,2")
    budget = Budget(Decimal("100"))
    provider = Mock(return_value=SimpleNamespace(status="completed"))
    adapter = InstrumentedResponses(model, budget, provider)
    for _ in range(6):
        adapter.create(input="synthetic")
    with pytest.raises(RuntimeError, match="budget"):
        adapter.create(input="synthetic")
    assert budget.calls == provider.call_count == 6
