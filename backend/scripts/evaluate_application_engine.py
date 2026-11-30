"""Plan and run a bounded writer comparison with synthetic evidence only."""

import argparse
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace
from unittest.mock import patch

OUTPUT_TOKEN_LIMIT = 1600
INPUT_TOKEN_LIMIT = 24_000
MAX_CALLS = 6


@dataclass(frozen=True)
class Model:
    name: str
    input_usd_per_million: Decimal
    output_usd_per_million: Decimal

    def cost(self, input_tokens, output_tokens):
        return (input_tokens * self.input_usd_per_million + output_tokens * self.output_usd_per_million) / 1_000_000


def parse_model(value):
    try:
        name, input_rate, output_rate = value.split(",")
        if not name or any(character.isspace() for character in name):
            raise ValueError
        rates = (Decimal(input_rate), Decimal(output_rate))
        if not all(rate.is_finite() and rate > 0 for rate in rates):
            raise ValueError
        return Model(name, *rates)
    except (ValueError, InvalidOperation) as exc:
        raise argparse.ArgumentTypeError("Use MODEL,INPUT_USD_PER_MILLION,OUTPUT_USD_PER_MILLION") from exc


@dataclass
class Budget:
    limit: Decimal
    reserved: Decimal = Decimal(0)
    calls: int = 0

    def reserve(self, model, input_tokens):
        estimate = model.cost(input_tokens, OUTPUT_TOKEN_LIMIT)
        if input_tokens > INPUT_TOKEN_LIMIT or self.calls >= MAX_CALLS or self.reserved + estimate > self.limit:
            raise RuntimeError("Evaluation request would exceed the declared budget")
        self.calls += 1
        self.reserved += estimate


@dataclass
class InstrumentedResponses:
    model: Model
    budget: Budget
    create_response: object
    requests: list[dict] = field(default_factory=list)

    def create(self, **request):
        request.update(model=self.model.name, max_output_tokens=OUTPUT_TOKEN_LIMIT, store=False)
        # One token per UTF-8 byte plus protocol headroom gives a conservative
        # local reservation for this plain-text and JSON-schema workload.
        upper_bound = len(json.dumps(request, ensure_ascii=False).encode("utf-8")) + 2048
        self.budget.reserve(self.model, upper_bound)
        started = perf_counter()
        usage = None
        status = "error"
        try:
            response = self.create_response(**request)
            usage = getattr(response, "usage", None)
            status = getattr(response, "status", None) or "unknown"
            return response
        finally:
            input_tokens = getattr(usage, "input_tokens", None)
            output_tokens = getattr(usage, "output_tokens", None)
            self.requests.append({
                "status": status,
                "latency_ms": round((perf_counter() - started) * 1000),
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "reasoning_tokens": getattr(getattr(usage, "output_tokens_details", None), "reasoning_tokens", None),
                "cached_input_tokens": getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", None),
                "estimated_usd": (str(self.model.cost(input_tokens, output_tokens))
                                  if input_tokens is not None and output_tokens is not None else None),
            })


def mock_response(**request):
    """Dry-run the real structured-output and grounding path without a client."""
    payload = json.loads(request["input"])
    cards = {row["id"]: row["facts"] for row in payload["evidence_cards"]}
    groups = {}
    for row in payload["requirements"]:
        if not row["may_draft"]:
            continue
        card_id = row["evidence_ids"][0]
        group = groups.setdefault(card_id, {"indices": [], "references": set()})
        group["indices"].append(row["index"])
        group["references"].update(row["planned_fact_ids"])
    narrative_order = ["situation", "task", "actions", "authority_context", "outcome", "reflection"]
    paragraphs = []
    for card_id, group in groups.items():
        facts = sorted(
            (fact for fact in cards[card_id] if fact["fact_id"] in group["references"]),
            key=lambda fact: narrative_order.index(fact["field"]),
        )
        paragraphs.append({
            "text": " ".join(fact["text"] for fact in facts),
            "requirement_indices": group["indices"],
            "evidence_ids": [card_id],
            "supporting_fact_ids": [fact["fact_id"] for fact in facts],
        })
    return SimpleNamespace(status="completed", output_text=json.dumps({"paragraphs": paragraphs}))


@contextmanager
def isolated_directory():
    previous = Path.cwd()
    with TemporaryDirectory(prefix="jobsleuth-eval-") as directory:
        os.chdir(directory)
        try:
            yield
        finally:
            os.chdir(previous)


def evaluate(models, budget, key=None):
    """Run the same synthetic, gold-mapped drafts for every selected model."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from backend.tests.synthetic_multi_essential import CASES, prose_evidence
    from backend.tests.synthetic_planning_holdout import CASES as HELD_OUT_CASES
    from lib.settings import settings
    from routes import application_builder

    cases = [CASES[0], HELD_OUT_CASES[0], CASES[2]]
    app = FastAPI()
    app.include_router(application_builder.router)
    report = []
    for model in models:
        if key:
            from openai import OpenAI
            client = OpenAI(api_key=key, base_url="https://api.openai.com/v1", max_retries=0, timeout=45.0)
        else:
            client = None
        responses = InstrumentedResponses(model, budget, client.responses.create if client else mock_response)
        try:
            with (
                patch.object(settings, "OPENAI_API_KEY", key or "synthetic-dry-run"),
                patch.object(application_builder, "verify_supabase_user"),
                patch("openai.OpenAI", return_value=SimpleNamespace(responses=responses)),
                TestClient(app) as api,
            ):
                for case in cases:
                    request_count_before = len(responses.requests)
                    started = perf_counter()
                    response = api.post("/application-builder", json=case.writer_payload())
                    response.raise_for_status()
                    result = response.json()
                    visible = prose_evidence(result, case)
                    covered = {row["requirement"] for row in result["coverage"] if row["status"] == "covered"}
                    card_by_id = {card["id"]: card for card in case.cards()}
                    claims = [fact for paragraph in result["paragraphs"] for fact in paragraph["supporting_facts"]]
                    cited = 0
                    for claim in claims:
                        source = card_by_id.get(claim["evidence_id"], {}).get(claim["field"], "")
                        values = source if isinstance(source, list) else [source]
                        cited += any(claim["text"] in value for value in values)
                    report.append({
                        "case": case.id, "format": case.format, "model": model.name, "provider": result["provider"],
                        "fallback_reason": result["fallback_reason"], "word_count": result["word_count"],
                        "latency_ms": round((perf_counter() - started) * 1000),
                        "provider_usage": (responses.requests[-1] if len(responses.requests) > request_count_before else None),
                        "grounded_source_facts": cited,
                        "total_source_facts": len(claims),
                        "exact_prose_anchors": visible,
                        "verified_audit_count": len(covered),
                        "unsupported_gap_reported_covered": case.gap in covered,
                        "known_prohibited_claim_found": case.prohibited.casefold() in result["draft"].casefold(),
                        "professional_quality": None,
                        "draft": result["draft"],
                    })
        finally:
            if client:
                client.close()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-api", action="store_true", help="Confirm prior approval to incur API costs")
    parser.add_argument("--model", action="append", type=parse_model, help="MODEL,INPUT_USD_PER_MILLION,OUTPUT_USD_PER_MILLION")
    parser.add_argument("--max-estimated-usd", type=Decimal, help="Approved total estimated USD budget")
    parser.add_argument("--output", type=Path, help="Optional synthetic review packet")
    args = parser.parse_args()
    models = args.model or [Model("synthetic-control", Decimal(1), Decimal(1))]
    if len(models) > 2 or len({model.name for model in models}) != len(models):
        parser.error("Select one or two distinct models")
    key = None
    budget_limit = args.max_estimated_usd if args.max_estimated_usd is not None else Decimal(1)
    if not budget_limit.is_finite() or budget_limit <= 0:
        parser.error("Use a finite, positive budget")
    if args.allow_live_api:
        key = os.environ.get("JOBSLEUTH_EVAL_OPENAI_API_KEY")
        if not key or not args.model or args.max_estimated_usd is None:
            parser.error("Live evaluation requires an evaluation key, explicit model rates and an approved budget")
        maximum_estimate = 3 * sum(model.cost(INPUT_TOKEN_LIMIT, OUTPUT_TOKEN_LIMIT) for model in models)
        if maximum_estimate > budget_limit:
            parser.error(f"Selected matrix could reserve up to USD {maximum_estimate}; choose lower-cost models or get approval for a higher budget")

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    budget = Budget(budget_limit)
    with isolated_directory():
        rows = evaluate(models, budget, key)
    report = {
        "mode": "live-writer" if key else "offline-mock",
        "calls": budget.calls, "estimated_reserved_usd": str(budget.reserved), "rows": rows,
    }
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**report, "rows": [{k: v for k, v in row.items() if k != "draft"} for row in rows]}, indent=2))


if __name__ == "__main__":
    main()
