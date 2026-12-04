"""Independent pre-actual review checks; exclusively hand-written fixtures."""
import copy
import itertools
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_only_residual_r1 as candidate
from test_typed_temporal_residual_v92 import fixture, fit_labels, rehash


def enumerate_joint(case, theta):
    """Direct product over H and all seven Y variables, without core inference."""
    full = np.zeros(len(candidate.core.FEATURES))
    full[list(candidate.INDICES)] = theta
    domains = [range(len(field['values'])) for field in case['fields']]
    marginal = [[[] for _ in field['values']] for field in case['fields']]
    scenario = [[] for _ in case['hypothesis_prior']]
    all_mass = []
    for h, prior in enumerate(case['hypothesis_prior']):
        for values in itertools.product(*domains):
            probability = float(prior)
            for i, value in enumerate(values):
                field = case['fields'][i]
                if field['active']:
                    probability *= field['smooth'][value] * np.exp(field['features'][h, value] @ full)
                else:
                    probability *= field['baseline'][value]
            all_mass.append(probability)
            scenario[h].append(probability)
            for i, value in enumerate(values):
                marginal[i][value].append(probability)
    mass = math.fsum(all_mass)
    return ([np.array([math.fsum(values) / mass for values in field]) for field in marginal],
            np.array([math.fsum(values) / mass for values in scenario]))


class IndependentEvidenceOnlyReview(unittest.TestCase):
    def test_joint_marginals_match_independent_enumeration_with_inactive_exact_zeros(self):
        packet = fixture()
        packet['baseline_prediction']['probabilities'][1]['p'] = {
            'fixture_alpha': 1.0, 'fixture_beta': 0.0, '__OTHER__': 0.0}
        rehash(packet)
        case = candidate.compile_packet(packet)['cases'][0]
        theta = np.zeros(len(candidate.FEATURES))
        theta[candidate.FEATURES.index('relation:education_institution:classmate:historical_overlap')] = 1.7
        theta[candidate.FEATURES.index('relation:birth_year:classmate:near_age')] = -0.8
        expected, scenario = enumerate_joint(case, theta)
        actual, cache = candidate._infer_case(case, theta)
        for i, (observed, wanted) in enumerate(zip(actual, expected)):
            np.testing.assert_allclose(observed, wanted, atol=2e-14, rtol=0)
            if not case['fields'][i]['active']:
                self.assertIs(observed, case['fields'][i]['baseline'])
        np.testing.assert_allclose(cache['scenario_weights'], scenario, atol=2e-14, rtol=0)

    def test_different_known_field_sets_keep_equal_world_weights_and_inactive_loss(self):
        packets = [fixture('review_fixture_world_A'), fixture('review_fixture_world_B')]
        labels = [fit_labels(packet) for packet in packets]
        labels[1]['labels'][1].update(truth_status='known', value='fixture_beta')
        config = candidate.default_config()
        _, examples = candidate._training_examples(
            packets, labels, [packet['queries']['world_id'] for packet in packets], config, 'engineering_fixture')
        self.assertEqual(len(examples), 2)
        np.testing.assert_allclose(examples[0][2], [.25, 0, .25, 0, 0, 0, 0], atol=0, rtol=0)
        np.testing.assert_allclose(examples[1][2], [1/6, 1/6, 1/6, 0, 0, 0, 0], atol=0, rtol=0)
        self.assertEqual(examples[0][3], 1/14)
        self.assertEqual(examples[1][3], 1/14)
        theta = np.linspace(-.1, .2, len(candidate.FEATURES))
        manual = .5 * config['ridge'] * float(theta @ theta)
        for case, targets, weights, drift_weight in examples:
            probabilities, _ = enumerate_joint(case, theta)
            for field, prediction, target, weight in zip(case['fields'], probabilities, targets, weights):
                manual += weight * float(np.sum((prediction-target)**2))
                manual += config['baseline_distance'] * drift_weight * float(np.sum((prediction-field['baseline'])**2))
        self.assertAlmostEqual(candidate._objective(theta, examples, config)[0], manual, places=13)

    def test_successful_optimizer_status_does_not_bypass_candidate_rejection(self):
        packet = fixture(); labels = fit_labels(packet); wid = packet['queries']['world_id']
        worse = np.zeros(len(candidate.FEATURES))
        worse[candidate.FEATURES.index('relation:education_institution:classmate:historical_overlap')] = -4
        config = candidate.default_config()
        _, examples = candidate._training_examples([packet], [labels], [wid], config, 'engineering_fixture')
        identity = sum(weight * float(np.sum((field['baseline']-target)**2))
                       for case, targets, weights, _ in examples
                       for field, target, weight in zip(case['fields'], targets, weights))
        self.assertGreater(candidate._objective(worse, examples, config)[0], identity)
        malformed = [np.zeros(len(candidate.FEATURES)), np.full(len(candidate.FEATURES), 5.0),
                     np.full(len(candidate.FEATURES), np.nan), np.zeros(len(candidate.FEATURES)-1), worse]
        before = copy.deepcopy(packet)
        for theta in malformed:
            result = SimpleNamespace(x=theta, success=True, message='literal review fixture', nit=1)
            with patch.object(candidate, 'minimize', return_value=result):
                model = candidate.fit([packet], [labels], [wid], purpose='engineering_fixture')
            self.assertEqual(model['kind'], 'identity')
            self.assertTrue(model['optimizer_success'])
            self.assertEqual(candidate.predict(model, packet, evaluation_mode='engineering_fixture')['prediction'],
                             packet['baseline_prediction'])
        self.assertEqual(packet, before)


if __name__ == '__main__':
    unittest.main()
