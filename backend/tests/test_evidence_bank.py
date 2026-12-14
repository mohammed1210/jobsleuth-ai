"""Tests for the private Evidence Bank API."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.main import app
from routes import evidence_bank

client = TestClient(app)


# These route tests use a deliberately synthetic identity, never a real JWT.
@pytest.fixture(autouse=True)
def synthetic_auth(monkeypatch):
    async def verified(authorization):
        if authorization != "Bearer valid_token":
            raise HTTPException(status_code=401, detail="Invalid test bearer token")
        return {"id": "user_123", "email": "test@example.org"}
    monkeypatch.setattr(evidence_bank, "verify_supabase_user", verified)


class FakeResult:
    def __init__(self, data):
        self.data = data


class FakeTable:
    def __init__(self):
        self.rows = []
        self.operation = "select"
        self.payload = None
        self.filters = []

    def select(self, *args, **kwargs):
        self.operation = "select"
        self.filters = []
        return self

    def insert(self, payload):
        self.operation = "insert"
        self.payload = payload
        self.filters = []
        return self

    def update(self, payload):
        self.operation = "update"
        self.payload = payload
        self.filters = []
        return self

    def delete(self):
        self.operation = "delete"
        self.filters = []
        return self

    def eq(self, field, value):
        self.filters.append((field, value))
        return self

    def _matches(self, row):
        return all(row.get(field) == value for field, value in self.filters)

    def execute(self):
        now = datetime.now(timezone.utc).isoformat()
        if self.operation == "insert":
            row = {"id": "ev-1", "created_at": now, "updated_at": now, **self.payload}
            self.rows.append(row)
            return FakeResult([row])

        if self.operation == "update":
            updated = []
            for row in self.rows:
                if self._matches(row):
                    row.update(self.payload)
                    updated.append(dict(row))
            return FakeResult(updated)

        if self.operation == "delete":
            removed = [dict(row) for row in self.rows if self._matches(row)]
            self.rows = [row for row in self.rows if not self._matches(row)]
            return FakeResult(removed)

        return FakeResult([dict(row) for row in self.rows if self._matches(row)])


class FakeClient:
    def __init__(self):
        self.evidence = FakeTable()

    def table(self, name):
        assert name == "evidence_cards"
        return self.evidence


def test_evidence_requires_authentication():
    response = client.get("/evidence")
    assert response.status_code == 401


def test_evidence_crud_is_scoped_to_authenticated_user(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(evidence_bank, "get_supabase_client", lambda: fake)
    headers = {"Authorization": "Bearer valid_token"}

    create = client.post(
        "/evidence",
        headers=headers,
        json={
            "title": "Major freight examination",
            "situation": "Complex operational examination",
            "task": "Assess options and recommend a safe course of action",
            "actions": ["Verified constraints", "Compared alternatives", "Recommended relocation"],
            "outcome": "Examination completed successfully",
            "reflection": "Use a named liaison earlier next time",
            "tags": ["investigation", "risk"],
            "behaviours": ["Making Effective Decisions"],
            "skills": ["decision making", "stakeholder management"],
            "authority_context": "Joint recommendation; senior officer retained final authority",
            "confidence": 90
        }
    )
    assert create.status_code == 201
    assert create.json()["user_id"] == "user_123"

    listed = client.get("/evidence", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    updated = client.patch("/evidence/ev-1", headers=headers, json={"confidence": 95})
    assert updated.status_code == 200
    assert updated.json()["confidence"] == 95

    removed = client.delete("/evidence/ev-1", headers=headers)
    assert removed.status_code == 200
    assert removed.json() == {"ok": True}


def test_internal_cv_profile_is_hidden_from_evidence_bank(monkeypatch):
    fake = FakeClient()
    now = datetime.now(timezone.utc).isoformat()
    base = {
        "situation": "",
        "task": "",
        "actions": [],
        "outcome": "",
        "reflection": "",
        "tags": [],
        "behaviours": [],
        "skills": [],
        "authority_context": None,
        "confidence": 70,
        "user_id": "user_123",
        "created_at": now,
        "updated_at": now,
    }
    fake.evidence.rows = [
        {"id": "manual-1", "title": "Real example", "source": "manual", **base},
        {"id": "cv-1", "title": "CV profile", "source": "cv_profile", **base},
    ]
    monkeypatch.setattr(evidence_bank, "get_supabase_client", lambda: fake)

    response = client.get("/evidence", headers={"Authorization": "Bearer valid_token"})
    assert response.status_code == 200
    assert [row["id"] for row in response.json()] == ["manual-1"]



def test_statement_import_returns_review_drafts_without_persisting(monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(evidence_bank, "get_supabase_client", lambda: fake)
    monkeypatch.setattr(
        evidence_bank,
        "_openai_evidence_import",
        lambda _text, _filename: [
            evidence_bank.EvidenceImportDraft(
                title="Multi-agency operational response",
                situation="An operational incident required coordination with partner agencies.",
                task="I was responsible for maintaining communication and recording updates.",
                actions=["I briefed police and operational colleagues as circumstances changed."],
                outcome="The incident was managed safely.",
                skills=["communication", "teamwork"],
                confidence=55,
                source_excerpt="I briefed police and operational colleagues as circumstances changed.",
            )
        ],
    )

    response = client.post(
        "/evidence/import",
        headers={"Authorization": "Bearer valid_token"},
        files={
            "file": (
                "old-statement.txt",
                (
                    b"During an operational incident I briefed police and operational colleagues "
                    b"as circumstances changed. I maintained accurate records and the incident was "
                    b"managed safely. This example demonstrates communication and teamwork."
                ),
                "text/plain",
            )
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["source_filename"] == "old-statement.txt"
    assert body["extraction_provider"] == "openai"
    assert len(body["drafts"]) == 1
    assert body["drafts"][0]["title"] == "Multi-agency operational response"
    assert body["drafts"][0]["confidence"] == 55
    assert fake.evidence.rows == []


@pytest.mark.parametrize("provider_drafts", [None, []])
def test_statement_import_star_fallback_is_conservative(monkeypatch, provider_drafts):
    monkeypatch.setattr(evidence_bank, "_openai_evidence_import", lambda _text, _filename: provider_drafts)
    text = b"""
Situation: A time-sensitive operational issue needed a safe response.
Task: I was responsible for checking the available information and escalating within my authority.
Action: I checked the records, contacted the relevant colleagues and documented the decision.
Result: The issue was resolved safely and the required record was completed.
Reflection: I would establish the named liaison earlier next time.
"""

    response = client.post(
        "/evidence/import",
        headers={"Authorization": "Bearer valid_token"},
        files={"file": ("star-example.txt", text, "text/plain")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["extraction_provider"] == "star-fallback"
    draft = body["drafts"][0]
    assert "time-sensitive operational issue" in draft["situation"]
    assert "checking the available information" in draft["task"]
    assert "contacted the relevant colleagues" in draft["actions"][0]
    assert "resolved safely" in draft["outcome"]


def test_statement_import_rejects_unstructured_text_when_no_ai(monkeypatch):
    monkeypatch.setattr(evidence_bank, "_openai_evidence_import", lambda _text, _filename: None)
    response = client.post(
        "/evidence/import",
        headers={"Authorization": "Bearer valid_token"},
        files={
            "file": (
                "generic.txt",
                b"I am a motivated professional with excellent communication skills. " * 4,
                "text/plain",
            )
        },
    )

    assert response.status_code == 422
    assert "could not reliably identify" in response.json()["detail"].lower()



def test_import_draft_accepts_typographic_docx_equivalents():
    raw = {
        "title": "Communication example",
        "actions": ['I said “keep going” — then recorded the outcome…'],
        "source_excerpt": 'I said “keep going” — then recorded the outcome…',
    }
    draft = evidence_bank._normalise_import_draft(
        raw,
        0,
        'I said "keep going" - then recorded the outcome...',
    )

    assert draft is not None
    assert draft.source_excerpt == 'I said "keep going" - then recorded the outcome...'


def synthetic_document(suffix: str, lines: list[str]) -> bytes:
    if suffix == "txt":
        return "\n".join(lines).encode()
    buffer = BytesIO()
    if suffix == "docx":
        from docx import Document

        document = Document()
        for line in lines:
            document.add_paragraph(line)
        document.save(buffer)
    else:
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

        writer = PdfWriter()
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({
                NameObject("/F1"): DictionaryObject({
                    NameObject("/Type"): NameObject("/Font"),
                    NameObject("/Subtype"): NameObject("/Type1"),
                    NameObject("/BaseFont"): NameObject("/Helvetica"),
                }),
            }),
        })
        content = DecodedStreamObject()
        page.replace_contents(content)
        content.set_data(("BT /F1 9 Tf 30 760 Td 14 TL "
                          + " ".join(f"({line}) Tj T*" for line in lines) + " ET").encode("ascii"))
        writer.write(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize("suffix", ["pdf", "docx", "txt"])
def test_import_and_save_restores_full_source_passages(suffix, monkeypatch):
    lines = [
        "Two new staff were learning the rota system.",
        "I was responsible for coaching both recruits.",
        "I held regular one-to-one meetings, gave specific feedback and agreed developmental tasks.",
        "I recognised their progress and checked their confidence at the next meeting.",
        "Both recruits could update the rota independently.",
        "I learned to check which tasks needed further practice.",
        "I did not approve the change. The manager approved the change.",
        "The coaching involved active listening.",
    ]
    raw = {
        "source_excerpt": " ".join(lines), "title": "Supporting new recruits",
        "situation": lines[0], "task": lines[1], "actions": ["held regular one-to-one meetings", lines[3]],
        "outcome": lines[4], "reflection": lines[5], "authority_context": "The manager approved the change",
        "skills": ["active listening", "budget authority"], "tags": {"bad": "shape"},
    }
    def completion(**request):
        assert "Preserve the full situation" in request["messages"][0]["content"]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps({"drafts": [raw]})))])

    monkeypatch.setattr("openai.OpenAI", lambda **_: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=completion)),
    ))
    monkeypatch.setattr(evidence_bank.settings, "ISOLATED_STAGING", False)
    monkeypatch.setattr(evidence_bank.settings, "OPENAI_API_KEY", "synthetic-fake-provider")
    fake = FakeClient()
    monkeypatch.setattr(evidence_bank, "get_supabase_client", lambda: fake)
    headers = {"Authorization": "Bearer valid_token"}
    file = (f"recruit-coaching.{suffix}", synthetic_document(suffix, lines))
    response = client.post("/evidence/import", headers=headers, files={"file": file})
    assert response.status_code == 200, response.text
    assert not fake.evidence.rows
    draft, = response.json()["drafts"]
    assert draft["actions"] == lines[2:4]
    assert draft["skills"] == ["active listening"]
    assert draft["authority_context"] == "The manager approved the change."
    assert draft["reflection"] == lines[5]
    saved = client.post("/evidence", headers=headers, json={**draft, "source": "statement_import"})
    assert saved.status_code == 201
    stored, = client.get("/evidence", headers=headers).json()
    assert stored["actions"] == lines[2:4]
    assert "source_excerpt" not in stored


def test_import_restores_negation_and_rejects_borrowed_incident_facts():
    source = ("I compared quotes but did not personally approve the purchase because the manager held authority. "
              "In another role I delivered equipment to the depot.")
    draft = evidence_bank._normalise_import_draft({
        "source_excerpt": "personally approve the purchase",
        "actions": ["personally approve the purchase", "I delivered equipment"],
        "outcome": "I secured approval",
    }, 0, source)
    assert draft.actions == [source.split(". ", maxsplit=1)[0] + "."]
    assert draft.outcome == ""


def test_import_does_not_copy_an_unbounded_unpunctuated_source_as_one_fact():
    action = "I reviewed dispatch records"
    source = f"{action} " + ("and miscellaneous unrelated notes " * 250)
    assert evidence_bank._normalise_import_draft({
        "source_excerpt": action, "actions": [action],
    }, 0, source) is None


@pytest.mark.parametrize(("summary", "action"), [
    ("held regular one-to-one meetings",
     "I held regular one-to-one meetings, recognised good work, gave feedback and agreed tasks to build confidence."),
    ("worked with them to create a plan",
     "I worked with them to create a plan, removed a scheduling barrier, escalated an access problem and checked progress each week."),
    ("assessed resources",
     "I assessed resources, changed the shift pattern and explained the changes to staff."),
    ("contributed to debriefs",
     "I contributed to debriefs, recorded lessons and used them to improve delivery of the next session."),
])
def test_import_keeps_actions_beyond_a_shortened_provider_summary(summary, action):
    draft = evidence_bank._normalise_import_draft(
        {"source_excerpt": summary, "actions": [summary]}, 0, action,
    )
    assert draft.actions == [action]
    assert draft.source_excerpt == action


def test_import_partial_star_keeps_known_fields_without_inventing_an_outcome():
    drafts = evidence_bank._fallback_star_import(
        "Situation: The apprentice had difficulty accessing a training system.\n"
        "Task: I was their mentor.\n"
        "Actions: I agreed a plan, escalated the access issue and arranged progress checks."
    )
    draft, = drafts
    assert draft.actions == ["I agreed a plan, escalated the access issue and arranged progress checks."]
    assert draft.outcome == ""


def test_import_draft_still_rejects_paraphrased_source_excerpt():
    raw = {
        "title": "Communication example",
        "actions": ["I briefed operational colleagues."],
        "source_excerpt": "I communicated clearly with the team.",
    }
    assert evidence_bank._normalise_import_draft(
        raw,
        0,
        "I briefed operational colleagues as circumstances changed.",
    ) is None


def test_import_draft_requires_verbatim_source_excerpt():
    raw = {
        "title": "Communication example",
        "actions": ["I briefed operational colleagues."],
        "source_excerpt": "I briefed people clearly.",
    }
    assert evidence_bank._normalise_import_draft(
        raw,
        0,
        "I briefed operational colleagues as circumstances changed.",
    ) is None


def test_statement_import_star_fallback_handles_blank_lines_between_fields(monkeypatch):
    monkeypatch.setattr(evidence_bank, "_openai_evidence_import", lambda _text, _filename: None)
    text = b"""
Situation:
A time-sensitive operational issue needed a safe response.

Task:
I was responsible for checking the available information and escalating within my authority.

Action:
I checked the records, contacted the relevant colleagues and documented the decision.

Result:
The issue was resolved safely and the required record was completed.

Reflection:
I would establish the named liaison earlier next time.
"""

    response = client.post(
        "/evidence/import",
        headers={"Authorization": "Bearer valid_token"},
        files={"file": ("star-blank-lines.txt", text, "text/plain")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["extraction_provider"] == "star-fallback"
    draft = body["drafts"][0]
    assert "time-sensitive operational issue" in draft["situation"]
    assert "checking the available information" in draft["task"]
    assert "contacted the relevant colleagues" in draft["actions"][0]
    assert "resolved safely" in draft["outcome"]


def test_live_import_replay_recovers_four_complete_actions_through_save(monkeypatch):
    from pathlib import Path

    capture = json.loads((Path(__file__).parent / "fixtures/pilot_import_route_replay.json").read_text())
    source = capture["source_paragraphs"]
    route_drafts = capture["returned_drafts"]
    assert all(draft["actions"] == [] for draft in route_drafts)
    # The capture starts after normalization. Replay that known lossy shape
    # at the provider boundary, without claiming it was the provider's JSON.
    message = SimpleNamespace(content=json.dumps({"drafts": route_drafts}))
    monkeypatch.setattr("openai.OpenAI", lambda **_: SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(create=lambda **_: SimpleNamespace(choices=[SimpleNamespace(message=message)]))
    )))
    monkeypatch.setattr(evidence_bank.settings, "ISOLATED_STAGING", False)
    monkeypatch.setattr(evidence_bank.settings, "OPENAI_API_KEY", "synthetic")
    database = FakeClient()
    monkeypatch.setattr(evidence_bank, "get_supabase_client", lambda: database)
    headers = {"Authorization": "Bearer valid_token"}
    response = client.post("/evidence/import", headers=headers,
                           files={"file": ("statement.docx", synthetic_document("docx", source))})
    assert response.status_code == 200
    drafts = response.json()["drafts"]
    expected = [paragraph.split(". ")[index] + "." for paragraph, index in zip(source, [2, 2, 2, 1])]
    assert [draft["source_excerpt"] for draft in drafts] == source
    assert [draft["actions"] for draft in drafts] == [[sentence] for sentence in expected]
    assert drafts[1]["authority_context"] == "The training lead authorised access."
    assert drafts[2]["outcome"] == "The team maintained the usual opening hours."
    assert drafts[3]["outcome"] == ""
    for draft in drafts:
        assert client.post("/evidence", headers=headers, json={**draft, "source": "statement_import"}).status_code == 201
    stored = client.get("/evidence", headers=headers).json()
    assert {row["title"]: row["actions"] for row in stored} == {row["title"]: row["actions"] for row in drafts}


def test_missing_actions_recovery_respects_incident_and_speaker():
    incident = 'The manager described her own work: "I checked the order. I reviewed the contract."'
    other = "I checked the register and explained the discrepancy."
    draft = evidence_bank._normalise_import_draft(
        {"source_excerpt": incident, "situation": incident}, 0, incident + "\n" + other,
    )
    assert draft is None


@pytest.mark.parametrize("provider_actions", [
    "I audited the register.",
    ["I audited the register.", "invented achievement"],
])
def test_import_recovers_partial_actions_in_original_order(provider_actions):
    source = "I checked the entries. I audited the register. The manager approved the change."
    draft = evidence_bank._normalise_import_draft({
        "source_excerpt": source, "actions": provider_actions, "outcome": "manager approved",
    }, 0, source)
    assert draft.actions == ["I checked the entries.", "I audited the register."]
    assert draft.outcome == "The manager approved the change."


def test_structured_import_keeps_observed_result_if_later_outcome_is_unknown():
    draft, = evidence_bank._fallback_star_import(
        "Situation: A launch was delayed.\nAction: I revised the checklist.\n"
        "Result: The team used the checklist. I have no evidence about the following launch."
    )
    assert draft.outcome == "The team used the checklist."


@pytest.mark.parametrize("shape", ["scalar", "array", "recovered"])
@pytest.mark.parametrize(("source", "claim", "expected"), [
    ('The manager said, "My team had a problem. I completed the approval." I logged the decision.',
     "I completed the approval.", ["I logged the decision."]),
    ("The supervisor wrote, 'The rota was short. I notified the staff.' I updated the register.",
     "I notified the staff.", ["I updated the register."]),
    ("New recruits needed support. I trained both recruits and wrote a reference guide. Both passed.",
     "I trained both recruits", ["I trained both recruits and wrote a reference guide."]),
    ("Support tickets had accumulated. I triaged them and liaised with the provider.",
     "I triaged them", ["I triaged them and liaised with the provider."]),
    ("A payment went missing. I reconciled the customer's account and logged the correction.",
     "I reconciled the customer's account", ["I reconciled the customer's account and logged the correction."]),
    ("The budget was tight. I approved the order if the quote was within budget. I filed the quote.",
     "I approved the order", ["I filed the quote."]),
    ("The request was pending. If authorised, I would approve it. I logged the request.",
     "I would approve it", ["I logged the request."]),
    ("The request was pending. I'd approve it if asked. I forwarded the request.",
     "I'd approve it", ["I forwarded the request."]),
    ("The rota had gaps. The supervisor arranged cover. I checked if the updates were visible.",
     "The supervisor arranged cover.", ["I checked if the updates were visible."]),
])
def test_import_checks_speaker_and_modality_consistently(shape, source, claim, expected):
    raw = {"source_excerpt": source, "situation": source.split(". ")[0],
           "actions": {"scalar": claim, "array": [claim], "recovered": []}[shape]}
    draft = evidence_bank._normalise_import_draft(raw, 0, source)
    assert draft.actions == expected
    assert draft.source_excerpt == source


@pytest.mark.parametrize("intro", [
    "This is a model answer for a hypothetical scenario.",
    "Sample response:",
    "For illustration, consider this example.",
    "Imagine a service interruption.",
])
def test_import_rejects_illustrative_document_context_outside_excerpt(intro):
    source = "I checked the figures and reported my findings."
    raw = {"source_excerpt": source, "actions": [source]}
    assert evidence_bank._normalise_import_draft(raw, 0, intro + "\n\n" + source) is None


@pytest.mark.parametrize("missing", [
    "I never found out whether either recruit passed.",
    "We couldn't confirm the result.",
    "The outcome was not observed.",
    "Results had not been measured.",
    "No follow-up was available.",
    "Unknown.",
    "N/A",
])
def test_import_leaves_missing_outcomes_blank_across_paths(missing):
    situation = "New recruits needed support."
    action = "I trained both recruits."
    raw = {"source_excerpt": f"{situation} {action} {missing}", "outcome": missing}
    draft = evidence_bank._normalise_import_draft(raw, 0, raw["source_excerpt"])
    assert draft.outcome == ""
    assert draft.actions == [action]
    draft, = evidence_bank._fallback_star_import(f"Situation: {situation}\nAction: {action}\nResult: {missing}")
    assert draft.outcome == ""


@pytest.mark.parametrize(("prefix", "suffix"), [
    ("The manager wrote:\n", ""),
    ("The manager said, “\n", "”"),
    ("The supervisor's account began, '", "'"),
    ("I was asked what I would do in a hypothetical exercise.\n", ""),
    ("Notes\nSample answer:\n", ""),
])
def test_star_import_keeps_original_reporting_and_modality_context(prefix, suffix):
    star = "Situation: A contract needed approval.\nAction: I approved the contract.\nResult: The supplier was awarded the work."
    assert evidence_bank._fallback_star_import(prefix + star + suffix) == []


def test_import_rejects_hypothetical_exercise_before_the_cited_context():
    excerpt = "I approved the contract. The supplier was awarded the work."
    source = "I was asked what I would do in a hypothetical exercise. " + excerpt
    assert evidence_bank._normalise_import_draft(
        {"source_excerpt": excerpt, "actions": ["I approved the contract."],
         "outcome": "The supplier was awarded the work."}, 0, source,
    ) is None


def test_star_keeps_labelled_action_fragment_and_skips_later_sample():
    source = ("Situation: Two recruits needed support.\n"
              "Action: Trained both recruits and wrote a guide.\n"
              "Result: Both passed their assessment.\n\n"
              "Sample answer:\n"
              "Situation: A contract needed approval.\n"
              "Action: I approved the contract.")
    draft, = evidence_bank._fallback_star_import(source)
    assert draft.actions == ["Trained both recruits and wrote a guide."]
    assert draft.outcome == "Both passed their assessment."


@pytest.mark.parametrize("preamble", [
    "If I were appointed, I would approach it as follows.",
    "Assuming the counter reopened, I would respond as follows.",
    "Example supplied by the procurement manager",
    "Account written by a colleague",
    "Our procurement manager's own personal statement",
    "Our procurement manager's own statement",
    "The following is the procurement manager's account of what she did",
    "Procurement manager's own statement",
    "Priya Shah's supporting statement",
    "Statement by the procurement manager",
])
def test_import_never_promotes_unverified_narrator_after_section_preamble(preamble):
    situation = "A contract needed approval."
    action = "I approved the contract."
    outcome = "The supplier was awarded the work."
    excerpt = f"{situation} {action} {outcome}"
    raw = {"source_excerpt": excerpt, "situation": situation, "actions": [action], "outcome": outcome}
    assert evidence_bank._normalise_import_draft(raw, 0, f"{preamble}\n{excerpt}") is None
    assert evidence_bank._fallback_star_import(
        f"{preamble}\nSituation: {situation}\nAction: {action}\nResult: {outcome}"
    ) == []


def test_star_does_not_confuse_an_action_object_with_a_narrator_heading():
    source = ("Situation: I coached an applicant.\n"
              "Action: I reviewed her supporting statement and gave feedback.\n"
              "Result: She revised the statement.")
    draft, = evidence_bank._fallback_star_import(source)
    assert draft.actions == ["I reviewed her supporting statement and gave feedback."]
    assert draft.outcome == "She revised the statement."
