"""Close immediate parent context without changing any original development statement."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,rows,save,lines,digest

def prepare(inputs_only=False):
    art=ROOT/'artifacts'
    old=art/'local/pilot4_probe'
    out=art/'local/pilot4_parent'
    m=load(art/'pilot/pilot4_manifest.json')
    fragments={}; people={}
    for g in m['groups']:
        folder=ROOT/m['base']/g['split']/g['group']/'snapshot'
        people.update({a['id']:a['nickname'] for a in rows(folder/'accounts.jsonl')})
        fragments.update({f['id']:f for p in rows(folder/'pages.jsonl') for f in p['fragments']})
    qs=rows(old/'public.jsonl'); labels={r['id']:r for r in rows(old/'evaluator.jsonl')}; different=[]
    for q in qs:
        known={f['id'] for f in q['fragments']}
        fixed=[]
        for f in q['fragments']:
            parent=f['parent']
            if parent and parent not in known:
                p=fragments[parent]
                fixed.append({'id':parent,'author_id':p['author'],'display':people[p['author']],'post':p['post'],
                     'parent':p['parent_comment'],'reply_to':p['reply_to'],'text':p['text'],'mentions':p['mentions'],'posted':p['published']})
                known.add(parent)
            fixed.append(f)
        if q['fragments']!=fixed:
            different.append(q['id'])
        q['fragments']=fixed
        labels[q['id']]['input_sha']=digest(q)
    lines(out/'public.jsonl',qs); lines(out/'evaluator.jsonl',labels.values())
    if not inputs_only:
        lines(out/'cache.jsonl',[r for r in rows(old/'native_raw.jsonl') if r['id'] not in different])
    save(out/'changed.json',different)
    return different
if __name__=='__main__': print(prepare())
