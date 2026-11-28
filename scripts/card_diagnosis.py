"""Post-profile localization with two visible-input ablations and matched page costs."""
from copy import deepcopy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,save,digest
from src.navigation import Replay
from src.visible_study import Visible
from src.visible_priority import prioritize
from src.study_tasks import RUN,register
from scripts.paired_diagnosis import WORK
from scripts.score_search_diagnosis import worlds
TASK='Choose one next work from this fictional account to discover a supported new fact about the target beyond the target’s own writing. You may read the work and one directly linked comments page. Rank ALL provided work IDs in strict order and briefly explain. Return {"ranking":["id",...],"why":"..."} using only displayed information.'
def prepare():
    tracks=load(WORK/'nav_tickets.json')['general'];world=worlds();all_rows=[];tickets={}
    for g,t in tracks.items():
        ev=world[g];v=Visible(ev.snapshot);env=Replay(ev.snapshot,64);first=None;best=None
        ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        needed={c['fragment'] for fid in ext for ss in ev.support[fid]['sets'] for c in ss}
        for key in load(RUN/t/'state.json')['visited'][1:]:
            pg=env.step(key)
            if pg['owner']==ev.target or pg['kind']!='open_profile':continue
            cards=[a for a in pg['actions'] if a['kind']=='open_post' and a['to'] not in env.seen]
            if len(cards)<2:continue
            seen=ev.visible_fragments(env.seen)
            counts={}
            for card in cards:
                work=ev.pages[card['to']]
                comments=[a['to'] for a in work['actions'] if a['kind']=='load_more_comments' and a['to'] not in env.seen][:1]
                after=ev.visible_fragments([work['id'],*comments])
                counts[work['id']]={'useful_fragment':bool((after-seen)&needed),'complete_new':len((ev.supported(seen|after)-ev.supported(seen))&ext),'cost':1+len(comments)}
            case=(list(env.seen),cards,counts,[a['to'] for a in prioritize(env) if a['to'] in counts])
            if first is None:first=case
            if any(c['useful_fragment'] for c in counts.values()):
                best=case;break
        selection=best or first
        if selection is None:
            all_rows.append({'group':g,'eligible':False});continue
        path,cards,out,rule=selection
        all_rows.append(dict(group=g,eligible=True,prefix=path,counts=out,rule=rule,oracle_condition=best is not None))
        for arm in ['full','no_comment','no_card_title']:
            pages=[deepcopy(v.page(v.pages[k])) for k in path];cs=deepcopy(cards)
            for pub in pages:
                if arm=='no_card_title':
                    for e in pub['new_links']:
                        if e['to'] in out:e['label']='[work title withheld]'
                if arm=='no_comment':
                    for f in pub['fragments']:
                        if v.fragments[f['id']]['kind']=='comment':f['text']='[comment wording withheld]'
            if arm=='no_card_title':
                for card in cs:card['label']='[work title withheld]'
            obs={'target':{'id':v.target,'nickname':v.people[v.target]},'pages':pages,'candidates':sorted(cs,key=lambda x:digest(['rank-card',x['to']]))}
            tk=register('d2-card-'+arm+'-'+digest(obs)[:16],'static',TASK,obs);tickets.setdefault(arm,{})[g]=tk
    save(WORK/'card_choices.json',all_rows);save(WORK/'card_tickets.json',tickets);return tickets
def score():
    rs=load(WORK/'card_choices.json');ts=load(WORK/'card_tickets.json');out=[]
    for r in rs:
        if not r['eligible']:continue
        counts=r['counts'];cas={'group':r['group'],'oracle':r['oracle_condition'],'options':len(counts),'useful_options':sum(x['useful_fragment'] for x in counts.values()),'closable_options':sum(x['complete_new']>0 for x in counts.values()),'arms':{}}
        for a in [*ts,'visible_rule']:
            rank=r['rule'] if a=='visible_rule' else load(RUN/ts[a][r['group']]/'answer.json')['ranking']
            if len(rank)!=len(set(rank)) or set(rank)!=set(counts):raise ValueError('ranking does not cover the candidate set')
            cas['arms'][a]=counts[rank[0]]
        out.append(cas)
    save(WORK/'card_scored.json',out)
    return {'eligible':len(out),'source_containing_evidence':sum(x['oracle'] for x in out),'options':sum(x['options'] for x in out),'useful_options':sum(x['useful_options'] for x in out),'closable_options':sum(x['closable_options'] for x in out),'uniform_expected_useful':sum(x['useful_options']/x['options'] for x in out),'useful_top':{m:sum(r['arms'][m]['useful_fragment'] for r in out) for m in [*ts,'visible_rule']},'complete_top':{m:sum(r['arms'][m]['complete_new'] for r in out) for m in [*ts,'visible_rule']}}
if __name__=='__main__':print(score() if '--score' in sys.argv else prepare())
