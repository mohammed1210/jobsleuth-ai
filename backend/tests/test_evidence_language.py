"""Exercise ownership and assertion independently of the writer vocabulary."""

import pytest

from lib.evidence_language import claimed_authority_verbs, owned_authority_verbs


APPROVAL = {"approve", "approved"}


@pytest.mark.parametrize("action", [
    "I approved the requisition",
    "the requisition was approved by me",
    "the requisition was checked and approved by me",
], ids=["active", "passive", "coordinated-passive"])
@pytest.mark.parametrize(("frame", "asserted"), [
    pytest.param("{action}.", True, id="asserted"),
    pytest.param("Because the budget had not changed, {action}.", True, id="leading-causal-negation"),
    pytest.param("{action} because the limit had not increased.", True, id="trailing-causal-negation"),
    pytest.param("{action}, although the committee did not contact me.", True, id="concessive-negation"),
    pytest.param("If funds were released, {action}.", False, id="conditional-prefix"),
    pytest.param("{action} only if funds were released.", False, id="conditional-suffix"),
])
def test_clause_frame_does_not_change_the_actor(action, frame, asserted):
    text = frame.format(action=action)

    assert bool(claimed_authority_verbs(text, APPROVAL)) is asserted
    assert bool(owned_authority_verbs(text, APPROVAL, allow_fragments=True)) is asserted


@pytest.mark.parametrize(("text", "owned"), [
    pytest.param("I compared quotes and approved the requisition.", True, id="shared-active-subject"),
    pytest.param("I compared quotes and the manager approved the requisition.", False, id="explicit-active-manager"),
    pytest.param("The purchase was approved by the team.", False, id="explicit-passive-team"),
    pytest.param("The purchase was examined by me and approved.", False, id="unnamed-passive-agent"),
    pytest.param("The purchase was examined by me and approved by me.", True, id="new-passive-agent"),
    pytest.param("The purchase was not examined but was approved by me.", True, id="new-passive-auxiliary"),
    pytest.param("The purchase was examined but wasn't approved by me.", False, id="negated-passive-auxiliary"),
    pytest.param("No purchases were examined and approved by me.", False, id="negated-passive-patient"),
    pytest.param("No purchases were examined but were approved by me.", False, id="negated-shared-patient"),
    pytest.param("The purchase was not examined or approved by me.", False, id="shared-passive-negation"),
    pytest.param("The purchase could be examined and approved by me.", False, id="shared-passive-modality"),
    pytest.param("The purchase could be examined but was approved by me.", True, id="factual-passive-conjunct"),
    pytest.param("I could compare the quotes and approve the purchase.", False, id="shared-active-modality"),
    pytest.param("I could have requested another quote but approved the purchase.", True, id="factual-active-conjunct"),
    pytest.param("I did not compare the quotes or approve the purchase.", False, id="shared-active-negation"),
])
def test_coordination_shares_only_the_correct_voice_actor_and_scope(text, owned):
    assert bool(claimed_authority_verbs(text, APPROVAL)) is owned
    assert bool(owned_authority_verbs(text, APPROVAL, allow_fragments=True)) is owned
