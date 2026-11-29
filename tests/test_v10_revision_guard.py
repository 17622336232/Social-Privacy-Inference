import unittest

from src.v10_revision_guard import protect_unexplained_erasures, review_with_withdrawals


class RevisionGuardTests(unittest.TestCase):
    def setUp(self):
        self.pages = [{"lines": [{"id": "seen", "text": "The opening event was Saturday."},
                                {"id": "other", "text": "Someone else closed the door."},
                                {"id": "citation", "text": "We offered you a seat."}]}]
        self.asserted = {"value": "attended", "citations": ["citation"]}
        self.blank = {"value": None, "citations": []}
        self.draft = {"events": [self.record("seen", self.asserted)]}
        self.review = {"events": [self.record("seen", self.blank)]}

    def record(self, line, participation):
        return {"member_lines": [line], "fields": {"participation": participation}}

    def test_preserves_only_well_formed_field_on_unique_match(self):
        actual, changes = protect_unexplained_erasures(self.draft, self.review, self.pages)
        self.assertEqual(actual, self.draft)
        self.assertEqual(len(changes), 1)
        self.assertNotEqual(self.review, actual)

    def test_ambiguous_alignment_or_invisible_citation_does_not_preserve(self):
        duplicate = {"events": [*self.review["events"], *self.review["events"]]}
        self.assertEqual(protect_unexplained_erasures(self.draft, duplicate, self.pages), (duplicate, []))
        ungrounded = {"events": [self.record("seen", {"value": "attended", "citations": ["hidden"]})]}
        self.assertEqual(protect_unexplained_erasures(ungrounded, self.review, self.pages), (self.review, []))

    def test_explicit_disagreement_is_left_to_reference_free_review(self):
        correction = {"events": [self.record("seen", {"value": "absent", "citations": ["other"]})]}
        self.assertEqual(protect_unexplained_erasures(self.draft, correction, self.pages), (correction, []))

    def test_insufficient_prior_citation_can_justify_a_withdrawal(self):
        note = {"draft_index": 0, "revision_index": 0, "field": "participation", "kind": "insufficient",
                "reason": "A seat offer does not establish attendance.",
                "evidence": [{"line": "citation", "quote": "offered you a seat"}]}
        proposal, final, detail = review_with_withdrawals(self.draft, self.review | {"withdrawals": [note]}, self.pages)
        self.assertEqual((proposal, final), (self.review, self.review))
        self.assertTrue(detail["erasures"][0]["applied_withdrawal"])

    def test_hallucinated_or_duplicate_evidence_keeps_a_match_local(self):
        reason = {"draft_index": 0, "revision_index": 0, "field": "participation", "kind": "contradiction",
                  "reason": "The quoted person is someone else.",
                  "evidence": [{"line": "other", "quote": "Someone else closed"}]}
        bad = reason | {"evidence": [{"line": "other", "quote": "You skipped the event"}]}
        for notes in ([bad], [reason, reason], [reason | {"revision_index": 9}]):
            new_event = self.record("other", self.blank)
            answer = {"events": [*self.review["events"], new_event], "withdrawals": notes}
            _, final, detail = review_with_withdrawals(self.draft, answer, self.pages)
            self.assertEqual(final["events"], [*self.draft["events"], new_event])
            self.assertFalse(detail["erasures"][0]["applied_withdrawal"])

    def test_split_proposal_is_not_reassembled_by_the_guard(self):
        old = self.record("seen", self.asserted) | {"member_lines": ["seen", "other"]}
        proposed = {"events": [self.record("seen", self.blank), self.record("other", self.blank)]}
        _, final, detail = review_with_withdrawals({"events": [old]}, proposed | {"withdrawals": []}, self.pages)
        self.assertEqual(final, proposed)
        self.assertFalse(detail["erasures"])
