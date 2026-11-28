"""Visible two-step value of information for the optional post-test candidate."""
import math


PROTOCOL = 'visible_lookahead_v1'
BIND_WEIGHT = 0.5
MIN_VALUE = 0.08
INSTRUCTIONS = """For every active group, compare 2 or 3 distinct plausible visible destinations (or all if fewer than 2 are available). Estimate expected new independently supportable target facts now and the expected number of previously unresolved target/occurrence bindings resolved now. Count only marginal information beyond what the visible pages already support. Then estimate the probability that exactly one additional legal follow-up will be useful and conditional new facts and bindings on that follow-up. A projected source is uncertain; never assume its unseen contents. Support each option with at least one exact visible fragment ID or the visible link witness page_id->destination_id and a brief specific reason. Include genuinely weak options when evidence is weak. The program selects/halts according to your estimates, re-evaluating after each opened page. Return {"evaluations":[{"group":"group id","options":[{"to":"frontier id","evidence":["visible fragment ID or link witness"],"reason":"why this public evidence implies or fails to imply new target facts","facts_now":0.0,"bindings_now":0.0,"follow_probability":0.0,"facts_if_follow":0.0,"bindings_if_follow":0.0}]}]}. Each expected count lies in [0,3]; the probability lies in [0,1]. Represent unavailable gains by zero. Do not emit a final fact report yet."""


def seen_index(pages):
    fragments = [f['id'] for p in pages for f in p['fragments']]
    links = {p['id']+'->'+e['to']:e['to'] for p in pages for e in p['links']}
    return {'fragments':fragments,'links':links}


def score(option, remaining):
    first = option['facts_now'] + BIND_WEIGHT*option['bindings_now']
    probability = option['follow_probability'] if remaining>=2 else 0.0
    follow = option['facts_if_follow'] + BIND_WEIGHT*option['bindings_if_follow']
    return (first + probability*follow)/(1+probability)


def resolve(packet, answer):
    cases = {g['group']:g for g in packet['groups']}
    evaluations = answer.get('evaluations')
    if not isinstance(evaluations,list) or len(evaluations)!=len(cases):
        raise ValueError('one option list is required per active group')
    if {r.get('group') for r in evaluations}!=set(cases):
        raise ValueError('unexpected group in lookahead response')
    decisions = []
    for r in evaluations:
        group = r['group']
        case = cases[group]
        frontier = {e['to'] for e in case['frontier']}
        refs = case['visible_sources']
        options = r.get('options')
        if not isinstance(options,list) or not min(2,len(frontier))<=len(options)<=min(3,len(frontier)):
            raise ValueError('supply the required number of distinct visible options')
        if len({v.get('to') for v in options})!=len(options):
            raise ValueError('option destinations must be distinct')
        ranked = []
        for option in options:
            to = option.get('to')
            if to not in frontier:
                raise ValueError('destination is not currently legal')
            cited = option.get('evidence')
            if not isinstance(cited,list) or not cited or not all(
                c in refs['fragments'] or refs['links'].get(c)==to for c in cited
            ):
                raise ValueError('an option citation must be a visible fragment or a link to that destination')
            if not isinstance(option.get('reason'),str) or not option['reason'].strip():
                raise ValueError('each option requires a reason')
            for key,limit in [('facts_now',3),('bindings_now',3),('follow_probability',1),
                              ('facts_if_follow',3),('bindings_if_follow',3)]:
                value = option.get(key)
                if type(value) not in (int,float) or not math.isfinite(value) or not 0<=value<=limit:
                    raise ValueError('invalid expected value: '+key)
            ranked.append((score(option,packet['remaining_opens']),to))
        best,to = min(ranked,key=lambda item:(-item[0],item[1]))
        action = to if best>=MIN_VALUE else None
        decisions.append(dict(group=group,to=action,note={
            'selected_score':best,'usable_now':packet['remaining_opens'],
            'option_scores':{t:v for v,t in ranked},
            'reason':next(o['reason'] for o in options if o['to']==to)}))
    return decisions
