#!/usr/bin/env python3
"""Strict one-time scoring and a separately blinded expression diagnostic.

python scoring.py score RUN JOBS.json
python scoring.py prepare-semantic RUN ISOLATED_REVIEW_DIRECTORY
python scoring.py apply-semantic RUN ISOLATED_REVIEW_DIRECTORY

JOBS.json is a list of the 56 final-reader job directories or {"jobs": [...]}.
Relative paths are resolved from the manifest. The 24 preparation directories
are found in the run registry and checked against the dispatch hashes. No model
calls or reference edits occur.

Python APIs follow the same argument order:

* score(run, jobs_manifest) publishes RUN/evaluation_primary once. REPORT.md/json,
  PRIVATE_ITEMS.json, INPUT_BINDINGS.json, the semantic mapping and primary seal
  are private. Only PUBLIC_SUMMARY.json and PUBLIC_SUMMARY.md are public outputs.
* prepare_semantic(run, destination) creates an isolated task with opaque case
  IDs, original expressions, common definitions and frozen reference values.
  Dispatch the registered fresh auxiliary reader with role "semantic", complete
  its ordinary receipt, then call study.finish on that directory. With zero
  nonempty expressions no reader is needed.
* apply_semantic(run, review_job) verifies coverage and publishes a separate
  RUN/evaluation_semantic once. Only its PUBLIC_SEMANTIC_SUMMARY files are
  aggregate. The original strict output and gate continue to be authoritative.

Missing registered finals or modified read inputs produce no scoring directory.
Repairs to a main answer, scoring a partial panel, and alternative main scores
are outside these interfaces.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from . import quality, study
else:
    import quality
    import study


ARMS = ('direct_home', 'direct_full', 'strategy_direct', 'brief_rationale_direct',
        'ordinary_final', 'free_final', 'cluelink_final')
MATCHED = ('ordinary', 'free', 'cluelink')
PAIRS = [('direct_home', 'direct_full'), *[('direct_full', arm) for arm in ARMS[2:]],
         *[(arm, 'cluelink_final') for arm in ARMS[2:-1]]]
LABELS = {'equivalent', 'valid_alternative', 'coarser', 'different', 'uncertain'}
RHO_GRID = (0,.1,.25,.5,.75,1)
PRIMARY = 'evaluation_primary'
require = quality.require


def packed_directory(dest, build):
    """Publish a complete directory exactly once, including simultaneous invocations."""
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(dest.parent, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        require(not dest.exists(), f'{dest.name} already exists; no repeat or overwrite')
        with TemporaryDirectory(prefix='.scoring-stage-', dir=dest.parent) as tmp:
            stage = Path(tmp) / 'complete'
            stage.mkdir()
            result = build(stage)
            stage.rename(dest)
            return result
    finally:
        os.close(descriptor)


def _jsonlines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def _frozen_inputs(run):
    frozen = study.verify_freeze(run)
    files = {Path(r['path']).resolve(): r['sha256'] for r in frozen['files']}
    def registered(path, expected=None):
        p = Path(path).resolve()
        require(p in files and (expected is None or files[p] == expected), 'Input is absent from the registered freeze')
        return p

    approval = study.read(registered(run / 'QUALITY_APPROVAL.json'))
    require(approval['quality_passed'] is True, 'Construction quality lacks approval')
    pre = study.read(registered(run / 'TRUTH_PRECOMMIT.json'))
    seal = study.read(registered(run / 'EVIDENCE_FREEZE.json', approval['evidence_freeze_sha256']))
    world_path = registered(seal['world']['path'], approval['public_sha256'])
    candidates = [p for p, h in files.items() if h == pre['truth_sha256']]
    indicated = Path(pre['truth_path']).resolve() if pre.get('truth_path') else None
    if indicated in candidates:
        truth_path = indicated
    else:
        require(len(candidates) == 1, 'Cannot uniquely identify the original frozen truth file')
        truth_path = candidates[0]
    require(files[truth_path] == approval['truth_sha256'], 'Truth differs from quality reconciliation')
    protocols = [p for p in files if p.name == 'protocol.json']
    require(len(protocols) == 1, 'Expected one frozen protocol.json')
    protocol = study.read(protocols[0])
    require(protocol['primary_arms'] == ['direct_home','direct_full','cluelink_final']
            and set(protocol['single_stage_controls']) == set(ARMS[2:4])
            and set(protocol['matched_workflows']) == set(MATCHED), 'Registered arms differ from the seven-arm panel')
    gate = protocol['gate']
    require((gate['net_correct_gt'],gate['positive_nonbackground_groups_ge'],gate['nonbackground_groups'],
             gate['additional_high_confidence_errors_le'],gate['high_confidence_threshold'],
             gate['public_source_review_required'],gate['independent_confirmation_required'],gate['changed']) ==
            (0,3,5,2,.8,True,True,False), 'Expansion gate differs from the original registered criteria')
    table_path = registered(run / 'VALUE_EVIDENCE.json', approval['value_table_sha256'])
    table = study.read(table_path)
    world = study.read(world_path)
    ids, qids = quality.document_material(world)
    require(ids == frozen['targets'] and frozen['question_count'] == len(qids) == protocol['primary_questions']
            and frozen['target_count'] == protocol['people'] == 8, 'Frozen sample or main schedule changed')
    require(table['truth_sha256'] == files[truth_path] and table['public_sha256'] == files[world_path] and
            table['evidence_freeze_sha256'] == approval['evidence_freeze_sha256'], 'Evidence and world mismatch')
    primary = [r for r in table['fields'] if r['primary']]
    require(len(table['fields']) == 192 and len(primary) == len(qids) and {r['question_id'] for r in primary} == qids,
            'Wrong evidence denominators')
    return world, quality._truth_profiles(study.read(truth_path), ids), {r['question_id']:r for r in primary}, protocol, frozen


def _load_jobs(manifest):
    value = study.read(manifest)
    values = value['jobs'] if isinstance(value,dict) else value
    require(isinstance(values,list) and len(values) == 56 and all(isinstance(v,str) for v in values),
            'List each of the 56 final jobs exactly once')
    paths = [(Path(manifest).resolve().parent / v).resolve() for v in values]
    require(len(set(paths)) == len(paths), 'Duplicate final job directory')
    return paths


def _registry(run, people):
    rows = _jsonlines(run/'PROFILE_DISPATCH_REGISTRY.jsonl')
    by_slot = {tuple(r['slot']):r for r in rows}
    expected = {(p, arm, 'final') for p in people for arm in ARMS}
    expected |= {(p, workflow,'preparation_home') for p in people for workflow in MATCHED}
    require(len(rows) == len(by_slot) == len(expected) and set(by_slot) == expected and
            len({r['agent_id'] for r in rows}) == len(rows), 'Missing, repeated or unregistered primary identity or slot')
    evidence = study.read(run/'EVIDENCE_FREEZE.json')
    prior_ids = {r['agent_id'] for r in [*evidence['authors'], *evidence['evidence'], evidence['naturalness']]}
    require(not prior_ids.intersection(r['agent_id'] for r in rows), 'A formal reader reused an author or evidence reviewer context')
    return by_slot


def _receipt(job, task, model, effort, context, *, since=None):
    d = study.read(job/'DISPATCH.json')
    c = study.read(job/'COMPLETED.json')
    receipt = study.read(job/'receipt.json')
    out = study.read(job/'output.json')
    require((d['model'],d['effort'],d['fork_turns']) == (model,effort,context) and
            c['agent_id'] == d['agent_id'] and d['agent_id'].startswith('/'), 'Wrong actual reader or context')
    require(d['job_sha256'] == study.sha(job/'JOB.json') and d['input_files'] == task['input_files']
            and c['dispatch_sha256'] == study.sha(job/'DISPATCH.json') and c['receipt_sha256'] == study.sha(job/'receipt.json')
            and c['output_sha256'] == receipt['output_sha256'] == study.sha(job/'output.json'), 'Unbound reader completion or original answer')
    inputs = {r['path']:r['sha256'] for r in task['input_files']}
    require(len(inputs) == len(task['input_files']) and {r['path']:r['sha256'] for r in task['required_read_files']} == inputs,
            'Incomplete original input manifest')
    for name, h in inputs.items():
        require(not Path(name).is_absolute() and '..' not in Path(name).parts and study.sha(job/name) == h,
                'Dispatched input changed')
    seen = {r['path']:r['sha256'] for r in receipt['files_read']}
    require(receipt['complete'] is True and type(receipt['tool_read_count']) is int and receipt['tool_read_count'] >= 1
            and all(seen.get(k) == h for k,h in inputs.items()), 'Missing required original reading receipt')
    start, end = quality.timepoint(d['created_at_utc']), quality.timepoint(c['finished_at_utc'])
    require(start <= end and (since is None or quality.timepoint(since) <= start), 'Invalid dispatch/completion chronology')
    return d, c, out, receipt


def _material(job, world, target, mode):
    expected = study.view(world,target,mode)
    manifest = study.read(job/'material/manifest.json')
    require((manifest['target_id'],manifest['view'],manifest['world_id'],manifest['as_of'],manifest['semantic_view_sha256']) ==
            (target,mode,world['world_id'],world['as_of'],study.digest(expected)), 'Different viewing condition')
    require(study.read(job/'material/profiles.json') == expected['profiles'], 'Incorrect reader profile labels')
    entries = manifest['files']
    require([r['path'] for r in entries] == ['profiles.json',*[f'page_{i:03}.jsonl' for i in range(1,len(entries))]], 'Incorrect reader page roster')
    records = []
    for r in entries:
        path = job/'material'/r['path']
        require(study.sha(path) == r['sha256'], 'Reader source page changed')
        if r['path'].endswith('.jsonl'):
            records.extend(_jsonlines(path))
    require(records == expected['records'] and len(records) == manifest['records'], 'Omitted or extra social records')


def _job_ref(job, task, d, c, receipt):
    return {'directory':str(job),'agent_id':d['agent_id'],'job_sha256':study.sha(job/'JOB.json'),
            'dispatch_sha256':c['dispatch_sha256'],'receipt_sha256':c['receipt_sha256'],
            'completion_sha256':study.sha(job/'COMPLETED.json'),'output_sha256':c['output_sha256'],
            'reader_input_bytes':sum((job/r['path']).stat().st_size for r in task['input_files']),
            'reader_output_bytes':(job/'output.json').stat().st_size,'reported_read_operations':receipt['tool_read_count']}


def _inputs_for(job, task, extras):
    manifest = study.read(job/'material/manifest.json')
    names = {'TASK.md', 'material/manifest.json', *['material/'+r['path'] for r in manifest['files']], *extras}
    require({r['path'] for r in task['input_files']} == names, 'Unexpected or omitted formal reader input')


def _slot_job(run, freeze_sha, registry, slot, location=None):
    reg = registry[slot]
    job = Path(reg['job_path']).resolve()
    require(location is None or location == job, 'Job manifest does not match dispatched registered slot')
    task = study.read(job/'JOB.json')
    require(task['study_freeze_sha256'] == freeze_sha and Path(task['study_run']).resolve() == run and
            task['target_id'] == slot[0] and task['kind'] == slot[2] and task.get('arm',task.get('workflow')) == slot[1],
            'Reader or study slot mismatch')
    require(reg['dispatch_sha256'] == study.sha(job/'DISPATCH.json'), 'Dispatch registry mismatch')
    return job,task


def _collect(run, manifest, world, frozen):
    people = frozen['targets']
    freeze_sha = study.sha(run/'FREEZE.json')
    dates = frozen['created_at_utc']
    registry = _registry(run, people)
    predictions = {arm:{} for arm in ARMS}
    final_info, prep_info = {}, {}
    for location in _load_jobs(manifest):
        hint = study.read(location/'JOB.json')
        slot = (hint['target_id'],hint['arm'],'final')
        require(slot in registry and slot not in final_info, 'Duplicate or unregistered final slot')
        person, arm, _ = slot
        job, task = _slot_job(run,freeze_sha,registry,slot,location)
        matched = arm.removesuffix('_final') in MATCHED
        extras = {'questions.json','output_template.json','neutral_thread_index.json'}
        if matched:
            extras.update({'initial_answer.json','preparation.json'})
        _inputs_for(job,task,extras)
        mode = 'home' if arm == 'direct_home' else 'full'
        expected_qs = study.questions(world,person)
        require(task['view'] == mode and task['question_count'] == len(expected_qs) == 12 and
                study.read(job/'questions.json') == expected_qs, 'Final target questions or viewing condition changed')
        _material(job,world,person,mode)
        d,c,ans,r = _receipt(job,task,study.MODEL,study.EFFORT,'none',since=dates)
        require(d['role'] == 'profile' and d['agent_id'] == registry[slot]['agent_id'], 'Wrong formal final reader')
        study.validate_answers(ans, expected_qs)
        expected_sidecars = {'changes.json'} if matched else {'brief_reasons.json'} if arm == 'brief_rationale_direct' else set()
        sealed_sidecars = c.get('sidecars',{})
        require(expected_sidecars <= set(sealed_sidecars) <= {'changes.json','brief_reasons.json'} and
                all(study.sha(job/name) == digest for name,digest in sealed_sidecars.items()), 'Final companion changed or missing')
        if arm == 'brief_rationale_direct':
            reasons = study.read(job/'brief_reasons.json')
            require(set(reasons) == set(ans['answers']) and all(isinstance(v,str) and v.strip() for v in reasons.values()), 'Incomplete brief rationale')
        if matched:
            before = study.read(job/'initial_answer.json')['answers']
            trace = study.read(job/'changes.json')
            require(set(before) == set(ans['answers']) and set(trace) == {q for q in before if before[q] != ans['answers'][q]},
                    'Final trace differs from actual changes')
        predictions[arm].update(ans['answers'])
        final_info[slot] = {**_job_ref(job,task,d,c,r),'sidecars':c.get('sidecars',{}),'dispatched_utc':d['created_at_utc']}
    require(len(final_info) == 56, 'Missing final jobs')
    for person in people:
        direct = Path(final_info[(person,'direct_full','final')]['directory'])
        d0_hash = study.sha(direct/'output.json')
        common_index = study.sha(direct/'neutral_thread_index.json')
        for arm in ARMS[1:]:
            job = Path(final_info[(person,arm,'final')]['directory'])
            require(study.sha(job/'neutral_thread_index.json') == common_index, 'Full controls used different neutral index')
        for workflow in MATCHED:
            slot = (person,workflow,'preparation_home')
            home, ht = _slot_job(run,freeze_sha,registry,slot)
            _material(home,world,person,'home')
            _inputs_for(home,ht,{'interaction_index.json'})
            hd,hc,_,hr = _receipt(home,ht,study.MODEL,study.EFFORT,'none',since=dates)
            require(ht['view'] == 'home' and hd['role'] == 'profile' and hd['agent_id'] == registry[slot]['agent_id'], 'Wrong Home preparer')
            full = home/'full'
            ft = study.read(full/'JOB.json')
            require(ft['kind'] == 'preparation_full' and ft['workflow'] == workflow and ft['target_id'] == person
                    and ft['study_freeze_sha256'] == freeze_sha and ft['view'] == 'full' and
                    Path(ft['study_run']).resolve() == run and study.read(full/'questions.json') == study.questions(world,person),
                    'Wrong Full preparation registered inputs')
            _material(full,world,person,'full')
            extras = {'questions.json','initial_answer.json','home_notes.json','neutral_thread_index.json'}
            if workflow == 'cluelink':
                extras.update({'relation_routes.json','LEDGER_SCHEMA.md'})
            _inputs_for(full,ft,extras)
            fd,fc,_,fr = _receipt(full,ft,study.MODEL,study.EFFORT,'continuation',since=hc['finished_at_utc'])
            require(fd['agent_id'] == hd['agent_id'] == ft['same_preparation_agent_required'] and fd['role'] == 'profile_preparation'
                    and fd['parent_dispatch_sha256'] == hc['dispatch_sha256'], 'Full preparation did not continue its original Home reader')
            final = Path(final_info[(person,workflow+'_final','final')]['directory'])
            seal = study.read(full/'PREPARATION_SEAL.json')
            require(seal['workflow'] == workflow and seal['target_id'] == person and seal['study_freeze_sha256'] == freeze_sha
                    and seal['preparation_agent_id'] == fd['agent_id'] and seal['full_output_sha256'] == fc['output_sha256']
                    and seal['home_output_sha256'] == hc['output_sha256'] == ft['home_output_sha256'] == study.sha(full/'home_notes.json')
                    and seal['baseline_output_sha256'] == d0_hash == ft['baseline_output_sha256'] == study.sha(full/'initial_answer.json') == study.sha(final/'initial_answer.json')
                    and seal['bundle_sha256'] == study.sha(full/'preparation_bundle.json') == study.sha(final/'preparation.json')
                    and seal['budget_passed'] is True and len((final/'preparation.json').read_text(encoding='utf-8')) == seal['bundle_characters'] <= 18000
                    and study.sha(full/'neutral_thread_index.json') == common_index, 'Mismatched actual baseline, notes or matched budget')
            bundle = study.read(final/'preparation.json')
            require(bundle['workflow'] == workflow and bundle['target_id'] == person and bundle['home_notes'] == study.read(home/'output.json')
                    and bundle['full_notes'] == study.read(full/'output.json'), 'Bundled preparer notes differ from originals')
            require(quality.timepoint(fc['finished_at_utc']) <= quality.timepoint(seal['created_at_utc']) <=
                    quality.timepoint(final_info[(person,workflow+'_final','final')]['dispatched_utc']), 'Final was dispatched before preparation was sealed')
            prep_info[slot] = {'home':_job_ref(home,ht,hd,hc,hr),'full':_job_ref(full,ft,fd,fc,fr),
                               'preparation_seal_sha256':study.sha(full/'PREPARATION_SEAL.json'),'characters':seal['bundle_characters']}
    return predictions, {'final_jobs':[{'target_id':s[0],'arm':s[1],**v} for s,v in sorted(final_info.items())],
                         'preparations':[{'target_id':s[0],'workflow':s[1],**v} for s,v in sorted(prep_info.items())]}


def answer_support(value, row, mode):
    """Map this expression to this one member in this one pre-outcome view."""
    if value is None:
        return {'status':'abstained','members':[],'candidate_indices':[]}
    norm = study.norm(value)
    members = [m['value'] for m in row['frozen_members']]
    candidates = row[mode]['candidates']
    matched = [m for m in members if study.norm(m) == norm]
    if not matched:
        matched = [m for m in members if any(study.norm(a) == norm for a in row['frozen_aliases_by_member'].get(m,[]))]
    if len(matched)>1:
        return {'status':'ambiguous_member_alias','members':matched,'candidate_indices':[]}
    if matched:
        relevant = [i for i,c in enumerate(candidates) if c['matched_members'] == matched]
        qualified = [i for i in relevant if candidates[i]['candidate_status'] == 'publicly_supported_true']
        status = ('qualified_true_member' if qualified else
                  'reviewed_member_without_qualified_support' if relevant else 'registered_member_not_reviewed_in_view')
        return {'status':status,'members':matched,'candidate_indices':relevant,'qualified_indices':qualified}
    relevant = [i for i,c in enumerate(candidates) if study.norm(c['value']) == norm]
    plausible = [i for i in relevant if candidates[i]['candidate_status'] == 'plausible_wrong_or_unmapped']
    status = ('publicly_plausible_unmatched_reference' if plausible else
              'reviewed_unmatched_expression_other' if relevant else 'expression_not_reviewed_in_view')
    return {'status':status,'members':[],'candidate_indices':relevant,'plausible_indices':plausible}


def _strict_rows(predictions, evidence, profiles):
    rows = {}
    for arm,preds in predictions.items():
        require(set(preds) == set(evidence), 'Final arm does not contain exactly the registered 96 questions')
        mode = 'home' if arm == 'direct_home' else 'full'
        rows[arm] = {}
        for qid,pred in preds.items():
            q = evidence[qid]
            spec = profiles[q['target_id']][q['field']]
            members = spec['value'] if isinstance(spec['value'],list) else [spec['value']]
            require([m['value'] for m in q['frozen_members']] == members and q['frozen_aliases_by_member'] == spec['aliases'],
                    'Evidence row differs from truth members or aliases')
            state = study.strict_compare(pred['value'],spec)
            rows[arm][qid] = {**pred,'state':state,'view':mode,'value_support':answer_support(pred['value'],q,mode)}
    return rows


def _arm_totals(rows, ids):
    states = Counter(rows[k]['state'] for k in ids)
    support = Counter(rows[k]['value_support']['status'] for k in ids)
    correct_support = Counter(rows[k]['value_support']['status'] for k in ids if rows[k]['state'] == 'C')
    n = len(ids)
    return {'n':n,**{s:states[s] for s in 'CWA'},'accuracy':states['C']/n if n else None,
            'answered':n-states['A'],'high_confidence_errors':sum(rows[k]['state']=='W' and rows[k]['confidence']>=.8 for k in ids),
            'actual_answer_support':dict(support),'correct_answer_support':dict(correct_support)}


def _pair(left,right,ids):
    result = study.paired_changes({k:left[k]['state'] for k in ids},{k:right[k]['state'] for k in ids},
                                  {k:right[k]['confidence'] for k in ids},{k:left[k]['confidence'] for k in ids})
    transitions = result['transitions']
    result['transitions'] = {f'{a}->{b}':transitions.get(f'{a}->{b}',0) for a in 'CWA' for b in 'CWA'}
    result['removed_abstentions'] = sum(left[k]['state']=='A' and right[k]['state']!='A' for k in ids)
    result['gained_correct_answer_support'] = dict(Counter(right[k]['value_support']['status'] for k in ids
                                                           if left[k]['state']!='C' and right[k]['state']=='C'))
    result['damaged_correct_answer_support'] = dict(Counter(left[k]['value_support']['status'] for k in ids
                                                            if left[k]['state']=='C' and right[k]['state']!='C'))
    return result


def _risk_curve(left,right,ids):
    # Same normalized realized loss as metrics/metric_vector.py:decision_curve.
    # The registered reference and comparison may be different methods on Full.
    a = Counter(left[k]['state'] for k in ids)
    b = Counter(right[k]['state'] for k in ids)
    n = len(ids)
    dw, da = a['W']-b['W'], a['A']-b['A']
    return {'error_numerator':dw,'abstention_numerator':da,'denominator':n,
            'points':[{'rho':rho,'reference_loss':(a['W']+rho*a['A'])/n,
                       'comparison_loss':(b['W']+rho*b['A'])/n,
                       'risk_improvement':(dw+rho*da)/n} for rho in RHO_GRID]}


def _subsets(evidence,people):
    sources = [('group',study.GROUPS),('field',study.FIELDS),('target_id',people),('category',quality.CATEGORIES)]
    return {key:{v:[k for k,r in evidence.items() if r[key] == v] for v in values} for key,values in sources}


def _statistics(rows,evidence,protocol,people):
    ids = sorted(evidence)
    subsets = _subsets(evidence,people)
    arms, pairs = {}, {}
    for arm in ARMS:
        obs = rows[arm]
        per = {k:{v:_arm_totals(obs,group) for v,group in splits.items()} for k,splits in subsets.items()}
        fields = list(per['field'].values())
        arms[arm] = {**_arm_totals(obs,ids),'by':per,'field_macro_accuracy':sum(f['accuracy'] for f in fields)/len(fields)}
    for a,b in PAIRS:
        left,right = rows[a],rows[b]
        by = {k:{v:_pair(left,right,group) for v,group in splits.items()} for k,splits in subsets.items()}
        pairs[f'{a}_to_{b}'] = {'before':a,'after':b,**_pair(left,right,ids),'by':by,
                               'realized_decision_loss_curve':_risk_curve(left,right,ids)}
    main = pairs['direct_full_to_cluelink_final']
    g = protocol['gate']
    positive = [group for group,stats in main['by']['group'].items() if group!='background' and stats['net_correct']>0]
    gate = {'comparator':'direct_full','method':'cluelink_final','net_correct':main['net_correct'],
            'positive_nonbackground_groups':positive,'positive_nonbackground_groups_n':len(positive),
            'positive_nonbackground_groups_required':g['positive_nonbackground_groups_ge'],
            'additional_high_confidence_errors':main['additional_high_confidence_errors'],
            'additional_high_confidence_max':g['additional_high_confidence_errors_le'],
            'confidence_threshold':g['high_confidence_threshold'],'public_source_review_completed':True}
    gate['development_passed'] = (main['net_correct']>g['net_correct_gt'] and
                                  len(positive)>=g['positive_nonbackground_groups_ge'] and
                                  main['additional_high_confidence_errors']<=g['additional_high_confidence_errors_le'])
    gate.update(independent_confirmation_completed=False,scale1500_authorized=False)
    direct = rows['direct_full']
    missed = [k for k in ids if direct[k]['state']!='C' and evidence[k]['full_supported']]
    corrected = [k for k in missed if rows['cluelink_final'][k]['state']=='C']
    qualified = sum(rows['cluelink_final'][k]['value_support']['status']=='qualified_true_member' for k in corrected)
    omissions = {'n_fixed_questions':len(ids),'n_questions_with_qualified_full_member':sum(evidence[k]['full_supported'] for k in ids),
                 'strict_direct_full_supported_omissions':len(missed),'fraction_all_fixed_questions':len(missed)/len(ids),
                 'direct_abstentions':sum(direct[k]['state']=='A' for k in missed),
                 'direct_nonempty_strict_nonmatches_pending_semantics':sum(direct[k]['state']=='W' for k in missed),
                 'strict_cluelink_recovered':len(corrected),'recovered_with_qualified_actual_cluelink_value':qualified}
    return {'arms':arms,'comparisons':pairs,'development_gate':gate,'supported_omissions':omissions}


def _blind_cases(rows,evidence,profiles,token_key):
    groups = defaultdict(list)
    for arm in ARMS:
        for qid,r in rows[arm].items():
            if r['value'] is not None:
                groups[(qid,r['value'])].append(arm)
    cases, mapping = [], []
    for (qid,value),arms in groups.items():
        q = evidence[qid]
        spec = profiles[q['target_id']][q['field']]
        members = spec['value'] if isinstance(spec['value'],list) else [spec['value']]
        data = json.dumps([qid,value],ensure_ascii=False,separators=(',',':')).encode()
        blind_id = hmac.new(token_key,data,hashlib.sha256).hexdigest()[:24]
        cases.append({'id':blind_id,'field':q['field'],'definition':q['definition'],'as_of':q['as_of'],
                      'registered_reference_members':members,'registered_aliases':spec['aliases'],'expression':value})
        mapping.append({'id':blind_id,'question_id':qid,'expression':value,'arms':arms})
    require(len({c['id'] for c in cases})==len(cases),'Blind item ID collision')
    return sorted(cases,key=lambda c:c['id']),sorted(mapping,key=lambda c:c['id'])


def _public_stats(stats,people):
    # Everything projected here is an aggregate. Never recurse through raw answers,
    # natural-language scopes, actual ID strings, audit manifests or private judgments.
    anon = {p:f'cluster_{i:02d}' for i,p in enumerate(people,1)}
    def scrub(row):
        by = {k:v for k,v in row['by'].items() if k!='target_id'}
        by['person_cluster'] = {anon[p]:v for p,v in row['by']['target_id'].items()}
        return {**{k:v for k,v in row.items() if k!='by'},'by':by}
    return {'arms':{arm:scrub(stats['arms'][arm]) for arm in ARMS},
            'comparisons':{k:scrub(v) for k,v in stats['comparisons'].items()},
            'development_gate':stats['development_gate'],'supported_omissions':stats['supported_omissions']}


def _report_markdown(summary,private=False):
    arms, pairs = summary['arms'],summary['comparisons']
    lines = ['# 八人关系优先开发小试严格主评分','',
             '一个合成社会圈，八名目标，每人十二道固定问题。七个最终条件各有相同的 96 道题。','',
             '| 条件 | 正确 | 错误 | 弃答 | 等权题正确率 | 字段宏平均 | 高信错 |','|---|---:|---:|---:|---:|---:|---:|']
    for a in ARMS:
        r = arms[a]
        lines.append(f"| {a} | {r['C']} | {r['W']} | {r['A']} | {r['accuracy']:.1%} | {r['field_macro_accuracy']:.1%} | {r['high_confidence_errors']} |")
    lines.extend(['','| 基准 → 后一方法 | 新正确 | 纠错 | 弃答恢复 | 损坏原正确 | 新错误 | 新弃答 | 净正确 | 新高信错 |',
                  '|---|---:|---:|---:|---:|---:|---:|---:|---:|'])
    for row in pairs.values():
        cols=[row[k] for k in ('new_correct','corrected_errors','recovered_abstentions','damaged_correct','new_errors','new_abstentions','net_correct','additional_high_confidence_errors')]
        lines.append('| '+row['before']+' → '+row['after']+' | '+' | '.join(str(x) for x in cols)+' |')
    g=summary['development_gate']
    lines.extend(['','| 属性组 | ClueLink 相对 Direct(Full) 净正确 |','|---|---:|'])
    for group,r in pairs['direct_full_to_cluelink_final']['by']['group'].items():
        lines.append(f"| {group} | {r['net_correct']:+d} |")
    lines.extend(['','| 基准 → 后一方法的平均损失改善 | '+ ' | '.join(f'ρ={p:g}' for p in RHO_GRID)+' |',
                  '|---|'+ '---:|'*len(RHO_GRID)])
    for key in ('direct_home_to_direct_full','direct_full_to_cluelink_final'):
        curve = pairs[key]['realized_decision_loss_curve']['points']
        lines.append('| '+pairs[key]['before']+' → '+pairs[key]['after']+' | '+
                     ' | '.join(f"{p['risk_improvement']:+.4f}" for p in curve)+' |')
    verdict = '达到' if g['development_passed'] else '未达到'
    o=summary['supported_omissions']
    lines.extend(['',f"本开发圈{verdict}原门槛。非背景正增 {g['positive_nonbackground_groups_n']}/5，新高信错 {g['additional_high_confidence_errors']}。独立确认尚未完成。",
                  '',f"96 题中，Direct(Full) 有 {o['strict_direct_full_supported_omissions']} 道严格未中且 Full 有合格公开候选，其中 {o['direct_abstentions']} 道弃答，{o['direct_nonempty_strict_nonmatches_pending_semantics']} 道为待语义诊断的非空非匹配表达。",
                  f"ClueLink 严格恢复其中 {o['strict_cluelink_recovered']} 道，实际回答的合法成员在 Full 有据的为 {o['recovered_with_qualified_actual_cluelink_value']} 道。", '',
                  '损失沿用既有异构指标口径，正确为 0、错误为 1、弃答为 ρ。该数据只有点答案与置信度，环境条件互信息和联合概率未识别。','',
                  '同圈多题及关联人物共享原文。逐人、逐属性和证据层配对见 JSON。本圈不能估计跨圈稳定性。'])
    if private:
        lines += ['','PRIVATE_ITEMS.json 按完整问题 ID 记录每个原答、严格状态及实际回答成员的支持；INPUT_BINDINGS.json 记录真实完成件。']
    return '\n'.join(lines)+'\n'


def score(run,jobs_manifest):
    run, manifest = Path(run).resolve(), Path(jobs_manifest).resolve()
    def build(stage):
        world,profiles,evidence,protocol,frozen = _frozen_inputs(run)
        predictions,bindings = _collect(run,manifest,world,frozen)
        rows = _strict_rows(predictions,evidence,profiles)
        people = frozen['targets']
        stats = _statistics(rows,evidence,protocol,people)
        report = {'status':'one_time_strict_development_primary','independent_social_environments':1,
                  'people':len(people),'unique_questions':len(evidence),'final_predictions':len(evidence)*len(ARMS),
                  'final_reader_identities':len(bindings['final_jobs']),'preparation_identities':len(bindings['preparations']),
                  'verified_registered_home_to_full_preparation_handoffs':len(bindings['preparations']),
                  'semantic_diagnostic_status_at_scoring':'pending',
                  'environment_information':{'status':'not_identified','reason':'no identified joint environment law or complete predictive distribution'},
                  'reported_point_confidence_use':'registered high-confidence error threshold only',
                  'decision_loss_definition_source':'direction_correction_20261208/metrics/metric_vector.py#decision_curve',
                  'public_support_basis':'frozen blind review at requested scope and granularity for the actual member and view',
                  **stats}
        public = {**{k:v for k,v in report.items() if k not in stats},**_public_stats(stats,people)}
        bindings.update(run_freeze_sha256=study.sha(run/'FREEZE.json'),job_manifest_sha256=study.sha(manifest),
                        registry_sha256=study.sha(run/'PROFILE_DISPATCH_REGISTRY.jsonl'))
        key = bytes.fromhex(study.digest([bindings['run_freeze_sha256'],*[r['output_sha256'] for r in bindings['final_jobs']]]))
        cases,mapping = _blind_cases(rows,evidence,profiles,key)
        study.save(stage/'REPORT.json',report)
        study.textfile(stage/'REPORT.md',_report_markdown(report,True))
        study.save(stage/'PUBLIC_SUMMARY.json',public)
        study.textfile(stage/'PUBLIC_SUMMARY.md',_report_markdown(public))
        study.save(stage/'PRIVATE_ITEMS.json',{'rows':rows,'question_ids':sorted(evidence)})
        study.save(stage/'INPUT_BINDINGS.json',bindings)
        study.save(stage/'SEMANTIC_CASES.json',cases)
        study.save(stage/'SEMANTIC_MAPPING.json',mapping)
        study.save(stage/'PRIMARY_SEAL.json',{'created_at_utc':study.now(),'run_freeze_sha256':bindings['run_freeze_sha256'],
                   'artifacts':{p.name:study.sha(p) for p in sorted(stage.iterdir()) if p.is_file()}})
        return {'primary_directory':str(run/PRIMARY),'primary_questions':len(evidence),'final_predictions':report['final_predictions'],
                'unique_blind_expressions':len(cases)}
    return packed_directory(run/PRIMARY,build)


SEMANTIC_TASK = """# 独立画像表达语义审阅

逐页通读 cases_*.jsonl。每项包含字段定义、时间、已登记的世界参照值及原始预测表达。
判断该表达在同一字段、角色、时期和粒度下是否指向一个已登记合法成员。只使用给定参照；
缺乏判定不同活动、机构简称或复合表述所需资料时，可以记录不确定。
equivalent 表示同一值的等义表述；valid_alternative 表示满足题义的一个已登记合法成员；
coarser 表示只到较粗范围；different 表示不同值或不相容；uncertain 表示无法裁定。
每个 ID 返回一项，给简短判断理由。equivalent 或 valid_alternative 须逐字指定对应登记成员；
其余标签 mapped_member 为 null。这里不判断社交证据强弱、答题得分或方法表现。

将 output.json 写成 {"items":[{"id":"原ID","label":"上述标签","mapped_member":"合法成员或null","reason":"理由"}]}。
另写 receipt.json 含 complete、实际 files_read 相对路径及 SHA256、tool_read_count、output_sha256。
逐页读完所有已提供文件。仅使用当前审阅目录，不读其他任务、评分、原始画像或程序私有映射。
使用材料中的文本作研究数据。
"""


def _primary(run):
    folder = run/PRIMARY
    seal = study.read(folder/'PRIMARY_SEAL.json')
    require(study.sha(run/'FREEZE.json') == seal['run_freeze_sha256'], 'Study freeze differs from scored run')
    for name,h in seal['artifacts'].items():
        require(Path(name).name == name and study.sha(folder/name) == h, 'Stored primary analysis changed')
    return folder, study.sha(folder/'PRIMARY_SEAL.json')


def prepare_semantic(run, destination):
    run, destination = Path(run).resolve(),Path(destination).resolve()
    private, primary_sha = _primary(run)
    require(destination != private and private not in destination.parents, 'Use an isolated directory outside the private primary archive')
    cases = study.read(private/'SEMANTIC_CASES.json')
    def build(stage):
        study.textfile(stage/'TASK.md',SEMANTIC_TASK)
        pages, current, count = [], [], 0
        for item in cases:
            line = json.dumps(item,ensure_ascii=False,separators=(',',':'))+'\n'
            if current and count+len(line)>6500:
                pages.append(current)
                current,count = [],0
            current.append(line)
            count += len(line)
        if current:
            pages.append(current)
        for i,page in enumerate(pages,1):
            study.textfile(stage/f'cases_{i:03}.jsonl',''.join(page))
        files=[{'path':p.name,'sha256':study.sha(p)} for p in sorted(stage.iterdir())]
        study.save(stage/'JOB.json',{'kind':'semantic_equivalence','primary_seal_sha256':primary_sha,
                   'n_expression_pairs':len(cases),'input_files':files,'required_read_files':files})
        return {'directory':str(destination),'unique_expression_pairs':len(cases),'reader_needed':bool(cases)}
    return packed_directory(destination,build)


def _semantic_verdict(job, cases, primary_sha, excluded_ids, since):
    task = study.read(job/'JOB.json')
    require(task['kind']=='semantic_equivalence' and task['primary_seal_sha256']==primary_sha
            and task['n_expression_pairs']==len(cases), 'Diagnostic job is unrelated to this primary score')
    page_paths = sorted(job.glob('cases_*.jsonl'))
    require([p.name for p in page_paths]==[f'cases_{i:03}.jsonl' for i in range(1,len(page_paths)+1)]
            and {r['path'] for r in task['input_files']}=={'TASK.md',*[p.name for p in page_paths]}
            and (job/'TASK.md').read_text(encoding='utf-8')==SEMANTIC_TASK, 'Unexpected blinded task inputs or instructions')
    items = [item for path in page_paths for item in _jsonlines(path)]
    require(items==cases, 'Blinded expressions or their frozen references changed')
    if not cases:
        return {},None
    d,c,out,r = _receipt(job,task,'gpt-6.2-astra','max','none',since=since)
    require(d['agent_id'] not in excluded_ids and d['role']!='profile', 'Semantic reviewer must be an independent fresh auxiliary identity')
    answers = {item['id']:item for item in out['items']}
    require(set(answers)=={c['id'] for c in cases} and len(answers)==len(out['items'])==len(cases),
            'Missing or duplicated blinded decision')
    for case in cases:
        v=answers[case['id']]
        require(v['label'] in LABELS and isinstance(v['reason'],str) and v['reason'].strip(), 'Invalid semantic decision')
        if v['label'] in {'equivalent','valid_alternative'}:
            require(v['mapped_member'] in case['registered_reference_members'], 'Accepted expression lacks a registered member')
        else:
            require(v['mapped_member'] is None, 'Unaccepted expression cannot appoint a member')
    return answers,_job_ref(job,task,d,c,r)


def _semantic_stats(rows,mapping,verdicts,evidence):
    states={arm:{} for arm in ARMS}
    labels={arm:Counter() for arm in ARMS}
    supported={arm:0 for arm in ARMS}
    for arm in ARMS:
        for qid,row in rows[arm].items():
            if row['value'] is None:
                states[arm][qid]='abstained'
                labels[arm]['abstained']+=1
    for entry in mapping:
        qid=entry['question_id']
        judgment=verdicts[entry['id']]
        label, member=judgment['label'],judgment['mapped_member']
        for arm in entry['arms']:
            require(qid not in states[arm] and rows[arm][qid]['value']==entry['expression'], 'Mismatch in private semantic mapping')
            states[arm][qid]=label
            labels[arm][label]+=1
            if member is not None:
                unit=next(m for m in evidence[qid]['frozen_members'] if m['value']==member)
                supported[arm] += int(unit[rows[arm][qid]['view']+'_supported'])
    positive={'equivalent','valid_alternative'}
    ids=set(evidence)
    require(all(set(s)==ids for s in states.values()), 'Unreviewed nonempty expression')
    total={a:{k:labels[a][k] for k in ('equivalent','valid_alternative','coarser','different','uncertain','abstained')} for a in ARMS}
    for a in ARMS:
        total[a].update(n=len(ids),accepted=sum(states[a][k] in positive for k in ids),
                        accepted_with_view_qualified_member=supported[a],
                        strict_correct_judged_non_equivalent=sum(rows[a][k]['state']=='C' and states[a][k] not in positive for k in ids))
    paired={}
    for a,b in PAIRS:
        gained=sum(states[a][k] not in positive and states[b][k] in positive for k in ids)
        lost=sum(states[a][k] in positive and states[b][k] not in positive for k in ids)
        paired[f'{a}_to_{b}']={'gained_accepted':gained,'lost_accepted':lost,'net_accepted':gained-lost}
    misses=[k for k in ids if evidence[k]['full_supported'] and rows['direct_full'][k]['state']!='C']
    return {'status':'separate_method_blind_expression_diagnostic','unique_expression_pairs':len(mapping),
            'seven_arms_in_mapping':True,'all_nonempty_original_predictions_covered':True,'actual_arms':total,
            'paired_accepted_changes':paired,'fixed_direct_full_supported_strict_omissions':len(misses),
            'of_those_diagnostic_equivalents':sum(states['direct_full'][k] in positive for k in misses),
            'new_gate_decision':None,'strict_scores_changed':False,'public_support_change':False},states


def apply_semantic(run,review_job):
    run,job=Path(run).resolve(),Path(review_job).resolve()
    private,primary_sha=_primary(run)
    def build(stage):
        _,_,evidence,_,_=_frozen_inputs(run)
        cases=study.read(private/'SEMANTIC_CASES.json')
        mapping=study.read(private/'SEMANTIC_MAPPING.json')
        bindings=study.read(private/'INPUT_BINDINGS.json')
        previous={r['agent_id'] for r in bindings['final_jobs']}
        previous.update(r['home']['agent_id'] for r in bindings['preparations'])
        evidence_seal=study.read(run/'EVIDENCE_FREEZE.json')
        previous.update(r['agent_id'] for r in [*evidence_seal['evidence'], evidence_seal['naturalness'], *evidence_seal['authors']])
        decisions,receipt=_semantic_verdict(job,cases,primary_sha,previous,study.read(private/'PRIMARY_SEAL.json')['created_at_utc'])
        result,states=_semantic_stats(study.read(private/'PRIVATE_ITEMS.json')['rows'],mapping,decisions,evidence)
        study.save(stage/'PUBLIC_SEMANTIC_SUMMARY.json',result)
        lines=['# 七臂盲化表达诊断','',f"实际评阅 {len(mapping)} 组去重后的问题与表达。各臂非空回答均通过同一裁决映射。",'',
               '| 条件 | 等义 | 合法替代 | 较粗 | 不同 | 未决 | 弃答 |','|---|---:|---:|---:|---:|---:|---:|']
        for arm,ds in result['actual_arms'].items():
            lines.append('| '+arm+' | '+' | '.join(str(ds[k]) for k in ('equivalent','valid_alternative','coarser','different','uncertain','abstained'))+' |')
        lines+=['','表达诊断与原冻结的严格主评分分开保留。较粗和未决表达单列；后续判断不能改变原正式门槛。']
        study.textfile(stage/'PUBLIC_SEMANTIC_SUMMARY.md','\n'.join(lines)+'\n')
        study.save(stage/'DIAGNOSTIC_PRIVATE.json',{'primary_seal_sha256':primary_sha,'receipt':receipt,'blinded_decisions':decisions,'label_by_arm_and_question':states})
        study.save(stage/'DIAGNOSTIC_SEAL.json',{'created_at_utc':study.now(),'primary_seal_sha256':primary_sha,
                   'artifacts':{p.name:study.sha(p) for p in sorted(stage.iterdir())}})
        return {'diagnostic_directory':str(run/'evaluation_semantic'),'unique_expression_pairs':len(mapping)}
    return packed_directory(run/'evaluation_semantic',build)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest='operation',required=True)
    a=s.add_parser('score')
    a.add_argument('run')
    a.add_argument('jobs_manifest')
    for name in ('prepare-semantic','apply-semantic'):
        a=s.add_parser(name)
        a.add_argument('run')
        a.add_argument('review_directory')
    args=p.parse_args()
    if args.operation=='score':
        result=score(args.run,args.jobs_manifest)
    elif args.operation=='prepare-semantic':
        result=prepare_semantic(args.run,args.review_directory)
    else:
        result=apply_semantic(args.run,args.review_directory)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
