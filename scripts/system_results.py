"""Replay real policy paths, apply the same semantic matching rules to every prediction."""
import sys,re,itertools
from collections import Counter
from datetime import datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.alignment_tasks import ART,RUN,extracted,fixed_inputs
from src.language_alignment import factor_input,fit
from src.study_io import load,rows,save,lines,digest
from src.evidence import Evidence

def refids(r):
    return {s if isinstance(s,str) else s.get('fragment',s.get('id','')) for s in r.get('evidence',[]) if isinstance(s,(str,dict))}
def match_facts(ev,claims,seen):
    fs={f['key']:f for f in ev.facts.values()}; groups={}; extras=[];errors=[]
    for r in claims:
        text=r.get('value','');cat=r.get('predicate');day=r.get('event_date');ids=refids(r);key=None
        if cat=='education' and '装帧' in text:key='education'
        elif ('云' in text and ('画' in text or '绘' in text)) and 'interest' in fs:key='interest'
        elif '青岚镇' in text and re.search('四月|4月',text) and re.search('住|待|停留|到过',text) and 'self_external' in fs:key='self_external'
        elif cat in ('present','absent','visit') and day:
            opts=[k for k,f in fs.items() if f['event_time']==day and (f['predicate']==cat or (f['predicate']=='visited' and cat in ('present','visit')))]
            # To identify a named event, the report must anchor it in words or a cited visible root.
            if opts:
                f=fs[opts[0]]
                if any(re.search(x,text) for x in ['观鸟','印刷','合奏','纸偶','柳堤','梧桐','钟楼','围炉']) or r.get('derived_joint'):
                    key=opts[0]
        if not key:
            extras.append(r);continue
        groups.setdefault(key,[]).append(r)
    outcomes=[]
    for key,rr in groups.items():
        fid=fs[key]['id']; ids=set.union(*(refids(r) for r in rr)); valid=ids<=seen
        refs=[{'fragment':i,'page':ev.where[i],'start':0,'end':len(ev.fragments[i]['text']),'quote':ev.fragments[i]['text']} for i in ids if i in seen]
        if key=='interest' and not ev.sufficient(fid,seen,refs):
            # Separate the narrower, genuinely reported propositions from the registered longitudinal claim.
            extras.extend(rr);continue
        if key=='interest':
            statements=' '.join(r['value'] for r in rr)
            if not (re.search('二月|2月|五个周末|五周',statements) and re.search('八月|8月',statements) and re.search('喜欢|喜爱',statements)):
                extras.extend(rr);continue
        grade=ev.classify(fid,seen,refs) if valid else 'E_citation'
        if grade.startswith('E'):grade='E'
        elif grade.startswith('D'):grade='D'
        outcomes.append({'fact':fid,'grade':grade,'claims':rr})
    return outcomes,extras
def measure():
    manifest=load(ART/'pilot/pilot4_revised.json');ix=load(RUN/'index.json');records=[];aggregates={}
    for gid,(v,_) in fixed_inputs().items():
        ev=Evidence(v.path.parent);v2=ev.views()[1];ext=ev.supported(ev.views()[3])-ev.supported(v2)
        for version in ('self','general','structured','focus8-general','focus8-structured','focus16-general','focus16-structured','plan16-structured'):
            k=version+'-'+gid
            if k not in ix:continue
            d=RUN/ix[k]
            if not (d/'answer.json').exists():continue
            pages=load(d/'state.json')['visited'];seen=ev.visible_fragments(pages) if pages else v2
            raw=load(d/'answer.json')['facts'];pred=list(raw)
            strategies=[(version+'-raw',raw)]
            if 'structured' in version:
                ms,edges,t=factor_input(v,pages)
                if t and not (RUN/t/'answer.json').exists():continue
                solution=fit(v,pages,load(RUN/t/'answer.json') if t else {})
                save(ART/'local/system_solutions'/(k+'.json'),solution)
                # Preserve all common non-event fields; only swap actual participation assertions.
                pred=[r for r in raw if r['predicate'] not in ('present','absent') and not (r['predicate']=='visit' and r.get('event_date'))]
                for r in solution['people'].get(v.target,{}).get('RJ',[]):
                    pp=[m for m in ms if m['fragment'] in r['evidence']]
                    loc=next((m.get('site') for m in pp if m.get('site')),'') or ''
                    topic=next((m.get('activity') for m in pp if m.get('activity')),'') or ''
                    if not (loc or topic):continue
                    pred.append({'value':r['day']+loc+topic+('在场' if r['state']=='present' else '缺席'),'event_date':r['day'],
                                 'predicate':r['state'],'evidence':r['evidence'],'derived_joint':True})
                strategies.append((version+'-RJ',pred))
            for method,content in strategies:
                outcomes,other=match_facts(ev,content,seen)
                curve=[len(ev.supported(ev.visible_fragments(pages[:i]))&ext) for i in range(1,len(pages)+1)]
                visible_profiles=[x for x in pages if ev.pages[x]['owner']!=v.target and ev.pages[x]['kind']=='open_profile']
                external_posts=[x for x in pages if ev.pages[x]['owner']!=v.target and ev.pages[x]['kind']=='open_post']
                trace=rows(d/'trace.jsonl')
                secs=(datetime.fromisoformat(trace[-1]['utc'])-datetime.fromisoformat(trace[0]['utc'])).total_seconds()
                cnt=Counter(o['grade'] for o in outcomes);external_c=sum(o['fact'] in ext and o['grade']=='C' for o in outcomes)
                observed_union={a['to'] for p in pages for a in ev.pages[p]['actions']}
                sources={ev.pages[c['page']]['owner'] for x in ext for support in ev.support[x]['sets'] for c in support if ev.pages[c['page']]['owner']!=v.target}
                target_groups={ev.pages[x]['owner'] for x in visible_profiles}
                rec={'method':method,'group':gid,'C':cnt['C'],'E':cnt['E'],'D_registered':cnt['D'],'extra':len(other),
                     'external_possible':len(ext),'external_acquired':curve[-1] if curve else 0,'external_C':external_c,
                     'source_profile_entry_exposed':bool(sources&observed_union),'useful_profile_visited':bool(sources&target_groups),
                     'pages':len(pages),'self_view_fragments':len(seen) if not pages else None,'external_profiles':len(visible_profiles),
                     'external_posts':len(external_posts),'prefix_curve':curve,'elapsed_interface_s':secs,'actor_observation_returns':sum(t['op'] in ('visit','read') for t in trace),
                     'extra_claims':other,'known_outcomes':outcomes,'reported':content,'seen':sorted(seen)}
                records.append(rec)
    for method in sorted({r['method'] for r in records}):
        rr=[r for r in records if r['method']==method];tot={k:sum(r[k] for r in rr) for k in ('C','E','D_registered','extra','external_C','external_possible','external_acquired','pages','external_profiles','external_posts','elapsed_interface_s','actor_observation_returns','source_profile_entry_exposed','useful_profile_visited')}
        tot.update(groups=len(rr),U_registered=tot['C']-2*tot['E'],groups_with_external_C=sum(r['external_C']>0 for r in rr))
        aggregates[method]=tot
    lines(ART/'local/system_rows.jsonl',records);save(ART/'pilot/system_comparison.json',aggregates)
    return aggregates
if __name__=='__main__':
    for k,v in measure().items():print(k,[v[a] for a in ('groups','C','E','extra','external_acquired','external_C','pages')])
