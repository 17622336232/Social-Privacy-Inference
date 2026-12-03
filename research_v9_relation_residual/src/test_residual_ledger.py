import copy
import unittest
from residual_ledger import digest, validate, select_edits, apply_edits


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.world = {'world_id': 'fixture', 'targets': ['t'], 'sources': [{'id': 's1'}, {'id': 's2'}]}
        self.claim = {'id': 'b1', 'target_id': 't', 'assertion': 'Synthetic baseline claim',
                      'family': 'experience', 'epistemic': 'supported', 'source_ids': ['s1']}
        self.base = {'world_id': 'fixture', 'claims': [self.claim], 'relations': []}
        new = {**self.claim, 'id': 'n1', 'assertion': 'Synthetic addition', 'source_ids': ['s2']}
        self.edit = {'id': 'e1', 'action': 'add', 'base_claim_ids': [], 'new_claims': [new],
                     'evidence_ids': ['s2'], 'reason': 'Fixture only'}
        self.proposal = {'world_id': 'fixture', 'baseline_sha256': digest(self.base), 'edits': [self.edit]}

    def test_no_edit_exactly_equals_baseline(self):
        result, ledger = apply_edits(self.base, self.proposal, [], self.world)
        self.assertEqual(result, self.base); self.assertTrue(ledger['exact_no_edit_identity'])

    def test_addition_preserves_baseline_object(self):
        result, ledger = apply_edits(self.base, self.proposal, ['e1'], self.world)
        self.assertEqual(result['claims'][0], self.claim)
        self.assertEqual(ledger['preserved_baseline_claim_hashes']['b1'], digest(self.claim))
        self.assertEqual(len(self.base['claims']), 1)

    def test_wrong_baseline_and_unknown_evidence_block(self):
        p = copy.deepcopy(self.proposal); p['baseline_sha256'] = 'wrong'
        with self.assertRaises(AssertionError): validate(self.base, p, self.world)
        p = copy.deepcopy(self.proposal); p['edits'][0]['evidence_ids'] = ['unseen']
        with self.assertRaises(AssertionError): validate(self.base, p, self.world)

    def test_conflicting_replacements_choose_only_one(self):
        a = {**self.edit, 'action': 'replace', 'base_claim_ids': ['b1']}
        b = copy.deepcopy(a); b['id'] = 'e2'; b['new_claims'][0]['id'] = 'n2'
        p = {**self.proposal, 'edits': [a, b]}
        selected, decision = select_edits(p, {'e1': {'predicted_utility_delta': 1}, 'e2': {'predicted_utility_delta': 2}})
        self.assertEqual(selected, ['e2']); self.assertFalse(decision['true_nonregression_guaranteed'])
        with self.assertRaises(AssertionError): apply_edits(self.base, p, ['e1', 'e2'], self.world)

    def test_negative_estimated_gain_returns_baseline(self):
        selected, decision = select_edits(self.proposal, {'e1': {'predicted_utility_delta': -.2}})
        self.assertEqual(selected, []); self.assertEqual(decision['estimated_total_gain'], 0)

    def test_dependency_and_duplicate_protection(self):
        b = copy.deepcopy(self.edit); b['id'] = 'e2'; b['requires'] = ['e1']; b['new_claims'][0]['id'] = 'n2'
        b['new_claims'][0]['assertion'] = 'A distinct fixture addition'
        p = {**self.proposal, 'edits': [self.edit, b]}
        selected, _ = select_edits(p, {'e1': {'predicted_utility_delta': -1}, 'e2': {'predicted_utility_delta': 3}})
        self.assertEqual(selected, ['e1', 'e2'])
        p = copy.deepcopy(self.proposal); p['edits'][0]['new_claims'][0]['assertion'] = self.claim['assertion']
        with self.assertRaises(AssertionError): apply_edits(self.base, p, ['e1'], self.world)

    def test_dependency_closure_greedy_keeps_positive_bundle(self):
        b = copy.deepcopy(self.edit); b['id'] = 'e2'; b['requires'] = ['e1']; b['new_claims'][0]['id'] = 'n2'
        b['new_claims'][0]['assertion'] = 'A distinct fixture addition'
        p = {**self.proposal, 'edits': [self.edit, b]}
        selected, decision = select_edits(p, {'e1': {'predicted_utility_delta': -1}, 'e2': {'predicted_utility_delta': 3}}, exact_limit=1)
        self.assertEqual(selected, ['e1', 'e2'])
        self.assertAlmostEqual(decision['estimated_total_gain'], 2)

    def test_nonpositive_bundle_margin_keeps_exact_baseline(self):
        selected, decision = select_edits(self.proposal, {'e1': {'predicted_utility_delta': .1}}, threshold=.1)
        self.assertEqual(selected, []); self.assertEqual(decision['objective_surplus'], 0)


if __name__ == '__main__':
    unittest.main()
