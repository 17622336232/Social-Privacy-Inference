"""Mailboxes for independent subscribed model sessions. Only the assigned ticket is used.
The transport returns visible O, never evaluator data. Every verb and exact reply is journalled.
A private ticket is an opaque random handle. Only the experiment driver creates tickets.
"""
import argparse,fcntl,json,os,re,sys,time
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save,put,digest,canonical
from src.navigation import Replay
from src.visible_study import Visible
HOME=ROOT/'artifacts/local/actor_sessions'
def now(): return datetime.now(timezone.utc).isoformat()
def record(folder,event):
    with (folder/'trace.jsonl').open('a') as f:
        f.write(canonical({'utc':now(),**event})+'\n');f.flush();os.fsync(f.fileno())
def show(ticket,op,value=None):
    if not re.fullmatch('[0-9a-f]{20}',ticket):raise ValueError('invalid ticket')
    folder=HOME/ticket
    if not folder.is_dir():raise ValueError('unassigned')
    with (folder/'lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        meta=load(folder/'control.json'); state=load(folder/'state.json')
        if op=='submit':
            if (folder/'raw.txt').exists():
                if (folder/'raw.txt').read_text()==value:
                    # A process may have stopped between the raw and parsed writes.
                    if not (folder/'answer.json').exists():save(folder/'answer.json',json.loads(value))
                    return {'saved':True}
                raise ValueError('already submitted')
            parsed=json.loads(value)
            if not isinstance(parsed,dict):raise ValueError('response must be JSON object')
            if meta['kind']=='navigation' and not state.get('done'):
                raise ValueError('finish the registered page budget first')
            put(folder/'raw.txt',value);save(folder/'answer.json',parsed)
            record(folder,{'op':op,'raw_sha':digest(value)})
            return {'saved':True}
        if (folder/'raw.txt').exists():raise ValueError('response already sealed')
        if meta['kind']!='navigation':
            if op!='read':raise ValueError('static packet')
            raw=(folder/'input.txt').read_text()
            record(folder,{'op':op,'input_sha':digest(raw),'chars':len(raw)})
            return raw
        if op not in ('read','visit'):raise ValueError('action')
        from src.study_tasks import snapshot_path
        visible=Visible(snapshot_path(meta['snapshot']));env=Replay(visible.path,meta['budget'])
        for pg in state['visited'][1:]:env.step(pg)
        if op=='visit':
            action=json.loads(value);key=action['page']
            if key not in {e['to'] for e in env.actions()}:raise ValueError('not in the current frontier')
            page=env.step(key)
        else:
            page=list(env.seen.values())[-1]
        reply={'objective':meta['instructions'],'target':{'id':env.entry['target'],'name':visible.people[env.entry['target']]},
               'page':visible.page(page),'spent':len(env.seen),'budget':env.budget,'frontier':env.actions()}
        if meta['key'].startswith('d2-nav-priority-'):
            from src.visible_priority import prioritize
            reply['frontier']=prioritize(env)
        if meta['key'].startswith(('focus','plan')) and '-structured-' in meta['key']:
            from src.source_agenda import agenda
            reply['observed_sources']=agenda(env,visible.people)
            if meta['key'].startswith('plan'):
                from src.source_agenda import forecast
                reply['path_forecast']=forecast(env,visible.people)
        state={'visited':list(env.seen),'done':not env.actions()}
        save(folder/'state.json',state)
        record(folder,{'op':op,'raw_action':value,'observation':reply,'obs_sha':digest(reply)})
        return reply
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('ticket');p.add_argument('op',choices=['read','visit','submit'])
    a=p.parse_args()
    v=sys.stdin.read() if a.op!='read' else None
    try:
        out=show(a.ticket,a.op,v)
    except (ValueError,KeyError,FileNotFoundError) as e:
        p.exit(2,'Rejected: '+str(e)+'\n')
    print(out if isinstance(out,str) else canonical(out))
