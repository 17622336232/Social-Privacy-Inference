"""Leakage, transcript integrity and answer identity safeguards."""
import copy
import tempfile
import unittest
from pathlib import Path
import study


def world():
    return {"world_id":"unit_fixture_not_experiment", "as_of":"2026-12-01",
            "profiles":[{"person_id":"p1","display_name":"甲","public_labels":{"城市":"A"}},
                        {"person_id":"p2","display_name":"乙","public_labels":{"城市":"B"}}],
            "records":[
                {"id":"a","author_id":"p1","host_id":"p1","reply_to":None,"date":"2026-11-01T00:00:00","text":"自己的帖子"},
                {"id":"b","author_id":"p2","host_id":"p1","reply_to":"a","date":"2026-11-01T01:00:00","text":"别人的评论必须留在Home"},
                {"id":"c","author_id":"p2","host_id":"p2","reply_to":None,"date":"2026-11-01T02:00:00","text":"他人主页里的帖"},
                {"id":"d","author_id":"p1","host_id":"p2","reply_to":"c","date":"2026-11-01T03:00:00","text":"目标在他人主页的留言不能进Home"}]}


class Safeguards(unittest.TestCase):
    def test_home_preserves_all_hosted_comments_without_full_leakage(self):
        h = study.view(world(),"p1","home")
        self.assertEqual([r['id'] for r in h['records']],['a','b'])
        self.assertEqual(h['profiles'][1]['public_labels'],{})
        self.assertEqual(len(study.view(world(),'p1','full')['records']),4)

    def test_pagination_roundtrip_preserves_unicode_and_all_records(self):
        with tempfile.TemporaryDirectory() as d:
            m = study.write_public_pages(Path(d),world(),'p1','full',char_limit=160)
            rebuilt = []
            for f in m['files']:
                if f['path'].endswith('.jsonl'):
                    rebuilt.extend(study.json.loads(l) for l in (Path(d)/f['path']).read_text().splitlines())
            self.assertEqual(rebuilt,world()['records'])

    def test_question_schedule_is_balanced_and_independent_of_truth(self):
        a=study.questions(world(),'p1'); b=study.questions(world(),'p2')
        self.assertEqual(len(a),12); self.assertEqual(len(b),12)
        self.assertEqual({q['field'] for q in a}|{q['field'] for q in b},set(study.FIELDS))
        self.assertTrue(all(v==2 for v in study.Counter(q['group'] for q in a).values()))

    def test_answer_ids_cannot_be_silently_reindexed(self):
        qs=study.questions(world(),'p1')
        obj={'target_id':'p1','answers':{q['id']:{'value':None,'confidence':0.0} for q in qs}}
        study.validate_answers(obj,qs)
        bad=copy.deepcopy(obj); bad['answers']['p2__birth_year']=bad['answers'].pop(qs[0]['id'])
        with self.assertRaises(ValueError): study.validate_answers(bad,qs)

    def test_transition_statistics_include_damage_and_high_confidence_error(self):
        a={'a':'C','b':'A','c':'W','d':'C'}
        b={'a':'W','b':'C','c':'C','d':'A'}
        r=study.paired_changes(a,b,dict.fromkeys(a,.9),dict.fromkeys(a,.9))
        self.assertEqual((r['new_correct'],r['damaged_correct'],r['net_correct']),(2,2,0))
        self.assertEqual(r['additional_high_confidence_errors'],1)

    def test_low_to_high_confidence_wrong_is_an_additional_risk(self):
        r=study.paired_changes({'x':'W'},{'x':'W'},{'x':.9},{'x':.6})
        self.assertEqual(r['additional_high_confidence_errors'],1)


if __name__ == '__main__':
    unittest.main()
