"""Blind citation audit of unregistered free-text predictions, with only observed context."""
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_tasks import register,RUN
from src.alignment_tasks import ART,fixed_inputs
from src.study_io import rows,load,save,digest
from scripts.system_results import refids
def prepare():
    rs=rows(ART/'local/system_rows.jsonl');out={}
    histfile=ART/'local/claim_review_history.json';hist=load(histfile) if histfile.exists() else {}
    oldfile=ART/'local/claim_review_tickets.json'
    if oldfile.exists():
        for g,t in load(oldfile).items():
            if t not in hist.setdefault(g,[]):hist[g].append(t)
    for group,(v,_) in fixed_inputs().items():
        claims={}
        for r in rs:
            if r['group']!=group:continue
            for claim in r['extra_claims']:
                ids=refids(claim);posts={v.fragments[i]['post'] for i in ids if i in v.fragments}
                ctx=sorted(i for i in r['seen'] if i in ids or v.fragments[i]['post'] in posts)
                k=digest([claim,ctx])[:16]
                claims[k]={'case':k,'assertion':claim,'visible_same_thread':ctx}
        done={j['case'] for t in hist.get(group,[]) if (RUN/t/'answer.json').exists() for j in load(RUN/t/'answer.json')['judgments']}
        claims={k:c for k,c in claims.items() if k not in done}
        selected={i for c in claims.values() for i in c['visible_same_thread']}
        packet={'target':v.target,'assertions':list(claims.values()),'dictionary':{i:v.compact(v.fragments[i]) for i in sorted(selected)}}
        prompt='仅审核每条命题自己的已引原句及该行允许的已读语境。不要用其他行的材料。判断命题的每一项重要细节是否能够由所引原句推出，额外语境只能用于理解或否证。尤其注意把打算说成做完、发布日期说成活动日、票根说成到场。每一行都返回 {"judgments":[{"case":"原case","entails":"yes/no/uncertain","why":"简短原因"}]}。不知实验方法与私有真值，不补猜。'
        if claims:out[group]=register('claimaudit-'+digest(packet)[:16],'static',prompt,packet)
    for g,t in out.items():
        if t not in hist.setdefault(g,[]):hist[g].append(t)
    save(histfile,hist)
    return out
if __name__=='__main__':print(prepare())
