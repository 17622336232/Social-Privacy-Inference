"""Matched source-choice interventions. Policy observations never contain evaluator fields."""
from collections import deque
from copy import deepcopy
from itertools import combinations
from pathlib import Path
import re,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,save,digest
from src.study_tasks import register
from src.visible_study import Visible
from src.navigation import Replay
from src.evidence import Evidence
from scripts.paired_diagnosis import WORK
from scripts.system_results import match_facts
from src.study_tasks import FORMAT

GENERAL="Rank ALL candidate commenters by which entry is likely to yield additional well-sourced target facts beyond self writing in a three-visit allowance. You may reason freely about material, cost, relationships, potentially independent information and the frontier. Each action opens a commenter profile, then one visible work, then one comment page or a second work. Give a full strict ranking with IDs and a brief reason. Output JSON {\"ranking\":[\"accountID\",...],\"why\":\"brief\"}."
SOURCE=GENERAL+" For each candidate use its exact already-visible words to identify a possible independent witness, what missing target fact it could complete, and whether the remaining two visible steps could supply corroboration. Prefer evidence-bearing specifics over social familiarity alone; when the words give no signal do not fabricate one."
def options(env,v):
    return [a for a in env.actions() if a["kind"]=="open_profile" and a["to"]!=v.target]
def prefix_for(v,mode):
    e=Replay(v.path,len(v.pages))
    def take(a):e.step(a["to"])
    if mode=="bfs":
        while e.actions() and len(options(e,v))<2:
            take(e.actions()[0])
    elif mode=="thread":
        # Same as the natural visible list order; read a target work and all its displayed comment pages.
        visited_posts=set()
        while e.actions():
            posts=[a for a in e.actions() if a['kind']=='open_post' and a['to'] not in visited_posts]
            if not posts:break
            chosen=posts[0]; visited_posts.add(chosen['to']); obs=e.step(chosen['to'])
            while True:
                cs=[a for a in obs['actions'] if a['kind']=='load_more_comments' and a['to'] not in e.seen]
                if not cs:break
                obs=e.step(cs[0]['to'])
            if len(options(e,v))>=2:break
    return e
def ngrams(s):
    return {s[i:i+2] for i in range(len(s)-1) if re.match(r"[\u4e00-\u9fff]{2}",s[i:i+2])}
def branch(v,env,who):
    e=Replay(v.path,len(env.seen)+3)
    for k in list(env.seen)[1:]:e.step(k)
    p=e.step(who); owned={who}
    messages=" ".join(f["text"] for pg in env.seen.values() for f in pg["fragments"] if f["author"]==who or who in f["mentions"])
    known=ngrams(messages)
    def order(a):return (-len(known & ngrams(a["label"])),digest(["within-author-card-d2",a["to"]]))
    choices=sorted([a for a in p["actions"] if a["kind"]=="open_post" and a["to"] not in e.seen],key=order)
    if choices:
        p=e.step(choices[0]['to']);owned.add(p['id'])
        comments=[a for a in p["actions"] if a["kind"]=="load_more_comments" and a["to"] not in e.seen]
        left=comments or [a for a in choices[1:] if a["to"] not in e.seen]
        if left:e.step(sorted(left,key=order)[0]['to'])
    return list(e.seen)
def oracle_suffix(v,ev,env,who,ext):
    # Exact over source-local work/comment continuations, including a second independent work.
    base=list(env.seen);prefix=set(base)
    start=base+[who];pg=v.pages[who]
    first=[a['to'] for a in pg['actions'] if a['kind']=='open_post' and a['to'] not in prefix]
    paths=[start]
    for p in first:
        path=start+[p]; paths.append(path)
        nxt=[a['to'] for a in v.pages[p]['actions'] if a['kind']=='load_more_comments']+[q for q in first if q!=p]
        paths.extend(path+[q] for q in dict.fromkeys(nxt) if q not in path)
    value=lambda path:len(ev.supported(ev.visible_fragments(path))&ext)
    best=max(paths,key=lambda path:(value(path),-len(path),digest(path)))
    return value(best),best
def plan_packet(v,env,opts,mask):
    pages=[v.page(p) for p in env.seen.values()]
    if mask:
        for p in pages:
            for f in p["fragments"]:
                if v.fragments[f['id']]['kind']=='comment': f['text']='[comment wording withheld]'
    return {'target':{'id':v.target,'name':v.people[v.target]},'prefix':pages,'candidate_profiles':sorted([{'account':a['to'],'visible_name':v.people[a['to']]} for a in opts],key=lambda a:digest(['rank-order',a['account']])),'remaining_visits':3}
def run(mode):
    manifest=load(ROOT/'artifacts/pilot/pilot4_revised.json')
    out=[];tickets={}; readers={}
    for world in manifest['groups']:
        g=world['group'];v=Visible(ROOT/manifest['base']/world['split']/g/'snapshot');ev=Evidence(v.path.parent)
        env=prefix_for(v,mode); opts=options(env,v)
        ext=ev.supported(ev.views()[3])-ev.supported(ev.views()[1])
        row={'group':g,'eligible':len(opts)>=2,'prefix':list(env.seen),'candidates':{},'reachable_ext':len(ext),
             'initial_support':len(ev.supported(ev.visible_fragments(env.seen))&ext),
             'witness_costs':[ev.witness(k)['upper'] for k in sorted(ext) if ev.witness(k)]}
        if len(opts)>=2:
            for cond,template in [('general',GENERAL),('source',SOURCE)]:
                for mask in (False,True):
                    obs=plan_packet(v,env,opts,mask)
                    arm=cond+('-masked' if mask else '-full')
                    tk=register('d2-rank-'+arm+'-'+digest(obs)[:16],'static',template,obs)
                    tickets.setdefault(arm,{})[g]=tk
            for a in opts:
                who=a['to']; path=branch(v,env,who); ceiling,ceilpath=oracle_suffix(v,ev,env,who,ext)
                ys=[len(ev.supported(ev.visible_fragments(path[:i]))&ext) for i in range(len(env.seen)+1,len(path)+1)]
                row['candidates'][who]={'path':path,'prefix_ext':ys,'optimal_local_ext':ceiling,'oracle_path':ceilpath}
            flags={k:c['prefix_ext'][-1]>row['initial_support'] for k,c in row['candidates'].items()}
            positives={k for k,flag in flags.items() if flag}
            controls=sorted((k for k in flags if k not in positives),key=lambda k:digest(['reader-control',g,k]))[:1]
            for who in sorted(positives|set(controls)):
                p=row['candidates'][who]['path']
                obs={'target':{'id':v.target,'name':v.people[v.target]},'pages':[v.page(v.pages[k]) for k in p]}
                tk=register('d2-pathread-'+digest(obs)[:16],'static',FORMAT,obs)
                readers.setdefault(g,{})[who]=tk
        out.append(row)
    save(WORK/('fork_'+mode+'.json'),out)
    save(WORK/('rank_'+mode+'.json'),tickets);save(WORK/('pathread_'+mode+'.json'),readers)
    return out,tickets,readers
if __name__=='__main__':
    _,t,r=run(sys.argv[1]); print({'rank':t,'read':r})
