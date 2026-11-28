"""Order only already-visible actions; this search policy has no evaluator or unvisited data."""
from collections import Counter, defaultdict
import re

POSITIVE=re.compile(r"一起|一块|那回|上回|上次|当时|合照|合影|照片|签到|记录|还在|票根|留着|纠正|更正|记错|补上|旧场|老场|当面|临时|没去|没来|那天|现场|我拍|我记|你拍|你记|我们|搭手|咱俩")
DATE=re.compile(r"\d+月\d+日|上周|周[一二三四五六日末]")
def grams(s):
    return {s[i:i+2] for i in range(len(s)-1) if re.fullmatch(r"[\u4e00-\u9fff]{2}",s[i:i+2])}
def prioritize(env):
    target=env.entry['target'];source_words=defaultdict(set);strong=Counter()
    labels=defaultdict(set);context=defaultdict(list);works=Counter();topics=set()
    for p in env.seen.values():
        owner=p['owner']
        if p['kind']=='open_post':
            works[owner]+=1
            if owner==target:topics|=grams(p['title'])
        for edge in p['actions']:
            labels[edge['to']].add(owner)
            context[edge['to']].append(p)
        for f in p['fragments']:
            if f['kind']=='comment':
                for actor in set([f['author'],*([f['reply_to']] if f.get('reply_to') else []),*f['mentions']])-{target}:
                    source_words[actor]|=grams(f['text'])
                    if owner==target:
                        strong[actor]=max(strong[actor],min(3,len(set(POSITIVE.findall(f['text'])))+bool(DATE.search(f['text']))))
    def score(a):
        parents=context[a['to']];kind=a['kind'];who=a['to'];s=0
        if kind=='open_profile':return 2+2.2*strong[who]
        for p in parents:
            own=p['owner']; textgrams=grams(a['label'])
            if kind=='open_post' and own==target:
                x=6.6 if works[target]<2 else 3/(1+works[target]/3)
            elif kind=='open_post':
                x=3+1.25*strong[own]+min(4,len(textgrams&(topics|source_words[own])))-1.4*works[own]
            elif kind=='load_more_comments':
                quoted=' '.join(f['text'] for f in p['fragments'])
                x=2+1.5*bool(POSITIVE.search(quoted))+min(2,len(grams(quoted)&topics)/3)
                x+=1.4 if own==target and not any(strong.values()) else 0
            else:x=1 if own==target else .4
            s=max(s,x)
        return s
    # Preserve the platform's public default order as a stable tie-break.
    return sorted(env.actions(),key=lambda a:-score(a))
