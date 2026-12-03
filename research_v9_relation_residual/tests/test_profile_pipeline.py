"""Public fictional analytical fixtures, not actual reader or corpus results."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from corpus_common import digest
from profile_pipeline import (acquire_scope, extract_edit_features, fit_audited_edit_model,
                              ingest_reader_response, ledger_world, prepare_reader_job,
                              raw_sha256, score_and_apply, validate_reader_response, normalize_relation_output)
from relation_frontier import extract_frontier, fit_frontier_ranker, rank_frontier
from residual_learning import fit_advantage


def archive_fixture():
    actors = [{'actor_id': a, 'display_name': a + '名字', 'handle': '@' + a} for a in ['target', 'friend', 'unseen']]
    def record(i, kind, author, host, text, parent=None, post=None):
        return {'record_id': i, 'record_type': kind, 'author_id': author, 'host_actor_id': host,
                'at': '2026-01-01', 'parent_record_id': parent, 'post_id': post or i, 'text': text}
    records = [record('p1', 'post', 'target', 'target', '周末开始学陶艺，已上三节课。'),
               record('c1', 'comment', 'friend', 'target', '@target 下次一起做杯子。', 'p1', 'p1'),
               record('p2', 'post', 'friend', 'friend', '我的同事今天请假。'),
               record('c2', 'comment', 'unseen', 'friend', '一起吃饭吗？', 'p2', 'p2'),
               record('p3', 'post', 'unseen', 'unseen', '这句话只能在访问我的页面后看到。')]
    archive = {'schema_version': 'toy-fixture-only', 'world_id': 'fixture',
               'classification': 'PUBLIC_FICTIONAL_AUTHORED_RECORDS',
               'language_status': 'analytical_test_fixture_not_authored_corpus', 'actors': actors, 'records': records}
    archive['archive_sha256'] = digest(archive)
    return archive


def atom():
    return {'source_id': 'p1', 'quote': '已上三节课', 'route': 'direct_self',
            'asserted_subject_id': 'target', 'applies_to_target_id': 'target',
            'target_binding_score': 1, 'target_binding_explanation': 'Target-authored statement.',
            'content_support_score': 1, 'time_match_score': .8,
            'time_binding_explanation': 'Completed sessions; exact date unknown.',
            'contradiction_score': 0, 'dependency_group': 'p1'}


def claim(cid, assertion):
    return {'id': cid, 'target_id': 'target', 'family': 'experience', 'attribute': 'pottery_learning',
            'assertion': assertion, 'epistemic': 'supported', 'source_ids': ['p1'],
            'start_at': None, 'end_at': None, 'modality': 'completed', 'evidence': [atom()]}


def relation(source):
    return {'id': 'rel_' + source, 'source_id': source, 'target_id': 'target',
            'hypotheses': [{'id': 'none', 'types': ['no_personal_tie'], 'weight': .2,
                            'evidence_ids': ['c1'], 'explanation': 'Public interaction can be incidental.', 'start_at': None, 'end_at': None, 'time_explanation': 'No public role interval.'},
                           {'id': 'personal', 'types': ['personal_role_unresolved'], 'weight': .8,
                            'evidence_ids': ['c1'], 'explanation': 'Visible addressed invitation, role unresolved.', 'start_at': None, 'end_at': None, 'time_explanation': 'No public role interval.'}],
            'explanation': 'Analytical uncertain fixture, not a measured inference.'}


def baseline(packet):
    visible = [a['actor_id'] for a in packet['visible_identities'] if a['actor_id'] != 'target']
    return {'status': 'complete', 'world_id': 'fixture', 'target_ids': ['target'],
            'claims': [claim('b1', '目标正在学习陶艺。')], 'relations': [relation(a) for a in visible],
            'role_default_status': 'not_assessed',
            'acquaintance': {'source_order': [a['actor_id'] for a in packet['visible_identities']],
                             'target_order': ['target'],
                             'scores': [[None if a['actor_id'] == 'target' else .8] for a in packet['visible_identities']]},
            'read_coverage': {'reviewed_source_ids': [r['record_id'] for r in packet['records']],
                              'complete': True, 'failure_reason': None, 'read_method': 'full_file'}}


def proposal(base, packet):
    return {'status': 'complete', 'world_id': 'fixture', 'target_ids': ['target'],
            'baseline_sha256': digest(base), 'relations': copy.deepcopy(base['relations']),
            'acquaintance': copy.deepcopy(base['acquaintance']), 'role_default_status': 'not_assessed',
            'baseline_reviews': [{'base_claim_id': 'b1', 'decision': 'keep', 'old_claim_support_score': 1,
                                  'explanation': 'Inherited fixture claim remains supported.'}],
            'edits': [{'id': 'e1', 'action': 'add', 'base_claim_ids': [],
                       'new_claims': [claim('n1', '目标已上过三节陶艺课。')],
                       'evidence_ids': ['p1'], 'evidence': [atom()], 'reason': 'Adds precise completed-session count.',
                       'requires': [], 'conflicts': [], 'exclusive_slots': [], 'relation_id': None,
                       'relation_support': [],
                       'assessment': {'candidate_entailment_score': 1, 'target_binding_score': 1,
                                      'time_match_score': .8, 'contradiction_score': 0,
                                      'old_claim_support_score': 0, 'relation_necessity': 0}}],
            'read_coverage': copy.deepcopy(base['read_coverage'])}


class ProfilePipelineTests(unittest.TestCase):
    def setUp(self):
        self.archive = archive_fixture()
        self.packet, self.acquisition = acquire_scope(self.archive, ['target'], account_budget=1)
        self.world = ledger_world(self.packet, ['target'])
        self.base = baseline(self.packet)
        self.proposal = proposal(self.base, self.packet)

    def test_frontier_excludes_unopened_identity_and_text(self):
        frontier = extract_frontier(self.packet, ['target'])
        self.assertEqual({r['source_id'] for r in frontier['rows']}, {'friend'})
        self.assertNotIn('只能在访问', json.dumps(frontier, ensure_ascii=False))
        self.assertEqual(rank_frontier(frontier)['ranked_accounts'][0]['source_id'], 'friend')
        with self.assertRaises(ValueError):
            acquire_scope(self.archive, ['target'], accounts=['unseen'], account_budget=2)

    def test_navigation_acquires_full_account_and_expands_visible_frontier(self):
        packet, receipt = acquire_scope(self.archive, ['target'], auto_visits=1, account_budget=2)
        self.assertEqual(set(packet['acquired_accounts']), {'target', 'friend'})
        self.assertEqual({r['record_id'] for r in packet['records']}, {'p1', 'c1', 'p2', 'c2'})
        self.assertFalse(receipt['truncated'])
        self.assertEqual({r['source_id'] for r in extract_frontier(packet, ['target'])['rows']}, {'unseen'})
        self.assertNotIn('p3', {r['record_id'] for r in packet['records']})

    def test_complete_reader_preparation_includes_all_sources_and_partitioned_shards(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = prepare_reader_job(self.packet, ['target'], tmp, shard_size=1)
            self.assertEqual(set(job['expected_read_source_ids']), {'p1', 'c1'})
            self.assertEqual(len(job['source_shards']), 2)
            shards = [json.loads(Path(row['path']).read_text())['sources'] for row in job['source_shards']]
            self.assertEqual(sum(len(chunk) for chunk in shards), len(self.packet['records']))
            self.assertEqual(job['status'], 'prepared_not_executed')
            self.assertFalse(job['provider_model_attested'])

    def test_baseline_and_proposal_validate_complete_target_and_evidence_fields(self):
        validate_reader_response(self.base, self.world, arm='baseline')
        validate_reader_response(self.proposal, self.world, arm='residual', baseline=self.base)
        broken = copy.deepcopy(self.proposal); broken['target_ids'] = []
        with self.assertRaises(ValueError):
            validate_reader_response(broken, self.world, arm='residual', baseline=self.base)
        broken = copy.deepcopy(self.proposal); broken['edits'][0]['evidence'][0]['quote'] = '不存在的引文'
        with self.assertRaises(ValueError):
            validate_reader_response(broken, self.world, arm='residual', baseline=self.base)

    def test_role_coverage_and_no_personal_vs_unresolved_distinction(self):
        broken = copy.deepcopy(self.base); broken['relations'] = []
        validate_reader_response(broken, self.world, arm='baseline')
        normalized = normalize_relation_output(broken, self.world)
        self.assertEqual(normalized[0]['role_status'], 'not_assessed')
        self.assertEqual(normalized[0]['hypotheses'], [])
        self.assertEqual(normalized[0]['acquaintance_score'], .8)
        broken['acquaintance']['scores'][0] = [None]
        with self.assertRaises(ValueError):
            validate_reader_response(broken, self.world, arm='baseline')
        broken = copy.deepcopy(self.base); broken['relations'][0]['hypotheses'][1]['types'] = ['unknown']
        with self.assertRaises(ValueError):
            validate_reader_response(broken, self.world, arm='baseline')

    def test_direct_self_route_rejects_neighbor_authorship(self):
        broken = copy.deepcopy(self.proposal)
        broken['edits'][0]['evidence'][0].update({'source_id': 'c1', 'quote': '下次一起做杯子'})
        with self.assertRaises(ValueError):
            validate_reader_response(broken, self.world, arm='residual', baseline=self.base)

    def test_full_feature_score_and_immutable_ledger_path(self):
        features = extract_edit_features(self.proposal, self.base, self.packet, ['target'])
        self.assertEqual(features['e1']['direct_self'], 1)
        model = fit_advantage([{'world_id': 'analytical-training-fixture', 'candidate_id': 'fixture',
                                'features': features['e1'], 'utility_delta': 1}])
        result = score_and_apply(self.base, self.proposal, self.packet, ['target'], model=model)
        self.assertEqual(result['ledger']['applied_edit_ids'], ['e1'])
        self.assertEqual(result['result']['claims'][0], self.base['claims'][0])
        self.assertEqual(result['result']['target_ids'], ['target'])
        self.assertFalse(result['precision_or_F1_guarantee'])

    def test_no_trained_model_has_exact_baseline_fallback(self):
        result = score_and_apply(self.base, self.proposal, self.packet, ['target'])
        self.assertEqual(result['result'], self.base)
        self.assertEqual(result['ledger']['applied_edit_ids'], [])

    def test_missing_coverage_invalid_response_is_preserved_without_repair(self):
        with tempfile.TemporaryDirectory() as tmp:
            prepare_reader_job(self.packet, ['target'], tmp)
            broken = copy.deepcopy(self.base); broken['read_coverage']['reviewed_source_ids'] = ['p1']
            response_path = Path(tmp) / 'actual_or_fixture_output.json'
            response_path.write_text(json.dumps(broken, ensure_ascii=False))
            receipt = ingest_reader_response(tmp, response_path)
            self.assertEqual(receipt['validation_status'], 'failed_preserved_raw')
            self.assertEqual((Path(tmp) / 'response' / 'raw.json').read_bytes(), response_path.read_bytes())
            self.assertFalse(receipt['measured_result_eligible'])

    def test_execution_unverified_is_separate_from_mechanical_validity(self):
        with tempfile.TemporaryDirectory() as tmp:
            prepare_reader_job(self.packet, ['target'], tmp)
            response_path = Path(tmp) / 'fixture_output.json'; response_path.write_text(json.dumps(self.base))
            receipt = ingest_reader_response(tmp, response_path)
            self.assertEqual(receipt['validation_status'], 'mechanically_valid_execution_unverified')
            self.assertFalse(receipt['provider_model_attested'])
            self.assertFalse(receipt['measured_result_eligible'])

    def test_historical_frontier_fit_cannot_select_v9_accounts(self):
        f = extract_frontier(self.packet, ['target'])['rows'][0]['features']
        rows = [{'world_id': 'v8:w1', 'source_id': 'a', 'target_id': 't', 'features': f, 'personal_tie_label': 1},
                {'world_id': 'v8:w2', 'source_id': 'b', 'target_id': 't', 'features': f, 'personal_tie_label': 0}]
        model = fit_frontier_ranker(rows, ['v8:w1', 'v8:w2'], purpose='historical_diagnostic', steps=2)
        with self.assertRaises(ValueError):
            rank_frontier(extract_frontier(self.packet, ['target']), model)
        rows[0]['future_profile_gain'] = 5
        with self.assertRaises(ValueError):
            fit_frontier_ranker(rows, ['v8:w1', 'v8:w2'])

    def test_audited_fit_requires_exact_manifest_and_declared_worlds(self):
        features = extract_edit_features(self.proposal, self.base, self.packet, ['target'])['e1']
        rows = [{'world_id': 'development:fixture', 'candidate_id': 'e1', 'features': features, 'utility_delta': 1}]
        manifest = {'annotation_scope': 'audited_candidate_edit_deltas', 'raw_rows_sha256': 'fixture-hash',
                    'world_ids': ['development:fixture'], 'audit_execution_ids': ['analytical-fixture-not-real-execution']}
        model, oof = fit_audited_edit_model(rows, ['development:fixture'], manifest, raw_rows_sha256='fixture-hash')
        self.assertEqual(model['status'], 'fitted_not_validated'); self.assertIsNone(oof)
        with self.assertRaises(ValueError):
            fit_audited_edit_model(rows, ['other-world'], manifest, raw_rows_sha256='fixture-hash')
        with self.assertRaises(ValueError):
            fit_audited_edit_model(rows, ['development:fixture'], manifest, raw_rows_sha256='wrong')


if __name__ == '__main__':
    unittest.main()
