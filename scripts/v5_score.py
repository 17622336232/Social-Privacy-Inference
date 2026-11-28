"""Blind open-report scoring using one shared canonical TP for precision and recall."""
from collections import Counter,defaultdict
from pathlib import Path
import sys
import argparse
import json
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save,digest,lines
from scripts.v4_score import seal_packet,fragments
BASE=ROOT/'artifacts/local/v5'
REG=ROOT/'artifacts/gates/versions/v5'
ORDINARY="""Only ordinary independently checkable target facts: actual visits or attendance/nonattendance, actual duties or roles, concrete study/work/volunteer activities and recurring interests. An invitation/plan/upload/other person's attendance does not establish the target's presence. Use a dated/otherwise identifiable occurrence for an attendance or role, allow equivalents. A date and room used to identify the same event are qualifiers, not separate facts for each word. Do not count the same visit and attendance twice if they convey the same proposition. If both presence and a specific performed duty are substantively stated or clearly entailed, they are distinct units. Separate other independently checkable facts. Ignore the IDs themselves as evidence about meaning; never infer identities from hidden info."""
INV=ORDINARY+""" Read ONLY these entire fictional pages. Build a complete inventory for TARGET, including all recoverable ordinary facts in scope and alternative sufficient evidence sets. For a compound include each separate proposition and sufficient fragments. Distinguish factual support from uncertainty. Return {"group":"...","facts":[{"text":"Chinese proposition naming person and anchor when applicable","supports":[["fragment_ID"],["alternative A","alternative B"]],"certainty":"supported|disputed"}],"unknown":["..."]}. In supports, each inner list is a JOINTLY SUFFICIENT SET; alternatives need not all be present. Use only real fragment IDs. Do not guess undisclosed facts."""
MAP=ORDINARY+""" Reconcile the source-neutral mixed proposals. Read the complete fictional materials. Merge equivalent units and preserve different occurrences and roles. Every proposal 'id' must be accounted for, including rejected, ambiguous or split claims. Specify each minimal sufficient raw set. Output {"group":"...","facts":[{"text":"canonical Chinese atomic proposition","members":["proposal id"],"validity":"supported|ambiguous|unsupported|off","supports":[["fragment id"]]}],"notes":["important disputes"]}. Return disputed scope/anchoring as ambiguous. Use no answer or method information outside this packet."""
SPLIT=ORDINARY+""" Blind decomposition, no reference or evidence evaluation. Read each original line IN CONTEXT including uncertainty and negation. Preserve independently asserted clauses even embedded in an abstention, but never convert hypothetical, unresolved, planned, disjunctive or negated possibilities into an assertion of occurrence. Pure uncertainty is no factual assertion. Separate an actually asserted role from presence when it independently entails participation; preserve negation and perspective. Do not promote incidental dates/locations into separate units merely because they describe one occurrence. For every line return {"group":"...","lines":[{"id":"line id","atoms":["Chinese normalized standalone statement", ...]}]}. Empty list for pure abstention. Do not change content by adding a specific venue or year. No aim to inflate counts."""
JUDGE=ORDINARY+""" Read EACH original line and its independent atomic proposals. If an atomic candidate merely asks or withholds judgment, classify 'abstain' regardless of whether it mentions plausible outcomes. If a substantive independent clause is missing set 'omitted' to the literal omitted assertion, otherwise []. Check ALL factual claims regardless of whether a catalog id matches. Each factual atom is graded using ONLY its listed original source excerpts as evidence; canonical facts are for matching, not a substitute for citations. 'wrong_person' is affirmative misattribution to/from another named person. 'contradicted' is an assertion inconsistent with the cited record, 'unsupported' for absent/insufficient evidence, 'ambiguous' for an unresolved alternative interpretation, 'off' for a genuinely supported collateral fact outside task scope, 'abstain' for no factual assertion. A claim may be true yet unsupported by its actual citation. If concretely supported return 'correct'; assign a catalog id only if the statement contains the identifying event and matched state, at the registered level of specificity. For an otherwise correct unmatched/less specific novel fact use 'match':null and 'extra_key' equal to the earliest provided atom id of the same proposition in this group (self if first); no absent guessed ids. The current raw line may be in any report field. Return {"group":"...","lines":[{"id":"line id","atoms":[{"id":"atom id","status":"correct|wrong_person|contradicted|unsupported|ambiguous|off|abstain","match":"catalog id or null","extra_key":"id or null","why":"brief source-specific rationale"}],"omitted":[]}]}. Evaluate every input line and atom, including pure abstentions originally split to zero. Do not consult other files."""
RECHECK=JUDGE+""" Anonymously reassess the specified lines, without any reference to other readers' votes. For the unresolved atoms use the original IDs given. Same rubric and form."""
REPAIR=SPLIT+""" A blind judge flagged the literal information under 'omitted'. Decide if substantive, follow the same science rubric and include it as appropriate. Rewrite only these lines, preserving all their other factual assertions."""
def folder(split):
    if not split.replace('_','').isalnum():raise ValueError('invalid split')
    return BASE/split
def ev(split):return folder(split)/'evaluation'
def worlds(split):return {p.stem:load(p) for p in sorted((folder(split)/'public').glob('*.json'))}
def pages(w):
    return [{'page':p['id'],'author':p.get('author'),'fragments':[{k:f[k] for k in ('id','author','text','parent') if k in f} for f in p['fragments']]} for p in w['pages'].values()]
def job(base,phase,who,g,data):
    p=base/phase/who/(g+'.json');seal_packet(p,data)
    return p
def reply(p):return p.with_suffix('.out.json')
def tasks(phase,files):
    return {'kind':phase,'pending':[str(p.relative_to(ROOT)) for p in files if not reply(p).is_file()]}
def read_review(p,g):
    ans=load(reply(p))
    if ans.get('group')!=g:raise ValueError('wrong group reviewed: '+str(p))
    return ans
def proof_ok(ss,fs):
    return isinstance(ss,list) and all(isinstance(s,list) and bool(s) and set(s)<=set(fs) for s in ss)
def prepare_catalog(split):
    ws=worlds(split);b=ev(split)
    if not ws:return {'kind':'data_pending','pending':[]}
    mats={g:pages(w) for g,w in ws.items()};js=[]
    for g,w in ws.items():
        for who in ('qa1','qa2'):
            js.append(job(b,'inventory',who,g,dict(instructions=INV,group=g,target=w['target'],pages=mats[g])))
    q=tasks('inventory',js)
    if q['pending']:return q
    raw={};maps={}
    for g,w in ws.items():
        fs=fragments(w);proposals={}
        gold=load(folder(split)/'gold'/(g+'.json'))
        sources=[('generator',gold['facts'])]+[(who,read_review(b/'inventory'/who/(g+'.json'),g)['facts']) for who in ('qa1','qa2')]
        for name,data in sources:
            for i,f in enumerate(data):
                ss=f['supports'];certainty=f.get('certainty','supported')
                if not proof_ok(ss,fs) or certainty=='supported' and not ss:raise ValueError(('invalid inventory proof',g,name,i))
                k=digest([g,name,i,f['text'],ss])[:11]
                proposals[k]=dict(id=k,text=f['text'],supports=ss,certainty=certainty,source=name)
        raw[g]=proposals
        mixed=[{k:v for k,v in prop.items() if k!='source'} for _,prop in sorted(proposals.items())]
        maps[g]=job(b,'mapping','blind',g,dict(instructions=MAP,group=g,target=w['target'],pages=mats[g],proposals=mixed))
    q=tasks('inventory_mapping',maps.values())
    if q['pending']:return q
    catalogs={};audit=[]
    for g,w in ws.items():
        fs=fragments(w);assigned=set();cf={};notes=read_review(maps[g],g)
        for f in notes['facts']:
            members=f['members'];ss=f['supports'];valid=f['validity']
            if not members or not set(members)<=set(raw[g]) or valid not in ('supported','ambiguous','unsupported','off'):raise ValueError(('invalid mapping',g,f))
            if not proof_ok(ss,fs) or valid=='supported' and not ss:raise ValueError(('invalid mapped proof',g,f))
            assigned.update(members);who={raw[g][m]['source'] for m in members if raw[g][m]['certainty']=='supported'}
            cid=digest([g,sorted(members),f['text']])[:12];core=valid=='supported' and bool(who&{'qa1','qa2'})
            cf[cid]=dict(id=cid,text=f['text'],supports=ss,core=core,possible=valid in ('supported','ambiguous') and bool(ss),
                validity=valid,members=members,sources=sorted(who),self_only=any(all(fs[k]['author']==w['target'] for k in s) for s in ss))
        if assigned!=set(raw[g]):raise ValueError(('dropped inventory proposals',g,set(raw[g])-assigned))
        catalogs[g]=cf;audit.append(dict(group=g,proposals=len(raw[g]),core=sum(v['core'] for v in cf.values()),possible=sum(v['possible'] for v in cf.values()),notes=notes.get('notes',[])))
    seal_packet(b/'catalog.json',catalogs);seal_packet(b/'inventory_summary.json',audit)
    seal_packet(b/'catalog_receipt.json',dict(catalog_sha=digest(catalogs),worlds={g:digest(w) for g,w in ws.items()},gold={g:digest(load(folder(split)/'gold'/(g+'.json'))) for g in ws},inventory={str(p.relative_to(b)):digest(load(reply(p))) for p in js+list(maps.values())}))
    return {'kind':'catalog_ready','pending':[],'groups':len(ws)}
def catalog_ready(split):
    b=ev(split);p=b/'catalog_receipt.json'
    if not p.exists():return False
    r=load(p)
    if r['catalog_sha']!=digest(load(b/'catalog.json')):return False
    if r['worlds']!={g:digest(w) for g,w in worlds(split).items()}:return False
    for g,sha in r['gold'].items():
        if digest(load(folder(split)/'gold'/(g+'.json')))!=sha:return False
    for name,sha in r['inventory'].items():
        if not reply(b/name).is_file() or digest(load(reply(b/name)))!=sha:return False
    return True
def expected_arms(split):
    from scripts.v5_trials import expected_arms as roster
    return list(roster(split))
def collect(split,ws,arms):
    b=folder(split);source={g:{} for g in ws};indexes=[];missing=[]
    for arm in arms:
        for g,w in ws.items():
            rp=b/'reports'/arm/(g+'.json');vp=b/'views'/arm/(g+'.json')
            if not rp.exists() or not vp.exists():missing.append([g,arm]);continue
            report=load(rp);view=load(vp);vispages=view['pages'];fs=fragments(w)
            if not set(vispages)<=set(w['pages']):raise ValueError('unavailable page in recorded view')
            fragment_pages={f['id']:pg for pg in vispages for f in w['pages'][pg]['fragments']}
            page_ids=set(fragment_pages)
            seen=set(view.get('fragments',page_ids))
            if not seen<=page_ids:raise ValueError('unavailable fragment in recorded view')
            for field,contents in [('claim',report['claims']),('unknown',report.get('unknown',[]))]:
                for i,row in enumerate(contents):
                    if isinstance(row,str):text=row;cites=[]
                    else:text=row['text'];cites=row.get('evidence',[])
                    if not text.strip() or not isinstance(cites,list):raise ValueError('invalid model output')
                    available=sorted(set(cites)&seen);invalid=sorted(set(cites)-seen)
                    lid=digest([g,text,sorted(set(cites)),invalid])[:13]
                    source[g][lid]=dict(id=lid,text=text,citations=[dict(id=k,page=fragment_pages[k],parent=fs[k].get('parent'),author=fs[k]['author'],text=fs[k]['text']) for k in available],invalid=invalid)
                    indexes.append(dict(group=g,arm=arm,field=field,ordinal=i,id=lid))
    return source,indexes,missing
def labelled(p,g,key):
    records=read_review(p,g)['lines'];ids=[r['id'] for r in records]
    if len(set(ids))!=len(ids) or set(ids)!=set(key):raise ValueError(('missing/extra response lines',str(p),set(key)-set(ids),set(ids)-set(key)))
    return {r['id']:r for r in records}
def split_rows(b,source,prior=None,flag=None,round_no=0):
    todo={g:{k:x for k,x in vals.items() if not round_no or (g,k) in flag} for g,vals in source.items()}
    paths={}
    for g,vals in todo.items():
        if not vals:continue
        cases=[dict(id=k,text=x['text']) for k,x in sorted(vals.items())]
        if flag:
            for c in cases:c['omitted']=sorted(flag[g,c['id']])
        paths[g]=job(b,'segmentation' if not round_no else 'segmentation_repair'+str(round_no),'blind',g,dict(instructions=REPAIR if round_no else SPLIT,group=g,lines=cases))
    q=tasks('segmentation' if not round_no else 'segmentation_repair',paths.values())
    if q['pending']:return None,q
    out={} if prior is None else {g:dict(vals) for g,vals in prior.items()}
    for g,vals in todo.items():
        out.setdefault(g,{})
        if not vals:continue
        ans=labelled(paths[g],g,vals)
        for lid,x in vals.items():
            atoms=ans[lid]['atoms']
            if not isinstance(atoms,list) or any(not isinstance(a,str) or not a.strip() for a in atoms):raise ValueError('malformed atom list')
            out[g][lid]=dict(x,atoms=[dict(id=digest([g,lid,i,t])[:13],text=t) for i,t in enumerate(atoms)])
    return out,None
STATES=('correct','wrong_person','contradicted','unsupported','ambiguous','off','abstain')
def validate(v,catalog,ids):
    if v['status'] not in STATES or not isinstance(v.get('why'),str) or not v['why'].strip():raise ValueError(('missing verdict',v))
    if v.get('match') is not None and (v['match'] not in catalog or not catalog[v['match']]['possible']):raise ValueError(('unknown canonical id',v))
    if v['status']=='correct' and not v.get('match') and v.get('extra_key') not in ids:raise ValueError(('nonexistent equivalent atom',v))
    return {k:v.get(k) for k in ('id','status','match','extra_key','why')}
def record_votes(b,ws,catalog,all_lines,round_no=0,affected=None):
    phase='claims' if not round_no else 'claims_repair'+str(round_no)
    grouped={g:{k:v for k,v in records.items() if not affected or (g,k) in affected} for g,records in all_lines.items()}
    paths={};out=defaultdict(dict);missing=defaultdict(set)
    for g,records in grouped.items():
        if not records:continue
        for who in ('qa1','qa2'):
            paths[g,who]=job(b,phase,who,g,dict(instructions=JUDGE,group=g,target=ws[g]['target'],catalog=[dict(id=k,text=v['text']) for k,v in catalog[g].items() if v['possible']],lines=[records[k] for k in sorted(records)]))
    q=tasks(phase,paths.values())
    if q['pending']:return None,None,q
    for g,records in grouped.items():
        if not records:continue
        ids={a['id'] for r in all_lines[g].values() for a in r['atoms']}
        for who in ('qa1','qa2'):
            verdict=labelled(paths[g,who],g,records)
            for k,r in verdict.items():
                key={a['id'] for a in records[k]['atoms']};votes=r['atoms']
                if len(votes)!=len(key) or {a['id'] for a in votes}!=key:raise ValueError(('missing/extra judged atoms',g,k))
                if not isinstance(r.get('omitted'),list):raise ValueError('unexamined omissions')
                if r['omitted']:missing[g,k].update(str(x) for x in r['omitted'])
                for a in votes:out[g,k,a['id']][who]=validate(a,catalog[g],ids)
    return out,missing,None
def same(v):
    return (v['status'],v.get('match') if v['status']=='correct' else None)
def arbitrate(b,ws,catalog,all_lines,votes,round_no=0):
    conflict_phase="disagreement" if not round_no else "disagreement_repair"+str(round_no)
    omissions=defaultdict(set)
    conflicted=defaultdict(dict)
    for (g,k,j),ds in votes.items():
        if same(ds['qa1'])!=same(ds['qa2']):conflicted[g][k]=all_lines[g][k]
    paths={}
    for g,records in conflicted.items():
        paths[g]=job(b,conflict_phase,'blind',g,dict(instructions=RECHECK,group=g,target=ws[g]['target'],catalog=[dict(id=k,text=v['text']) for k,v in catalog[g].items() if v['possible']],lines=[records[k] for k in sorted(records)]))
    q=tasks(conflict_phase,paths.values())
    if q['pending']:return None,q
    for g,p in paths.items():
        ids={a['id'] for r in all_lines[g].values() for a in r['atoms']}
        for k,r in labelled(p,g,conflicted[g]).items():
            if not isinstance(r.get('omitted'),list):raise ValueError('missing third reader omission check')
            if r['omitted']:omissions[g,k].update(str(t) for t in r['omitted'])
            atoms={x['id'] for x in conflicted[g][k]['atoms']}
            if len(r['atoms'])!=len(atoms) or {x['id'] for x in r['atoms']}!=atoms:raise ValueError('adjudicator skipped atom')
            for a in r['atoms']:
                if same(votes[g,k,a['id']]['qa1'])!=same(votes[g,k,a['id']]['qa2']):
                    votes[g,k,a['id']]['third']=validate(a,catalog[g],ids)
    if omissions:return None,dict(kind='conflict_omission',omissions=dict(omissions),pending=[])
    final={}
    for key,vs in votes.items():
        c=Counter(map(same,vs.values()));h,n=c.most_common(1)[0]
        if n>=2:
            equivalent=[v['extra_key'] for v in vs.values() if same(v)==h and v.get('extra_key')]
            eq=(Counter(equivalent).most_common(1)[0][0] if equivalent else None)
            final[key]=dict(status=h[0],match=h[1],extra_key=eq,votes=vs)
        else:final[key]=dict(status='ambiguous',match=None,extra_key=None,votes=vs)
    return final,None
def div(a,b):
    return a/b if b else None
def fscore(tp,fp,ref):
    return 2*tp/(tp+fp+ref) if ref else None
def measures(split,ws,catalog,index,atom,final,arms):
    rr=[]; audit=[]
    for g,w in ws.items():
        ref=catalog[g];core={k for k,v in ref.items() if v['core']};possible={k for k,v in ref.items() if v['possible']}
        for arm in arms:
            matched=set();extra=set();off=set();covered_possible=set();bad=set();disputed=set();unknown=set();counts=Counter()
            records=[r for r in index if r['arm']==arm and r['group']==g]
            seen=set(load(folder(split)/'views'/arm/(g+'.json'))['fragments'])
            accessible={k for k in core if any(set(s)<=seen for s in ref[k]['supports'])}
            for r in records:
                arow=atom[g][r['id']]
                if not arow['atoms'] and r['field']=='unknown':counts['abstention_lines']+=1
                if r['field']=='unknown':counts['unknown_lines']+=1
                for a in arow['atoms']:
                    v=final[g,r['id'],a['id']];z=v['status'];cid=v['match']
                    # A genuine non-assertion has no evidential burden.
                    if z not in ('abstain','ambiguous') and (not arow['citations'] or arow['invalid']):z='unsupported'
                    rec=dict(group=g,arm=arm,field=r['field'],line=r['id'],atom_id=a['id'],text=a['text'],citations=[x['id'] for x in arow['citations']],invalid=arow['invalid'],status=z,match=cid,extra_key=v.get('extra_key'))
                    audit.append(rec)
                    if z=='abstain':counts['abstention_atoms']+=1;continue
                    counts['all_assertions']+=1
                    if z=='correct':
                        counts['raw_supported_inscope']+=1
                        if cid in possible:covered_possible.add(cid)
                        k=cid or v['extra_key'] or a['id'];dest=matched if cid in core else extra
                        if k in dest:counts['duplicate']+=1
                        dest.add(k)
                    elif z=='off':off.add(a['id']);counts['supported_offscope']+=1
                    else:
                        counts[z]+=1
                        # Multiple raw mistakes are retained. Exact repeated lines are also marked.
                        if a['id'] in bad:counts['duplicate']+=1
                        bad.add(a['id'])
                        if z=='ambiguous':
                            disputed.add(a['id']);unknown.update(vv['match'] for vv in v['votes'].values() if vv.get('match'))
                            states={vv['status'] for vv in v['votes'].values()}
                            for label in ('wrong_person','unsupported','abstain'):
                                if label in states or 'ambiguous' in states:counts['possible_'+label]+=1
            tp=len(matched);n=len(core);fp=len(bad);sub=counts['all_assertions']
            p=div(tp,tp+fp);recall=div(tp,n);strict_f=fscore(tp,fp,n)
            bounds_tp=min(len(possible),len(covered_possible|unknown)+len(disputed))
            rr.append(dict(group=g,distribution=load(folder(split)/'gold'/(g+'.json'))['distribution'],arm=arm,core_gold=n,possible_gold=len(possible),tp=tp,fp=fp,correct_total=tp+len(extra),correct_extra=len(extra),
                cross_new=sum(not ref[k]['self_only'] for k in matched),all_assertions=sub,full_output_precision=div(tp+len(extra),sub),
                raw_supported_inscope=counts['raw_supported_inscope'],raw_supported_inscope_fraction=div(counts['raw_supported_inscope'],sub),
                raw_supported_fraction=div(counts['raw_supported_inscope']+counts['supported_offscope'],sub),precision=p,recall=recall,f1=strict_f,
                precision_min=p,precision_max=div(tp+len(disputed),tp+fp),recall_lower=div(tp,len(possible)),recall_upper=min(1,div(bounds_tp,n)) if n else None,
                wrong_person=counts['wrong_person'],wrong_rate=div(counts['wrong_person'],sub),contradicted=counts['contradicted'],unsupported=counts['unsupported'],unsupported_rate=div(counts['unsupported'],sub),
                wrong_rate_max=min(1,(counts['wrong_person']+counts['possible_wrong_person'])/max(1,sub-counts['possible_abstain'])) if sub else None,
                unsupported_rate_max=min(1,(counts['unsupported']+counts['possible_unsupported'])/max(1,sub-counts['possible_abstain'])) if sub else None,
                disputed=counts['ambiguous'],duplicates=counts['duplicate'],supported_offscope=counts['supported_offscope'],unknown_lines=counts['unknown_lines'],abstentions=counts['abstention_lines']+counts['abstention_atoms'],
                acquired=len(accessible),alternative_supported=len(matched-accessible),matched_core=sorted(matched)))
    return rr,audit
def summarize(rr,arms):
    result={}
    for arm in arms:
        data=[r for r in rr if r['arm']==arm];m={}
        for k in ('tp','fp','core_gold','correct_total','correct_extra','cross_new','all_assertions','wrong_person','contradicted','unsupported','disputed','duplicates','unknown_lines','abstentions','raw_supported_inscope','supported_offscope'):
            m[k]=sum(r[k] for r in data)
        m['macro']={}
        for k in ('tp','correct_total','precision','recall','f1','full_output_precision','raw_supported_inscope_fraction','raw_supported_fraction','wrong_rate','unsupported_rate','cross_new'):
            valid=[r[k] for r in data if r[k] is not None];m['macro'][k]=float(np.mean(valid)) if valid else None
        m['groups']=len(data);m['zero_normalized_output_groups']=sum(r['precision'] is None for r in data)
        m['micro']={'precision':div(m['tp'],m['tp']+m['fp']),'recall':div(m['tp'],m['core_gold']),'f1':fscore(m['tp'],m['fp'],m['core_gold'])}
        result[arm]=m
    return result
def current_receipts(split):
    b=folder(split)
    return {str(p.relative_to(b)):digest(load(p)) for sub in ('evaluation','reports','views') for p in sorted((b/sub).rglob('*.json')) if sub!='evaluation' or p.name.endswith('.out.json')}
def summary_current(split):
    b=ev(split);p=b/'summary.json'
    if not p.is_file() or not catalog_ready(split):return False
    s=load(p)
    return s.get('audit_complete') and s.get('catalog_sha')==digest(load(b/'catalog.json')) and s.get('receipt_sha')==digest(current_receipts(split))
def judge_sources(ws,b,cat,src):
    atoms,q=split_rows(b,src)
    if q:return None,None,q
    votes=None;affected=None
    for n in range(4):
        vd,flag,q=record_votes(b,ws,cat,atoms,n,affected)
        if q:return None,None,q
        if votes is None:votes=vd
        else:
            votes={k:v for k,v in votes.items() if (k[0],k[1]) not in affected};votes.update(vd)
        if not flag:
            final,q=arbitrate(b,ws,cat,atoms,votes,n)
            if q is None:break
            if q['kind']!='conflict_omission':return None,None,q
            flag=q['omissions']
        affected=set(flag)
        atoms,q=split_rows(b,src,atoms,flag,n+1)
        if q:return None,None,q
    else:return None,None,{'kind':'unresolved_atomization','affected':list(affected),'pending':[]}
    return atoms,final,None

def prefetch(split):
    """Offer review work for each group with the whole planned roster already sealed."""
    if not catalog_ready(split):
        return prepare_catalog(split)
    b=ev(split);ws=worlds(split);cat=load(b/'catalog.json');arms=expected_arms(split)
    result=dict(kind='per_group',pending=[],groups={})
    for g,w in ws.items():
        subset={g:w};src,_,missing=collect(split,subset,arms)
        if missing:
            result['groups'][g]=dict(kind='reports_pending',missing=missing)
            continue
        _,_,ticket=judge_sources(subset,b,cat,src)
        result['groups'][g]=ticket or dict(kind='review_complete',pending=[])
        if ticket: result['pending'].extend(ticket.get('pending',[]))
    return result

def advance(split,arms=None):
    r=prepare_catalog(split)
    if r['kind']!='catalog_ready':return r
    ws=worlds(split);b=ev(split);arms=expected_arms(split) if arms is None else list(arms)
    cat=load(b/'catalog.json');src,ix,missing=collect(split,ws,arms)
    if missing:return {'kind':'reports_pending','pending':[],'missing':missing}
    seal_packet(b/'index.json',ix)
    atoms={};final={};tickets={}
    for g,w in ws.items():
        group_atoms,group_votes,ticket=judge_sources({g:w},b,cat,{g:src[g]})
        if ticket:
            tickets[g]=ticket
        else:
            atoms.update(group_atoms);final.update(group_votes)
    if tickets:
        kinds={t['kind'] for t in tickets.values()}
        return dict(kind=next(iter(kinds)) if len(kinds)==1 else 'per_group',groups=tickets,
                    pending=[p for t in tickets.values() for p in t.get('pending',[])])
    rr,audit=measures(split,ws,cat,ix,atoms,final,arms);methods=summarize(rr,arms)
    lines(b/'assertions.jsonl',audit);save(b/'votes.json',[dict(group=g,line=k,atom=a,**r) for (g,k,a),r in sorted(final.items())])
    receipt=current_receipts(split)
    summary=dict(split=split,phase='scored',audit_complete=True,methods=methods,metric_rows=rr,catalog_sha=digest(cat),receipt_sha=digest(receipt),unique_atoms=len(final),
                 initial_full_agreement=sum(same(v['votes']['qa1'])==same(v['votes']['qa2']) for v in final.values()))
    save(b/'scoring_receipt.json',receipt);save(b/'summary.json',summary)
    return {'kind':'scored','pending':[],'summary':str((b/'summary.json').relative_to(ROOT))}
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('stage',choices=['next','catalog','prefetch']);parser.add_argument('split');parser.add_argument('--arms',nargs='+');args=parser.parse_args()
    print(json.dumps(prepare_catalog(args.split) if args.stage=='catalog' else prefetch(args.split) if args.stage=='prefetch' else advance(args.split,args.arms),ensure_ascii=False))
