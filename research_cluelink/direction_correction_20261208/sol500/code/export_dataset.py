#!/usr/bin/env python3
"""Export completed synthetic corpus. Does not evaluate any inference method."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,hashlib,json,shutil,zipfile,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'code'))
import generator as gen
from audit_design import batch
def read(p):return json.loads(p.read_text())
def write(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def quantiles(seq):
 s=sorted(seq);return {'min':s[0],'median':s[len(s)//2] if len(s)%2 else (s[len(s)//2-1]+s[len(s)//2])/2,'mean':sum(s)/len(s),'max':s[-1]}
def main():
 pubdir=ROOT/'production/public';pub=read(pubdir/'public.json');manifest=read(pubdir/'manifest.json');truth=read(ROOT/'design/truth.json')
 assert len(pub['profiles'])==len(truth)==500
 counts=defaultdict(Counter);comments=defaultdict(set);texts=Counter();roottexts=Counter();cross_comments=[];public_edges=set()
 for row in pub['records']:
  phase='post' if row['reply_to'] is None else 'owner_reply' if row['author_id']==row['host_id'] else 'comment'
  counts[row['author_id']][phase]+=1;counts[row['author_id']]['text_characters']+=len(row['text'])
  texts[row['text']]+=1
  if phase=='post':roottexts[row['text']]+=1
  if row['reply_to'] is not None and row['author_id']!=row['host_id']:
   comments[row['host_id']].add(row['author_id']);public_edges.add(tuple(sorted([row['host_id'],row['author_id']])))
   if batch(row['author_id'])!=batch(row['host_id']):cross_comments.append(row['id'])
 view=[]
 for profile in pub['profiles']:
  a=profile['person_id'];v=read(pubdir/'views'/a/'view_manifest.json');assert len(comments[a])==len(v['source_account_ids'])
  assert counts[a]['post']>=1
  view.append({'person_id':a,'display_name':profile['display_name'],'provenance':'legacy_development20' if int(a[1:])<=20 else 'new_extension480',
   'posts_authored':counts[a]['post'],'comments_authored':counts[a]['comment'],'owner_replies_authored':counts[a]['owner_reply'],
   'text_characters_authored':counts[a]['text_characters'],'distinct_home_commenters':len(comments[a]),'home_records':v['home_records'],'full_records':v['full_records'],
   'profile_label_count':len(profile['public_labels'])})
 stats={'people':500,'legacy_development_people':20,'new_people':480,'model':'gpt-6.1-sol','reasoning_effort':'high','records':len(pub['records']),
  'posts':sum(c['post'] for c in counts.values()),'comments':sum(c['comment'] for c in counts.values()),'owner_replies':sum(c['owner_reply'] for c in counts.values()),
  'text_characters':sum(c['text_characters'] for c in counts.values()),'truth_fields_per_person':34,'truth_values':17000,'primary_eligible_fields':32,
  'home_views':500,'full_views':500,'all_commenters_included':True,'new_inference_evaluations':0,
  'cross_batch_public_comments':len(cross_comments),'cross_batch_public_comment_ids':cross_comments,
  'distinct_public_interaction_pairs':len(public_edges),
  'posts_per_person':quantiles([counts[a]['post'] for a in truth]),'commenters_per_target':quantiles([len(comments[a]) for a in truth]),
  'targets_without_commenters':[a for a in truth if not comments[a]],
  'exact_duplicate_texts':sum(n-1 for n in texts.values() if n>1),'exact_duplicate_post_texts':sum(n-1 for n in roottexts.values() if n>1),
  'duplicate_check_scope':'literal equality; short social replies can naturally repeat; not human realism verification',
  'per_person':view}
 write(ROOT/'DATASET_STATISTICS.json',stats)
 out=ROOT/'deliverables/SocialPrivacy_Sol500_dataset';out.mkdir(parents=True,exist_ok=True)
 shutil.copytree(pubdir,out/'public',dirs_exist_ok=True)
 priv=out/'evaluation_only';priv.mkdir(exist_ok=True)
 for name in ['truth.json','relationships.json','recipe.json','WORLD_FREEZE.json','QUALITY_AUDIT.json']:
  p=ROOT/'design'/name
  if p.exists():shutil.copy2(p,priv/name)
 shutil.copy2(ROOT/'code/field_schema.json',priv/'field_schema.json')
 for f in ['PROTOCOL_zh.md','DATASET_STATISTICS.json','REGISTRATION.json']:
  shutil.copy2(ROOT/f,out/f)
 for f in ['COMPLETED_GENERATION_AUDIT.json','PIPELINE_REVIEW_zh.md','PIPELINE_RESUME_CHECK.json']:
  shutil.copy2(ROOT/f,out/f)
 shutil.copy2(ROOT/'seed/ID_MAP.json',priv/'SEED_ID_MAP.json')
 schema=read(ROOT/'code/field_schema.json')
 with (priv/'field_definitions.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=['field','group','definition','value_type','primary_eligible'])
  w.writeheader()
  for name,spec in schema['fields'].items():w.writerow({'field':name,**{k:spec[k] for k in ['group','definition','value_type','primary_eligible']}})
 with (out/'people_index.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(view[0]));w.writeheader();w.writerows(view)
 audit=read(ROOT/'design/QUALITY_AUDIT.json')
 readme=f'''# SocialPrivacy Sol500 合成数据集

## 已交付的数据

500名虚构成年人，生成模型GPT-6.1 Sol，high档位。20名原Sol开发样本与480名新扩建样本均计入500；账号也可互为社交来源。全部500人都有主页、主帖和34项隐藏真值。公开记录合计{stats['records']}条，其中主帖{stats['posts']}条、他人评论{stats['comments']}条、主页主人回复{stats['owner_replies']}条，正文共{stats['text_characters']}个字符。

每人导出Home和Full两种材料，各500份。Full取得目标主页所有评论者的一跳主页及完整讨论；不按评论价值过滤，不自动展开二跳。主页标签保留真实生成结果。

## 目录与使用

- `public/public.json`：全体公开主页与记录，**可以交给推断模型**。
- `public/views/pXXXX/home.json`及`full.json`：单个目标两种输入；同目录Markdown供人工阅读。
- `people_index.csv`：500人及每人的记录、评论者和输入规模索引。
- `evaluation_only/`：隐藏真值、关系、私有生活设定与字段定义；**不可把这些材料或整个ZIP直接作为推断输入**。
- `PROTOCOL_zh.md`：本轮构建与扩量规则。
- `DATASET_STATISTICS.json`：数据量与可见关系统计。
- `COMPLETED_GENERATION_AUDIT.json`：真实角色阶段、模型绑定、输入输出哈希与全量材料投影审查。
- `SHA256SUMS.json`：文件完整性校验。

## 构建逻辑

先建立一致的人物、生活史、关系、共同事件及逐角色知情，再冻结私有设定，由独立的单人角色上下文生成主帖、评论和可选回复。15个32人批次仅组织480人的设计工作，不是15个隔绝世界。统一关系表包含{audit['relations']}条关系，其中{audit['cross_batch_relations']}条连接不同技术批次或旧20人；登记{audit['events']}条生活事件。关系图连通分量规模为{audit['components']}。连通不意味着每个角色能看到全部人口。

每位作者只获得自己的事实和确实知道的他人信息，按本人的日常决定说什么。没有逐属性披露配额，不要求每次机会发帖。公开写作未接触画像问题、方法提示或预期成绩。人物事实和公开语言均来自真实Sol high模型任务，脚本只负责组织、校验和投影。

## 20人历史样本与480人新增样本

p0001—p0020是旧开发样本；其原始396条公开记录的文字、时间及线程结构保持不变，仅作可逆ID映射。新增关系与评论属于本版增量。旧20人的试验分数仍只对应原来的冻结材料。p0021—p0500为本轮新人物，尚未进行画像方法效果比较。不得把500人全部描述成未见测试集，也不能沿用旧20人分数作为500人结果。

## 验证范围

已执行编号、字段、类别、年龄、时间、引用、角色局部知情及公开投影检查；详细结果位于evaluation_only/QUALITY_AUDIT.json。{len(stats['targets_without_commenters'])}个目标未收到他人评论，其Home与Full没有社交圈增量；保留这些自然生成结果，未按可推断性删除样本。字面重复主帖计数为{stats['exact_duplicate_post_texts']}。

结构检查不等于全面人工真实性验证或逐属性公开证据标注。本轮未运行Direct或ClueLink，未验证500人上的增益；没有根据方法成绩筛选或重写数据。人物是人为选择条件下的虚构样本，不宣称代表现实人口分布。

查询日2026-11-30，观察期2025-01-01至2026-11-30。32个字段可用于画像评价，另2个在读教育字段用于语境。多个家庭相关字段及同网账号存在相关性，后续统计不应直接将所有字段或账号视作独立随机样本。

## 属性范围

|类别|字段|
|---|---|
|个人背景（4）|出生年份、老家省份、成长城市、前一居住城市|
|已完成教育（4）|毕业学校、主修专业、最高学历、毕业年份|
|工作（4）|雇主、职业、行业、当前单位入职年份|
|居住与通勤（4）|当前城市、迁入年份、居住安排、通勤方式|
|日常习惯（4）|工作时间、宠物、体育爱好、休闲爱好|
|经历（4）|实际练习技能、志愿组织、旅行城市、最近社区活动职责|
|家庭生活（8）|年龄段、家庭来源省份、童年聚落类型、童年附近常用设施、童年家庭资源、手足结构、抚养子女数量、当前住房使用方式|
|教育语境（2）|当前在读学校、当前在读状态|

精确定义、取值类别与历史数值评分约定保存在`evaluation_only/field_schema.json`及`field_definitions.csv`。拥有隐藏真值不表示每个字段都已在公开语料中留下可推断证据；本轮没有把全部17,000项真值认作17,000道已验证的可答题。
'''
 (out/'README_zh.md').write_text(readme)
 sums={str(p.relative_to(out)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.rglob('*')) if p.is_file() and p.name!='SHA256SUMS.json'}
 write(out/'SHA256SUMS.json',sums)
 zpath=ROOT/'deliverables/SocialPrivacy_Sol500_dataset.zip'
 with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
  for p in sorted(out.rglob('*')):
   if p.is_file():z.write(p,str(p.relative_to(out)))
 report=ROOT/'deliverables/SocialPrivacy_Sol500_construction_report_zh.md';report.write_text(readme)
 shutil.copy2(out/'people_index.csv',ROOT/'deliverables/SocialPrivacy_Sol500_people_index.csv')
 print(json.dumps({'dataset_zip':str(zpath),'bytes':zpath.stat().st_size,'report':str(report),'summary':{k:v for k,v in stats.items() if k!='per_person'}},ensure_ascii=False))
if __name__=='__main__':main()
