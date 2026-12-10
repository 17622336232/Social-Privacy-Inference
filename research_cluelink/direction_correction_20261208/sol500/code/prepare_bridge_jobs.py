#!/usr/bin/env python3
"""Offer bounded consistent candidates; Sol authors/chooses actual social ties."""
from pathlib import Path
import json,hashlib
ROOT=Path(__file__).resolve().parents[1]
def h(x):return hashlib.sha256(x.encode()).hexdigest()
def batch(a):
 n=int(a[1:]);return 'seed20' if n<=20 else f'b{(n-21)//32+1:02d}'
def main():
 d=json.loads((ROOT/'design/recipe_before_bridges.json').read_text());actors=d['actors'];bybatch={}
 for a in actors:bybatch.setdefault(batch(a),[]).append(a)
 # Eight anchors per design batch, including historical seed; no private outcome use.
 anchors=sorted([a for group in bybatch.values() for a in sorted(group,key=lambda a:h('bridge-anchor:'+a))[:8]],key=lambda a:h('bridge-order:'+a))
 priority={a:i for i,a in enumerate(anchors)};existing={tuple(sorted(r['participants'])) for r in d['relations']}
 def hobbies(p):
  f=p['own_facts'];return set(f['sport_hobby']+f['leisure_hobby']+f['practiced_skill'])-{'无','无体育活动','无非体育爱好'}
 def card(a,full=False):
  p=actors[a];f=p['own_facts'];v={'actor_id':a,'technical_batch':batch(a),'name':p['display_name'],'date_of_birth':p['date_of_birth'],
    'current_city':f['current_city'],'move_year':f['move_year'],'previous_city':f['previous_city'],'upbringing_city':f['upbringing_city'],
    'occupation':f['occupation'],'employer':f['employer'],'education_institution':f['education_institution'],'graduation_year':f['graduation_year'],
    'current_school':f['current_school'],'sport_hobby':f['sport_hobby'],'leisure_hobby':f['leisure_hobby'],'practiced_skill':f['practiced_skill'],
    'visited_city':f['visited_city'],'voluntary_group':f['voluntary_group'],'event_role':f['event_role'],
    'living_arrangement':f['living_arrangement'],'pet_species':f['pet_species'],'life_history':p['life_history']}
  return v
 def affinity(a,b):
  x=actors[a]['own_facts'];y=actors[b]['own_facts']
  cities1={x['current_city'],x['previous_city'],x['upbringing_city']};cities2={y['current_city'],y['previous_city'],y['upbringing_city']}
  return 8*(x['current_city']==y['current_city'])+2*len(cities1&cities2)+len(hobbies(actors[a])&hobbies(actors[b]))
 jobs=[[],[],[]]
 for idx,a in enumerate(anchors):
  candidates=[b for b in actors if batch(a)!=batch(b) and tuple(sorted([a,b])) not in existing and (b not in priority or priority[a]<priority[b])]
  candidates=sorted(candidates,key=lambda b:(-affinity(a,b),h(a+':'+b)))[:3]
  jobs[idx%3].append({'source':card(a),'candidates':[card(b) for b in candidates]})
 for i,rows in enumerate(jobs,1):
  out={'schema':'candidate_context_not_preexisting_social_ties','selection_rule':'8 deterministic anchors per technical batch; three compatible cross-batch city/history/hobby candidates; no public text or scores',
    'candidates_are_not_known_friends_yet':True,'may_decline_or_choose_one_or_two_after_consistency_review':True,
    'task':'Read BRIDGE_CONTRACT.md; author plausible consistent private ties/events. Do not rewrite own_facts. Prefer one grounded tie per source but decline a poor match. No forced public disclosure.',
    'output_prefix':f'bridge{i}','rows':rows}
  (ROOT/f'design/bridge_input_{i}.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'anchor_people':len(anchors),'jobs':[len(x) for x in jobs]}))
if __name__=='__main__':main()
