"""Opt-in live smoke evaluation using the synthetic Application Engine benchmark."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live-api", action="store_true", help="Confirm approval to incur API costs")
    parser.add_argument("--sector", type=int, default=2, choices=range(10))
    args = parser.parse_args()
    key = os.environ.get("JOBSLEUTH_EVAL_OPENAI_API_KEY")
    if not args.allow_live_api or not key:
        parser.error("Requires --allow-live-api and a separate JOBSLEUTH_EVAL_OPENAI_API_KEY")

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    with TemporaryDirectory(prefix="jobsleuth-eval-") as directory:
        os.chdir(directory)
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from backend.tests.synthetic_application_cases import SECTORS
        from backend.tests.test_application_engine_benchmark import HEADERS, evaluate
        from lib.settings import settings
        from routes import application_builder, vacancy_analysis

        settings.OPENAI_API_KEY = key
        for field in ("SUPABASE_URL", "SUPABASE_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
            setattr(settings, field, "")
        app = FastAPI()
        app.include_router(vacancy_analysis.router)
        app.include_router(application_builder.router)

        with (
            patch.object(vacancy_analysis, "verify_supabase_user"),
            patch.object(application_builder, "verify_supabase_user"),
            TestClient(app) as client,
        ):
            def post(path, payload):
                response = client.post(path, headers=HEADERS, json=payload)
                response.raise_for_status()
                return response.json()

            counts, providers = evaluate(post, [SECTORS[args.sector]], max_variants=1)
    print(json.dumps({**counts, "mode": "live-opt-in", "providers": providers}, sort_keys=True))


if __name__ == "__main__":
    main()
