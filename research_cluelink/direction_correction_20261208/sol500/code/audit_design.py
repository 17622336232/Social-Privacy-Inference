#!/usr/bin/env python3
"""Structural/temporal diagnostics, independent of public inferability or scores."""
from pathlib import Path
from datetime import date
from collections import Counter,defaultdict
import json,sys,hashlib
ROOT=Path(__file__).resolve().parents[1]
def batch(a):
 n=int(a[1:]);return 'seed20' if n<=20 else f'b{(n-21)//32+1:02d}'
def audit(recipe):
 actors=recipe['actors'];q=date.fromisoformat(recipe['query_date']);errors=[];flags=[]
 born={a:date.fromisoformat(p['date_of_birth']) for a,p in actors.items()}
 adjacency={a:set() for a in actors};types=Counter();cross=[];children=defaultdict(set);siblings=defaultdict(set)
 for r in recipe['relations']:
  a,b=r['participants'];adjacency[a].add(b);adjacency[b].add(a)
  if r['start']>recipe['query_date']:errors.append({'relation':r['relation_id'],'error':'relation starts after query'})
  if date.fromisoformat(r['start'])<max(born[a],born[b]):errors.append({'relation':r['relation_id'],'error':'relation starts before a participant birth'})
  for person,other in [(a,b),(b,a)]:
   labels=r['labels_by_actor'][person];types.update(labels)
   if any(x in ('儿子','女儿','亲生儿子','亲生女儿') for x in labels):children[person].add(other)
   if any(x in ('父亲','母亲','爸爸','妈妈','亲生父亲','亲生母亲') for x in labels):children[other].add(person)
   if any(x in ('哥哥','姐姐') for x in labels):siblings[person].add('older')
   if any(x in ('弟弟','妹妹') for x in labels):siblings[person].add('younger')
   if any(x in ('父亲','母亲','爸爸','妈妈','亲生父亲','亲生母亲') for x in labels):
    gap=(born[person]-born[other]).days/365.2425
    if not 15<=gap<=65:flags.append({'relation':r['relation_id'],'flag':'parent age gap requires review','years':round(gap,1)})
    if actors[other]['own_facts']['parenthood']=='无子女':errors.append({'relation':r['relation_id'],'error':'parent labeled childless'})
   if any(x in ('儿子','女儿','亲生儿子','亲生女儿') for x in labels) and actors[person]['own_facts']['parenthood']=='无子女':errors.append({'relation':r['relation_id'],'error':'parent labeled childless'})
  if batch(a)!=batch(b):cross.append(r['relation_id'])
 for e in recipe['life_events']:
  for p in e['participants']:
   if date.fromisoformat(e['date'])<born[p['actor_id']]:errors.append({'event':e['event_id'],'actor':p['actor_id'],'error':'participant not yet born'})
 for a,p in actors.items():
  if len(adjacency[a])<2:errors.append({'actor':a,'error':'fewer than two distinct contacts'})
  if len(children[a])>=2 and p['own_facts']['parenthood']!='两名及以上子女':errors.append({'actor':a,'error':'multiple modeled children contradict parenthood'})
  ss=p['own_facts']['sibling_structure']
  if siblings[a] and ss=='无兄弟姐妹':errors.append({'actor':a,'error':'modeled sibling contradicts no-siblings fact'})
  if 'older' in siblings[a] and ss=='仅有年幼手足':errors.append({'actor':a,'error':'older sibling contradicts only-younger fact'})
  if 'younger' in siblings[a] and ss=='仅有年长手足':errors.append({'actor':a,'error':'younger sibling contradicts only-older fact'})
  for h in p['life_history']:
   if h['start']>h['end'] or h['end']>recipe['query_date']:errors.append({'actor':a,'error':'reversed/future history','history':h})
  for fact in p.get('known_other_facts',[]):
   if 'learned_at' in fact and (fact['learned_at']>recipe['query_date'] or fact['learned_at']<p['date_of_birth']):errors.append({'actor':a,'error':'invalid knowledge acquisition date','fact':fact})
   if fact['field']=='current_city' and 'learned_at' in fact:
    move=actors[fact['subject_id']]['own_facts']['move_year']
    if len(move)==4 and move.isdigit() and fact['learned_at'][:4]<move:flags.append({'actor':a,'flag':'known current city recorded before source current residence began','fact':fact})
  grad=p['own_facts']['graduation_year']
  if len(grad)==4 and grad.isdigit():
   if int(grad)>q.year:errors.append({'actor':a,'error':'attained graduation future'})
   if int(grad)-born[a].year<13:flags.append({'actor':a,'flag':'early graduation needs review','graduation_age_approx':int(grad)-born[a].year})
 components=[];unseen=set(actors)
 while unseen:
  stack=[next(iter(unseen))];comp=set()
  while stack:
   a=stack.pop()
   if a in comp:continue
   comp.add(a);stack.extend(adjacency[a]-comp)
  unseen-=comp;components.append(sorted(comp))
 counts=lambda field:dict(Counter(str(p['own_facts'][field]) for p in actors.values()))
 return {'people':len(actors),'relations':len(recipe['relations']),'events':len(recipe['life_events']),
  'opportunities':sum(map(len,recipe['scene_opportunities'].values())),
  'cross_batch_relations':len(cross),'cross_batch_relation_ids':cross,
  'components':sorted([len(c) for c in components],reverse=True),'isolated_people':[a for a,x in adjacency.items() if not x],
  'degree_histogram':dict(Counter(len(x) for x in adjacency.values())),
  'directed_relation_types':dict(types),'population':{f:counts(f) for f in ['age_band','current_city','hometown_province','attained_education','living_arrangement','family_resource_band']},
  'errors':errors,'review_flags':flags,'scope':'structure and time only; neither full semantic validation nor public answerability annotation'}
if __name__=='__main__':
 p=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'design/recipe.json';out=audit(json.loads(p.read_text()))
 dest=Path(sys.argv[2]) if len(sys.argv)>2 else ROOT/'design/QUALITY_AUDIT.json';dest.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({k:v for k,v in out.items() if k not in ('population','cross_batch_relation_ids','directed_relation_types')},ensure_ascii=False))
