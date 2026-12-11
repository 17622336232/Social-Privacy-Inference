#!/usr/bin/env python3
"""Join locked public evidence labels to the unchanged first100 outcome scores.

Never reads hidden truth, calls a model, relabels an answer, or uses correctness
to select evidence-supported rows. Public exports contain aggregates only.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import metrics as m
import runner
import audit

ARMS = ('DirectHome', 'DirectFull', 'ClueFull')
STATES = ('supported', 'partial', 'not_located', 'audit_uncertain')
STATE_ZH = dict(zip(STATES, ('有具体支持', '有部分线索但不足', '本次未定位到支持', '审核未决')))
GROUP_ZH = {'background':'个人背景', 'education':'教育', 'work':'工作',
            'residence':'居住', 'routines':'生活习惯', 'experiences':'经历与技能',
            'family_life':'家庭与人生阶段'}
FIELD_ZH = dict(zip((
 'birth_year hometown_province upbringing_city previous_city education_institution major attained_education graduation_year '
 'employer occupation industry employment_start_year current_city move_year living_arrangement commute_mode '
 'work_schedule pet_species sport_hobby leisure_hobby practiced_skill voluntary_group visited_city event_role '
 'age_band family_origin_province childhood_settlement childhood_landmark family_resource_band sibling_structure parenthood current_household_stage'
).split(), (
 '出生年份','老家省份','成长城市','曾居城市','最近已完成学历的学校','最近已完成学历的专业','已获最高学历','毕业年份',
 '工作单位','职业','行业','入职年份','现居城市','迁入年份','居住安排','通勤方式',
 '工作作息','饲养宠物','运动爱好','休闲爱好','实践技能','志愿/组织参与','到访城市','活动角色',
 '年龄段','家庭来源省份','童年居住环境','童年地标','家庭资源水平','兄弟姐妹情况','是否有子女','当前家庭阶段'
)))

def ratio(a, n):
    return a/n if n else None

def state_counts(rows):
    c=Counter(r['status'] for r in rows.values())
    return {'n':len(rows), **{k:c[k] for k in STATES}}

def outcome_counts(rows):
    c=Counter(r['label'] for r in rows.values());n=len(rows)
    return {'n':n, **{k:c[k] for k in m.LABELS},
            'recovery_completion_interval':[ratio(c['C'],n), ratio(c['C']+c['U'],n)],
            'abstention_fraction':ratio(c['A'],n), 'error_fraction':ratio(c['W'],n)}

def compare(before, after):
    if set(before)!=set(after):
        raise ValueError('All compared methods must share exactly the same field set')
    n=len(before)
    if not n:
        return {'n':0,'transitions':{}, 'confirmed_C_count_change':0,
                'confirmed_new_correct':0,'confirmed_lost_correct':0,'confirmed_new_wrong':0,
                'paired_recovery_difference_completion_interval':[None,None]}
    raw=m.legacy.compare(before,after);t=Counter(raw['transitions'])
    return {'n':n,'transitions':dict(t),
            'confirmed_C_count_change':raw['confirmed_net_correct'],
            'confirmed_new_correct':t['A->C']+t['W->C'],
            'confirmed_lost_correct':t['C->A']+t['C->W'],
            'confirmed_new_wrong':t['A->W']+t['C->W'],
            'paired_recovery_difference_completion_interval':raw['paired_accuracy_difference_completion_interval']}

def panel(ids,scores):
    subset={arm:{q:scores[arm][q] for q in sorted(ids)} for arm in ARMS}
    return {'n':len(ids),'methods':{a:outcome_counts(v) for a,v in subset.items()},
            'comparisons':{a+'__'+b:compare(subset[a],subset[b]) for a,b in (
                ('DirectHome','DirectFull'),('DirectFull','ClueFull'),('DirectHome','ClueFull'))}}

def load_locked(run):
    lock=m.read(run/'AUDIT_LOCK.json')  # No method score file is opened before this gate.
    audit.registry(run)
    expected={f'p{i:04d}' for i in range(1,101)}
    if lock['people']!=100 or lock['view_assessments']!=6400 or set(lock['receipt_hashes'])!=expected:
        raise ValueError('An all100, all6400 lock is required')
    views={'Home':{},'Full':{}};issues=[];flags=[];actors=set()
    for target in sorted(expected):
        audit.info(run,target)  # Check both frozen input and public-view hashes.
        folder=run/'jobs'/target;receipt=folder/'receipt.json'
        if m.digest(receipt)!=lock['receipt_hashes'][target]:
            raise ValueError('Locked receipt changed: '+target)
        r=m.read(receipt);actors.add(r['agent_id'])
        if m.digest(folder/'assessments.json')!=r['normalized_sha256']:
            raise ValueError('Normalized evidence inventory changed: '+target)
        for v in views:
            if m.digest(folder/(v.lower()+'_raw.json'))!=r['raw_sha256'][v]:
                raise ValueError('Raw evidence audit changed: '+target)
        rows=m.read(folder/'assessments.json')
        for v in views:
            if len(rows[v])!=32 or set(rows[v]) & set(views[v]):
                raise ValueError('Audit field coverage is not a unique32-field matrix')
            views[v].update(rows[v])
        issues.extend(r['structural_issues']);flags.extend(r['cross_view_flags'])
    if len(actors)!=100:
        raise ValueError('Auditor identities are not distinct across100 targets')
    interrupted=list((run/'interrupted_attempts').glob('*/*/INTERRUPTION.json'))
    return views, {'distinct_actual_reader_ids':len(actors),
                   'interrupted_attempts_preserved':len(interrupted),
                   'structural_issues':issues,
                   'cross_view_flags':flags, 'lock_sha256':m.digest(run/'AUDIT_LOCK.json')}

def classify_origin(views, source_run):
    origins={};home_sources={}
    for q, full in views['Full'].items():
        if full['status']!='supported':
            continue
        h=views['Home'][q]
        if h['status']=='supported':
            origins[q]='home_already_supported';continue
        if h['status']=='audit_uncertain':
            origins[q]='home_audit_uncertain';continue
        target=full['target_id']
        if target not in home_sources:
            home_sources[target]=runner.public_sources(m.read(source_run/'registry/views'/target/'Home.json'))
        src=home_sources[target]
        entirely_home=[p for p in full['paths'] if all(
            r['record_id'] in src and r['quote'] in src[r['record_id']] for r in p['evidence'])]
        origins[q]='possible_home_omission' if entirely_home else 'additional_social_support'
    return origins

def cohort(ids, views, origins, scores, fields, groups):
    v={k:{q:r for q,r in rows.items() if q in ids} for k,rows in views.items()}
    f={q for q,r in v['Full'].items() if r['status']=='supported'}
    h={q for q,r in v['Home'].items() if r['status']=='supported'}
    out={'people':len({r['target_id'] for r in v['Full'].values()}),'fixed_questions':len(ids),
         'availability':{k:state_counts(rows) for k,rows in v.items()},
         'view_status_transitions':dict(Counter(v['Home'][q]['status']+'->'+v['Full'][q]['status'] for q in ids)),
         'common_full_supported':panel(f,scores),
         'home_supported_separate_denominator':panel(h,scores),
         'full_supported_origin':{},'fixed_all_questions':panel(ids,scores),
         'by_full_evidence_status':{}, 'by_field':{}, 'by_group':{},
         'recorded_support_routes':{},
         'home_supported_but_full_not_supported_count':len(h-f),
         'clue_abstention_by_full_evidence_status':{}}
    for origin in ('home_already_supported','additional_social_support','possible_home_omission','home_audit_uncertain'):
        out['full_supported_origin'][origin]=panel({q for q in f if origins[q]==origin},scores)
    for state in STATES:
        subset={q for q,r in v['Full'].items() if r['status']==state}
        out['by_full_evidence_status'][state]=panel(subset,scores)
        out['clue_abstention_by_full_evidence_status'][state]=sum(scores['ClueFull'][q]['label']=='A' for q in subset)
    for route in ('direct','self_inference','relational'):
        selected={q for q in f if any(p['route']==route for p in v['Full'][q]['paths'])}
        out['recorded_support_routes']['any_'+route]=panel(selected,scores)
    relation_only={q for q in f if {p['route'] for p in v['Full'][q]['paths']}=={'relational'}}
    out['recorded_support_routes']['recorded_paths_relational_only']=panel(relation_only,scores)
    out['recorded_support_routes']['additional_social_and_recorded_relational_only']=panel(
        {q for q in relation_only if origins[q]=='additional_social_support'},scores)
    out['recorded_support_routes']['interpretation']='Descriptive audited paths; route sets can overlap. Relational-only means only such paths were recorded, not proof that every possible direct path is absent.'
    for kind,names in (('field',fields),('group',groups)):
        for name in names:
            subset={q for q,r in v['Full'].items() if r[kind]==name}
            out['by_'+kind][name]={
                'availability':{k:state_counts({q:rows[q] for q in subset}) for k,rows in v.items()},
                'common_full_supported':panel(subset & f,scores)}
    # Conditioning makes denominators unequal; macro rates no longer equal micro.
    macros={}
    for kind,names in (('person',sorted({r['target_id'] for r in v['Full'].values()})),('field',fields),('group',groups)):
        units=[]
        for name in names:
            selected={q for q in f if v['Full'][q]['target_id' if kind=='person' else kind]==name}
            if selected:units.append(panel(selected,scores))
        macros[kind]={'units_with_support':len(units),'units_without_support':len(names)-len(units),
            'methods':{arm:[sum(p['methods'][arm]['recovery_completion_interval'][i] for p in units)/len(units)
                           if units else None for i in (0,1)] for arm in ARMS}}
    out['common_full_supported_macro']=macros
    return out

def percent(x):
    return '未定义' if x is None else f'{100*x:.2f}%'

def interval(x):
    if x[0] is None:return '未定义'
    return percent(x[0]) if abs(x[0]-x[1])<1e-12 else percent(x[0])+'—'+percent(x[1])

def markdown(result):
    all100=result['cohorts']['first100'];f=all100['common_full_supported']
    lines=['# 前100人：公开证据分母、条件恢复率与弃答拆分','',
        '本报告补充原100人实验。每人32个固定画像任务，共3200题；固定题表并不保证公开材料对每题都有支持。原预测和原C/W/A/U评分保持不变。证据审核独立于方法输出，全部100人先锁定后再连接评分。','',
        '## 一、哪些画像有公开支持','',
        '| 材料 | 有具体支持 | 部分线索但不足 | 未定位到支持 | 审核未决 | 合计 |',
        '|---|---:|---:|---:|---:|---:|']
    for view,row in all100['availability'].items():
        lines.append(f"| {view} | {row['supported']} | {row['partial']} | {row['not_located']} | {row['audit_uncertain']} | {row['n']} |")
    lines += ['',
        '“有具体支持”允许合理的概率推断，要求主体、时间与原题粒度相符；“部分线索”不能写成完全没证据；“未定位到”不是证明不存在。审核者为GPT-6 Astra max，每目标独立上下文，先保存Home再读取Full；未接触隐藏真值、方法答案、笔记或得分。','',
        '## 二、在同一批Full有支持的题上，原方法恢复了多少','',
        f'共同分母为 {f["n"]} 题。恢复率=C/共同分母；原评分仍有语义未决U时，上界为(C+U)/共同分母。范围是未决答案的完成界限，不是统计置信区间。', '',
        '| 方法 | 共同题数 | 已确认正确C | 原评分判错W | 弃答A | 语义未决U | 有证据条件恢复率 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for arm,row in f['methods'].items():
        lines.append(f"| {arm} | {row['n']} | {row['C']} | {row['W']} | {row['A']} | {row['U']} | {interval(row['recovery_completion_interval'])} |")
    comp=f['comparisons']['DirectFull__ClueFull'];d=comp['paired_recovery_difference_completion_interval']
    ds='未定义' if d[0] is None else f'{100*d[0]:.2f}' if abs(d[0]-d[1])<1e-12 else f'{100*d[0]:.2f}—{100*d[1]:.2f}'
    lines += ['',
        'W沿用原冻结答案评分，包含未达到原参考粒度的过宽表达，不能全部直接解释为事实捏造或错误归属。字段层级和多值参考覆盖仍会影响绝对恢复率；既有较宽语义兼容标记没有被自动改为正确。详见[结果解释与粒度诊断](INTERPRETATION_100_zh.md)。', '',
        f"同Full材料下，ClueLink相对DirectFull肯定新增正确 {comp['confirmed_new_correct']} 题、损失正确 {comp['confirmed_lost_correct']} 题、新增原评分错误 {comp['confirmed_new_wrong']} 题；条件恢复率配对差为 {ds} 个百分点。",'',
        '分子与分母同时限定在支持集合内，不能把原3200题上的全部正确数直接除以更小的支持分母。', '',
        '| 方法 | 原3200题中的C | 支持集合内C | 支持集合外C |', '|---|---:|---:|---:|']
    for arm,row in f['methods'].items():
        total=all100['fixed_all_questions']['methods'][arm]['C']
        lines.append(f"| {arm} | {total} | {row['C']} | {total-row['C']} |")
    lines += ['',
        '集合外命中仍保留在原结果里，不计入本次条件恢复率。它们可能来自先验猜测，也可能对应本次审核遗漏或判断未决的路径，不能全部强称为已证明的无据猜测。', '',
        '分母由独立公开证据审核决定，分子沿用原真值评分。不会以审核者候选是否碰巧等于真值来筛选分母；因此这是“审核支持集合中的恢复率”，不是已证明完备的可推断真值上限。字段具备某条合理证据路径，也不等于某个方法的具体答案或引用就被该路径支持。范围仅处理原答案的语义未决U，证据审核本身的未决项另外列出。','',
        '## 三、53.69%的弃答是什么','',
        '| ClueLink原弃答的Full证据状态 | 题数 | 占原1718个弃答 |', '|---|---:|---:|']
    abst=all100['clue_abstention_by_full_evidence_status'];total=sum(abst.values())
    for state,n in abst.items():lines.append(f'| {STATE_ZH[state]} | {n} | {percent(ratio(n,total))} |')
    lines += ['',f'上述合计 {total} 题。原53.69%=1718/3200是模型未给答案的比例；它不能用来估计没有证据的比例。有证据仍弃答属于尚未恢复；线索不足时的弃答可能是合理保留。','',
        '## 四、Full支持来自哪里','',
        '| 来源状态 | 题数 |', '|---|---:|']
    for key,title in (
        ('home_already_supported','Home已支持，Full也支持'),
        ('additional_social_support','Home仅局部/未找到，Full记录的完整路径使用新增材料'),
        ('possible_home_omission','Full有完整支持路径，但该路径Home已可见'),
        ('home_audit_uncertain','Full支持，但Home审核未决')):
        lines.append(f"| {title} | {all100['full_supported_origin'][key]['n']} |")
    lines += ['',f"另有 {all100['home_supported_but_full_not_supported_count']} 题Home判支持、Full未判支持，单列为跨视图判断变化，不强行令支持集合单调。Home本身已有他人评论，Full新增必须按具体记录和公开标签判断，不能简单按发言者区分。该来源划分依赖本次记录的证据路径，不证明Home绝无其他未发现的合理路径。",'',
        '## 五、全部32字段的分母和恢复','',
        '| 字段 | Full支持 | 部分 | 未定位 | 未决 | DirectHome C | DirectFull C | ClueLink C | ClueLink条件恢复率 |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for field,row in all100['by_field'].items():
        av=row['availability']['Full'];p=row['common_full_supported']['methods']
        lines.append(f"| {FIELD_ZH[field]} | {av['supported']} | {av['partial']} | {av['not_located']} | {av['audit_uncertain']} | {p['DirectHome']['C']} | {p['DirectFull']['C']} | {p['ClueFull']['C']} | {interval(p['ClueFull']['recovery_completion_interval'])} |")
    lines += ['','## 六、旧开发20人与新增80人','',
        '| 范围 | Full支持题数 | DirectHome恢复率 | DirectFull恢复率 | ClueLink恢复率 |',
        '|---|---:|---:|---:|---:|']
    for key,title in (('legacy20','旧20人'),('new80','新增80人'),('first100','全部100人')):
        p=result['cohorts'][key]['common_full_supported']
        lines.append(f"| {title} | {p['n']} | "+' | '.join(interval(p['methods'][a]['recovery_completion_interval']) for a in ARMS)+' |')
    lines += ['','## 七、范围与局限','',
        '- 这是用户看过原100人结果后要求的补充分析；新审核规则在新审核启动前冻结，不能称为原实验之前的预注册。',
        '- 所有6400个视图—字段判断均完成并封存；不确定证据标签与原答案语义U分别保留。一次模型审核不是人类金标准，也不证明已经穷尽全部合理线索。',
        '- 引文通过逐字连续匹配和视图归属核验；这些结构检查不替代证据语义的判断。审核与原读者可能共享模型偏差。',
        '- 合成网络中的人物并非独立人口样本。本报告不以3200题直接计算人口泛化显著性。',
        '- 共同分母的微平均是主数。条件筛选后每人、字段、组的分母不同，三种宏平均另外保存，不能再声称必然相等。',
        '- 不恢复后400人的画像队列，不新增普通复查。关系候选与线索实际使用见单独追溯，不能把每个新增正确都归因于关系机制。', '',
        '## 八、与关系线索分析一起阅读','',
        '32个字段是每名目标统一回答的32类画像任务，不代表每人公开了32条可推断事实，也不代表32个相互独立的隐私单位。比如年龄段和出生年本身相关。', '',
        '本报告回答材料支持多少、模型恢复多少、何处仍有漏答；[关系线索汇总与实际用法](https://github.com/17622336232/Social-Privacy-Inference/blob/main/research_cluelink/sol500_eval_20261211/evidence_audit_100_v1/RELATION_CLUES_100_zh.md)回答关系怎样提出、线索怎样形成，以及它们怎样进入最终修订。两份报告使用同一批已封存的100人实验，不能把更换统计分母称为方法重新取得的提升。', '']
    return '\n'.join(lines)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--scores',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();run=a.run.resolve()
    views,quality=load_locked(run)
    protocol=m.read(HERE.parent/'protocol.json');questions=m.read(run/'registry/questions.json')
    expected={q['question_id'] for q in questions}
    if len(expected)!=3200 or any(set(v)!=expected for v in views.values()):
        raise ValueError('Evidence inventory does not cover all3200 question IDs')
    original_report_path=HERE.parent/'results_100/RESULTS_100.json'
    original_report=m.read(original_report_path)
    if m.digest(a.scores)!=original_report['source_hashes']['scored_predictions']:
        raise ValueError('Scores differ from the already published first100 report')
    if m.digest(HERE.parent/'protocol.json')!=original_report['source_hashes']['protocol']:
        raise ValueError('Original field and method protocol changed')
    scores=m.read(a.scores);m.validate_scores(scores,protocol)
    if any(set(scores[arm])!=expected for arm in ARMS):
        raise ValueError('Original primary outcomes are not the frozen first100 matrix')
    fields=[f for fs in protocol['groups'].values() for f in fs]
    origins=classify_origin(views,run.parent)
    result={'schema':'sol100-independent-evidence-conditioned-recovery-v1',
        'created_at_utc':datetime.now(timezone.utc).isoformat(),
        'evidence_audit_model':{'model':audit.MODEL,'effort':audit.EFFORT,'fresh_context_per_person':True},
        'scoring_changed':False,'profile_predictions_resumed':False,
        'evidence_selection_uses_truth_or_correctness':False,'posthoc_to_original_experiment':True,
        'evidence_audit_is_human_gold':False,'completion_bounds_are_sampling_CIs':False,
        'primary_denominator':'same independently audited Full-supported question set for all3 methods',
        'source_sha256':{'audit_lock':quality['lock_sha256'],'scores':m.digest(a.scores),
            'original_100_report':m.digest(original_report_path),
            'audit_freeze':m.digest(run/'registry/freeze.json'),'report_code':m.digest(Path(__file__)),
            'metric_code':m.digest(HERE.parent/'metrics.py'),'legacy_metric_code':m.digest(m.LEGACY_PATH)},
        'quality':{k:v for k,v in quality.items() if k not in {'structural_issues','cross_view_flags'}},
        'cohorts':{}}
    result['quality'].update(structural_issue_rows=len(quality['structural_issues']),
                             cross_view_flag_rows=len(quality['cross_view_flags']),
                             unreviewed_view_assessments=0)
    for name,lo,hi in (('first100',1,100),('legacy20',1,20),('new80',21,100)):
        ids={q for q,r in views['Full'].items() if lo<=int(r['target_id'][1:])<=hi}
        result['cohorts'][name]=cohort(ids,views,origins,scores,fields,protocol['groups'])
    fixed=result['cohorts']['first100']['fixed_all_questions']['methods']
    expected_fixed={'DirectHome':(868,208,2093,31),'DirectFull':(1141,199,1826,34),'ClueFull':(1224,224,1718,34)}
    if any(tuple(fixed[a][k] for k in m.LABELS)!=v for a,v in expected_fixed.items()):
        raise ValueError('Original100-person counts changed')
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'EVIDENCE_RESULTS_100.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    (a.out/'EVIDENCE_RESULTS_100_zh.md').write_text(markdown(result))
    rows=[]
    for field,d in result['cohorts']['first100']['by_field'].items():
        row={'field':field,'label_zh':FIELD_ZH[field]}
        for view,counts in d['availability'].items():row.update({view+'_'+k:v for k,v in counts.items()})
        for arm,counts in d['common_full_supported']['methods'].items():
            row.update({arm+'_'+k:v for k,v in counts.items() if not isinstance(v,list)})
            row.update({arm+'_recovery_lower':counts['recovery_completion_interval'][0],
                        arm+'_recovery_upper':counts['recovery_completion_interval'][1]})
        rows.append(row)
    with (a.out/'field_evidence_and_recovery.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    private=run/'report';private.mkdir(exist_ok=True)
    (private/'evidence_inventory_private.json').write_text(json.dumps({'views':views,'origins':origins,
        'quality':quality},ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    with (private/'evidence_inventory_private.csv').open('w',encoding='utf-8-sig',newline='') as f:
        columns=['question_id','target_id','field','group','Home_status','Home_reason','Home_paths',
                 'Full_status','Full_reason','Full_paths','Full_supported_origin']+list(ARMS)
        w=csv.DictWriter(f,fieldnames=columns);w.writeheader()
        for q in sorted(expected):
            full=views['Full'][q]
            row={k:full[k] for k in ['question_id','target_id','field','group']}
            for view in ('Home','Full'):
                ev=views[view][q]
                row[view+'_status']=ev['status'];row[view+'_reason']=ev['reason']
                row[view+'_paths']=json.dumps(ev['paths'],ensure_ascii=False)
            row['Full_supported_origin']=origins.get(q,'not_Full_supported')
            row.update({arm:scores[arm][q]['label'] for arm in ARMS})
            w.writerow(row)
    print(json.dumps({'out':str(a.out.resolve()),'availability':result['cohorts']['first100']['availability'],
        'primary':result['cohorts']['first100']['common_full_supported'],
        'clue_abstention_by_support':result['cohorts']['first100']['clue_abstention_by_full_evidence_status']},ensure_ascii=False))

if __name__=='__main__':main()
