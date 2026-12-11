"""Non-chargeable hosted Apply smoke against a confirmed disposable staging pair."""

import os
import re

import httpx


CRITERION = "Experience reviewing dispatch records"
RIGHT_TO_WORK = "You must have the right to work in the UK."
QTS = "You must hold current Qualified Teacher Status."
ADVERT = f"""Dispatch Records Assistant
Example Staging Distribution

Essential requirements
- {CRITERION}

Eligibility
- {RIGHT_TO_WORK}

How to apply
Submit a supporting statement of up to 120 words.
"""
EDUCATION_ADVERT = f"""Class Teacher
Example Staging School

Essential requirements
- Experience reviewing pupil attendance records

Eligibility
- {RIGHT_TO_WORK}
- {QTS}
"""
OWNER_TITLES = {"A": "Staging smoke dispatch records", "B": "Staging smoke pupil attendance"}


def required(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing {name}")
    return value


def targets():
    backend = required("STAGING_BACKEND_URL").rstrip("/")
    frontend = required("STAGING_VERCEL_URL").rstrip("/")
    project = required("STAGING_SUPABASE_REF")
    if not re.fullmatch(r"https://jobsleuth-staging[-a-z0-9]*\.up\.railway\.app", backend):
        raise RuntimeError("The backend must use the dedicated jobsleuth-staging Railway hostname")
    if not re.fullmatch(r"https://jobsleuth-staging[-a-z0-9]*\.vercel\.app", frontend):
        raise RuntimeError("The frontend must use the dedicated jobsleuth-staging Vercel preview hostname")
    if not re.fullmatch(r"[a-z]{20}", project):
        raise RuntimeError("Set STAGING_SUPABASE_REF to the verified disposable project ref")
    return backend, frontend, f"https://{project}.supabase.co"


def expect_status(response, expected, check):
    if response.status_code != expected:
        raise RuntimeError(f"{check}: expected HTTP {expected}, got {response.status_code}")
    return response


def require(condition, check):
    if not condition:
        raise RuntimeError(check)


def smoke(client, backend, frontend, supabase):
    configuration = expect_status(client.get(f"{backend}/config"), 200, "Backend configuration").json()
    require(
        configuration.get("isolated_staging") is True
        and configuration.get("openai", {}).get("configured") is False
        and configuration.get("stripe", {}).get("configured") is False,
        "Hosted smoke requires an isolated backend with OpenAI and Stripe credentials absent",
    )
    expect_status(client.get(f"{backend}/health"), 200, "Backend health")
    expect_status(client.get(f"{backend}/evidence"), 401, "Anonymous evidence denial")

    preflight_headers = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"}
    allowed = client.options(f"{backend}/vacancy-intelligence", headers={**preflight_headers, "Origin": frontend})
    require(allowed.headers.get("access-control-allow-origin") == frontend, "Staging preview origin was not allowed")
    denied = client.options(
        f"{backend}/vacancy-intelligence", headers={**preflight_headers, "Origin": "https://unrelated-preview.vercel.app"},
    )
    require("access-control-allow-origin" not in denied.headers, "Unrelated preview origin was allowed")

    anonymous_preview = client.get(f"{frontend}/apply/vacancy")
    require(anonymous_preview.status_code in {302, 303, 307, 308, 401, 403}, "Preview access protection was not enforced")
    expect_status(client.get(
        f"{frontend}/apply/vacancy", headers={"x-vercel-protection-bypass": required("STAGING_VERCEL_BYPASS")},
    ), 200, "Protected Apply preview")

    owners = {}
    publishable = required("STAGING_SUPABASE_PUBLISHABLE_KEY")
    for owner, title in OWNER_TITLES.items():
        auth = expect_status(client.post(
            f"{supabase}/auth/v1/token", params={"grant_type": "password"}, headers={"apikey": publishable},
            json={"email": required(f"STAGING_SMOKE_{owner}_EMAIL"), "password": required(f"STAGING_SMOKE_{owner}_PASSWORD")},
        ), 200, f"Synthetic owner {owner} sign-in").json()
        headers = {"Authorization": f"Bearer {auth['access_token']}"}
        user_id = auth["user"]["id"]
        cards = expect_status(client.get(f"{backend}/evidence", headers=headers), 200, f"Owner {owner} evidence").json()
        require(all(card["user_id"] == user_id for card in cards), f"Owner {owner} received evidence from another account")
        card = next((card for card in cards if card["title"] == title), None)
        require(card is not None, f"Seed the known synthetic card for owner {owner}")
        owners[owner] = (headers, card, user_id)

    headers, card, owner_id = owners["A"]
    other_headers, other_card, other_id = owners["B"]
    require(owner_id != other_id and card["id"] != other_card["id"], "Smoke accounts must be distinct")
    expect_status(client.patch(
        f"{backend}/evidence/{card['id']}", headers=other_headers, json={"title": "Unexpected cross-account update"},
    ), 404, "Cross-account evidence update denial")

    def analyse(advert, answer):
        extracted = expect_status(client.post(
            f"{backend}/vacancy-intelligence", headers=headers, json={"vacancy_text": advert},
        ), 200, "Vacancy extraction").json()
        require(extracted["provider"] == "deterministic-v2", "Provider-free extraction expected")
        payload = [
            {"text": item["text"], "category": item["category"], "blocker": item["explicit_blocker"],
             "eligibility_answer": answer.get(item["text"], "unsure") if item["category"] == "eligibility" else None}
            for item in extracted["eligibility"] + extracted["requirements"]
        ]
        title, organisation, *_ = advert.splitlines()
        return expect_status(client.post(
            f"{backend}/vacancy-analysis", headers=headers,
            json={"job": {"title": title, "organisation": organisation}, "requirements": payload, "evidence_cards": [card]},
        ), 200, "Vacancy analysis").json()

    education = analyse(EDUCATION_ADVERT, {RIGHT_TO_WORK: "yes", QTS: "no"})
    require(education["decision"] == "SKIP" and any(
        item["requirement"] == QTS and item["status"] == "not-met" for item in education["requirements"]
    ), "The teaching credential failed to block the application")

    dispatch = analyse(ADVERT, {RIGHT_TO_WORK: "yes"})
    require(dispatch["decision"] == "APPLY", "Seeded dispatch evidence did not establish an eligible match")
    criterion = next((item for item in dispatch["requirements"] if item["requirement"] == CRITERION), None)
    require(criterion is not None, "Dispatch criterion missing from the analysed vacancy")
    draft = expect_status(client.post(
        f"{backend}/application-builder", headers=headers,
        json={"word_limit": 120, "requirements": [{"text": CRITERION, "match_strength": criterion["match_strength"],
               "evidence_ids": [card["id"]]}], "evidence_cards": [card]},
    ), 200, "Provider-free application draft").json()
    require(
        draft["can_generate"] and draft["provider"].startswith("deterministic-")
        and draft["fallback_reason"] == "no_api_key" and draft["warnings"]
        and 0 < draft["word_count"] <= 120
        and any(item["requirement"] == CRITERION and item["status"] == "covered" for item in draft["coverage"]),
        "The seeded fallback draft must be grounded, labelled and within the word cap",
    )


def main():
    try:
        backend, frontend, supabase = targets()
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            smoke(client, backend, frontend, supabase)
    except (httpx.HTTPError, KeyError, ValueError) as error:
        raise SystemExit(f"Hosted staging smoke failed ({type(error).__name__})") from None
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    print("Hosted staging smoke passed: protected preview, owner isolation, credential stop and labelled draft")


if __name__ == "__main__":
    main()
