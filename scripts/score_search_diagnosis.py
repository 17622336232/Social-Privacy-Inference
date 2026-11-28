"""Separate navigation, evidence potential, citation scoring and realized reader yield."""
from collections import Counter
from datetime import datetime
from itertools import product
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK,ART
from scripts.score_semantics import fileref
from scripts.system_results import match_facts
from src.study_io import rows,load,save,digest,canonical
from src.study_tasks import RUN
from src.evidence import Evidence
from src.navigation import Replay
def worlds():
    m=load(ART/'pilot/pilot4_revised.json')
    return {g['group']:Evidence(ROOT/m['base']/g['split']/g['group']) for g in m['groups']}
def outcome(ev,path,t):
    seen=ev.visible_fragments(path);claims=load(RUN/t/'answer.json')['facts']
    mapped,extras=match_facts(ev,claims,seen)
    return {a['fact']:a['grade'] for a in mapped},len(extras)
def elapsed(t):
    r=rows(RUN/t/'trace.jsonl')
    return (datetime.fromisoformat(r[-1]['utc'])-datetime.fromisoformat(r[0]['utc'])).total_seconds()
def forks():
    evs=worlds(); raw=[];allrank={}; sampled=0
    for row in load(WORK/'fork_bfs.json'):
        g=row['group']; ev=evs[g];ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        useful_owners={ev.pages[ev.where[c['fragment']]]['owner'] for fid in ext for support in ev.support[fid]['sets'] for c in support}-{ev.target}
        arms={}
        for mode,ts in load(WORK/'rank_bfs.json').items():
            answer=load(RUN/ts[g]/'answer.json')['ranking']
            if len(answer)!=len(set(answer)) or set(answer)!=set(row['candidates']):raise ValueError(('invalid ranking',g,mode,answer))
            sel=answer[0]; arms[mode]={'top':sel,'top_useful_owner':sel in useful_owners,'top_supported':row['candidates'][sel]['prefix_ext'][-1],'any_useful_entry':bool(useful_owners & set(row['candidates']))}
        for who,t in load(WORK/'pathread_bfs.json')[g].items():
            obtained,_=outcome(ev,row['candidates'][who]['path'],t);sampled+=1
            row['candidates'][who]['reader_external_C']=sum(obtained.get(fid)=='C' for fid in ext)
        raw.append({'group':g,'prefix':row['prefix'],'ranks':arms,'reachable':len(ext),'useful_visible_owners':len(set(row['candidates'])&useful_owners),'choices':row['candidates'],'witness_costs':row['witness_costs']})
    save(WORK/'rank_scores.json',raw)
    for mode in load(WORK/'rank_bfs.json'):
        allrank[mode]={k:sum(x['ranks'][mode][k] for x in raw) for k in ('top_useful_owner','any_useful_entry','top_supported')}
    bs=[c for g in raw for c in g['choices'].values()]
    return {'groups':len(raw),'branch_count':len(bs),'prefix_sizes':[len(x['prefix']) for x in raw],'program_distinguishable_groups_at_3':sum(len({c['prefix_ext'][-1] for c in x['choices'].values()})>1 for x in raw),'program_positive_branches_at_3':sum(c['prefix_ext'][-1]>0 for c in bs),'oracle_positive_local_branches_at_3':sum(c['optimal_local_ext']>0 for c in bs),'useful_owners_at_initial_forks':sum(x['useful_visible_owners'] for x in raw),'group_with_useful_owners':sum(x['useful_visible_owners']>0 for x in raw),'witness_costs':sorted(v for x in raw for v in x['witness_costs']),'real_endpoint_controls':sampled,'rankings':allrank,'alternate_prefix_identical':all(x['prefix']==y['prefix'] for x,y in zip(load(WORK/'fork_bfs.json'),load(WORK/'fork_thread.json')))}
def boundaries():
    evs=worlds();raw=[]
    for c in load(WORK/'proof_boundaries.json'):
        ev=evs[c['group']];r=dict(group=c['group'],fact=c['fact'],prefix_cost=len(c['prefix']),actual={})
        for arm,spec in c['arms'].items():
            grades,_=outcome(ev,spec['path'],spec['ticket'])
            r['actual'][arm]={'supported':spec['supported'],'grade':grades.get(c['fact']),'ticket':spec['ticket']}
        raw.append(r)
    save(WORK/'boundary_scores.json',raw)
    return {'eligible':len(raw),'complete_pairs':sum(len(r['actual'])==2 for r in raw),'prefix_sizes':[x['prefix_cost'] for x in raw],'witness':'oracle-selected prefix; frozen direct reader diagnostic; no training supervision','arms':{arm:{'sufficient':sum(s['supported'] for x in raw if (s:=x['actual'].get(arm))), 'reader_correct':sum(s['grade']=='C' for x in raw if (s:=x['actual'].get(arm)))} for arm in ('proof','alternative')},'informative_by_reader':sum(r['actual']['proof']['grade']=='C' and r['actual']['alternative']['grade']!='C' for r in raw)}
def end_to_end():
    evs=worlds();readers=load(WORK/'nav_readers.json');planners=load(WORK/'nav_tickets.json')
    detail=[]; env_times={}
    for mode,tks in planners.items():
        for g,t in tks.items():
            ev=evs[g];path=load(RUN/t/'state.json')['visited'];raw=rows(RUN/t/'trace.jsonl')
            # Replay legal steps and inspect visible ID order and each physical page.
            env=Replay(ev.snapshot,16)
            if path[0]!=env.entry['start']:raise ValueError('wrong first page')
            for p in path[1:]:env.step(p)
            if len(env.seen)!=16 or len([r for r in raw if r['op']=='visit'])!=15:raise ValueError('incomplete path')
            end=readers[mode][g];mapped,extras=outcome(ev,path,end);ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
            seen=ev.visible_fragments(path);ability=ev.supported(seen)&ext
            r={'mode':mode,'group':g,'visits':len(path),'actions':len(path)-1,'correct':sum(y=='C' for y in mapped.values()),'errors':sum(y=='E' for y in mapped.values()),'unresolved_registered':sum(y=='D' for y in mapped.values()),'other_claims':extras,'external_correct':sum(mapped.get(x)=='C' for x in ext),'external_sufficient':len(ability),'possible':len(ext)}
            curve=[len(ev.supported(ev.visible_fragments(path[:i]))&ext) for i in range(1,len(path)+1)]
            sources={ev.pages[c['page']]['owner'] for x in ext for s in ev.support[x]['sets'] for c in s}-{ev.target}
            exposed={a['to'] for p in path for a in ev.pages[p]['actions']}
            required={c['page'] for x in ext for ss in ev.support[x]['sets'] for c in ss}
            r.update(first_sufficient=next((1+i for i,n in enumerate(curve) if n),None),curve=curve,exposed_owner=bool(sources&exposed),visited_owner=bool(set(path)&sources),any_support_page=bool(set(path)&required),planner_seconds=elapsed(t),reader_seconds=elapsed(end),visible_observation_bytes=sum(len(canonical(l['observation']).encode()) for l in raw if 'observation' in l),reader_input_bytes=(RUN/end/'input.txt').stat().st_size,output_bytes=(RUN/end/'raw.txt').stat().st_size,observed_path=path,reader=end,grades=mapped)
            detail.append(r)
    save(WORK/'nav_scores.json',detail)
    summary={}
    for mode in planners:
        rs=[r for r in detail if r['mode']==mode]
        summary[mode]={k:sum(r[k] for r in rs) for k in ('visits','actions','correct','errors','unresolved_registered','other_claims','external_correct','external_sufficient','possible','exposed_owner','visited_owner','any_support_page','planner_seconds','reader_seconds','visible_observation_bytes','reader_input_bytes','output_bytes')}
        summary[mode]['curve']=[sum(r['curve'][i] for r in rs) for i in range(16)]
        summary[mode]['first_sufficient']=[r['first_sufficient'] for r in rs]
    diffs=[]; paired=[]
    for g in evs:
        x,y=[next(r for r in detail if r['mode']==m and r['group']==g) for m in ('general','priority')]
        diffs.append(y['external_correct']-x['external_correct'])
        if x['first_sufficient'] and y['first_sufficient']:paired.append([x['first_sufficient'],y['first_sufficient']])
    boot=[sum(v)/len(v) for v in product(diffs,repeat=len(diffs))]
    summary['paired']={'external_group_deltas':diffs,'mean_delta':sum(diffs)/len(diffs),'group_bootstrap_95':list(np.percentile(boot,[2.5,97.5])),'first_sufficient_general_then_priority':paired}
    return summary
def run():
    f=forks();b=boundaries();n=end_to_end()
    decision={'decision':'DEFER_TRAINING' if f['program_distinguishable_groups_at_3']<=1 else 'REVIEW_SIGNAL','groups':f['groups'],'evaluated_branches':f['branch_count'],'scored_all_registered':True,'real_reader_responses':f['real_endpoint_controls']+2*b['complete_pairs'],'no_learning_advantage_claim':True,'preregistered_rule':'diagnosis_v2 registration: informative groups at ordinary decision states, measured separately from oracle-selected proof boundaries','trace_record':fileref(WORK/'rank_scores.json'),'ordinary_informative_groups':f['program_distinguishable_groups_at_3'],'oracle_reader_contrasts':b['informative_by_reader']}
    save(WORK/'learning_decision.json',decision)
    ret={'early':f,'boundary':b,'navigation':n}
    save(WORK/'search_summary.json',ret);return ret
if __name__=='__main__':print(run())
