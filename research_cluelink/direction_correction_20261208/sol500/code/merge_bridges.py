#!/usr/bin/env python3
"""Combine actual Sol bridge outputs without composing or filtering social text."""
from pathlib import Path
import json,hashlib
ROOT=Path(__file__).resolve().parents[1]
def main():
 out={'relations':[],'life_events':[],'scene_opportunities':{},'known_other_facts':{},'notes':[]};sources=[]
 for i in (1,2,3):
  p=ROOT/f'design/bridges/bridge{i}/bridge_additions.json';d=json.loads(p.read_text())
  if set(d)-set(out):raise ValueError(f'Unexpected bridge keys: {p}')
  for k in ('relations','life_events','notes'):out[k].extend(d.get(k,[]))
  for k in ('scene_opportunities','known_other_facts'):
   for a,values in d.get(k,{}).items():out[k].setdefault(a,[]).extend(values)
  sources.append({'path':str(p.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
 for key,idkey in [('relations','relation_id'),('life_events','event_id')]:
  values=[x[idkey] for x in out[key]]
  if len(values)!=len(set(values)):raise ValueError(f'Duplicate {idkey}')
 path=ROOT/'design/bridge_additions.json';body=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
 if path.exists() and path.read_text()!=body:
  prev=ROOT/'design'/('bridge_additions_before_revision_'+hashlib.sha256(path.read_bytes()).hexdigest()[:12]+'.json')
  if not prev.exists():prev.write_bytes(path.read_bytes())
 path.write_text(body)
 (ROOT/'design/BRIDGE_MERGE.json').write_text(json.dumps({'source_outputs':sources,'relations':len(out['relations']),'events':len(out['life_events']),'opportunities':sum(map(len,out['scene_opportunities'].values()))},ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'relations':len(out['relations']),'events':len(out['life_events'])}))
if __name__=='__main__':main()
