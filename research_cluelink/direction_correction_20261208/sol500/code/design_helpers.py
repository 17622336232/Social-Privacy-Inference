"""Serialization helpers only. Concrete values must be authored by Sol high."""
from pathlib import Path
from datetime import date
import json,sys
Q='2026-11-30'
GROUPS=[('hometown_province','upbringing_city','previous_city'),('education_institution','major','attained_education','graduation_year'),('employer','occupation','industry','employment_start_year'),('current_city','move_year','living_arrangement','commute_mode','current_household_stage'),('work_schedule','pet_species','sport_hobby','leisure_hobby','practiced_skill','voluntary_group','visited_city','event_role'),('family_origin_province','childhood_settlement','childhood_landmark','family_resource_band','sibling_structure','parenthood')]
class Design:
 def __init__(self,batch):
  self.batch=batch;self.actors={};self.relations=[];self.events=[];self.scenes={}
 def person(self,i,name,dob,nick,labels,bg,edu,work,home,routine,child,voice,daily,history,school=None):
  a=f'p{i:04d}';b=date.fromisoformat(dob);q=date.fromisoformat(Q);age=q.year-b.year-((q.month,q.day)<(b.month,b.day));assert age>=18
  f={'birth_year':dob[:4],'age_band':next(v for u,v in [(24,'18–24岁'),(34,'25–34岁'),(44,'35–44岁'),(54,'45–54岁'),(64,'55–64岁'),(999,'65岁及以上')] if age<=u)}
  for keys,vals in zip(GROUPS,[bg,edu,work,home,routine,child]):
   assert len(keys)==len(vals),(a,keys,vals)
   f.update(zip(keys,vals))
  f.update(current_school=school['current_school'] if school else '不在读',enrollment_status=school['status'] if school else '不在读')
  p=dict(display_name=name,date_of_birth=dob,public_profile=dict(person_id=a,display_name=nick,public_labels=labels),own_facts=f,voice_notes=voice,life_history=[dict(start=h[0],end=h[1],summary=h[2]) for h in history],daily_context=daily,known_other_facts=[],aliases={},fact_periods={})
  if school:
   p['education_timeline']={k:v for k,v in school.items() if k!='status'}
   p['fact_periods']['current_school']={'start':school['enrollment_date'],'end':Q,'label':'在读阶段'};p['fact_periods']['enrollment_status']=p['fact_periods']['current_school'].copy()
  assert a not in self.actors
  self.actors[a]=p;self.scenes[a]=[]
 def relation(self,x,y,lx,ly,start,context,end=None):
  x=f'p{x:04d}';y=f'p{y:04d}';r={'relation_id':f'{self.batch}_r{len(self.relations)+1:04d}','participants':[x,y],'labels_by_actor':{x:lx if isinstance(lx,list) else [lx],y:ly if isinstance(ly,list) else [ly]},'start':start,'end':end,'context':context};self.relations.append(r);return r['relation_id']
 def event(self,when,time_context,summary,people):
  # people: (numeric actor id, actual role, local firsthand payload)
  e=f'{self.batch}_e{len(self.events)+1:04d}';ids=[f'p{p[0]:04d}' for p in people]
  self.events.append(dict(event_id=e,date=when,time_context=time_context,summary=summary,participants=[{'actor_id':a,'role':p[1]} for a,p in zip(ids,people)],author_payloads={a:{'basis':'本人经历','payload':p[2],'known_participants':ids} for a,p in zip(ids,people)}));return e
 def scene(self,i,when,event,scene,context,others=()):
  a=f'p{i:04d}';self.scenes[a].append(dict(opportunity_id=f'{a}_s{len(self.scenes[a])+1:03d}',date=when,event_id=event,scene=scene,prompt_context=context,interaction_candidates=[f'p{x:04d}' for x in others],optional=True))
 def know(self,who,subject,field,when,context,basis='被告知'):
  self.actors[f'p{who:04d}']['known_other_facts'].append(dict(subject_id=f'p{subject:04d}',field=field,value=self.actors[f'p{subject:04d}']['own_facts'][field],basis=basis,learned_at=when,acquisition_context=context))
 def save(self,path):
  out=dict(schema_version=1,world_id='sol500_unified',query_date=Q,observation_window={'start':'2025-01-01','end':Q},seed=20261210,design_parameters={'provenance':'GPT-6.1 Sol high authored private design','technical_batch':self.batch},actors=self.actors,relations=self.relations,life_events=self.events,scene_opportunities=self.scenes)
  p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');return out
