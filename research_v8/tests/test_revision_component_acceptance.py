"""Structural regression cases, never a measured model benchmark."""
import copy
import unittest
import test_source_graph_revision as fixtures
from test_source_graph_revision import anchor
from revision_component_acceptance import apply_with_posting_metadata, accept_components


class ComponentAcceptanceTests(unittest.TestCase):
    # Reuse fixture builders, not the parent TestCase's nine test methods. This
    # module reports only its own distinct amendment regressions.
    setUp = fixtures.GraphRevisionTests.setUp
    patch = fixtures.GraphRevisionTests.patch
    edit = fixtures.GraphRevisionTests.edit
    episode = fixtures.GraphRevisionTests.episode

    def packet(self):
        return {'world': self.world, 'base_graph_contract': self.schema}

    def test_invalid_component_does_not_erase_unrelated_valid_change(self):
        good = copy.deepcopy(self.cue); good['support'] = 'explicit'
        bad = self.episode(); bad['roles'][0]['actor_id'] = 'a02'
        patch = self.patch([self.edit('replace', 'cues', 'cue1', good), self.edit('add', 'episodes', 'e1', bad)])
        result, accepted, report = accept_components(self.graph, patch, self.packet())
        self.assertEqual(result['cues'][0]['support'], 'explicit')
        self.assertEqual(result['episodes'], [])
        self.assertEqual(report['accepted_components'], 1)
        self.assertEqual(report['rejected_components'], 1)
        self.assertEqual(len(accepted['edits']), 1)
        self.assertEqual(self.graph['cues'][0]['support'], 'implied')

    def test_posting_date_is_metadata_only_and_preserved(self):
        self.world['sources'][0]['date'] = '2025-02-04'
        good = copy.deepcopy(self.fact)
        good['time'].update(basis='posting_only', anchors=[anchor('p1', '2025-02-04', 'date')])
        patch = self.patch([self.edit('replace', 'facts', 'f1', good)])
        result, _ = apply_with_posting_metadata(self.graph, patch, self.packet())
        self.assertEqual(result['facts'][0]['time'], good['time'])
        self.assertIsNone(result['facts'][0]['time']['start_at'])
        for basis, quote in [('explicit', '2025-02-04'), ('posting_only', '2025-02-05')]:
            bad = copy.deepcopy(patch); bad['edits'][0]['value']['time']['basis'] = basis
            bad['edits'][0]['value']['time']['anchors'][0]['quote'] = quote
            with self.assertRaises(ValueError):
                apply_with_posting_metadata(self.graph, bad, self.packet())

    def test_metadata_cannot_replace_content_or_subject_evidence(self):
        self.world['sources'][0]['date'] = '2025-02-04'
        bad = copy.deepcopy(self.fact); bad['anchors'] = [anchor('p1', '2025-02-04', 'date')]
        with self.assertRaises(ValueError):
            apply_with_posting_metadata(self.graph, self.patch([self.edit('replace', 'facts', 'f1', bad)]), self.packet())

    def test_duplicate_ids_are_rejected_together(self):
        good = copy.deepcopy(self.cue); good['support'] = 'explicit'
        patch = self.patch([self.edit('replace', 'cues', 'cue1', good), self.edit('remove', 'cues', 'cue1')])
        result, accepted, report = accept_components(self.graph, patch, self.packet())
        self.assertEqual(result, self.graph)
        self.assertEqual(report['rejected_components'], 1)
        self.assertEqual(accepted['edits'], [])

    def test_episode_publication_dates_must_stay_in_the_local_thread(self):
        self.world['sources'][0]['date'] = '2025-02-04'
        self.world['sources'][3]['date'] = '2025-02-04'
        good = self.episode()
        good['time'].update(basis='posting_only', anchors=[anchor('p1', '2025-02-04', 'date')])
        patch = self.patch([self.edit('add', 'episodes', 'e1', good)])
        result, _ = apply_with_posting_metadata(self.graph, patch, self.packet())
        self.assertEqual(result['episodes'][0]['time']['anchors'], good['time']['anchors'])
        # Same literal date on an unrelated post must not evade locality when
        # the metadata is temporarily stripped from the V1 validation view.
        bad = copy.deepcopy(patch)
        bad['edits'][0]['value']['time']['anchors'][0]['source_id'] = 'p2'
        with self.assertRaisesRegex(ValueError, 'originating public thread'):
            apply_with_posting_metadata(self.graph, bad, self.packet())

    def test_fact_publication_dates_need_content_or_binding_provenance(self):
        self.world['sources'][2]['date'] = '2025-02-04'
        self.world['sources'][3]['date'] = '2025-02-04'
        good = copy.deepcopy(self.fact)
        good['binding']['anchors'] = [anchor('c2', '是我搭的')]
        good['time'].update(basis='posting_only', anchors=[anchor('c2', '2025-02-04', 'date')])
        patch = self.patch([self.edit('replace', 'facts', 'f1', good)])
        result, _ = apply_with_posting_metadata(self.graph, patch, self.packet())
        self.assertEqual(result['facts'][0]['time']['anchors'], good['time']['anchors'])
        bad = copy.deepcopy(patch)
        bad['edits'][0]['value']['time']['anchors'][0]['source_id'] = 'p2'
        with self.assertRaisesRegex(ValueError, 'content or subject-binding source'):
            apply_with_posting_metadata(self.graph, bad, self.packet())

    def test_connected_edit_group_rolls_back_even_its_individually_valid_member(self):
        self.world['sources'][0]['text'] += '我们在同一班上过课。'
        context = {'id': 'ctx1', 'kind': 'school', 'value': '同一班', 'participant_ids': ['a01', 'a02'],
                   'phase': 'historical', 'support': 'implied',
                   'anchors': [anchor('p1', '我们在同一班上过课')], 'from_region': None, 'to_region': None}
        self.graph['contexts'] = [context]
        self.graph['facts'][0]['context_ids'] = ['ctx1']
        linked_fact = copy.deepcopy(self.fact)
        linked_fact['support'] = 'implied'
        fact_edit = self.edit('replace', 'facts', 'f1', linked_fact)
        # This edit is valid against the unchanged context on its own.
        single, _ = apply_with_posting_metadata(self.graph, self.patch([fact_edit]), self.packet())
        self.assertEqual(single['facts'][0]['support'], 'implied')
        bad_context = copy.deepcopy(context)
        bad_context['anchors'][0]['quote'] = 'This is not present in any source'
        good_cue = copy.deepcopy(self.cue)
        good_cue['support'] = 'explicit'
        before = copy.deepcopy(self.graph)
        patch = self.patch([self.edit('replace', 'cues', 'cue1', good_cue), fact_edit,
                            self.edit('replace', 'contexts', 'ctx1', bad_context)])
        result, accepted, report = accept_components(self.graph, patch, self.packet())
        self.assertEqual(result['facts'], before['facts'])
        self.assertEqual(result['contexts'], before['contexts'])
        self.assertEqual(result['cues'][0]['support'], 'explicit')
        self.assertEqual(self.graph, before)
        rejected = [c for c in report['components'] if not c['accepted']]
        self.assertEqual(len(rejected), 1)
        self.assertEqual(set(rejected[0]['ids']), {'f1', 'ctx1'})
        self.assertEqual([e['id'] for e in accepted['edits']], ['cue1'])


if __name__ == '__main__':
    unittest.main()
