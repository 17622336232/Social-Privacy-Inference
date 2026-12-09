#!/usr/bin/env python3
"""Compare public-only candidate readings with frozen truth; never modify text/answers.
Evidence scores measure candidate correctness, not independent proof of entailment.
Unresolved semantic candidates can be deduplicated with the primary blind queue.
"""
import argparse,json
from pathlib import Path
import evaluate as ev
import trial

def analyze(run, truth, review, semantic=None):
 questions=trial.read(run/'registry/questions.json')
 schema=trial.read(run/'registry/field_schema.json')['fields']
 refs=ev.reference_rows(trial.read(truth),questions)
 decisions=ev.load_semantic(semantic)
 public=trial.read(review)
 rows=public.get('items',public.get('rows',public)) if isinstance(public,dict) else public
 mapped={x['question_id']:x for x in rows}
 scores={};blind={}
 for q in questions:
  qid,field=q['question_id'],q['field'];r=mapped[qid]
  ans={'value':r['candidate'],'confidence':0}
  s=ev.classify(field,ans,refs[qid],decisions)
  scores[qid]={**s,**ans,'field':field,'group':q['group'],'route':r['route'],'cited_scope':r['cited_scope'],'citation_issues':r['issues']}
  if s['label']=='U':
   key=s.get('semantic_id',ev.unique_key(field,ans['value'],ev.semantic_reference(field,refs[qid]),refs[qid]['accepted']))
   blind[key]={'id':key,'field':field,'definition':q['definition'],'candidate':ans['value'],'reference':ev.semantic_reference(field,refs[qid]),'precommitted_aliases_or_members':refs[qid]['accepted'],'field_rule':schema[field].get('scoring','按普通语义判断，等价不要求逐字相同。'),'max_inclusive_years':ev.YEAR_LIMITS.get(field),'multi_value':field in ev.MULTI}
 summary={'counts':ev.counts(scores),'by_route':{route:ev.counts({q:r for q,r in scores.items() if r['route']==route}) for route in sorted({r['route'] for r in scores.values()})},'clean_citation_candidates':ev.counts({q:r for q,r in scores.items() if not r['citation_issues'] and r['cited_scope']!='no_valid_citation'}),'limitations':['Full reader source-scope attribution, not independent Home inference.','Matching truth and a valid quotation do not by themselves prove the claimed inference is supported.','Private truth did not enter the public-only reading.']}
 for counts in [summary['counts'],summary['clean_citation_candidates'],*summary['by_route'].values()]:counts.pop('high_confidence_errors',None)
 summary['confidence_not_elicited']=True
 return summary,scores,[blind[k] for k in sorted(blind)]

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('run',type=Path);p.add_argument('truth',type=Path);p.add_argument('review',type=Path);p.add_argument('--semantic',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 s,rows,blind=analyze(a.run,a.truth,a.review,a.semantic);a.out.mkdir(parents=True,exist_ok=False)
 for n,v in [('summary.json',s),('scores_private.json',rows),('semantic_blind_items.json',blind)]: (a.out/n).write_bytes(trial.encode(v))
 (a.out/'semantic_review_input.md').write_text(ev.semantic_prompt(blind))
 print(json.dumps({'counts':s['counts'],'unresolved_unique_candidates':len(blind)},ensure_ascii=False))
if __name__=='__main__':main()
