"""Blind new-cohort retest of independently represented positive and negative time constraints."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from scripts import v6_alignment_study as trial
from scripts.v5_trials import locked
from src import v6_alignment
from src.study_io import digest
from src.v6_time_constraints import compare, slot_parts
from src.v6_time_worlds import BASE, SPLIT, prepare as worlds

STORE=BASE/SPLIT
PAPER=ROOT/'artifacts/paper/v6/temporal_retest'
BASE_PARSE=v6_alignment.parse

EXTRACTION = """ Separate positive time coordinates from explicit exclusions in the local source: include optional "excluded_slots":[{"slot":"morning/afternoon/evening phrase or numbered round explicitly ruled out","evidence":["local anchor ID"]}]. Return [] if none. Use the original words or a synonymous clearly identifiable Chinese time phrase. "Only first round" alone rules out no time of day. If a source says a scheduled event never took place, use event=no_event. Keep texts that describe an actual event and contrast later unobserved sessions distinct. Otherwise preserve partial coordinates exactly as explicitly observed, without assuming every turn number is globally unique."""


def constrain(x,y):
    out=compare(x,y)
    if out is None:
        return None
    for a,b in ((x,y),(y,x)):
        positive=slot_parts(b['coordinates'].get('slot'))
        if any(p and p.items()<=positive.items() for p in a.get('excluded_slots',[])):
            return None
    return out


def extracted(packet,answer):
    inputs=BASE_PARSE(packet,answer)
    valid={f['id'] for page in packet['pages'] for f in page['fragments']}
    for row in answer['mentions']:
        key=row['anchor']
        result=[]
        for item in row.get('excluded_slots',[]):
            witnesses=set(item['evidence'])
            if key not in witnesses or not witnesses<=valid:
                raise ValueError('time exclusion requires its visible local source')
            test=slot_parts(item['slot'])
            if test:
                result.append(test)
        inputs[key]['excluded_slots']=result
    return inputs


@contextmanager
def relation(enabled=True):
    old=v6_alignment.pair_strength
    original=v6_alignment.parse
    v6_alignment.pair_strength=constrain if enabled else compare
    v6_alignment.parse=extracted
    try:
        yield
    finally:
        v6_alignment.pair_strength=old
        v6_alignment.parse=original


def infer(packet,answer,globally):
    with relation():
        return v6_alignment.infer(packet,answer,globally)


def stage():
    manifest=worlds()
    files=('scripts/v6_temporal_retest.py','src/v6_time_worlds.py','src/v6_time_constraints.py',
           'src/v6_alignment.py','scripts/v6_alignment_study.py','artifacts/gates/versions/v6/time_repair_protocol.md')
    registration={'files':{p:digest((ROOT/p).read_text()) for p in files},'data':manifest,
                  'model':'gpt-6.1-terra','effort':'medium','status':'locked independent development'}
    locked(STORE/'registration.json',registration)
    pending=[]
    ids=trial.batches()
    for arm in trial.ARMS:
        for b in range(len(ids)//2):
            dir=STORE/'mechanism'/arm/f'batch_{b:02d}'
            meaning=' A notice explicitly saying the proposed occurrence never happened is no_event for both query types. '
            instructions=trial.INSTRUCTIONS+meaning+trial.STRATEGY[arm]
            if arm=='extract':
                instructions+=EXTRACTION
            doc={'instructions':instructions,'groups':[trial.case(g) for g in ids[2*b:2*b+2]]}
            locked(dir/'request.json',doc)
            if not (dir/'receipt.json').exists():
                pending.append({'arm':arm,'batch':b})
    return pending


@contextmanager
def namespace():
    keys={'STORE':STORE,'PAPER':PAPER,'SPLIT':SPLIT,'infer':infer,'prepare':stage}
    orig={k:getattr(trial,k) for k in keys}
    for k,v in keys.items():
        setattr(trial,k,v)
    try:
        yield
    finally:
        for k,v in orig.items():
            setattr(trial,k,v)


def operate(action,arm=None,batch=None,answer=None):
    with namespace():
        if action=='prepare':
            return stage()
        if action=='score':
            return trial.score()
        return trial.serve(arm,batch,action,answer)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['prepare','score','read','submit'])
    p.add_argument('arm',choices=trial.ARMS,nargs='?')
    p.add_argument('batch',type=int,nargs='?')
    p.add_argument('response',nargs='?')
    a=p.parse_args()
    print(json.dumps(operate(a.action,a.arm,a.batch,a.response),ensure_ascii=False,separators=(',',':')))
