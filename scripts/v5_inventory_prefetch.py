"""Prepare the registered mixed-inventory packets without releasing a partial reference."""
from pathlib import Path
import argparse
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_score import ev,worlds,read_review,reply,folder,pages,MAP,proof_ok,fragments,job
from src.study_io import load,digest

def prefetch(split):
    b=ev(split);scheduled=[]
    for group,world in worlds(split).items():
        source={role:b/'inventory'/role/(group+'.json') for role in ('qa1','qa2')}
        if not all(reply(path).exists() for path in source.values()):continue
        candidates={'generator':load(folder(split)/'gold'/(group+'.json'))['facts']}
        candidates.update({role:read_review(path,group)['facts'] for role,path in source.items()})
        source_fragments=fragments(world);mixed={}
        for origin,facts in candidates.items():
            for i,fact in enumerate(facts):
                cites=fact['supports'];certainty=fact.get('certainty','supported')
                if not proof_ok(cites,source_fragments) or certainty=='supported' and not cites:
                    raise ValueError(('invalid source inventory proof',group,origin,i))
                uid=digest([group,origin,i,fact['text'],cites])[:11]
                mixed[uid]=dict(id=uid,text=fact['text'],supports=cites,certainty=certainty)
        packet=dict(instructions=MAP,group=group,target=world['target'],pages=pages(world),
                    proposals=[mixed[k] for k in sorted(mixed)])
        # Frozen full preparation verifies this same visible packet byte-for-byte.
        p=job(b,'mapping','blind',group,packet)
        if not reply(p).exists():scheduled.append(group)
    return scheduled
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('split');print(' '.join(prefetch(p.parse_args().split)))
