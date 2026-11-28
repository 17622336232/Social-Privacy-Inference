"""Resume the next real stage of the synthetic study from sealed receipts."""
import hashlib
import math
from pathlib import Path
import statistics
import sys
from scipy.stats import t
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load, save
from src.v5_worlds import prepare
from scripts.v5_trials import REG, BASE, run_stage, expected_arms, file_lock
from scripts import v5_score as scoring
from scripts.v5_data_audit import describe
from scripts.v5_evaluation_tables import export
from scripts.v5_source_study import train, evaluate
from scripts.v5_mechanism import step as mechanism, score as mechanism_score
from scripts.v5_trial_costs import measure

PAPER=ROOT/'artifacts/paper/v5'
RESUME='python scripts/run_pipeline.py --phase all --resume'
FROZEN_FILES=['src/v5_worlds.py','scripts/v5_data_audit.py','scripts/v5_actor.py','scripts/v5_methods.py','scripts/v5_trials.py',
  'scripts/v5_lookahead.py','scripts/v5_score.py','scripts/v4_score.py','scripts/v4_trials.py','scripts/v5_source_study.py','scripts/v5_mechanism.py',
  'scripts/v5_evaluation_tables.py','scripts/v5_prefix.py','artifacts/gates/versions/v5/secondary_protocol.md','artifacts/gates/versions/v5/design.json','artifacts/gates/versions/v5/scoring.md',
  'artifacts/gates/versions/v5/nav_weights.json','artifacts/gates/versions/v5/retest.json']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def group_sd(split):
    data=load(scoring.ev(split)/'summary.json')['metric_rows']
    f={(x['arm'],x['group']):x['f1'] for x in data}
    return statistics.stdev(f['method',g]-f['generic',g] for g in sorted({x['group'] for x in data}))
def sample(splits,plan):
    sd=max(plan['sd_floor'],*(group_sd(s) for s in splits))
    for n in range(plan['min_n'],plan['max_n']+1,plan['multiple']):
        if t.ppf(.975,n-1)*sd/math.sqrt(n)<=plan['interval_half_width_target']:break
    return dict(n=n,sd=sd,target=plan['interval_half_width_target'],planned_halfwidth=float(t.ppf(.975,n-1)*sd/math.sqrt(n)),development_sd={s:group_sd(s) for s in splits})
def lock_study(splits,decision,follow=False):
    p=REG/('freeze2.json' if follow else 'freeze.json')
    if p.exists():return load(p)
    if not all(scoring.summary_current(s) for s in splits):raise ValueError('development evidence incomplete')
    stage='test2' if follow else 'test'
    if any((BASE/stage/'public').glob('*.json')):raise ValueError('test already released before freeze')
    design=load(REG/'design.json');size=sample(splits,design['formal_sample'])
    entries=FROZEN_FILES+(['artifacts/gates/versions/v5/dev3.json'] if follow else [])
    settings={k:decision[k] for k in ('search_variant','binding_variant')}
    frozen=dict(**settings,n=size['n'],size=size,method_arms=decision.get('method_arms',design['independent_arms']),
        model=design['transport'],method_hashes={k:sha(ROOT/k) for k in entries},generator_sha256=sha(ROOT/'src/v5_worlds.py'),
        development={s:sha(scoring.ev(s)/'summary.json') for s in splits},prior_outcomes=dict(retest_rationale=decision.get('rationale')),
        primary_estimand=design['primary_estimand'],statistical_plan=design['inference'])
    if follow:
        frozen['scope']=decision['scope']
    save(p,frozen);return frozen
def material(split,n):
    if not (BASE/split/'worlds_sealed.json').exists():prepare(split,n)
    manifest=load(BASE/split/'worlds_sealed.json')
    if len(manifest['groups'])!=n:raise ValueError('material roster differs from registered count')
    if not (PAPER/split/'data_quality.json').exists():describe(split)
def record(split,n,allow_trials=True):
    material(split,n)
    scored=scoring.summary_current(split)
    ref={'kind':'catalog_ready','pending':[],'groups':n} if scored else scoring.prepare_catalog(split)
    formal=split in ('test','test2')
    out={'groups':n,'catalog':ref,'input_commands':[]}
    if not formal or ref['kind']=='catalog_ready':
        if allow_trials and scored:
            total=n*len(expected_arms(split))
            out.update(trials=dict(status='complete',registered=total,completed=total,pending=[],dependencies=[]),
                       scoring=dict(kind='scored',pending=[],summary=str((scoring.ev(split)/'summary.json').relative_to(ROOT))))
        elif allow_trials:
            trials=run_stage(split);out['trials']=trials
            out['input_commands'] += [f"python scripts/v5_actor.py {split} {x['arm']} {x['batch']} read" for x in trials['pending']]
            if trials['status']=='complete':out['scoring']=scoring.advance(split)
            elif ref['kind']=='catalog_ready':out['scoring']=scoring.prefetch(split)
            scored=out.get('scoring',{}).get('kind')=='scored'
        if split=='test':
            out['mechanism']=mechanism_score(split)
            if 'completed' in out['mechanism'] and not (PAPER/split/'mechanism_group_intervals.csv').exists():
                from scripts.v5_mechanism_statistics import run as mechanism_statistics
                mechanism_statistics(split)
            if 'completed' in out['mechanism'] and not (PAPER/split/'fixed_event_costs.csv').exists():
                from scripts.v5_event_costs import export as event_costs
                event_costs(split)
            from scripts.v5_prefix import prefix
            out['prefix']=prefix(split)
    if ref['kind']=='catalog_ready' and not (PAPER/split/'audited_sources.csv').exists():export(split)
    if scored:
        done=BASE/split/'analysis_checkpoint.json'
        fingerprint=sha(scoring.ev(split)/'summary.json')
        if not done.exists() or load(done).get('summary_sha256')!=fingerprint:
            from scripts.v5_rare_errors import run as rare_errors
            from scripts.v5_scope_sensitivity import audit as scope
            from scripts.v5_source_uncertainty import run as source_uncertainty
            from scripts.v5_elapsed import elapsed
            from scripts.v5_navigation_evidence import run as navigation_evidence
            export(split);measure(split);rare_errors(split);scope(split);source_uncertainty(split);elapsed(split)
            navigation_evidence(split)
            if split in ('dev3','test2'):
                from scripts.v5_forecast_audit import audit as lookahead_audit
                lookahead_audit(split)
            if not (PAPER/'source'/(split+'_source_rollouts.csv')).exists():evaluate(split,n)
            save(done,dict(summary_sha256=fingerprint))
    return out
def lifecycle(phase,offline=False,resume=True):
    from scripts.v5_resource_review import review as resource_review
    resource_review()
    design=load(REG/'design.json');ready=[];stages={};waiting=[]
    def result(status,reason,action,complete=False,synthetic_finished=False):
        public=dict(status=status,reason=reason,next_action=action,resume=RESUME,project_complete=complete,
               native_jobs=len(ready),pending_scientific_actions=waiting,synthetic_finished=synthetic_finished,
               groups={s:v['groups'] for s,v in stages.items()},offline=offline)
        from scripts.v5_stage_history import observe
        save(BASE/'queue.json',dict(**public,stages=stages,native_inputs=ready,scoped_outcomes=observe(stages)));save(PAPER/'lifecycle.json',public)
        return (0 if complete or synthetic_finished or status=='DEVELOPMENT_COMPLETE' else 75),public
    def work(split,n,allow=True):
        s=record(split,n,allow);stages[split]=s
        ready.extend(s['input_commands'])
        for k in ('catalog','scoring','prefix'):ready.extend(s.get(k,{}).get('pending',[]))
        for v in s.get('mechanism',{}).values():
            if isinstance(v,list):ready.extend(v)
    def need(stage,msg):
        waiting.append(stage);return result('BATCH_COMPLETE' if not ready else 'MODEL_WORK_READY',msg,stage)
    material('train',64)
    if not (PAPER/'source/training.json').exists():train()
    cohorts=design['development_cohorts']
    with file_lock(BASE/'lifecycle'):
        for split,n in cohorts.items():
            cfg=REG/'retest.json'
            allow=split=='dev' or cfg.exists()
            work(split,n,allow)
            if not allow:waiting.append('Register a concrete dev2 revision from opened dev candidates before starting revised model trials.')
        if any(not scoring.summary_current(s) for s in cohorts):
            return need('Process the sealed subscription reader and blinded scoring packets; resume after each job.', 'Development reports or semantic audits outstanding.')
        if not (REG/'development_decision.json').exists():
            return need('Compare paired dev and dev2 outcomes, research risks and costs; write development_decision.json with selected variants and rationale.',
                        'Data suffice for a method decision; the choice must be evidenced before formal release.')
        frozen=lock_study(list(cohorts),load(REG/'development_decision.json'))
        if phase=='develop':return result('DEVELOPMENT_COMPLETE','Frozen configuration and independent sample size exist.',RESUME)
        stage='test'
        while True:
            work(stage,frozen['n'])
            if not scoring.summary_current(stage):
                return need('Run frozen blind inventories, reports, controls and assertion grading.', 'Independent observed outcomes outstanding.')
            secondary_ready=('completed' in stages['test'].get('mechanism',{}) and
                             stages['test'].get('prefix',{}).get('kind')=='scored')
            conclusion=REG/(stage+'_review.json')
            if not conclusion.exists():
                if not secondary_ready:
                    return need('Complete the fixed-event and retained-prefix blind experiments.', 'Primary comparison scored; secondary outcomes outstanding.')
                waiting.append('Evaluate paired F1, evidence headroom, dominant reading errors and genuinely distinct candidate designs. Register follow-up or a supported exhaustion decision.')
                return result('FORMAL_TEST_COMPLETE','Independent phase scored; scientific decision is outstanding.',waiting[-1])
            verdict=load(conclusion)
            if verdict.get('summary_sha')!=sha(scoring.ev(stage)/'summary.json'):raise ValueError('post-test review does not match receipts')
            if verdict.get('decision')=='new_candidate' and stage=='test':
                dc=REG/'dev3.json'
                if not dc.exists():return need('Implement the distinct route in the evidence-linked review and register dev3.json.','New candidate selected.')
                c=load(dc);work('dev3',c['n'])
                if not scoring.summary_current('dev3'):return need('Run dev3 blind readers and grade independent development evidence.','Fresh candidate trials active.')
                disposition=REG/'dev3_review.json'
                if disposition.exists() and load(disposition).get('status')=='CANDIDATE_FAILED':
                    if load(disposition).get('summary_sha256')!=sha(scoring.ev('dev3')/'summary.json'):
                        raise ValueError('dev3 retirement does not match sealed results')
                    return result('CANDIDATE_FAILED','Retired the V5 lookahead after independent development; V6 branches remain active.',
                                  'python scripts/run_pipeline.py --study v6 --phase all --resume')
                decision=REG/'development_decision2.json'
                if not decision.exists():return need('Assess the new candidate against the registered comparators and resource budget; record decision2.', 'Development review needed.')
                frozen=lock_study(['dev3'],load(decision),True);stage='test2';continue
            if not secondary_ready:
                return need('Complete the fixed-event and retained-prefix blind experiments.', 'Primary comparison scored; secondary outcomes outstanding.')
            if verdict.get('decision') not in ('supported','bounded_exhaustion'):return need('Evaluate or implement the next evidence-backed candidate from the latest review.','Scientific action remains.')
            if not verdict.get('evidence') or not verdict.get('limitations'):raise ValueError('missing substantive scientific review')
            from scripts.v5_paper import build
            from scripts.v5_english_paper import build as english
            if stage=='test2':
                from scripts.v5_familywise import export as familywise
                familywise()
            outputs=[]
            for completed in {'test':('test',), 'test2':('test','test2')}[stage]:
                outputs.extend(build(completed))
                outputs.append(english(completed))
            if not outputs or not all(Path(x).is_file() for x in outputs):raise ValueError('paper deliverables incomplete')
            from scripts.v5_case_state import status as case_status
            human=case_status()
            if human['status']!='AUTHORIZED_CASE_VERIFIED':
                waiting.append(human['checklist'])
                return result('SYNTHETIC_RESEARCH_COMPLETE','Frozen results and scientific decisions are sealed. The consent-scoped real-case branch still needs independent personal confirmation.',human['next'],synthetic_finished=True)
            return result('PROJECT_COMPLETE','Frozen synthetic outcomes, scientific decisions and authorized case receipt available.','Reproduce with '+RESUME,True,True)
