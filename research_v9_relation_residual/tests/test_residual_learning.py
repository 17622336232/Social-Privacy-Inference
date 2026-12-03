"""Analytical fictional fixtures only; no measured-reader/performance evidence."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from residual_learning import (crossfit_advantage, edit_utility_delta, fit_advantage,
                               predict_advantage, relation_support_summary,
                               select_paired_risk_policy, feature_vector)


class ResidualLearningTests(unittest.TestCase):
    def test_replacement_accounts_for_correct_claim_damage(self):
        self.assertEqual(edit_utility_delta(correct_lost=1, false_added=1), -4)
        self.assertEqual(edit_utility_delta(correct_added=1, false_removed=1), 4)
        self.assertEqual(edit_utility_delta(correct_lost=1), -1)
        self.assertEqual(edit_utility_delta(), 0)

    def test_label_leak_and_nonfinite_features_rejected(self):
        for features in ({'gold': 1}, {'target_binding_score': float('nan')}):
            with self.assertRaises(ValueError):
                feature_vector(features)

    def test_unknown_personal_role_is_its_own_support_hypothesis(self):
        summary = relation_support_summary({'none': .1, 'personal_unresolved': .9},
                                           {'none': 0, 'personal_unresolved': .8})
        self.assertAlmostEqual(summary['role_weighted_support'], .72)
        with self.assertRaises(ValueError):
            relation_support_summary({'none': .1, 'personal_unresolved': .9}, {'none': 0})

    def test_role_mixture_retains_ambiguity(self):
        result = relation_support_summary({'work': .6, 'school': .4}, {'work': 1, 'school': 0})
        self.assertAlmostEqual(result['role_weighted_support'], .6)
        self.assertAlmostEqual(result['role_support_variance'], .24)
        self.assertEqual(result['role_worst_plausible_support'], 0)

    def test_advantage_learns_opposite_outcomes_without_probability_claim(self):
        rows = [{'world_id': 'w1', 'candidate_id': 'good',
                 'features': {'action_add': 1, 'candidate_entailment_score': 1}, 'utility_delta': 1},
                {'world_id': 'w2', 'candidate_id': 'bad',
                 'features': {'action_replace': 1, 'old_claim_support_score': 1}, 'utility_delta': -4}]
        model = fit_advantage(rows, ridge=.1)
        self.assertGreater(predict_advantage(model, rows[0]['features']), 0)
        self.assertLess(predict_advantage(model, rows[1]['features']), 0)
        self.assertFalse(model['score_is_probability'])

    def test_equal_world_weighting_prevents_prolific_world_domination(self):
        rows = [{'world_id': 'w1', 'candidate_id': str(i), 'features': {}, 'utility_delta': 1}
                for i in range(10)]
        rows += [{'world_id': 'w2', 'candidate_id': 'only', 'features': {}, 'utility_delta': -1}]
        self.assertAlmostEqual(predict_advantage(fit_advantage(rows), {}), 0, places=10)

    def test_crossfit_excludes_entire_world_not_only_one_candidate(self):
        rows = [{'world_id': 'w' + str(w), 'candidate_id': str(c),
                 'features': {'action_add': 1}, 'utility_delta': w - 2}
                for w in range(4) for c in range(2)]
        result = crossfit_advantage(rows, folds=2)
        self.assertEqual(len(result['predictions']), 8)
        for fold in result['fit_records']:
            self.assertFalse(set(fold['training_world_ids']) & set(fold['held_world_ids']))
        self.assertEqual(len({(r['world_id'], r['candidate_id']) for r in result['predictions']}), 8)

    @staticmethod
    def records(n=4, candidate_loss=0, utility=1):
        records = []
        for index in range(n):
            for policy in ('baseline', 'edit'):
                records.append({'world_id': 'w' + str(index), 'policy_id': policy,
                                'paired_losses': {'fdp_delta': 0 if policy == 'baseline' else candidate_loss,
                                                  'recall_damage': 0 if policy == 'baseline' else candidate_loss},
                                'selection_utility': 0 if policy == 'baseline' else utility})
        return records

    @staticmethod
    def calibrate(records, **kwargs):
        return select_paired_risk_policy(records,
                                         policy_hashes={'baseline': '0' * 64, 'edit': '1' * 64},
                                         tolerances={'fdp_delta': .05, 'recall_damage': .05}, **kwargs)

    def test_four_world_pilot_cannot_claim_narrow_nonregression(self):
        result = self.calibrate(self.records())
        self.assertEqual(result['selected_policy_id'], 'baseline')
        self.assertEqual(result['status'], 'baseline_fallback')
        self.assertGreater(result['paired_hoeffding_radius'], 1)
        self.assertEqual(result['candidates'][0]['upper_paired_losses']['fdp_delta'], 0)

    def test_strong_favorable_paired_losses_can_pass_under_assumptions(self):
        result = self.calibrate(self.records(n=100, candidate_loss=-.9))
        self.assertEqual(result['selected_policy_id'], 'edit')
        self.assertAlmostEqual(result['paired_hoeffding_radius'], math.sqrt(2 * math.log(2 / .05) / 100))
        self.assertIn('per-target safety', result['not_claimed'])

    def test_calibration_rejects_partial_worlds_and_train_overlap(self):
        with self.assertRaises(ValueError):
            self.calibrate(self.records()[:-1])
        with self.assertRaises(ValueError):
            self.calibrate(self.records(), training_world_ids=['w0'])

    def test_calibration_rejects_nonidentity_baseline_and_out_of_range_loss(self):
        rows = self.records()
        rows[0]['paired_losses']['fdp_delta'] = .1
        with self.assertRaises(ValueError):
            self.calibrate(rows)
        rows = self.records()
        rows[1]['paired_losses']['fdp_delta'] = 2
        with self.assertRaises(ValueError):
            self.calibrate(rows)

    def test_negative_utility_candidate_is_not_selected_even_if_risk_passes(self):
        result = self.calibrate(self.records(n=100, candidate_loss=-.9, utility=-1))
        self.assertEqual(result['selected_policy_id'], 'baseline')


if __name__ == '__main__':
    unittest.main()
