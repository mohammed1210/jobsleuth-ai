"""Plan drafts around source facts and the available body word budget."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from lib.application_grounding import field_values
from lib.evidence_matching import (
    _tokens,
    complete_action_support,
    deterministic_match,
    distributable_criterion_parts,
    has_personal_management_scope,
    has_school_setting_experience,
    independent_criterion_parts,
    requires_personal_management_scope,
    requires_school_setting_experience,
)
from lib.transferable_capabilities import requires_personal_credential, transferable_requirement_gaps

from lib.evidence_language import affirmative_action_clauses

NARRATIVE_FIELDS = ("situation", "task", "actions", "authority_context", "outcome", "reflection")
ACTION_FIELDS = frozenset({"actions", "authority_context"})
_DESCRIPTORS = {"experience", "excellent", "demonstrat", "strong", "ability", "good", "skills"}


@dataclass(frozen=True)
class SourceFact:
    evidence_id: str
    field: str
    text: str

    @property
    def words(self) -> int:
        return len(self.text.split())

    def reference(self) -> dict[str, str]:
        return {"evidence_id": self.evidence_id, "field": self.field, "text": self.text}


@dataclass(frozen=True)
class EvidenceBundle:
    facts: tuple[SourceFact, ...]
    verified: bool

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(fact.evidence_id for fact in self.facts))

    @property
    def words(self) -> int:
        return sum(fact.words for fact in self.facts)


@dataclass
class EvidencePlan:
    criteria: dict[int, EvidenceBundle]
    groups: dict[str, list[SourceFact]]


def supported_requirement(requirement: Any) -> bool:
    return (
        requirement.match_strength in {"strong", "partial"}
        and not requires_personal_credential(requirement.text)
        and bool(requirement.evidence_ids)
    )


def supports_card_scope(requirement: str, card: Any) -> bool:
    if requires_personal_credential(requirement):
        return False
    if requires_personal_management_scope(requirement) and not has_personal_management_scope(card):
        return False
    if requires_school_setting_experience(requirement) and not has_school_setting_experience(card, requirement):
        return False
    return True


def _project_card(facts: tuple[SourceFact, ...]) -> Any:
    fields = {field: " ".join(fact.text for fact in facts if fact.field == field)
              for field in NARRATIVE_FIELDS if field != "actions"}
    return SimpleNamespace(**fields, actions=[fact.text for fact in facts if fact.field == "actions"])


def written_facts_support(requirement: str, facts: tuple[SourceFact, ...]) -> bool:
    """Check the requirement against the visible action/outcome facts for one card."""
    card = _project_card(facts)
    if not supports_card_scope(requirement, card) or transferable_requirement_gaps(requirement, card):
        return False
    if complete_action_support(requirement, card):
        return True
    if len(independent_criterion_parts(requirement)) > 1:
        return False
    match = deterministic_match(requirement, card)
    terms = _tokens(requirement) - _DESCRIPTORS
    action_terms = _tokens(" ".join(
        clause for action in [*card.actions, card.authority_context]
        for clause in affirmative_action_clauses(action)
    ))
    if not terms & action_terms:
        return False
    relevant = action_terms | _tokens(card.outcome)
    return match["strength"] == "strong" or len(terms & relevant) * 2 >= len(terms)


def source_facts(card: Any) -> tuple[SourceFact, ...]:
    return tuple(SourceFact(str(card.id), field, text)
                 for field in NARRATIVE_FIELDS for text in field_values(card, field))


def criterion_witness(requirement: str, facts: tuple[SourceFact, ...]) -> tuple[SourceFact, ...]:
    """Keep the actions and context needed for one criterion, with the recorded outcome."""
    if not any(fact.field in ACTION_FIELDS for fact in facts):
        return ()
    if not written_facts_support(requirement, facts):
        return ()
    # When the full card has a complete capability proof, preserve that proof
    # while trimming. A weaker keyword link must not replace the proof.
    complete = complete_action_support(requirement, _project_card(facts))
    kept = facts
    for fact in reversed(facts):
        if fact.field in {"outcome", "authority_context"}:
            continue
        remaining = tuple(item for item in kept if item != fact)
        if not any(item.field in ACTION_FIELDS for item in remaining):
            continue
        supported = (complete_action_support(requirement, _project_card(remaining)) if complete
                     else written_facts_support(requirement, remaining))
        if supported:
            kept = remaining
    return kept


def distributed_witness(
    requirement: str, facts_by_card: dict[str, tuple[SourceFact, ...]],
) -> tuple[SourceFact, ...]:
    """Select a complete proof for each independent capability, keeping each incident intact."""
    parts = distributable_criterion_parts(requirement)
    if not parts:
        return ()
    selected: list[SourceFact] = []
    for part in parts:
        options = [
            criterion_witness(part, facts) for facts in facts_by_card.values()
            if complete_action_support(part, _project_card(facts))
        ]
        witness = min((option for option in options if option),
                      key=lambda option: sum(fact.words for fact in option), default=())
        if not witness:
            return ()
        selected.extend(witness)
    if len({fact.evidence_id for fact in selected}) < 2:
        return ()
    return tuple(dict.fromkeys(selected))


def _nominated_witness(requirement: Any, evidence_id: str, facts: tuple[SourceFact, ...]) -> tuple[SourceFact, ...]:
    """Resolve hints from an analysis against this exact card, including its authority and outcome."""
    selected = [link for link in getattr(requirement, "evidence_facts", []) if link.evidence_id == evidence_id]
    if not selected:
        return ()
    request = {(fact.field, fact.text) for link in selected for fact in link.facts}
    current = {(fact.field, fact.text) for fact in facts}
    if not request or not request <= current:
        return ()
    candidates = tuple(fact for fact in facts
                       if (fact.field, fact.text) in request or fact.field in {"authority_context", "outcome"})
    if (complete_action_support(requirement.text, _project_card(facts))
            and not complete_action_support(requirement.text, _project_card(candidates))):
        return ()
    return criterion_witness(requirement.text, candidates)


def plan_application(requirements: list[Any], cards_by_id: dict[str, Any], body_budget: int) -> EvidencePlan:
    """Reserve complete essential bundles before optional facts or secondary criteria."""
    catalog = {key: source_facts(card) for key, card in cards_by_id.items()}
    options: dict[int, list[EvidenceBundle]] = {}
    for index, requirement in enumerate(requirements):
        if not supported_requirement(requirement):
            continue
        candidates: list[EvidenceBundle] = []
        for evidence_id in dict.fromkeys(requirement.evidence_ids):
            card = cards_by_id.get(evidence_id)
            if card is None or not supports_card_scope(requirement.text, card):
                continue
            facts = catalog[evidence_id]
            if not facts:
                continue
            witness = (_nominated_witness(requirement, evidence_id, facts)
                       or criterion_witness(requirement.text, facts))
            if witness:
                candidates.append(EvidenceBundle(witness, True))
            else:
                # Preserve older drafts/excerpts with only a card-level match.
                # These references do not verify coverage. Whole facts are
                # available to the final audit and can still be rejected there.
                action = next((fact for fact in facts if fact.field in ACTION_FIELDS), None)
                outcome = next((fact for fact in facts if fact.field == "outcome"), None)
                excerpt = tuple(fact for fact in (action, outcome) if fact)
                if action:
                    candidates.append(EvidenceBundle(excerpt, False))
        distributed = distributed_witness(requirement.text, {
            evidence_id: catalog[evidence_id] for evidence_id in requirement.evidence_ids if evidence_id in catalog
        })
        if distributed:
            candidates.append(EvidenceBundle(distributed, True))
        if candidates:
            options[index] = candidates

    def priority(index: int) -> tuple[bool, bool, bool, int, int]:
        requirement = requirements[index]
        verified = [bundle.words for bundle in options[index] if bundle.verified]
        return (requirement.category != "essential", not verified, requirement.match_strength != "strong",
                min(verified or [bundle.words for bundle in options[index]]), index)

    plan = EvidencePlan({}, {})
    remaining = body_budget

    def new_facts(bundle: EvidenceBundle) -> list[SourceFact]:
        return list(dict.fromkeys(fact for fact in bundle.facts if fact not in plan.groups.get(fact.evidence_id, [])))

    for index in sorted(options, key=priority):
        for bundle in sorted(options[index], key=lambda item: (
            not item.verified, sum(fact.words for fact in new_facts(item)),
        )):
            additions = new_facts(bundle)
            cost = sum(fact.words for fact in additions)
            if cost > remaining:
                continue
            plan.criteria[index] = bundle
            for fact in additions:
                plan.groups.setdefault(fact.evidence_id, []).append(fact)
            remaining -= cost
            break

    # Add a short context fact when it improves readability. Do not exhaust
    # the allowance on unrelated actions or reflection.
    for evidence_id, selected in plan.groups.items():
        context = next((fact for fact in catalog[evidence_id] if fact.field in {"situation", "task"}), None)
        if context and context not in selected and context.words <= min(remaining, 30):
            selected.append(context)
            remaining -= context.words
        order = {fact: index for index, fact in enumerate(catalog[evidence_id])}
        selected.sort(key=order.__getitem__)
    return plan
