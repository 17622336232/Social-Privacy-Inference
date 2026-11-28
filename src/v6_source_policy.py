"""Estimate marginal *whole report* coverage for all visible destinations."""
from math import isfinite

FORMAT = """Propose the marginal probability of adding each distinct, not-yet-supported ordinary fact to the substantiated report. Cover EVERY currently legal destination, even implausible ones. A legal link indicates access, not a guarantee of any event or fact. Use the same scale for target-authored reports, entry conversation and independent posts. No bonus for visiting a new account. A title or a mention of an invitation is not a factual assertion. For each legal destination provide its destination ID, one or more visible link IDs pageID->destinationID or original fragment IDs as evidence for considering the lead, probability of obtaining each fact on the next page, and conditional probability of completing the same or another fact through one additional legal page. If no positive prospect give empty facts and follow arrays and follow_p 0. Use an identical Chinese key for an apparently identical claim anywhere in the same group; use a very short hypothetical proposition such as '目标本人记录的已发生活动参与' or a narrower topic or role when the evidence allows. Distinguish factual content inferred from already-observed evidence from potential future content, and only score genuine expected increments. Do not disclose unsupported possibilities as final facts. Respond {"groups":[{"group":"id","actions":[{"to":"id","witness":["visible ID"],"now":[["hypothesis",0.0]],"follow_p":0.0,"follow":[["hypothesis",0.0]]}]}]}. All probabilities in [0,1]. The controller will choose the legal destination or stop; provide no direct choice."""


def probability(value):
    if type(value) not in (float,int) or not isfinite(value) or not 0<=value<=1:
        raise ValueError('probability outside [0,1]')
    return float(value)


def unique_hypotheses(pairs):
    options={}
    for key,value in pairs:
        if not isinstance(key,str) or not key.strip() or len(key)>70:
            raise ValueError('hypothesis key must be a short text')
        key=key.strip()
        p=probability(value)
        options[key]=max(p,options.get(key,0.))
    return options


def ranked_actions(case, values, remaining):
    legal={v['to'] for v in case['frontier']}
    proposals=values['actions']
    if len(proposals)!=len(legal) or {a['to'] for a in proposals}!=legal:
        raise ValueError('score each and only legal frontier destination')
    fragments=set(case['visible_fragment_ids'])
    links=set(case['visible_link_ids'])
    result=[]
    for a in proposals:
        cite=set(a['witness'])
        if not cite or not cite<=fragments|links:
            raise ValueError('prospect requires a visible witness')
        if any(x in links and not x.endswith('->'+a['to']) for x in cite):
            raise ValueError('link witness does not lead to the proposed move')
        now=unique_hypotheses(a['now'])
        later=unique_hypotheses(a['follow'])
        p=probability(a['follow_p']) if remaining>1 else 0.
        # Each hypothesis can contribute at most one fact. A second visit is
        # charged only when expected, and overlapping hypotheses are discounted.
        gap=sum((1-now.get(k,0.))*value for k,value in later.items())
        expected=sum(now.values())+p*gap
        result.append({'to':a['to'],'yield_per_page':expected/(1+p),
                       'marginal_fact_mass':expected,'follow_probability':p})
    return sorted(result,key=lambda row:(-row['yield_per_page'],row['to']))
