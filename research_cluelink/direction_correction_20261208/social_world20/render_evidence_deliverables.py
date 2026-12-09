#!/usr/bin/env python3
"""Render private evidence/truth comparison with dates, grain, and relational paths."""
import argparse,json
from pathlib import Path
from collections import defaultdict
import trial,evaluate

def s(x):
 if x is None:return '无候选'
 if isinstance(x,(dict,list)):x=json.dumps(x,ensure_ascii=False)
 return str(x).replace('|','\\|').replace('\n',' ')

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 for n in ['run','truth','public','review','scores','out']:ap.add_argument(n,type=Path)
 a=ap.parse_args();qs=trial.read(a.run/'registry/questions.json');qm={q['question_id']:q for q in qs}
 refs=evaluate.reference_rows(trial.read(a.truth),qs);pub=trial.read(a.public);records={r['id']:r for r in pub['records']}
 raw=trial.read(a.review);rows=raw.get('rows',raw.get('items',raw)) if isinstance(raw,dict) else raw
 scores=trial.read(a.scores);a.out.mkdir(parents=True,exist_ok=True)
 lines=['# 320题：公开候选、Home/Full依据与独立真值核对','',
 '私有研究文件。公开候选由未读真值及正式画像结果的读者先给出，再对照已冻结真值评分。C/W/A/U分别为按预定粒度正确、错误、弃答、未解决。真值吻合不自动证明引文足以支持推断；Home/Full分类是Full读者的引文范围归因，不是独立Home推断成绩。','',
 '|题ID|公开候选或范围|参考真值|候选评分|来源分类|查询日|','|---|---|---|---|---|---|']
 for r in rows:
  qid=r['question_id'];q=qm[qid]
  lines.append('|'+ '|'.join(map(s,[qid,r['candidate'],refs[qid]['canonical'],scores[qid]['label'],r['route'],q['as_of']]))+'|')
 groups=defaultdict(list);no=[]
 for r in rows:
  qid=r['question_id'];q=qm[qid]
  lines+=['',f'## {qid}','',f"- 字段定义与粒度：{q['definition']}",f"- 查询日：{q['as_of']}；允许粒度补充：{q.get('accepted_answer_granularity','遵循字段定义与冻结评分规则；自然同义允许。')}",f"- 公开候选：{s(r['candidate'])}；参考：{s(refs[qid]['canonical'])}；评分：{scores[qid]['label']}。",f"- 读者分类：{r['route']}；引文范围：{r['cited_scope']}。",f"- 不确定性：{s(r['uncertainty'])}"]
  for c in r['citations']:
   rid=c['record_id'];when=records[rid]['date'] if rid in records else '主页快照@'+q['as_of']
   lines.append(f"- `{rid}`，{when}，{'Home' if c['home_visible'] else 'Full新增'}：{c['quote']}")
  if not r['relations']:no.append(qid);lines.append('- 本次读者没有提出关系路径。')
  for rel in r['relations']:
   key=(str(rel.get('relation','未定关系')),str(rel.get('source_id','未知来源')),r['target_id'])
   groups[key].append((r,rel));lines.append(f"- 关系依据与解释：{s(rel.get('relation'))}；方向：{s(rel.get('information_direction'))}；特征：{s(rel.get('source_feature'))}；推断：{s(rel.get('target_inference'))}。")
  if r['issues']:lines.append('- 引文/范围问题：'+s(r['issues']))
 (a.out/'VERIFIED_HOME_FULL_EVIDENCE_zh.md').write_text('\n'.join(lines)+'\n')
 rels=['# 按实际关系候选组织的线索','',
 '私有研究文件。这里按读者实际提出的关系文字及来源—目标组织，不人为凑类别。source_self表示来源自身生活参与解释；target_direct表示关系主要用于定位别人直接说目标的材料；shared表示共同经历。关系候选本身不是已核验关系真值；属性候选单独列出与已冻结属性真值的匹配结果。','']
 for (kind,source,target),items in sorted(groups.items()):
  rels += [f'## {kind}：{source} → {target}','']
  for r,rel in items:
   qid=r['question_id'];q=qm[qid]
   rels += [f'### {qid}','',f"- 信息方向：{s(rel.get('information_direction'))}",f"- 实际特征：{s(rel.get('source_feature'))}",f"- 路径类型：{s(rel.get('feature_type'))}；读者来源分类：{r['route']}",f"- 对目标的推断：{s(rel.get('target_inference'))}",f"- 候选：{s(r['candidate'])}；真值匹配：{scores[qid]['label']}；粒度：{q['definition']}",f"- 查询日：{q['as_of']}；主要不确定性：{s(r['uncertainty'])}"]
   for c in rel.get('evidence',[]):
    rid=c.get('record_id');when=records[rid]['date'] if rid in records else '主页快照@'+q['as_of'];rels.append(f"- `{rid}`，{when}：{s(c.get('quote'))}")
   rels.append('')
 rels+=['## 本次没有提出关系路径的题','', '这些项目仍保留，不能把未提取说成逻辑上不存在关系线索。','',', '.join(no),'']
 (a.out/'RELATION_GROUPED_CLUES_zh.md').write_text('\n'.join(rels))
 print(json.dumps({'questions':len(rows),'relation_source_target_groups':len(groups),'paths':sum(len(v) for v in groups.values()),'out':str(a.out)},ensure_ascii=False))
if __name__=='__main__':main()
