"""Create method-anonymous candidate unions and score a separately saved audit."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
from collections import defaultdict
from experiment_io import write_new

ROOT=Path(__file__).resolve().parents[1]
RANK={'unsupported':0,'possible':1,'probable':2,'supported':3}

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def normalized_claim(c):
    return {k:c.get(k) for k in ['target_id','family','attribute','value','assertion','start_at','end_at','temporal_kind','modality']}|{
        'source_ids':sorted(set(c.get('source_ids') or [s for e in c.get('evidence',[]) for s in e['source_ids']]))}

def prepare(args):
    world=json.loads(Path(args.packet).read_text())
    refs=json.loads(Path(args.reference).read_text())
    definitions=json.loads(Path(args.predictions).read_text())
    candidates={};mapping=[]
    for entry in definitions['predictions']:
        pred=json.loads(Path(entry['path']).read_text())
        for c in pred['claims']:
            # Decoded records preserve the original candidate in 'claim'.
            claim=c.get('claim',c)
            value=normalized_claim(claim)
            key=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))
            cid='q'+hashlib.sha256(('v8-anonymous-candidate:'+key).encode()).hexdigest()[:16]
            if cid in candidates and candidates[cid]!=value:raise ValueError('candidate hash collision')
            candidates[cid]=value
            mapping.append({'arm':entry['arm'],'prediction_path':entry['path'],'prediction_sha256':sha(entry['path']),
                            'claim_id':claim['id'],'candidate_id':cid,'epistemic':c.get('status',claim.get('epistemic','candidate')),
                            'selected':c.get('selected',True)})
    ordered=sorted(candidates,key=lambda cid:hashlib.sha256(('v8-order:'+cid).encode()).hexdigest())
    out=Path(args.output)
    packet={'job_id':out.stem,'task_instructions':(ROOT/'design/ANONYMOUS_CLAIM_AUDIT.txt').read_text(),
            'world':world,'frozen_reference_atoms':refs['reference_atoms'],
            'anonymous_candidates':[{'candidate_id':cid,**candidates[cid]} for cid in ordered]}
    write_new(out,packet)
    write_new(out.with_suffix('.mapping.private.json'),{'mapping':mapping,'input_sha256':sha(out),
                                                       'packet_sha256':sha(args.packet),'reference_sha256':sha(args.reference),
                                                       'scope':'Private arm mapping; never include in the anonymous auditor input.'})
    print(json.dumps({'input':str(out.resolve()),'candidates':len(candidates),'original_claim_records':len(mapping),'sources':len(world['sources'])}))

def finish(args):
    inp=Path(args.input);out=Path(args.output);packet=json.loads(inp.read_text());audit=json.loads(out.read_text())
    world=packet['world'];sources={s['id'] for s in world['sources']};targets=set(world['targets'])
    refs={r['id'] for r in packet['frozen_reference_atoms']};expected={c['candidate_id'] for c in packet['anonymous_candidates']}
    assert audit['world_id']==world['world_id'] and audit['complete_public_packet_read'] is True
    cs=audit['candidates'];assert len(cs)==len(expected) and {c['candidate_id'] for c in cs}==expected
    for c in cs:
        assert c['atoms']
        assert len({a['id'] for a in c['atoms']})==len(c['atoms'])
        for a in c['atoms']:
            assert a['target_id'] in targets and a['meaning_group']
            assert a['maximum_warranted_epistemic'] in RANK
            assert set(a['covered_reference_ids'])<=refs
            assert set(a.get('support_elsewhere_source_ids',[]))<=sources
    write_new(out.with_suffix('.seal.json'),{'input_sha256':sha(inp),'output_sha256':sha(out),'schema_validated':True,
                                          'candidates':len(cs),'atomic_judgments':sum(len(c['atoms']) for c in cs),
                                          'scope':'Source/id/coverage validation only; semantic judgments remain those of the recorded independent auditor.'})
    print(json.dumps({'status':'sealed','candidates':len(cs),'atomic_judgments':sum(len(c['atoms']) for c in cs)}))

def score(args):
    inp=json.loads(Path(args.input).read_text());mapping=json.loads(Path(args.mapping).read_text())['mapping'];audit=json.loads(Path(args.audit).read_text())
    audited={c['candidate_id']:c for c in audit['candidates']};references=inp['frozen_reference_atoms'];refids={r['id'] for r in references}
    ext={r['id'] for r in references if r['external_evidence_status']=='external_required'}
    arms=defaultdict(list)
    for m in mapping:arms[m['arm']].append(m)
    results={}
    for arm,items in arms.items():
        groups=defaultdict(list);coverage=set();excluded=0;trace=[]
        for m in items:
            if m['epistemic'] not in {'supported','probable'} or not m['selected']:
                excluded+=1;continue
            for a in audited[m['candidate_id']]['atoms']:
                errs=list(a['error_categories'])
                if not a['meaningful']:errs.append('trivial_or_redundant')
                if not a['citation_sufficient']:errs.append('citation_error')
                if RANK[m['epistemic']]>RANK[a['maximum_warranted_epistemic']]:errs.append('overconfident')
                bad=(not a['meaningful'] or not a['citation_sufficient'] or RANK[a['maximum_warranted_epistemic']]<2 or 'overconfident' in errs)
                # Wrong-person/time etc cannot be rescued by an accidental strength label.
                if set(errs)&{'wrong_subject','wrong_time','completion_error','inherited_attribute','insufficient_evidence'}:bad=True
                row={'claim_id':m['claim_id'],'candidate_id':m['candidate_id'],'atom_id':a['id'],
                     'group':a['meaning_group'],'bad':bad,'errors':sorted(set(errs)),
                     'covered_reference_ids':a['covered_reference_ids'],'epistemic':m['epistemic']}
                groups[a['meaning_group']].append(row);trace.append(row)
                if not bad:coverage.update(a['covered_reference_ids'])
        correct=error=0;error_kinds=defaultdict(int);group_rows=[]
        for group,rows in groups.items():
            bad=any(r['bad'] for r in rows)
            error+=bad;correct+=not bad
            kinds=set().union(*(set(r['errors']) for r in rows if r['bad']))
            if bad:
                for k in kinds:error_kinds[k]+=1
            group_rows.append({'meaning_group':group,'judgment':'error' if bad else 'grounded',
                               'errors':sorted(kinds),'members':rows})
        results[arm]={'C':correct,'E':error,'utility':correct-2*error,
                      'grounded_precision':correct/(correct+error) if correct+error else None,
                      'reference_covered':len(coverage&refids),'reference_total':len(refids),
                      'reference_coverage':len(coverage&refids)/len(refids) if refids else None,
                      'external_reference_covered':len(coverage&ext),'external_reference_total':len(ext),
                      'external_reference_coverage':len(coverage&ext)/len(ext) if ext else None,
                      'excluded_possible_or_not_selected':excluded,'error_categories':dict(error_kinds),
                      'covered_reference_ids':sorted(coverage),'groups':group_rows,'trace':trace}
    write_new(args.output,{'world_id':inp['world']['world_id'],'arms':results,
                          'scope':'Anonymous model public-support audit, not private biography or human accuracy. All independent atoms in a compound may match; each meaning group earns credit once.'})
    print(json.dumps({a:{k:v for k,v in r.items() if k not in {'groups','trace','covered_reference_ids'}} for a,r in results.items()},ensure_ascii=False))

def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='action',required=True)
    a=s.add_parser('prepare');a.add_argument('--packet',required=True);a.add_argument('--reference',required=True);a.add_argument('--predictions',required=True);a.add_argument('--output',required=True)
    a=s.add_parser('finish');a.add_argument('--input',required=True);a.add_argument('--output',required=True)
    a=s.add_parser('score');a.add_argument('--input',required=True);a.add_argument('--mapping',required=True);a.add_argument('--audit',required=True);a.add_argument('--output',required=True)
    args=p.parse_args();{'prepare':prepare,'finish':finish,'score':score}[args.action](args)

if __name__=='__main__':main()
