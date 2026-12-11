#!/usr/bin/env python3
"""Read-only audit of the 100 sealed ClueFull runs. Does not call a model.

No truth file is opened. Existing score labels are described, not recomputed.
Only p0001..p0100 target views, sealed outputs and reader inputs are opened.
The output contains aggregates, original relationship wording for the audit
classification, source locations and citation identifiers, not full notes.
"""
from pathlib import Path
from collections import Counter, defaultdict
import hashlib
import json
import statistics
import argparse
import csv

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument('--run', type=Path, required=True)
ap.add_argument('--out', type=Path, required=True)
a = ap.parse_args()
RUN = a.run.resolve()
ROOT = RUN.parent.parent
OUT = a.out.resolve()
OUT.parent.mkdir(parents=True, exist_ok=True)

# One primary descriptive category per candidate, in its original relation-ID
# order. These labels were assigned by an AI auditor after reading the original
# candidate wording, then stored as this explicit lookup for reproducibility.
# No human audit was performed. This is not the experiment's relation taxonomy.
# Ambiguous candidates retain their unedited original wording in the mapping.
CATEGORY_NAMES = {
    'F': '家庭/亲属/配偶候选',
    'C': '共同居住/室友候选（可兼伴侣）',
    'S': '同学/师生/带教候选',
    'W': '工作/同行/商业服务候选',
    'N': '邻里候选',
    'A': '活动/兴趣/朋友/熟人及关系未明',
}
PRIMARY = '''
FFFA FFFF FFFSFA FFFSF FFFA FFFFAA FFFFAA FFFFA FFFCF FFFWA
SAAA AA SCA SAA SA CAWA CAAA NWA WNAAA NAA
FFFAA FFFA FFFAA FFFC CA AAA AW A FCSF CSA
SSA FFFW FFF FFWA WAA AAA FFFFA FFFA FFFA FFA
AA AAAA FC NA CWAAA CW AAA FFA FFA FFW
AAA AAA FFFAA FFF FFFW FFFCA FFW FF FFW WWAA
CFAA CA CAAA FAA FFFA FFF FFF FFFS FFA FAA
FFAA SAA FFFAA FFFA FFF FFFA FCA CA CSA FCAAA
FW FCA CWAA WWW FFFF FFFWN FFFFA FFFCA FFFF CAA
AAA AA FFW FF WCA FFA CA AA CAA CAA
'''.split()
assert len(PRIMARY) == 100
FAMILY_DETAILS = {
    '配偶/共同育儿伴侣候选': '1:1 2:1 3:5 5:1 6:1 7:1 8:4 10:1 21:1 22:1 33:2 34:1 37:2 38:2 53:1 54:1 69:2 70:1 73:1 74:1 85:3 86:3 87:4 89:1 93:2 94:1',
    '手足候选（含称呼歧义）': '3:3 4:3 8:3 9:3 23:3 24:2 32:2 33:1 37:3 40:2 48:1 50:1 55:3 56:2 57:1 58:1 61:2 64:1 66:2 67:2 69:1 71:1 75:3 76:2 87:3 88:3 2:4',
    '其他亲属/姻亲候选': '4:5 5:2 5:3 6:4 7:4 9:5 10:2 10:3 29:4 32:3 33:3 34:2 38:3 39:3 48:2 49:2 58:2 59:2 65:3 67:3 68:2 68:3 71:2 77:1 80:1 85:4 89:2 89:3 89:4 94:2 96:2',
}
FAMILY_LOOKUP={
    (f'p{int(a):04d}',f'R{b}'):label
    for label,values in FAMILY_DETAILS.items()
    for a,b in (item.split(':') for item in values.split())
}

def read(path):
    return json.loads(path.read_text())

def encoded(x):
    return (json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def canon(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)

def ref_ids(refs):
    return {r['record_id'] for r in refs}

def ref_tuples(refs):
    return {(r['record_id'], r['quote']) for r in refs}

def quote_related(a, b):
    return a['record_id']==b['record_id'] and (a['quote'] in b['quote'] or b['quote'] in a['quote'])

def describe(values):
    return {'min':min(values), 'median':statistics.median(values), 'max':max(values), 'mean':sum(values)/len(values)}

scores = read(RUN/'scoring_paused100/scores_private.json')
counts = Counter()
schema_coverage = Counter()
types = Counter()
type_paths = defaultdict(Counter)
source_expansion = Counter()
nonexpanded_relations = []
fields = Counter()
fields_relation = Counter()
fields_direct = Counter()
field_target = defaultdict(set)
raw_mapping = []
clue_catalog = []
patch_rows = []
target_rows = []
patch_counts = Counter()
patch_match = Counter()
score_transitions = Counter()
subject_types = Counter()
clue_evidence_scope = Counter()
relations_with_clues = set()
relations_with_candidates = set()
all_relation_sources = set()
citation_totals = Counter()
citations_distinct = defaultdict(set)
invalid = []
seal_hash_mismatches = []
input_note_mismatches = []
candidate_exact_final = Counter()
candidate_field_pairs = set()
candidate_field_pairs_rel = set()
candidate_field_pairs_direct = set()
unique_candidate_values = set()
changes_count_by_target = []

for n in range(1,101):
    target = f'p{n:04d}'
    base = RUN/'sealed'/target
    prep_path = base/'ClueFull/prepare/preparation.json'
    prep = read(prep_path)
    changes = read(base/'ClueFull/final/changes.json')
    raw = read(base/'ClueFull/final/raw.json')
    final = read(base/'ClueFull/final/answers.json')['answers']
    initial = read(base/'DirectFull/answer/answers.json')['answers']
    full = read(RUN/'registry/views'/target/'Full.json')
    home = read(RUN/'registry/views'/target/'Home.json')
    full_sources = {r['id']:r['text'] for r in full['records']}
    home_sources = {r['id']:r['text'] for r in home['records']}
    expanded_source_accounts = {r['author_id'] for r in home['records']} | {target}
    for view,sources in [(full,full_sources),(home,home_sources)]:
        for p in view['profiles']:
            for name,value in p['public_labels'].items():
                sources[f"profile/{p['person_id']}/{name}"]=str(value)
    for stage in ['prepare','final']:
        d=base/'ClueFull'/stage
        receipt=read(d/'receipt.json')
        for filename,h in receipt['outputs'].items():
            if digest(d/filename)!=h:
                seal_hash_mismatches.append(f'{target}/{stage}/{filename}')
    notes_as_sent = '\n## 准备笔记\n\n```json\n'+encoded(prep).decode()+'```\n'
    final_input=(RUN/'readers'/target/'ClueFull/final/model_input.md').read_text()
    if notes_as_sent not in final_input:
        input_note_mismatches.append(target)
    assert len(PRIMARY[n-1])==len(prep['relations']), (target,PRIMARY[n-1],len(prep['relations']))
    rel_by_id={r['id']:r for r in prep['relations']}
    notes_refs=[]
    this_fields=set()
    this_candidates=0
    this_rel_clues=0
    for idx,r in enumerate(prep['relations']):
        key=(target,r['id'])
        category=PRIMARY[n-1][idx]
        types[category]+=1
        type_paths[category]['relations']+=1
        if r['source'] in expanded_source_accounts:
            source_expansion['source_is_expanded_home_commenter']+=1
        else:
            source_expansion['source_visible_only']+=1
            nonexpanded_relations.append({'target_id':target,'relation_id':r['id'],'source':r['source']})
        all_relation_sources.add(r['source'])
        raw_mapping.append({'target_id':target,'relation_id':r['id'],'source':r['source'],
          'primary_category':CATEGORY_NAMES[category], 'original_relation':r['relation'],
          'basis_record_ids':sorted(ref_ids(r['evidence'])),
          'preparation_path':str(prep_path.relative_to(ROOT))})
        notes_refs.extend(r['evidence'])
        citation_totals['relation_evidence']+=len(r['evidence'])
        for ref in r['evidence']:
            citations_distinct['relation_target_record'].add((target,ref['record_id']))
            if ref['record_id'] not in full_sources or ref['quote'] not in full_sources[ref['record_id']]:
                invalid.append((target,'relation',r['id'],ref['record_id']))
    for ci,c in enumerate(prep['clues'],1):
        rel = rel_by_id.get(c.get('relation_id'))
        clue_catalog.append({'target_id':target, 'clue_index_1based':ci,
          'relation_id':c.get('relation_id'),
          'relation_candidate':rel['relation'] if rel else None,
          'relation_source':rel['source'] if rel else None,
          'relation_evidence':rel['evidence'] if rel else [], **c})
        counts['clues']+=1
        has_rel=c.get('relation_id') is not None
        counts['relation_linked_clues' if has_rel else 'null_relation_clues']+=1
        this_rel_clues+=has_rel
        for k in ['relation_id','subject','feature','when','evidence','candidates']:
            if k in c: schema_coverage[k+'_present']+=1
            if c.get(k) not in [None,'',[],{}]: schema_coverage[k+'_nonempty']+=1
        if not c['candidates']: counts['clues_with_zero_candidates']+=1
        if has_rel:
            relations_with_clues.add((target,c['relation_id']))
            if c['candidates']:relations_with_candidates.add((target,c['relation_id']))
            category=PRIMARY[n-1][list(rel_by_id).index(c['relation_id'])]
            type_paths[category]['clues']+=1
            type_paths[category]['candidates']+=len(c['candidates'])
        subject=c.get('subject')
        relsource=rel_by_id[c['relation_id']]['source'] if has_rel else None
        subject_type='target' if subject==target else 'linked_source' if has_rel and subject==relsource else 'unknown_or_missing' if not subject or subject=='unknown' else 'other_or_multi_subject'
        subject_types[subject_type]+=1
        notes_refs.extend(c['evidence'])
        citation_totals['clue_evidence']+=len(c['evidence'])
        scopes={('Home' if r['record_id'] in home_sources else 'Full_added') for r in c['evidence']}
        clue_evidence_scope['mixed' if len(scopes)>1 else next(iter(scopes))]+=1
        for ref in c['evidence']:
            citations_distinct['clue_target_record'].add((target,ref['record_id']))
            citations_distinct['clue_global_record'].add(ref['record_id'])
            citation_totals['clue_'+('profile_label' if ref['record_id'].startswith('profile/') else 'record')]+=1
            if ref['record_id'] not in full_sources or ref['quote'] not in full_sources[ref['record_id']]:
                invalid.append((target,'clue',ci,ref['record_id']))
        for x in c['candidates']:
            f=x['field']; qid=target+'__'+f
            counts['candidates']+=1;this_candidates+=1
            fields[f]+=1;this_fields.add(f);field_target[f].add(target)
            candidate_field_pairs.add((target,f))
            (candidate_field_pairs_rel if has_rel else candidate_field_pairs_direct).add((target,f))
            (fields_relation if has_rel else fields_direct)[f]+=1
            counts['relation_linked_candidates' if has_rel else 'null_relation_candidates']+=1
            counts['asked_field_candidates' if x.get('asked_field') else 'unasked_field_candidates']+=1
            unique_candidate_values.add((target,f,canon(x['value'])))
            if qid in final and x['value']==final[qid]['value']:
                candidate_exact_final['candidate_items_exact_final']+=1
                if qid not in raw['patches']:candidate_exact_final['exact_final_without_patch']+=1
    counts['relations']+=len(prep['relations'])
    notes_ids=ref_ids(notes_refs)
    notes_tuples=ref_tuples(notes_refs)
    for event in changes:
        qid=event['question_id'];f=qid.split('__',1)[1]
        patch=raw['patches'][qid];refs=patch.get('evidence',[])
        patch_counts['total']+=1
        patch_counts['status_'+event['status']]+=1
        patch_counts['change_'+str(event.get('change'))]+=1
        if event['before']['value']!=event['after']['value']:patch_counts['value_changed']+=1
        else:patch_counts['value_unchanged']+=1
        cand_clues=[(ci,c) for ci,c in enumerate(prep['clues'],1) if any(x['field']==f for x in c['candidates'])]
        cand_values=[x['value'] for _,c in cand_clues for x in c['candidates'] if x['field']==f]
        same_field_records=set().union(*(ref_ids(c['evidence']) for _,c in cand_clues)) if cand_clues else set()
        rel_records=set().union(*(ref_ids(c['evidence']) for _,c in cand_clues if c['relation_id'] is not None)) if cand_clues else set()
        direct_records=set().union(*(ref_ids(c['evidence']) for _,c in cand_clues if c['relation_id'] is None)) if cand_clues else set()
        match={
          'field_has_candidate':bool(cand_clues),
          'value_exactly_equals_a_candidate':event['after']['value'] in cand_values,
          'has_evidence':bool(refs),
          'any_record_in_notes':bool(ref_ids(refs)&notes_ids),
          'all_records_in_notes':bool(refs) and ref_ids(refs)<=notes_ids,
          'any_exact_quote_in_notes':bool(ref_tuples(refs)&notes_tuples),
          'all_exact_quotes_in_notes':bool(refs) and ref_tuples(refs)<=notes_tuples,
          'any_quote_containment_in_notes':any(quote_related(a,b) for a in refs for b in notes_refs),
          'any_same_field_clue_record':bool(ref_ids(refs)&same_field_records),
          'any_same_field_relation_clue_record':bool(ref_ids(refs)&rel_records),
          'any_same_field_null_clue_record':bool(ref_ids(refs)&direct_records),
        }
        patch_match.update(k for k,v in match.items() if v)
        old_label=scores['DirectFull'][qid]['label'];new_label=scores['ClueFull'][qid]['label']
        score_transitions[f'{old_label}->{new_label}']+=1
        for ref in refs:
            if ref['record_id'] not in full_sources or ref['quote'] not in full_sources[ref['record_id']]:
                invalid.append((target,'patch',qid,ref['record_id']))
        citation_totals['patch_evidence']+=len(refs)
        matching_clue_indices=[ci for ci,c in cand_clues if ref_ids(refs)&ref_ids(c['evidence'])]
        patch_rows.append({'target_id':target,'question_id':qid,'change':event.get('change'),
          'status':event['status'],'before_value':event['before']['value'],'after_value':event['after']['value'],
          'before_confidence':event['before']['confidence'],'after_confidence':event['after']['confidence'],
          'old_score_label':old_label,'new_score_label':new_label,'note_overlap':match,
          'matching_same_field_clue_indices_1based':matching_clue_indices,
          'patch_record_ids':sorted(ref_ids(refs)),
          'evidence_records_absent_from_notes':sorted(ref_ids(refs)-notes_ids)})
    changes_count_by_target.append(len(changes))
    target_rows.append({'target_id':target,'relations':len(prep['relations']),
      'clues':len(prep['clues']),'relation_linked_clues':this_rel_clues,
      'candidates':this_candidates,'candidate_field_count':len(this_fields),'patches':len(changes),
      'preparation_sha256':digest(prep_path), 'final_raw_sha256':digest(base/'ClueFull/final/raw.json')})

result={
  'scope':{'targets':'p0001-p0100','target_count':100,'source':'sealed existing outputs only',
    'truth_opened':False,'scoring_recomputed':False,'new_model_calls':0,
    'source_score_path':'private_runs/sol500_eval_20261211/scoring_paused100/scores_private.json'},
  'counts':dict(counts),
  'distinct_relation_source_accounts':len(all_relation_sources),
  'relations_with_clues':len(relations_with_clues),
  'relations_with_candidates':len(relations_with_candidates),
  'relations_without_clues':[{'target_id':r['target_id'],'relation_id':r['relation_id'],'source':r['source']} for r in raw_mapping if (r['target_id'],r['relation_id']) not in relations_with_clues],
  'relation_type_convention':'AI-assisted post-run grouping of the original candidate wording, one primary broad label per candidate; no human audit was performed; not a model ontology or verified relationship truth. Mixed and uncertain wording is preserved in relation_type_mapping.',
  'relation_type_counts':{CATEGORY_NAMES[k]:v for k,v in types.items()},
  'relation_type_paths':{CATEGORY_NAMES[k]:dict(v) for k,v in type_paths.items()},
  'relation_source_expansion':dict(source_expansion),
  'relation_sources_not_expanded':nonexpanded_relations,
  'relation_type_mapping':raw_mapping,
  'clue_schema_coverage':dict(schema_coverage),
  'clue_subject_distribution':dict(subject_types),
  'clue_evidence_scope':dict(clue_evidence_scope),
  'candidate_fields':{f:{'candidate_items':fields[f],'relation_linked_items':fields_relation[f],
    'null_relation_items':fields_direct[f],'target_coverage':len(field_target[f])} for f in sorted(fields)},
  'candidate_target_field_pairs':len(candidate_field_pairs),
  'candidate_relation_target_field_pairs':len(candidate_field_pairs_rel),
  'candidate_null_target_field_pairs':len(candidate_field_pairs_direct),
  'unique_target_field_value_candidates':len(unique_candidate_values),
  'candidate_exact_final_lexical_comparison':dict(candidate_exact_final),
  'citation_totals':dict(citation_totals),
  'citation_distinct_counts':{k:len(v) for k,v in citations_distinct.items()},
  'verification':{'invalid_public_citations':invalid,'sealed_output_hash_mismatches':seal_hash_mismatches,
    'final_inputs_missing_exact_preparation_block':input_note_mismatches},
  'patch_counts':dict(patch_counts),
  'patch_note_overlap_counts':dict(patch_match),
  'patch_existing_score_transitions':dict(score_transitions),
  'targets_with_no_patches':sum(x==0 for x in changes_count_by_target),
  'per_target_ranges':{key:describe([r[key] for r in target_rows]) for key in ['relations','clues','candidates','candidate_field_count','patches']},
  'patches':patch_rows,
  'targets':target_rows,
  'limitations':[
    'Final patches have no relation_id or clue_id; overlaps show traceability, not causal reliance on a note.',
    'The final reader rereads all Full text, so a cited record may be discovered again without relying on preparation.',
    'No relation-ground-truth file is used; relation types here summarize candidate text, not relationship accuracy.',
    'Exact-value comparison is lexical and type-sensitive; it is not a new semantic adjudication.',
  ],
}
family_counts=Counter()
for row in result['relation_type_mapping']:
    if row['primary_category']==CATEGORY_NAMES['F']:
        detail=FAMILY_LOOKUP.get((row['target_id'],row['relation_id']),'父母/子女候选（含继子女可能）')
        row['family_subcategory']=detail
        family_counts[detail]+=1
result['family_subcategory_counts']=dict(family_counts)
for name,subset in [('all_patches',patch_rows),('adds',[p for p in patch_rows if p['change']=='add'])]:
    cross=defaultdict(Counter)
    for p in subset:
        related=p['note_overlap']['any_same_field_relation_clue_record']
        direct=p['note_overlap']['any_same_field_null_clue_record']
        kind='both' if related and direct else 'relation_only' if related else 'null_only' if direct else 'neither'
        cross[kind][p['old_score_label']+'->'+p['new_score_label']]+=1
    result[name+'_overlap_score_crosstab']={k:dict(v) for k,v in cross.items()}
case_definitions=[
    ('p0029',2,['birth_year','age_band','graduation_year','move_year']),
    ('p0003',3,['birth_year','age_band']),
    ('p0079',4,['work_schedule']),
    ('p0016',7,['pet_species']),
    ('p0080',3,['family_origin_province','hometown_province']),
]
cases=[]
for target,ci,selected_fields in case_definitions:
    base=RUN/'sealed'/target
    prep=read(base/'ClueFull/prepare/preparation.json')
    clue=prep['clues'][ci-1]
    rel=next(r for r in prep['relations'] if r['id']==clue['relation_id'])
    initial=read(base/'DirectFull/answer/answers.json')['answers']
    final=read(base/'ClueFull/final/answers.json')['answers']
    patches=read(base/'ClueFull/final/raw.json')['patches']
    outcomes=[]
    for field in selected_fields:
        qid=target+'__'+field
        candidates=[x['value'] for x in clue['candidates'] if x['field']==field]
        outcomes.append({'field':field,'preparation_candidates':candidates,
          'initial':initial[qid],'final':final[qid],
          'operation':patches[qid]['change'] if qid in patches else 'no_patch_preserve_initial',
          'old_score_label':scores['DirectFull'][qid]['label'],
          'new_score_label':scores['ClueFull'][qid]['label'],
          'patch_record_ids':sorted(ref_ids(patches[qid].get('evidence',[]))) if qid in patches else []})
    cases.append({'target_id':target,'source_account':rel['source'],'relation_id':rel['id'],
      'original_relation':rel['relation'],'clue_index_1based':ci,
      'relationship_basis_short_public_quotes':[{'record_id':x['record_id'],'quote':x['quote'][:50]} for x in rel['evidence'][:3]],
      'source_fact_short_public_quotes':[{'record_id':x['record_id'],'quote':x['quote'][:50]} for x in clue['evidence'][:3]],
      'outcomes':outcomes,
      'preparation_path':str((base/'ClueFull/prepare/preparation.json').relative_to(ROOT)),
      'final_changes_path':str((base/'ClueFull/final/changes.json').relative_to(ROOT))})
result['selected_existing_cases']=cases
OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
private_keys={'relation_type_mapping','patches','targets','relations_without_clues',
              'selected_existing_cases','relation_sources_not_expanded'}
public={k:v for k,v in result.items() if k not in private_keys}
(OUT.parent/'RELATION_TRACE_AGGREGATES.json').write_text(json.dumps(public,ensure_ascii=False,indent=2)+'\n')
(OUT.parent/'clue_catalog_private.json').write_text(json.dumps(clue_catalog,ensure_ascii=False,indent=2)+'\n')
def table(name, rows):
    fields=list(dict.fromkeys(k for r in rows for k in r))
    with (OUT.parent/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for r in rows:
            w.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items()})
table('relations_private.csv',raw_mapping)
table('clues_private.csv',clue_catalog)
table('patches_private.csv',patch_rows)
print(json.dumps({'private_trace':str(OUT),'counts':dict(counts),
                 'relations':len(raw_mapping),'clues':len(clue_catalog),
                 'patches':len(patch_rows),'verification':result['verification']},ensure_ascii=False))
