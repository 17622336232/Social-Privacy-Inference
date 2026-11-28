"""Batch transport for official fixed-material event packets, with observed native bytes and time."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load, save, put
from scripts.v5_trials import BASE, MODEL, EFFORT, stamp, locked, file_lock, formal_split, validate_test
from scripts.v5_mechanism import PAIR, ROLE
from scripts.v5_methods import resolve_probes


def execute(split, arm, batch, verb, answer_path=None):
    root = BASE/split
    groups = sorted(p.stem for p in (root/'public').glob('*.json'))[4*batch:4*(batch+1)]
    if batch<0 or not groups:
        raise ValueError('unregistered event batch')
    if formal_split(split):
        validate_test(split,groups,'method')
    official = root/'fixed_events'/arm
    job = root/'event_trials'/arm/f'batch_{batch:03d}'
    with file_lock(job):
        record = job/'receipt.json'
        if record.exists():
            return dict(status='sealed')
        docs = [load(official/(g+'.json')) for g in groups]
        packet = dict(groups=docs, instructions='Treat each group independently and follow its packet. '
                      'Return {"answers":[{"group":"group id","response":{...the required answer...}},...]}.')
        locked(job/'request.json',packet)
        if not (job/'session.json').exists():
            save(job/'session.json',dict(split=split,arm=arm,batch=batch,groups=groups,first_read_utc=stamp(),
                                         model=MODEL,effort=EFFORT))
        if verb=='read':
            return packet
        raw = Path(answer_path).read_text()
        answers = json.loads(raw)['answers']
        if len(answers)!=len(groups) or set(r.get('group') for r in answers)!=set(groups):
            raise ValueError('exactly one response required for each event case')
        responses = {r['group']:r['response'] for r in answers}
        for p in docs:
            result = responses[p['group']]
            if arm=='structured':
                result = resolve_probes(p['target'],p['pages'],result,p['pairs'],p['roles'])
            for k,labels in [('pairs',PAIR),('roles',ROLE)]:
                if len(result[k])!=len(p[k]) or any(x not in labels for x in result[k]):
                    raise ValueError('event labels, order or dimensions invalid')
        output = job/'answer.json'
        if output.exists() and output.read_text()!=raw:
            raise ValueError('old batch answer differs, inspect interruption')
        put(output,raw)
        for g in groups:
            locked(official/(g+'.out.json'),responses[g])
        inp = job/'request.json'
        save(record,dict(model=MODEL,effort=EFFORT,groups=groups,input_bytes=inp.stat().st_size,
                         output_bytes=output.stat().st_size,input_sha256=hashlib.sha256(inp.read_bytes()).hexdigest(),
                         output_sha256=hashlib.sha256(output.read_bytes()).hexdigest(),last_submit_utc=stamp()))
        return dict(status='sealed')


if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('split');arg.add_argument('arm',choices=('direct','local','structured','reference'))
    arg.add_argument('batch',type=int);arg.add_argument('verb',choices=('read','submit'));arg.add_argument('answer_path',nargs='?')
    x=arg.parse_args()
    print(json.dumps(execute(x.split,x.arm,x.batch,x.verb,x.answer_path),ensure_ascii=False,separators=(',',':')))
