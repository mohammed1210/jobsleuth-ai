from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.scripts.evaluate_application_engine import (
    OUTPUT_TOKEN_LIMIT,
    Budget,
    EvaluationAuthenticationError,
    InstrumentedResponses,
    blind_packets,
    evaluate,
    generation_status,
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
                                     store=False, service_tier="default", input="synthetic")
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


@pytest.mark.parametrize("status", [401, 403])
def test_writer_stops_at_first_authentication_failure(monkeypatch, status):
    error = RuntimeError("provider response with private content")
    error.status_code = status
    create = Mock(side_effect=error)
    client = SimpleNamespace(responses=SimpleNamespace(create=create), close=Mock())
    constructor = Mock(return_value=client)
    monkeypatch.setattr("openai.OpenAI", constructor)
    budget = Budget(Decimal("5"))

    with pytest.raises(EvaluationAuthenticationError, match=f"1 dispatched request.*HTTP {status}") as caught:
        evaluate([parse_model("one,1,2"), parse_model("two,1,2")], budget, key="synthetic-test-key")

    assert "private content" not in str(caught.value)
    assert budget.calls == create.call_count == 1
    assert constructor.call_args.kwargs["max_retries"] == 0
    client.close.assert_called_once_with()



def test_blind_packet_hides_metadata_and_excludes_fallback():
    rows = [
        {"case": "clinic", "draft": "A synthetic response.", "model": "premium-model",
         "provider": "openai-grounded-v1", "generation_status": "mock_ai_success"},
        {"case": "clinic", "draft": "The fallback excerpt.", "model": "less-expensive-model",
         "provider": "deterministic-grounded-v2", "generation_status": "fallback"},
    ]
    manifest, packet = blind_packets(rows, {"clinic": {"word_limit": 100}}, shuffle=lambda provided: None)
    assert len(manifest) == 2
    assert len(packet["samples"]) == 1
    assert packet["samples"][0]["sample"] == manifest[0]["sample"]
    assert not {"model", "provider", "generation_status", "provider_usage"} & packet["samples"][0].keys()
    assert generation_status({"can_generate": True, "draft": "Fallback", "provider": "deterministic-grounded-v2",
                              "fallback_reason": "unavailable"}, live=True) == "fallback"
    assert generation_status({"can_generate": True, "draft": "Synthetic", "provider": "openai-grounded-v1",
                              "fallback_reason": None}, live=False) == "mock_ai_success"
