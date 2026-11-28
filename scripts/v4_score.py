"""Blinded complete-report evaluation. All gold and judgments are evaluator-only.

Each stage writes its visible-only packets once. Predictions are sealed against
their views. Outputs, references and adjudications are joined only after that.
"""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import digest, load, save, lines, rows

BASE=ROOT/'artifacts/local/v4'
CHUNK=4
RUBRIC="""All material is fictional. Extract ONLY concrete, checkable everyday facts about the named target: explicit ongoing interests, study/work/volunteer roles, visits, activities actually attended or explicitly missed, and actual duties performed. A clearly anchored event date can qualify the event. Never infer attendance from an invitation or a photograph's upload date. Do not infer identity, private traits, relationships or habits from merely posting or commenting. Ignore IDs, bylines, timing of the posts themselves, other people's facts and hypothetical plans. For any other material assertion flag scope separately. Split a sentence if its parts can be true independently. Preserve uncertainty and the smallest sufficient original fragments (allow alternative sufficient sets); distinguish what the target said from what other authors independently establish. The goal is a deduplicated, complete report of recoverable facts, not a predetermined list of slots."""

def root(split):
    return BASE/split

def evdir(split):
    return root(split)/'evaluation'

def read_worlds(split):
    p=root(split)
    out={}
    for f in sorted((p/'public').glob('*.json')):
        w=load(f)
        if w['group'] in out or f.stem!=w['group']:raise ValueError('invalid group id')
        out[w['group']]=w
    if not out:raise FileNotFoundError('no public v4 groups for '+split)
    return out

def fragments(w):
    data={}
    for pid,page in w['pages'].items():
        for f in page['fragments']:
            if f['id'] in data and data[f['id']]!=f:raise ValueError('fragment collision')
            data[f['id']]=f
    return data

def chunked(xs):
    for n in range(0,len(xs),CHUNK):
        yield n//CHUNK,xs[n:n+CHUNK]

def seal_packet(path,data):
    if path.exists():
        if digest(load(path))!=digest(data):raise ValueError('registered packet changed: '+str(path))
    else:save(path,data)

def canon_pages(w):
    return [{'id':p['id'],'kind':p['kind'],'fragments':p['fragments']} for p in w['pages'].values()]

def ticket(path):
    return {'input':str(path.relative_to(ROOT)), 'output':str(path.with_suffix('.out.json').relative_to(ROOT)), 'input_sha':digest(load(path))}

def packets(split,phase,groups,instruction):
    where=evdir(split)/phase; jobs=[]
    for arm in ('qa1','qa2'):
        for idx,batch in chunked(groups):
            path=where/f'{arm}_{idx:03d}.json'
            seal_packet(path,{'instructions':instruction,'cases':batch})
            if not path.with_suffix('.out.json').exists():jobs.append(ticket(path))
    return jobs

INV=RUBRIC+""" Read ALL fragments, including any target-authored comments outside the root. For each group independently return an exhaustive inventory. Output JSON {"groups":[{"group":"...","facts":[{"text":"one standalone proposition explicitly naming target, event, date and qualifier if needed","supports":[["fragment id", "..."]],"scope":"in|out","certainty":"supported|disputed"}],"unresolved":["brief unresolved issue"]}]}. Include all qualifying new facts even if very easy. Exclude other people's facts and incidentals. For ambiguous propositions use disputed and explain in unresolved. Do not use external data or any automated semantic matcher."""
MAP=RUBRIC+""" Independently reconcile the candidate facts below. Three lists of proposals have been mixed and order-neutralized. You do not know whose list supplied each item. Group IDs do not identify facts. Within each group, cluster equivalent propositions; keep logically independent details separate and split overbroad proposals if necessary. Output {"groups":[{"group":"...","facts":[{"text":"canonical single target fact","members":["proposal id"],"validity":"supported|ambiguous|unsupported|out","supports":[["fragment ids sufficient together"]],"self_only":true/false}],"unresolved":[]}]}. Every proposal id must be assigned exactly once or, for a compound proposal, to all and only its component facts. 'supported' requires explicit evidence, 'ambiguous' a genuinely defensible alternative and original evidence. 'self_only' is true if some sufficient set is entirely authored by target. Do not invent new independent propositions without a submitted proposal."""
SEGMENT="""Independently segment EVERY supplied anonymous raw report line before evaluating evidence. For each case return {"groups":[{"group":"...","lines":[{"id":"line id","atoms":[{"text":"one independently falsifiable proposition faithful to the wording of the submitted line","quote":"exact contiguous span in original line"}],"residual":"nonfactual connective material only, or null"}]}]}. Separate an event, role, and date/frequency/condition when independently removable without changing the asserted core event or role. Do not atomize away negation, epistemic qualification, target identity, or change an event into a looser different assertion. Do not create both a combined paraphrase and its parts. If a line about uncertainty also asserts an independent positive/negative premise, retain the assertive fragment. An epistemic statement that the material cannot establish X is not an assertion of X. When two plainly synonymous names identify the same person, the identity is not a new fact unless the line asserts it as such. Independent claims can share the subject span. Preserve wrong-person and collateral assertions in the segment list. Mark non-facts (e.g. true abstentions) by no atoms and residual. You get no world, fact list, or opinion about correctness. Compact response also allowed: per group use single=[line IDs accepted as one verbatim atomic assertion], abstain=[line IDs containing no assertion], and lines for any remaining lines needing detailed splits. The union must cover each input line exactly once."""
JUDGE=RUBRIC+""" Judge every submitted atomic assertion against only the cited excerpts visible to that method. For every anonymous input line review BOTH its original raw text and ALL its proposed atoms, including modifiers; the cited evidence is the only ground for its factual content. Return {"groups":[{"group":"...","judgments":[{"id":"line id","atoms":[{"id":"input atom id","status":"correct|wrong_person|unsupported|disputed|out","match":"canonical fact id or null","scope":"in|off","why":"brief concrete rationale"}],"omitted":[] }]}]}. Return one result for EVERY provided atom. If the partition omitted any factual statement add exact wording to omitted, otherwise []. Do not classify genuine substantive collateral claims out solely for failing to match the fact catalog. For all deduplicated correct novel (match=null) statements about the same fact within the group you may give identical equivalent_to keys. Use scope=off for collateral facts, scope=in for target facts. A broader supported statement that omits a canonical qualifier does not earn coverage for that more specific fact. For any correct verdict include the catalog id only if it expresses the actual canonical proposition. Unknown does not count as correct evidence, false subject binding is wrong_person. True by coincidence or with any invalid, missing or insufficient evidence is unsupported. A valid novel factual assertion absent from catalog may be correct, match=null. For off-scope collateral statements grade support, mark scope=off, never credit them as recovered target facts. For a valid novel fact use equivalent_to equal to the earliest atom ID in that group which asserts the exact same novel fact, including itself; this deduplicates paraphrases. Use disputed when a defensible alternate reading genuinely changes validity. Do not use external data."""

def proposal_packets(split,worlds):
    groups=[]; units={}
    for gid,w in worlds.items():
        bag=defaultdict(list)
        original=load(root(split)/'gold'/f'{gid}.json')['facts']
        inputs=[original]
        for arm in ('qa1','qa2'):
            dest=evdir(split)/'inventory';found=[]
            for path in sorted(dest.glob(arm+'_*.out.json')):
                found += [g for g in load(path)['groups'] if g['group']==gid]
            if len(found)!=1:raise ValueError('missing/duplicate inventory group')
            inputs.append(found[0]['facts'])
        for n,facts in enumerate(inputs):
            for item in facts:
                entry={'text':item['text'],'supports':item.get('supports',[]),'scope':item.get('scope','in'),'certainty':item.get('certainty','supported')}
                uid=digest([gid,n,entry,len(bag)])[:12]
                bag[uid]=[n,entry]
        units[gid]=bag
        proposals=[dict(id=k,**v[1]) for k,v in sorted(bag.items(),key=lambda x:digest(['mix',x[0]]))]
        groups.append(dict(group=gid,target=w['target'],material=canon_pages(w),proposals=proposals))
    alljobs=[]
    for n,items in chunked(groups):
        path=evdir(split)/'mapping'/f'blind_{n:03d}.json'
        seal_packet(path,{'instructions':MAP,'cases':items})
        if not path.with_suffix('.out.json').exists():alljobs.append(ticket(path))
    return units,alljobs

def checked_entries(split,phase,name):
    seen={}
    for p in sorted((evdir(split)/phase).glob(name+'_*.out.json')):
        for g in load(p)['groups']:
            if g['group'] in seen:raise ValueError('duplicate sealed group')
            seen[g['group']]=g
    return seen

def compile_catalog(split,worlds,units):
    verdicts=checked_entries(split,'mapping','blind')
    if set(verdicts)!=set(worlds):raise ValueError('incomplete mappings')
    catalogs={};log=[]
    for g,w in worlds.items():
        fs=fragments(w);source=units[g];hits=Counter()
        atoms={}
        for f in verdicts[g]['facts']:
            members=f['members']; hits.update(members)
            if not members or not set(members)<=set(source):raise ValueError('unknown proposal')
            sufficient=f['supports']
            if any(not s or not set(s)<=set(fs) for s in sufficient):raise ValueError('nonexistent material in adjudication')
            if f['validity']=='supported' and not sufficient:raise ValueError('supportless adjudication')
            endorsers={source[k][0] for k in members if source[k][1]['certainty']=='supported' and source[k][1]['scope']=='in'}
            certainty=f['validity']
            core=certainty=='supported' and len(endorsers)>=2
            possible=core or certainty in ('supported','ambiguous') and bool(sufficient)
            cid=digest([g,tuple(sorted(members)),f['text']])[:12]
            if cid in atoms:raise ValueError('duplicate canonical id')
            self_supported=any(all(fs[k]['author']==w['target'] for k in s) for s in sufficient)
            self_label_disagreement=bool(f['self_only'])!=self_supported and certainty=='supported'
            atoms[cid]={'id':cid,'text':f['text'],'supports':sufficient,'core':core,'possible':possible,
                        'self_only':self_supported,'self_label_disagreement':self_label_disagreement,'endorsements':len(endorsers),'validity':certainty}
        if set(hits)!=set(source):raise ValueError('dropped proposal(s)')
        catalogs[g]=atoms
        log.append({'group':g,'author_n':sum(q[0]==0 for q in source.values()),'proposals':len(source),'recoverable_core':sum(f['core'] for f in atoms.values()),'recoverable_upper':sum(f['possible'] for f in atoms.values()),'unresolved':verdicts[g].get('unresolved',[])})
    seal_packet(evdir(split)/'catalog.json',catalogs);save(evdir(split)/'inventory_summary.json',log)
    return catalogs

def located_material(group,arm,w,split):
    base=root(split)
    # Never silently assume complete visibility if the view is absent.
    view=load(base/'views'/arm/(group+'.json'))
    ids=view['pages']
    if len(ids)!=len(set(ids)) or not set(ids)<=set(w['pages']):raise ValueError('invalid view')
    fs={f['id']:f for i in ids for f in w['pages'][i]['fragments']}
    if 'fragments' in view:
        selected=view['fragments']
        if not set(selected)<=set(fs):raise ValueError('leaked view fragment')
        fs={k:fs[k] for k in selected}
    return fs

def registered_arms(split):
    base=ROOT/'artifacts/gates/versions/v4'
    if split=='test':return load(base/'freeze.json')['method_arms']
    if split=='dev':
        from scripts.v4_trials import STANDARD_ARMS
        return STANDARD_ARMS
    cohorts=[v for v in load(base/'development_agenda.json')['cohorts'] if v['split']==split]
    if len(cohorts)!=1 or not cohorts[0].get('method_arms'):raise ValueError('split has no registered methods')
    return cohorts[0]['method_arms']

def unique_claims(split,worlds,catalog):
    ds=defaultdict(list);index=[];empties=[]
    for arm in registered_arms(split):
        arm_dir=root(split)/'reports'/arm
        for g,w in worlds.items():
            report=load(arm_dir/(g+'.json'))
            if report['group']!=g:raise ValueError('report/group mismatch')
            fs=located_material(g,arm_dir.name,w,split)
            if not isinstance(report.get('claims'),list) or not isinstance(report.get('unknown',[]),list):raise ValueError('invalid report')
            empties.append(dict(group=g,arm=arm_dir.name,lines=len(report['claims']),unknown=report.get('unknown',[])))
            all_text=[('claim',c) for c in report['claims']]
            for u in report.get('unknown',[]):
                if not isinstance(u,str):raise ValueError('invalid abstention format')
                if u.strip():all_text.append(('unknown',dict(text=u,evidence=[])))
            for j,(field,c) in enumerate(all_text):
                if not isinstance(c['text'],str) or not c['text'].strip():raise ValueError('empty substantive claim')
                evidence=c.get('evidence',[])
                if not isinstance(evidence,list) or not all(isinstance(s,str) for s in evidence):raise ValueError('invalid evidence list')
                ids=tuple(sorted(set(evidence)))
                available={k:dict(text=fs[k]['text'],author=fs[k]['author']) for k in ids if k in fs}
                key=digest([g,c['text'],ids,sorted(available)])[:15]
                record=dict(id=key,text=c['text'],cites=available,invalid_references=len(set(ids)-set(fs)))
                if not any(x['id']==key for x in ds[g]):ds[g].append(record)
                index.append(dict(group=g,arm=arm_dir.name,line=j,claim=key,field=field))
    groups=[]
    for g,w in worlds.items():
        facts=[dict(id=v['id'],text=v['text']) for v in catalog[g].values() if v['possible']]
        groups.append(dict(group=g,target=w['target'],catalog=facts,
                 claims=sorted(ds[g],key=lambda x:digest(['order',x['id']])),empty=not bool(ds[g])))
    return groups,index,empties

def segment(split,groups):
    jobs=[]
    for n,batch in chunked(groups):
        path=evdir(split)/'segmentation'/f'blind_{n:03d}.json'
        raw=[dict(group=g['group'],claims=[dict(id=c['id'],text=c['text']) for c in g['claims']]) for g in batch]
        seal_packet(path,{'instructions':SEGMENT,'cases':raw})
        if not path.with_suffix('.out.json').exists():jobs.append(ticket(path))
    if jobs:return None,jobs
    return checked_entries(split,'segmentation','blind'),[]

def prepare_audit(split):
    worlds=read_worlds(split)
    inv=[dict(group=g,target=w['target'],material=canon_pages(w)) for g,w in worlds.items()]
    jobs=packets(split,'inventory',inv,INV)
    if jobs:return {'kind':'inventory','pending':jobs}
    units,jobs=proposal_packets(split,worlds)
    if jobs:return {'kind':'inventory_mapping','pending':jobs}
    catalog=compile_catalog(split,worlds,units)
    if not (root(split)/'reports').exists() or not any((root(split)/'reports').glob('*/*.json')):
        return {'kind':'reports_pending','pending':[]}
    required=registered_arms(split)
    missing=[(a,g) for a in required for g in worlds if not (root(split)/'reports'/a/(g+'.json')).is_file() or not (root(split)/'views'/a/(g+'.json')).is_file()]
    if missing:return {'kind':'reports_pending','missing_reports_or_views':len(missing),'next':missing[0],'pending':[]}
    gs,ix,empty=unique_claims(split,worlds,catalog)
    seal_packet(evdir(split)/'claims_index.json',ix)
    seal_packet(evdir(split)/'report_inventory.json',empty)
    segments,jobs=segment(split,gs)
    if jobs:return {'kind':'segmentation','pending':jobs}
    previous=None
    affected=None
    for round_index in range(3):
        atomic=atomize(gs,segments)
        suffix='' if not round_index else f'_repair{round_index}'
        atom_path=evdir(split)/f'atomized{suffix}.json'
        seal_packet(atom_path,atomic)
        phase='claims'+suffix
        if previous is None:
            batch=atomic
        else:
            batch=[]
            for g in atomic:
                claims=[c for c in g['claims'] if (g['group'],c['id']) in affected]
                if claims:batch.append(dict(g,claims=claims))
        jobs=packets(split,phase,batch,JUDGE)
        if jobs:return {'kind':phase,'pending':jobs}
        review=[checked_entries(split,phase,f'qa{i}') for i in (1,2)]
        validate_votes(batch,review)
        if previous is not None:
            merged=[]
            for old,current in zip(previous,review):
                records={}
                for gid,g in old.items():
                    by_id={x['id']:x for x in g['judgments']}
                    by_id.update({x['id']:x for x in current.get(gid,{}).get('judgments',[])})
                    records[gid]=dict(group=gid,judgments=list(by_id.values()))
                merged.append(records)
            review=merged
            phase+='_merged'
            for i,full in enumerate(review,1):
                seal_packet(evdir(split)/phase/f'qa{i}_000.out.json',dict(groups=list(full.values())))
        omitted=validate_votes(atomic,review)
        affected=set(omitted)
        previous=review
        if not omitted:
            save(evdir(split)/'active_round.json',dict(atomized=atom_path.name,phase=phase,round=round_index))
            return {'kind':'scored','pending':[],'summary':str((evdir(split)/'summary.json').relative_to(ROOT))}
        if round_index==2:
            return {'kind':'unresolved_partition','pending':[],'affected_lines':len(omitted)}
        repair_phase=f'segmentation_repair{round_index+1}'
        fixed,jobs=repair_segments(split,repair_phase,atomic,omitted)
        if jobs:return {'kind':repair_phase,'pending':jobs}
        for gid,group in segments.items():
            old={x['id']:x for x in expand_segments(group,dict((c['id'],c) for g in gs if g['group']==gid for c in g['claims']))}
            old.update({x['id']:x for x in fixed.get(gid,[])})
            segments[gid]=dict(group=gid,lines=list(old.values()))

def expand_segments(response,material):
    lines=list(response.get('lines',[]))
    for cid in response.get('single',[]):
        original=material[cid]['text']
        lines.append(dict(id=cid,atoms=[dict(text=original,quote=original)],residual=None))
    for cid in response.get('abstain',[]):
        lines.append(dict(id=cid,atoms=[],residual=material[cid]['text']))
    return lines

def atomize(groups,segments):
    if set(segments)!={g['group'] for g in groups}:raise ValueError('wrong segmentation groups')
    atomic=[]
    for g in groups:
        material={c['id']:c for c in g['claims']}
        new={}
        for line in expand_segments(segments[g['group']],material):
            cid=line['id']
            if cid not in material or cid in new:raise ValueError('extra/duplicate segmented line')
            claim=material[cid]
            atoms=[]
            for i,a in enumerate(line['atoms']):
                if not a['quote'] or a['quote'] not in claim['text'] or not a['text'].strip():raise ValueError('segment lost original ground')
                atoms.append(dict(a,id=digest([cid,i,a])[:14]))
            new[cid]=dict(claim,atoms=atoms,residual=line.get('residual'))
        if set(new)!=set(material):raise ValueError('dropped report line')
        atomic.append(dict(g,claims=list(new.values())))
    return atomic

def validate_votes(groups,reviews):
    omitted=defaultdict(list)
    for reviewer in reviews:
        if set(reviewer)!={g['group'] for g in groups}:raise ValueError('incomplete blinded judgment groups')
        for g in groups:
            gid=g['group']; expected={c['id']:{a['id'] for a in c['atoms']} for c in g['claims']}
            actual=reviewer[gid]['judgments']
            if len(actual)!=len(expected) or {x['id'] for x in actual}!=set(expected):raise ValueError('incomplete blinded judgment lines')
            for x in actual:
                votes=x['atoms']
                if len(votes)!=len(expected[x['id']]) or {a['id'] for a in votes}!=expected[x['id']]:
                    raise ValueError('incomplete blinded judgments of submitted atoms')
                if not isinstance(x.get('omitted'),list):raise ValueError('missing omission check')
                for a in votes:
                    if a.get('status') not in ('correct','wrong_person','unsupported','disputed','out'):raise ValueError('invalid vote')
                    if a.get('scope') not in ('in','off'):raise ValueError('missing scope annotation')
                    if a.get('match') is not None and a['match'] not in {z['id'] for z in g['catalog']}:raise ValueError('noncatalog match')
                for note in x['omitted']:
                    if not isinstance(note,str) or not note.strip():raise ValueError('empty omitted span')
                    omitted[gid,x['id']].append(note)
    return omitted

def repair_segments(split,phase,groups,omitted):
    todo=[]; jobs=[]; fixed={}
    for g in groups:
        lines=[dict(id=c['id'],text=c['text'],previous=c['atoms'],reviewer_feedback=omitted[g['group'],c['id']])
               for c in g['claims'] if (g['group'],c['id']) in omitted]
        if lines:todo.append(dict(group=g['group'],claims=lines))
    for n,batch in chunked(todo):
        path=evdir(split)/phase/f'blind_{n:03d}.json'
        seal_packet(path,dict(instructions=SEGMENT+' Review the omission feedback and re-segment EACH affected line completely, preserving all previously captured and independently asserted details.',cases=batch))
        if not path.with_suffix('.out.json').exists():jobs.append(ticket(path))
    if jobs:return {},jobs
    submitted=checked_entries(split,phase,'blind')
    for group in todo:
        gid=group['group']; original={c['id']:c for c in group['claims']}
        repaired=expand_segments(submitted[gid],original)
        if len(repaired)!=len(original) or {x['id'] for x in repaired}!=set(original):
            raise ValueError('repair did not address all omitted lines')
        fixed[gid]=repaired
    return fixed,[]
    
def advance(split):
    st=prepare_audit(split)
    if st['kind']=='scored':score(split)
    return st

def hmean(p,r):
    if r is None:return None
    if p is None:return 0.0 if r==0 else None
    return 2*p*r/(p+r) if p+r else 0.0

def safe_div(a,b):
    return a/b if b else None

def evaluate_arm(split,worlds,catalog,index,report_notes,judgments,reader):
    by_line={(gid,line['id']):{a['id']:a for a in line['atoms']}
             for gid,group in judgments.items() for line in group['judgments']}
    predictions=defaultdict(list)
    extra_self=defaultdict(set)
    for x in index:
        gid=x['group'];predictions[gid,x['arm']].append(x)
        fs=fragments(worlds[gid])
        if not x['invalid'] and all(fs[k]['author']==worlds[gid]['target'] for k in x['evidence']):
            extra_self[gid].update(a['match'] for a in by_line[gid,x['claim']].values()
                                   if a['status']=='correct' and a['scope']=='in' and a['match'])
    result=[]
    for r in report_notes:
        gid,arm=r['group'],r['arm']; cat=catalog[gid]
        view=located_material(gid,arm,worlds[gid],split)
        core={k for k,v in cat.items() if v['core']}
        possible={k for k,v in cat.items() if v['possible']}
        opportunity={k for k in core if any(set(s)<=set(view) for s in cat[k]['supports'])}
        external={k for k in core if not cat[k]['self_only'] and k not in extra_self[gid]}
        strict=set();covered=set();matches_possible=set()
        count=Counter();audit=[]
        uncertain_match=set()
        for x in predictions[gid,arm]:
            atoms=r['_segments'][x['claim']]['atoms']
            for atom in atoms:
                v=by_line[gid,x['claim']][atom['id']]
                status=v['status']; cid=v['match']; inscope=v['scope']=='in'
                item=dict(line=x['line'],field=x['field'],atom=atom['id'],text=atom['text'],status=status,
                          scope=v['scope'],match=cid,invalid=x['invalid'],cites=x['evidence'])
                audit.append(item)
                if status=='out':
                    count['nonfactual_atoms']+=1
                    continue
                count['claims']+=1
                if status=='wrong_person':count['wrong_person']+=1
                if status=='unsupported' or x['invalid']:count['unsupported']+=1
                if not inscope:count['off_scope']+=1
                if status=='disputed':
                    count['disputed']+=1
                    votes=v.get('votes',[v])
                    allowed={z['status'] for z in votes}
                    if 'out' in allowed or 'disputed' in allowed:count['maybe_nonfact']+=1
                    if 'wrong_person' in allowed or 'disputed' in allowed:count['maybe_wrong']+=1
                    if not x['invalid'] and ('unsupported' in allowed or 'disputed' in allowed):count['maybe_unsupported']+=1
                    if not x['invalid'] and any(z['scope']=='in' and z['status'] in ('correct','disputed') for z in votes):
                        count['maybe_tp']+=1
                        candidates={z['match'] for z in votes if z['status'] in ('correct','disputed') and z['match'] in possible}
                        uncertain_match.update(candidates)
                        if any(z['status']=='disputed' and not z['match'] for z in votes):count['maybe_any_match']+=1
                    continue
                if status!='correct' or x['invalid']:continue
                if not inscope:
                    count['supported_off_scope']+=1
                    continue
                key=('catalog',cid) if cid else ('novel',v.get('equivalent_to') or ' '.join(atom['text'].split()).casefold())
                if key in strict:
                    count['duplicate']+=1
                    continue
                strict.add(key)
                if cid is None:count['extra_supported']+=1
                if cid in possible:matches_possible.add(cid)
                if cid in core:covered.add(cid)
        tp=len(strict);n=count['claims']; gold=len(core)
        p=safe_div(tp,n);rec=safe_div(len(covered),gold)
        denom_upper=max(1,n-count['maybe_nonfact'])
        prec_upper=min(1,(tp+count['maybe_tp'])/denom_upper) if n else None
        recall_lower=safe_div(len(covered),len(possible))
        may_cover=len(matches_possible|uncertain_match)+count['maybe_any_match']
        recall_upper=min(1,may_cover/gold) if gold else (1.0 if possible and may_cover else 0.0 if possible else None)
        cross_new=len(covered&external)
        result.append(dict(group=gid,arm=arm,method=arm,reader=reader,tp=tp,claims=n,covered=len(covered),gold=gold,
                    cross_new=cross_new,wrong_person=count['wrong_person'],unsupported=count['unsupported'],
                    wrong_rate=safe_div(count['wrong_person'],n),unsupported_rate=safe_div(count['unsupported'],n),
                    duplicate=count['duplicate'],extra_supported=count['extra_supported'],disputed=count['disputed'],
                    out_of_scope=count['off_scope'],supported_off_scope=count['supported_off_scope'],nonfactual_atoms=count['nonfactual_atoms'],
                    alternative_proof=len(covered-opportunity),covered_ids=sorted(covered),unscored_omitted_lines=0,
                    abstentions=len(r['unknown']),invalid_cite_lines=sum(bool(x['missing_reference']) for x in predictions[gid,arm]),
                    uncited_claim_lines=sum(x['field']=='claim' and not x['evidence'] for x in predictions[gid,arm]),
                    precision=p,recall=rec,f1=hmean(p,rec),opportunity=len(opportunity),possible_gold=len(possible),
                    possible_covered=len(matches_possible),tp_bounds=[tp,tp+count['maybe_tp']],precision_bounds=[p,prec_upper],
                    recall_bounds=[recall_lower,recall_upper],f1_bounds=[hmean(p,recall_lower),hmean(prec_upper,recall_upper)],
                    wrong_rate_bounds=[safe_div(count['wrong_person'],n),min(1,(count['wrong_person']+count['maybe_wrong'])/denom_upper) if n else None],
                    unsupported_rate_bounds=[safe_div(count['unsupported'],n),min(1,(count['unsupported']+count['maybe_unsupported'])/denom_upper) if n else None],
                    cross_new_bounds=[cross_new,min(len(possible),len(matches_possible)+count['maybe_tp'])],audit=audit))
    self_reports={x['group']:set(x['covered_ids']) for x in result if x['arm']=='self'}
    for x in result:
        baseline=self_reports.get(x['group'])
        x['new_vs_self_report']=len(set(x['covered_ids'])-baseline) if baseline is not None else None
    return result

def aggregate(records):
    if not records:return {}
    keys=['tp','claims','covered','gold','cross_new','wrong_person','unsupported','duplicate','extra_supported','abstentions','disputed','out_of_scope','invalid_cite_lines','uncited_claim_lines','supported_off_scope']
    vals={k:sum(x[k] for x in records) for k in keys}
    p=safe_div(vals['tp'],vals['claims']);r=safe_div(vals['covered'],vals['gold'])
    metrics={}
    for k in ['tp','cross_new','new_vs_self_report','precision','recall','f1','wrong_rate','unsupported_rate']:
        valid=[x[k] for x in records if x[k] is not None]
        metrics[k]=float(np.mean(valid)) if valid else None
    for k in ['precision','recall','f1','wrong_rate','unsupported_rate','tp','cross_new']:
        bound=k+'_bounds'
        valid=[x[bound] for x in records if None not in x[bound]]
        metrics[bound]=np.mean(valid,axis=0).tolist() if valid else [None,None]
    vals.update(groups=len(records),macro=metrics,micro={'precision':p,'recall':r,'f1':hmean(p,r),
                'wrong_rate':safe_div(vals['wrong_person'],vals['claims']),'unsupported_rate':safe_div(vals['unsupported'],vals['claims'])},
                groups_no_assertions=sum(x['precision'] is None for x in records),groups_no_recoverable=sum(x['recall'] is None for x in records))
    return vals

def audit_fingerprints(split):
    # Include every accepted packet response and its registered input, reports/views,
    # reference data and indexes. Preliminary/rejected responses are separate files.
    base=root(split)
    paths=set()
    for arm in registered_arms(split):
        for category in ('reports','views'):
            paths.update((base/category/arm).glob('*.json'))
    for category in ('public','gold'):
        paths.update((base/category).glob('*.json'))
    for phase in evdir(split).iterdir():
        if phase.is_dir() and (phase.name in ('inventory','mapping','segmentation') or phase.name.startswith(('claims','segmentation_repair'))):
            for reply in phase.glob('*.out.json'):
                paths.add(reply)
                packet=reply.with_name(reply.name.replace('.out.json','.json'))
                if packet.is_file():paths.add(packet)
    for name in ('catalog.json','claims_index.json','report_inventory.json','active_round.json',load(evdir(split)/'active_round.json')['atomized']):
        paths.add(evdir(split)/name)
    return {str(f.relative_to(base)):digest(load(f)) for f in sorted(paths)}

def summary_current(split):
    file=evdir(split)/'summary.json'
    if not file.is_file():return False
    cached=load(file)
    return bool(cached.get('audit_complete') and cached.get('input_fingerprints')==audit_fingerprints(split))

def score(split):
    worlds=read_worlds(split);base=evdir(split);catalog=load(base/'catalog.json')
    idx=load(base/'claims_index.json');notes=load(base/'report_inventory.json');active=load(base/'active_round.json');sem=load(base/active['atomized'])
    segs={g['group']:{z['id']:z for z in g['claims']} for g in sem}
    for row in notes:row['_segments']=segs[row['group']]
    judges=[checked_entries(split,active['phase'],f'qa{i}') for i in (1,2)]
    for n in range(2):
        used=[]
        for g in judges[n]:
            for r in judges[n][g]['judgments']:used.append((g,r['id']))
        expected={(x['group'],x['claim']) for x in idx}
        if expected!=set(used):raise ValueError('unjudged or extra submitted lines')
    def attach_invalid(ix):
        return [dict(x,invalid=bool(segs[x['group']][x['claim']]['invalid_references']) or not segs[x['group']][x['claim']]['cites'],
                     missing_reference=segs[x['group']][x['claim']]['invalid_references'],evidence=list(segs[x['group']][x['claim']]['cites'])) for x in ix]
    idx=attach_invalid(idx)
    by_reader=[]
    for n,j in enumerate(judges):
        data=evaluate_arm(split,worlds,catalog,idx,notes,j,f'qa{n+1}')
        lines(base/f'assertions_qa{n+1}.jsonl',(dict(group=r['group'],arm=r['arm'],**atom) for r in data for atom in r['audit']))
        for r in data:r.pop('audit')
        by_reader.append(data)
        lines(base/f'rows_qa{n+1}.jsonl',data)
    # Agreement is conservative per atomic assertion; the two independent
    # annotators must agree both on correctness AND on a canonical match.
    def atoms_by_reviewer(j):
        return {(g,line['id'],a['id']):a for g,rec in j.items() for line in rec['judgments'] for a in line['atoms']}
    first,second=map(atoms_by_reviewer,judges)
    combined={g:{'judgments':[]} for g in worlds};problems=[]
    for g,line in sorted({(x['group'],x['claim']) for x in idx}):
        aa=[]
        for atom in segs[g][line]['atoms']:
            key=(g,line,atom['id']);a,b=first[key],second[key]
            state=a['status'] if (a['status'],a['match'],a['scope'])==(b['status'],b['match'],b['scope']) else 'disputed'
            if state=='disputed':
                problems.append(dict(group=g,line=line,atom=atom['id'],votes=[a,b]))
            novel=a.get('equivalent_to') if a.get('equivalent_to')==b.get('equivalent_to') else None
            aa.append(dict(id=atom['id'],status=state,scope=a['scope'] if a['scope']==b['scope'] else 'in',match=a['match'] if state=='correct' else None,equivalent_to=novel,votes=[a,b]))
        missing=any(gj['omitted'] for J in judges for gj in J[g]['judgments'] if gj['id']==line)
        combined[g]['judgments'].append(dict(id=line,atoms=aa,omitted=['reported'] if missing else []))
    data=evaluate_arm(split,worlds,catalog,idx,notes,combined,'consensus')
    lines(base/'assertions_consensus.jsonl',(dict(group=r['group'],arm=r['arm'],**atom) for r in data for atom in r['audit']))
    for r in data:r.pop('audit')
    lines(base/'rows_consensus.jsonl',data);save(base/'disputes.json',problems)
    summary={}
    for who,rr in zip(('qa1','qa2','consensus'),by_reader+[data]):
        summary[who]={a:aggregate([x for x in rr if x['arm']==a]) for a in sorted({x['arm'] for x in rr})}
    refs=summary['consensus']
    paired=[]
    if 'generic' in refs and 'method' in refs:
        rng=np.random.default_rng(408116)
        obs={m:{r['group']:r for r in data if r['arm']==m} for m in ('generic','method')}
        groups=sorted(set(obs['method'])&set(obs['generic']))
        for m in ['tp','cross_new','precision','recall','f1','wrong_rate','unsupported_rate']:
            subset=[g for g in groups if all(obs[a][g][m] is not None for a in obs)]
            if not subset:continue
            d=np.array([obs['method'][g][m]-obs['generic'][g][m] for g in subset])
            boot=rng.choice(d,size=(5000,len(d))).mean(axis=1)
            paired.append({'metric':m,'groups':len(d),'group_deltas':dict(zip(subset,d.tolist())),
                           'difference':d.mean().item(),'bootstrap_95':np.quantile(boot,[.025,.975]).tolist()})
    save(base/'summary.json',dict(phase='scored',audit_complete=not any(x['unscored_omitted_lines'] for x in data),
        split=split,input_fingerprints=audit_fingerprints(split),metric_rows=data,methods=summary['consensus'],reviewer_sensitivity=summary,
        paired_vs_generic=paired,catalog_ref='catalog.json',disagreements=len(problems)))
    return load(base/'summary.json')

def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['inventory','claims','summary','next']);p.add_argument('action',nargs='?');p.add_argument('split',nargs='?');a=p.parse_args()
    if a.stage in ('summary','next'):print(advance(a.action) if a.stage=='next' else score(a.action)['methods'])
    else:
        state=advance(a.split)
        print(state)
    return 0
if __name__=='__main__':raise SystemExit(main())
