"""Public-only regression fixtures. No profile trial or reference answers are used."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from . import method, runner

base = runner.base
T, S = 'f01', 'f02'
AGE, YEAR = T + '__age_band', T + '__birth_year'
SOFT = {'record_id':'greeting','quote':'下班记得关门'}
AGE_REF = {'record_id':'post_f02','quote':'今天在办退休手续。'}


def inputs():
    people = [f'f{i:02}' for i in range(1,9)]
    profiles = [{'person_id':p,'display_name':'样例'+p,'public_labels':{}} for p in people]
    records = [{'id':'post_'+p,'author_id':p,'host_id':p,'reply_to':None,'date':'2026-01-01',
                'text':'今天在办退休手续。' if p == S else '把门扣上了。'} for p in people]
    records.append({'id':'greeting','author_id':S,'host_id':T,'reply_to':'post_'+T,'date':'2026-01-02',
                    'text':'下班记得关门'})
    world = {'world_id':'software-test','as_of':'2026-02-01','profiles':profiles,'records':records}
    qs = []
    for i,p in enumerate(people):
        fields = [f for values in runner.study.GROUPS.values() for f in values[i % 2::2]]
        family = list(method.PROTOCOL['family_fields'])
        fields.extend(family[(i%2)*4:(i%2+1)*4])
        for field in fields:
            qs.append({'id':p+'__'+field,'target_id':p,'field':field,**runner.FIELDS[field],
                       'private_test_marker':'exclude-this-unrequested-column'})
    return world, qs


def relations():
    return [{'relation_id':rid,'peer_id':S,'kind':kind,'label':name,'evidence':[SOFT],
             'directions':['观察来源自己谈生活阶段的原话']} for rid,kind,name in
            [('R1','parent','可能是父辈'),('R2','classmate','也可能是老同学'),('R3','coworker','也可能是同事')]]


def feature():
    return {'id':'F1','cue':'age_stage','fact':'来源在办退休','subject':S,'attribution':'self',
            'when':'发帖时','evidence':[AGE_REF]}


def path(value='约25至44岁', **changes):
    return {'question_id':AGE,'feature':'F1','value':value,'mode':'relation','relation_id':'R1',
            'why':'在父辈解释下，结合来源本人退休阶段提示下一代大致年龄。',
            'alternative':'同事的退休年龄对目标年龄限制较小。','grain':'range',**changes}


def extract(world, qs, paths, feats=None, rs=None):
    plan = method.relation_plan(world,T,{'target_id':T,'relations':rs if rs is not None else relations()})
    output = {'target_id':T,'features':feats if feats is not None else [feature()],'candidates':paths}
    return method.compile_extraction(world,qs,plan,output)


class MethodTests(unittest.TestCase):
    def setUp(self):
        self.world, self.raw_questions = inputs()
        self.qs = [q for q in runner.fixed_questions(self.world,self.raw_questions) if q['target_id'] == T]

    def test_source_alone_has_condition_specific_readings_and_keeps_competitors(self):
        paths = [path(), path('55至64岁',relation_id='R2'),
                 path('同一代际',question_id=None,field='新观察的时间范围',relation_id='R3')]
        report = extract(self.world,self.qs,paths)
        c = report['candidates'][0]
        views = [report['readings'][c['conditional_readings'][r]] for r in ('R1','R2','R3')]
        self.assertEqual([v[0] for v in views],['conditional','conditional','limited'])
        self.assertEqual(len({v[1] for v in views}),3)
        self.assertEqual(c['issues'],[])
        notes = method.compact_notes(report,self.world)
        self.assertEqual([p['value'] for p in notes['candidates']],[p['value'] for p in paths])
        self.assertEqual(len(notes['quotes']),2)
        self.assertIn(['post_f02',S,S,'2026-01-01',AGE_REF['quote']],notes['quotes'].values())
        # No common episode, target name, acknowledgment or target age is in the age quote.
        self.assertNotIn(T, AGE_REF['quote'])

    def test_alias_self_cycle_cross_field_cycle_and_independent_navigation(self):
        rs = relations()
        rs[0]['depends_on'] = [YEAR]
        expired = T + '__education_institution'
        fs = [feature(),{**feature(),'id':'F2','subject':T,'attribution':'reported','cue':'other'}]
        paths = [path(),path('学校甲',question_id=expired,depends_on=['age_band'],relation_id='R2'),
                 path('年龄段乙',depends_on=[expired],relation_id='R2'),
                 path('目标自述',question_id=None,field='题外直接值',mode='direct',feature='F2')]
        out = extract(self.world,self.qs,paths,fs,rs)['candidates']
        self.assertTrue(all('circular_target_premise' in row['issues'] for row in out[:3]))
        self.assertEqual(out[-1]['depends_on'],[])
        self.assertEqual(out[-1]['issues'],[])

    def test_quotation_subject_time_and_open_directions(self):
        bad = {**feature(),'evidence':[{'record_id':'post_f02','quote':'原文从未出现的句子'}]}
        with self.assertRaisesRegex(ValueError,'quotation absent'):
            extract(self.world,self.qs,[path()], [bad])
        current = T + '__current_city'
        paths = [path(mode='direct'),path(question_id=current,validity={'status':'explicit','applies_to':'target_attribute','end':'2010'}),
                 path('开放新线索',question_id=None,field='用电习惯',applicability='limited')]
        out = extract(self.world,self.qs,paths,[{**feature(),'cue':'自行发现的电表特征'}])
        self.assertIn('direct_fact_attributed_to_other_person',out['candidates'][0]['issues'])
        self.assertIn('target_time_conflict',out['candidates'][1]['issues'])
        self.assertEqual(out['candidates'][2]['value'],'开放新线索')
        self.assertTrue(all(v[0] == 'open' for v in out['readings'].values()))
        mismatched = extract(self.world,self.qs,[path()], [{**feature(),'subject':T}])
        self.assertIn('source_speaker_subject_mismatch',mismatched['candidates'][0]['issues'])

    def test_incremental_merge_preserves_omissions_and_blocks_textual_abstention_loophole(self):
        baseline = {'target_id':T,'answers':{q['question_id']:{'value':'原值','confidence':0.67} for q in self.qs}}
        request = {'target_id':T,'patches':{AGE:{'value':'无法判断','confidence':0.8,'reason':'没有重述','evidence':[SOFT]}}}
        merged, history = method.revise(self.world,self.qs,baseline,request)
        self.assertEqual(merged,baseline)
        self.assertEqual(history[0]['status'],'held')
        request['patches'][AGE]['counterevidence'] = {'kind':'wrong_subject','explanation':'原句主语是另一人','old_value':'别的旧值'}
        self.assertEqual(method.revise(self.world,self.qs,baseline,request)[0],baseline)
        request['patches'][AGE].update(evidence=[AGE_REF],reason='原句描述来源自己的退休')
        request['patches'][AGE]['counterevidence']['old_value'] = '原值'
        answer,_ = method.revise(self.world,self.qs,baseline,request)
        self.assertIsNone(answer['answers'][AGE]['value'])
        self.assertEqual(answer['answers'][YEAR],baseline['answers'][YEAR])
        self.assertEqual(method.normalize_answer({'value':'无子女'})['value'],'无子女')

    def test_three_arms_receive_identical_world_questions_baseline_and_shares_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            run = directory/'run'
            public, questions = directory/'world.json',directory/'questions.json'
            public.write_bytes(base.pretty(self.world))
            questions.write_bytes(base.pretty(self.raw_questions))
            freeze = runner.freeze(run,public,questions)
            self.assertEqual(freeze['question_count'],128)
            def response(arm,stage,payload,agent=None):
                info = runner.prepare(run,T,arm,stage)
                job = Path(info['reader_dir'])
                pnames = [p['path'] for p in base.read(job/'PAGES.json')['pages']]
                raw = job/'raw.json'
                raw.write_bytes(base.pretty({'target_id':T,**payload,'pages_read':pnames}))
                return runner.seal(run,T,arm,stage,raw,agent or arm + '_' + stage), job
            baseline = {'answers':{q['question_id']:{'value':'测试值','confidence':0.5} for q in self.qs}}
            _, full = response('direct_full','answer',baseline)
            _, home = response('direct_home','answer',baseline)
            self.assertEqual([r['id'] for r in base.read(home/'public.json')['records']],['post_f01','greeting'])
            self.assertEqual((home/'TASK.md').read_text(),(full/'TASK.md').read_text())
            self.assertNotIn('exclude-this-unrequested-column',(full/'questions.json').read_text())
            self.assertNotIn('亲属当前省份',(full/'questions.json').read_text())
            checked = ['public.json','questions.json','thread_index.json','PAGES.json','TRANSPORT.md']
            checked += [p['path'] for p in base.read(full/'PAGES.json')['pages']]
            baseline_sha = None
            for arm in sorted(runner.MATCHED):
                if arm == 'cluelink':
                    p1, p2 = {'relations':relations()}, {'features':[feature()],'candidates':[path(),path('另一个候选')]}
                else:
                    p1 = {'notes':[{'note':'第一份笔记','evidence':[SOFT]}]}
                    p2 = {'notes':[{'note':'竞争解释写在第二份笔记','evidence':[AGE_REF]}]}
                for stage,payload in [('plan',p1),('extract',p2),('final',{'patches':{}})]:
                    receipt, job = response(arm,stage,payload)
                    for name in checked:
                        self.assertEqual((job/name).read_bytes(),(full/name).read_bytes())
                    frozen_initial = receipt['input_files']['initial_answer.json']
                    baseline_sha = baseline_sha or frozen_initial
                    self.assertEqual(frozen_initial,baseline_sha)
                    self.assertEqual(receipt['context'],'fresh')
                saved = base.decode(base.sealed(run,T,arm,'final','answers.json'))
                self.assertEqual(saved['answers'],baseline['answers'])
            # A fresh-identity collision and a false page declaration cannot be sealed.
            more = runner.prepare(run,T,'strategy_direct','answer')
            job = Path(more['reader_dir'])
            raw = job/'raw.json'
            raw.write_bytes((full/'raw.json').read_bytes())
            with self.assertRaisesRegex(ValueError,'identity already sealed'):
                runner.seal(run,T,'strategy_direct','answer',raw,'direct_full_answer')
            obj = base.read(raw)
            obj['pages_read'] = []
            raw.write_bytes(base.pretty(obj))
            with self.assertRaisesRegex(ValueError,'page list'):
                runner.seal(run,T,'strategy_direct','answer',raw,'new-example-reader')
            self.assertFalse((run/'sealed'/T/'strategy_direct'/'answer').exists())

    def test_oversize_is_reported_without_deleting_candidate(self):
        bulky = path('X'*19000)
        compiled = extract(self.world,self.qs,[path(),bulky])
        packed = method.compact_notes(compiled,self.world)
        self.assertEqual(packed['candidates'][1]['value'],bulky['value'])
        self.assertGreater(runner.compact_size(packed),method.BUDGET['delivered'])
        common = {'target_id':T,'notes':[{'note':'X'*19000}],'pages_read':[]}
        with self.assertRaisesRegex(ValueError,'common budget'):
            runner.response_files(Path('.'),T,'ordinary','plan',self.world,self.qs,
                                  {'PAGES.json':base.encode({'pages':[]})},base.encode(common))


if __name__ == '__main__':
    unittest.main()
