"""Run deterministic navigation reference policies and the witnessed branch-label diagnostic."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,save,rows,lines,digest
from src.alignment_tasks import fixed_inputs,ART,RUN
from src.evidence import Evidence
from src.navigation import Replay
from src.source_agenda import forecast
from scripts.system_results import match_facts
def run():
    records=[];cases=load(ART/'local/branch_paths.json');branch=[]
    for gid,(v,_) in fixed_inputs().items():
        ev=Evidence(v.path.parent);ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        for strat in ('fifo','relationship'):
            for budget in (8,16):
                env=Replay(v.path,budget)
                while front:=env.actions():
                    choice=front[0]['to']
                    if strat=='relationship':
                        opts=forecast(env,v.people)['options']
                        if opts:
                            term=opts[0]['next'];choice=term if isinstance(term,str) else term[0]
                        else:
                            previews=[a for a in front if a['kind'] in ('load_more_comments','open_post')]
                            if previews:choice=previews[0]['to']
                    env.step(choice)
                records.append({'group':gid,'method':strat,'budget':budget,'path':list(env.seen),'external_acquired':len(ev.supported(ev.visible_fragments(env.seen))&ext)})
        for row in [c for c in cases if c['group']==gid]:
            ans=load(RUN/row['ticket']/'answer.json')['facts']
            visible=ev.visible_fragments(row['pages']);known,extra=match_facts(ev,ans,visible)
            c=sum(o['grade']=='C' for o in known);e=sum(o['grade']=='E' for o in known)
            branch.append({'group':gid,'arm':row['arm'],'C':c,'E':e,'U':c-2*e,'D':len(extra)+sum(o['grade']=='D' for o in known),
                           'external_model_C':sum(o['grade']=='C' and o['fact'] in ext for o in known),
                           'external_upper':len(ev.supported(visible)&ext)})
    lines(ART/'local/selection_reference.jsonl',records);lines(ART/'local/branch_model_labels.jsonl',branch)
    compared=[]
    for g,_ in fixed_inputs().items():
        b={r['arm']:r for r in branch if r['group']==g}
        for h in [1,3]:
            rowa,rowb=b['A'+str(h)],b['alternative'+str(h)]
            compared.append({'h':h,'delta_U':rowa['U']-rowb['U'],'external_diff':rowa['external_model_C']-rowb['external_model_C'],
                             'a_gain':rowa['U']-b['prefix']['U'],'b_gain':rowb['U']-b['prefix']['U']})
    summary={'sampled_development_states':4,'real_static_reader_responses':len(branch),
             'branch_pairs':{str(h):{'n':4,'nonzero_registered_U':sum(r['h']==h and r['delta_U']!=0 for r in compared),
                                     'nonzero_external':sum(r['h']==h and r['external_diff']!=0 for r in compared)} for h in (1,3)},
             'branch_ends_with_registered_external_support':sum(r['external_upper']>0 for r in branch if r['arm']!='prefix'),
             'actual_BQ_training_labels':0,'reader':'same frozen model, direct factual readout; diagnostic, not certified R_J training labels',
             'references':[{ 'method':m,'budget':b,'external_acquired':sum(r['external_acquired'] for r in records if (r['method'],r['budget'])==(m,b))}
                           for m in ('fifo','relationship') for b in (8,16)]}
    save(ART/'pilot/branch_diagnostic.json',summary);return summary
if __name__=='__main__':print(run())
