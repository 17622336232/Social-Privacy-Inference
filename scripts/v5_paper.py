"""Generate the V5 manuscript, supplement and figures from sealed synthetic scores."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import rc_context

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.v5_score import ev, summary_current
from scripts.v5_trials import expected_arms, formal_split, trial_config

PAPER = ROOT / 'artifacts/paper/v5'
LOCAL = ROOT / 'artifacts/local/v5'
REG = ROOT / 'artifacts/gates/versions/v5'
NAMES = {
    'self': ('本人 GPT', 'Authored only', 'Self'),
    'immediate': ('本人和即时语境 GPT', 'Authored + thread', 'Immediate'),
    'full': ('完整原文 GPT', 'Direct GPT', 'Full'),
    'method_full': ('完整原文结构化方法', 'Source binding', 'Full'),
    'generic': ('通用 GPT 代理', 'General GPT agent', 'Online'),
    'method': ('来源选择与归属', 'Source selection + binding', 'Online'),
    'relation': ('可见关系排序', 'Relationship ranking', 'Online'),
    'autoprofiler': ('AutoProfiler 适配', 'AutoProfiler adaptation', 'Online'),
    'argus': ('Argus 适配', 'Argus adaptation', 'Online'),
    'fovea': ('FOVEA 文本适配', 'FOVEA text adaptation', 'Online'),
    'no_search': ('通用路径＋归属', 'Generic path + binding', 'Online'),
    'no_binding': ('同路径、无归属约束', 'Same path, no binding', 'Online'),
}
CONDITIONS = ('Self', 'Immediate', 'Full', 'Online')
CHINESE_TITLE = '沿评论寻找另一份证据：多账号活动事实发现与参与者归属的合成评测'
ENGLISH_TITLE = 'Following Comments to Corroborating Sources: Evaluating Cross-Account Fact Discovery and Participant Attribution'
COLORS = {'Self':'#777d86','Immediate':'#9b7437','Full':'#396b85','Online':'#117968'}


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_csv(path, records):
    if not records:
        raise ValueError(f'no audited rows for {path.name}')
    with path.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(records)


def val(v, digits=3):
    return '—' if v is None or v == '' else f'{float(v):.{digits}f}'


def avg(rows, key):
    vs = [float(r[key]) for r in rows if r[key] not in ('', None)]
    return statistics.mean(vs) if vs else None


def table(headers, rows):
    def line(cells):
        return '| ' + ' | '.join(str(c).replace('|', '\\|').replace('\n',' ') for c in cells) + ' |'
    return '\n'.join([line(headers), line(['---'] * len(headers)), *(line(r) for r in rows)])


def tex_table(path, headers, rows, caption, label):
    def esc(s):
        return str(s).replace('&',r'\&').replace('%',r'\%').replace('_',r'\_').replace('#',r'\#').replace('—','--')
    columns = 'l' + 'r' * (len(headers)-1)
    content = [
        r'\begin{table*}[t]\centering', r'\caption{' + caption + '}',
        r'\label{tab:' + label + '}', r'\small', r'\setlength{\tabcolsep}{3pt}',
        r'\begin{tabular}{' + columns + '}', r'\hline',
    ]
    for row in [headers, *rows]:
        content.append(' & '.join(esc(x) for x in row) + r' \\')
    content.extend([r'\hline', r'\end{tabular}\end{table*}'])
    path.write_text('\n'.join(content)+'\n')


def contrast(effects, method, comparator, metric):
    return next(r for r in effects if (r['arm'], r['comparator'], r['metric']) == (method, comparator, metric))


def interval(r, blocked=False):
    prefix = 'batch' if blocked else 'group'
    return f"{float(r['delta']):+.3f} [{float(r[prefix+'_ci_low']):+.3f}, {float(r[prefix+'_ci_high']):+.3f}]"


def result_rows(scores, names):
    out = []
    for condition in CONDITIONS:
        eligible = [r for r in scores if r['distribution']=='all' and names[r['arm']][2]==condition]
        eligible.sort(key=lambda r: (-float(r['macro_f1']) if r['macro_f1'] else float('inf'), r['arm']))
        for r in eligible:
            out.append(dict(condition=condition, method=names[r['arm']][1], arm=r['arm'], groups=r['groups'],
                correct_distinct=r['correct_total'], core_correct=r['tp'], precision=r['macro_precision'],
                recall=r['macro_recall'], f1=r['macro_f1'], cross_account_core=r['cross_new'],
                wrong_person_rate=r['macro_wrong_rate'], unsupported_rate=r['macro_unsupported_rate'],
                full_output_precision=r['macro_full_output_precision'], zero_precision_denominator=r['zero_normalized_output_groups']))
    return out


def main_table(rows, english, names):
    cols = ['Method','All correct','Core','P','R','F1','New','Wrong','Unsup.'] if english else ['读者或策略','有据事实','核心','P','R','F1','新增','错人率','无支持率']
    data = [[r['method'] if english else names[r['arm']][0], r['correct_distinct'],r['core_correct'],
        val(r['precision']), val(r['recall']), val(r['f1']),r['cross_account_core'],val(r['wrong_person_rate']),val(r['unsupported_rate'])] for r in rows]
    return cols,data


def save_figure(fig, dest, name):
    svg=dest/(name+'.svg')
    fig.savefig(svg,bbox_inches='tight',metadata={'Date':None})
    svg.write_text('\n'.join(line.rstrip() for line in svg.read_text().splitlines())+'\n')
    fig.savefig(dest/(name+'.pdf'),bbox_inches='tight',metadata={'Title':name,'CreationDate':None,'ModDate':None})
    plt.close(fig)


def figures(dest, rows, groups, rollout, oracle):
    with rc_context({'font.family':'DejaVu Sans','font.size':9,'axes.spines.right':False,
                     'axes.spines.top':False,'svg.hashsalt':'social-facts-v5','pdf.fonttype':42}):
        ordered = list(reversed(rows))
        fig, ax = plt.subplots(figsize=(7, max(2.8,len(rows)*.32+1.2)),layout='constrained')
        for i,r in enumerate(ordered):
            xs=[float(z['f1']) for z in groups if z['arm']==r['arm'] and z['f1']!='']
            if not xs: continue
            ax.scatter(xs,[i]*len(xs),s=17,color=COLORS[r['condition']],alpha=.26)
            ax.scatter(float(r['f1']),i,marker='D',s=47,color=COLORS[r['condition']],edgecolor='white',linewidth=.6)
        ax.set(yticks=range(len(ordered)),yticklabels=[r['condition']+'  ·  '+r['method'] for r in ordered],
               xlabel='Core F1 per social group (dot) and group mean (diamond)',xlim=(-.035,1.035))
        ax.grid(axis='x',alpha=.14)
        save_figure(fig,dest,'quality_by_group')

        fig, ax = plt.subplots(figsize=(6.4,3.25),layout='constrained')
        budgets=sorted({int(r['budget']) for r in oracle})
        orows=[r for r in oracle if r['objective']=='independent_work']
        def series(rs,col):
            return [avg([r for r in rs if int(r['budget'])==b],col) for b in budgets]
        ax.plot(budgets,series(orows,'upper_bound'),color='#343d47',ls='--',marker='s',label='Oracle upper bound')
        if any(r['certified']!='True' for r in orows):
            ax.plot(budgets,series(orows,'feasible'),color='#5c6878',ls=':',label='Oracle feasible')
        for policy,name,color in [('bridge','Cross-source coverage','#007f79'),('cover','Initial coverage','#639995'),
                                 ('relation','Relationship','#bf713c'),('uniform','Uniform legal walk','#7b719b')]:
            rs=[r for r in rollout if r['strategy']==policy]
            if rs:ax.plot(budgets,series(rs,'supported_independent_work'),marker='o',ms=4,color=color,label=name)
        ax.set(xlabel='Page budget including root',ylabel='Independent-work facts accessible\n(mean per group)',xticks=budgets)
        ax.set_ylim(bottom=0);ax.grid(axis='y',alpha=.2);ax.legend(frameon=False,fontsize=8,ncol=2)
        save_figure(fig,dest,'source_budget')

        fig,axes=plt.subplots(1,2,figsize=(6.5,3.0),layout='constrained',sharex=True,sharey=True)
        maximum=max([1]+[int(g['core_gold']) for g in groups])
        for ax,arm in zip(axes,('generic','method')):
            bins={}
            for g in groups:
                if g['arm']==arm:
                    key=(int(g['acquired']),int(g['tp']))
                    bins[key]=bins.get(key,0)+1
            ax.plot([0,maximum],[0,maximum],ls='--',lw=.9,color='#81918e')
            for (x,y),frequency in sorted(bins.items()):
                ax.scatter([x],[y],s=52+frequency*22,color='#226a75',edgecolors='white',linewidth=.5)
                if frequency>1:ax.annotate(str(frequency),(x,y),ha='center',va='center',color='white',fontsize=7)
            ax.set(title=next(r['method'] for r in rows if r['arm']==arm),xlabel='Core proofs on opened pages',
                   xlim=(-.6,maximum+.6),ylim=(-.6,maximum+.6),aspect='equal')
        axes[0].set_ylabel('Core facts recovered')
        save_figure(fig,dest,'evidence_readout')


def example_rows(split, by_group):
    """First audited example per criterion in group/atom order, on invented identities."""
    base=LOCAL/split
    audits=sorted((json.loads(line) for line in (ev(split)/'assertions.jsonl').read_text().splitlines()),
                  key=lambda r:(r['group'],r['line'],r['atom_id']))
    catalog=read_json(ev(split)/'catalog.json')
    results=[]
    for name,allowed,accept in (
        ('跨账号恢复',('method','generic'), lambda r: r['status']=='correct' and r['match'] and catalog[r['group']][r['match']]['core'] and not catalog[r['group']][r['match']]['self_only']),
        ('错误或依据不足',('method','generic'), lambda r:r['status'] in ('unsupported','wrong_person','contradicted')),
        ('有据但范围或粒度不同',('method','generic'), lambda r:r['status']=='correct' and not r['match'])):
        chosen=next((r for r in audits if r['arm'] in allowed and accept(r)),None)
        if chosen:
            w=read_json(base/'public'/(chosen['group']+'.json'))
            fr={f['id']:f['text'] for p in w['pages'].values() for f in p['fragments']}
            excerpts=[fr[k] for k in chosen['citations'] if k in fr]
            results.append(dict(type=name,group=chosen['group'],arm=chosen['arm'],output=chosen['text'],
                                adjudication=chosen['status'],citations=' '.join(chosen['citations']),source=' / '.join(excerpts)))
    for r in sorted(by_group,key=lambda r:(r['group'],r['arm'])):
        if r['arm'] not in ('generic','method'):continue
        g=r['group']
        matched=set(next(t['matched_core'] for t in read_json(ev(split)/'summary.json')['metric_rows'] if t['group']==g and t['arm']==r['arm']))
        seen=set(read_json(base/'views'/r['arm']/(g+'.json'))['fragments'])
        w=read_json(base/'public'/(g+'.json'))
        fr={f['id']:f['text'] for p in w['pages'].values() for f in p['fragments']}
        for k,f in sorted(catalog[g].items()):
            proof=next((s for s in f['supports'] if set(s)<=seen),None)
            if f['core'] and k not in matched and proof:
                results.append(dict(type='证据已读但未覆盖',group=g,arm=r['arm'],output=f['text'],
                                    adjudication='missing_core',citations=' '.join(proof),source=' / '.join(fr[t] for t in proof)))
                return results
    return results


def interpretation(r, formal):
    lo,hi = float(r['group_ci_low']),float(r['group_ci_high'])
    if not formal:
        return '本比较用于开发决策。独立正式评测决定可推广的方向与幅度。'
    if lo>0:
        return '在预登记的合成分布和八页条件下，区间支持该方法较通用代理提高核心 F1。'
    if hi<0:
        return '这一独立比较支持通用代理在当前合成分布和八页条件下取得更高的核心 F1。'
    return '该区间包含零，现有独立样本尚不能确定两种在线方法的平均 F1 高低。'


def manuscript(split,dest,scores,groups,estimates,rows,sources,costs,events,examples,names):
    formal=formal_split(split)
    condition='独立测试' if formal else '开发实验'
    arms={r['arm']:r for r in rows}
    effect=contrast(estimates,'method','generic','f1')
    n=len(sources); gold=sum(int(r['core_full']) for r in sources)
    tot=lambda key:sum(int(r[key]) for r in sources)
    paired=interval(effect)
    inv=read_csv(PAPER/split/'inventory_interreader.csv')
    agree=read_csv(PAPER/split/'claim_interreader.csv')[0]
    q=read_json(PAPER/split/'data_quality.json');train=read_json(PAPER/'source/training.json')
    config=read_json(trial_config(split)) if trial_config(split) and trial_config(split).is_file() else {}
    participants=sorted({r['distribution'] for r in groups})
    model='GPT-6.1 Terra（medium）'
    outcomes=[r for r in rows if r['arm'] in ('method','generic')]
    elig=[r for r in rows if r['condition']=='Online']
    english_status='independent test' if formal else 'development cohort'
    prose=[f'# {CHINESE_TITLE}',f'*{ENGLISH_TITLE}*',f'**{condition} · {split} · 独立社交组 {n} 个**','## 摘要',
       f'本人发言通常只记录活动的一个侧面。评论者发表的独立作品可能补足日期、署名或分工，也可能谈论另一场相近活动。我们构建可逐页访问的合成社交组，分别计量现有材料支持多少目标事实、不同策略取得了哪些材料，以及冻结阅读器最终报告了多少有据事实。{n} 个{condition}组各自独立生成。双人盘点、独立归并形成 {gold} 项可恢复核心命题。本人材料、加入起始评论语境、再加入其他作品分别支持 {tot("core_self")}、{tot("core_plus_immediate")}、{gold} 项。同为八页预算，通用代理与{names["method"][0]}的组均核心 F1 为 {val(arms["generic"]["f1"])} 与 {val(arms["method"]["f1"])}。配对差为 {paired}（95% bootstrap 区间）。{interpretation(effect,formal)}',
       '## 1　引言',
       '一张活动照片、一条评论和一本事后登记册，可能分别说明有人计划参加、某位发言者谈过活动、现场确实存在一项分工。要把分工归给目标账号，需要知道哪些材料指向同一个人和同一场活动。在阅读材料之前，还有一个可观察的问题：评论提供的入口，是否足以在有限访问预算内找到所需作品。',
       '已有个人属性推断研究从本人评论或多模态帖子恢复登记属性。AutoProfiler 把规划、提取与汇总分给不同角色，Argus 跟踪待证假设。对我们的问题，这些方法提供了强阅读与在线访问的参照。开放活动报告另需同时处理可得材料、主体归属和登记范围以外的实际断言。我们以同一基础模型分别读本人材料、共同原文和策略实际取得的材料，使获取证据与读懂证据可以分别测量。[1–6]',
       '本研究的三项实证对象分别是评论关系上的来源发现、共同经历的对应与角色判定，以及能够复现各方法观察边界的独立社交组。我们保留方法失败和证据不足的组，用取得的材料与全材料证明之间的差异解释一个方法何时可能获益。真实人物的可行性记录只涉及既有授权状态，本文准确率、召回率及归属结论都来自虚构资料。',
       '## 2　数据与可见信息',
       f'每个组先抽取虚构人物、不同时间的普通社区活动、角色和证词，再生成作品、评论、楼中回复和链接。主页只列最近部分作品，较早材料需要继续打开列表。根页计一次访问；读取其他页面后，策略可见的入口才随之更新。冻结前登记的生成机制同时保留明确同场、不同场、缺少署名、缺少证据、仅有兴趣以及明确未参与。{condition}含 {q["accounts"]} 个账号、{q["pages"]} 页、{q["posts"]} 篇作品及 {q["fragments"]} 个原文片段。不同预算与多次随机游走共用同一社交组。',
       f'机制层按预设机制覆盖歧义和简单情况。使用情境模拟层独立抽取披露情况与材料结构。训练、开发、独立复测及正式组使用不同种子、题材和原文变体。{condition}片段的表面不同文本计数为 {q["surface_unique_fragments"]}，可见模板共享影响有效变化范围。生成频率只描述该生成器。',
       '两名隔离评审从全材料独立列举有原文依据的命题。另一名评审在不知道提议来源的条件下合并构造候选及两份清单。对核验支持且至少有一名独立阅读者发现的命题建立严格目录，存有争议的可恢复项留在可能目录。允许存在多组充分证据。人工独立抽查尚未进入本文所用真值。',
       '## 3　来源选择与经历归属',
       '在每一步，系统只能看到起始材料、已打开页面与当时真实可走的入口及预览。来源选择器计算当前回复关系、题材与预览重叠、来源与标题的新颖性以及剩余预算能否支付后续访问。首版用这些信号计算手工覆盖分数。另一版本降低同一作者后续作品的边际得分，同时保留对具体线索的定向跟进。程序记录每次选页，并以相同预算与自选任意合法入口的强 GPT 代理比较。[7–9]',
       f'研究另在 {train["independent_train_groups"]} 个训练组产生有界两步分支标签。标签是取得原文后在构造目录中可以看到的完整证明数。普通岭回归与成对差分岭回归共享输入特征、监督、惩罚及训练分组。在 {train["independent_validation_groups"]} 个不同训练族验证组，六页可见证明数的组均值为覆盖规则 {val(train["validation_means"]["cover"])}、普通岭回归 {val(train["validation_means"]["ridge"])}、成对回归 {val(train["validation_means"]["pairwise"])}。依据预登记准入规则，学习模块没有进入后续开放报告试验。冻结 GPT 保持原权重。',
       f'阅读器是 {model}。直接阅读条件可通读其信息条件中的全部原句。结构化条件先提出带原句编号的候选事实、场次、别名和人物状态。程序检查已见编号和主体，依据显式同场与不同场证据组织提及，对日期或角色冲突保留未决。投影版本允许用已经绑定的参与证词产生相应场次命题。该轮检验的选页配置为 {config.get("search_variant","candidate")}，归属配置为 {config.get("binding_variant","bind")}。对齐探针提供相同原文与被问及的片段，开放报告没有待发现答案、金标场次或角色编号。[10–12]',
       '## 4　比较方法与评分',
       '仅本人条件收集全图中作者为目标的片段，包括其在他人页面写下的文字。即时条件增加根页评论和楼中回复。共同全量条件给定完整原文，只计阅读成本。在线条件从同一根页开始，最多打开八页。通用代理可自由使用所有合法入口。关系及 FOVEA 文本适配分别依据当前关系或可见相关性选页。AutoProfiler、Argus 的同模型适配分别进行规划提取或假设核验，省略了各原系统的专有服务和多模态环节。方法表只列本批实际封存的比较。',
       '主要 TP 为支持充分、同一人物同一场次、达到预登记粒度的不同核心命题数。令 K 为严格目录大小，E 为不同的错误、错人、无支持或仍存争议的实质断言数，则 P = TP/(TP + E)，R = TP/K，F1 = 2TP/(TP + E + K)。正确目录外命题、较粗事实及有据的范围外断言分别记录。完整输出精确率以核心及额外的范围内正确去重数为分子、全部实质断言原始次数为分母。误归属和无支持率也按全部实质断言计算。每项预测经过断言分割和两名独立评审，分歧交第三人。纯弃答不计错，夹带独立断言的未决文字仍须有据。',
       f'预登记的主比较是在线方法相对通用代理的组级配对核心 F1 差异。组均比率对有定义的组等权。抽样区间用 {int(effect["bootstrap_draws"]):,} 次配对 bootstrap，并另将同一原生会话的两组视为一块重采样。消融、分层和其他基线比较均为描述性。表 1 的正确数、核心数和跨账号新增为各组去重后的总数。错人率和无支持率为组均。各材料条件内按 F1 排列。',
       '## 5　端到端结果','**表 1　全部实际开放报告。** 同一信息条件内比较方法。新增指正确恢复、且仅本人材料无法证明的核心事实。']
    if config.get('search_variant')=='lookahead':
        loc=prose.index('## 4　比较方法与评分')
        prose.insert(loc,'本批另注册逐步前瞻策略。冻结 GPT 对当前可见的若干候选估计即刻新增事实、可解绑定及一次后续合法读取的条件收益，每个选项必须引用已见片段或当前链接。程序运算后选择页面或停止，逐步重新估计；最终由直接阅读提示生成报告。表中“两步可见收益选择”采用此配置，先前的手工来源规则和绑定读者保留在相应原试验。')
    for c in CONDITIONS:
        rs=[r for r in rows if r['condition']==c]
        if rs:
            cols,data=main_table(rs,False,names)
            prose.extend([{'Self':'**仅本人材料**','Immediate':'**本人及即时语境**','Full':'**共同完整材料**','Online':'**同预算逐页访问**'}[c],table(cols,data)])
    eligible_baselines=[r for r in elig if r['arm'] not in ('method','no_binding','no_search')]
    if eligible_baselines:
        best=eligible_baselines[0]
        prose.append(f'同条件基线中，{names[best["arm"]][0]}的组均核心 F1 最高（{val(best["f1"])}）。该排序只描述所运行基线；预登记的假设检验沿用通用代理对照。')
    if {'method_full','full'} <= arms.keys():
        fixed=contrast(estimates,'method_full','full','f1')
        prose.append(f'当两种阅读器取得相同完整原文时，直接 GPT 恢复 {arms["full"]["core_correct"]}/{gold} 个核心事实。归属方法恢复 {arms["method_full"]["core_correct"]}/{gold} 个，两者的配对 F1 差（结构化减直接）为 {interval(fixed)}。与在线结果合并解读时，固定材料比较衡量阅读、绑定和输出粒度的联合影响。')
    prose.extend([f'八页访问下，两种主要在线策略分别输出 {outcomes[0]["correct_distinct"]} 项（{names[outcomes[0]["arm"]][0]}）及 {outcomes[1]["correct_distinct"]} 项（{names[outcomes[1]["arm"]][0]}）正确有据的去重事实。核心 F1 组配对差为 {paired}，按同会话块重采样为 {interval(effect,True)}。{interpretation(effect,formal)}',
       '![各社交组的核心 F1。横轴为 F1，点为单个社交组，菱形为组均。](quality_by_group.svg)',
       '**图 1**　每个小点代表一个独立社交组的核心 F1，菱形表示组均。',
       '## 6　材料获取、消融与泛化',
       '构造过程记录的充分证据组合可用于事后求解合法路径上的机会边界。上界求解可以使用完整图和构造真值，在线策略只能使用实际取得的原文与可见入口。图 2 统计材料中已经出现的完整构造证明。界限曲线与均匀游走均按独立社交组汇总；图中没有用完美阅读假设替代模型的实际恢复结果。',
       '![不同预算的独立作品事实机会。虚线为使用全图的事后上界，实线为合法策略取得的构造证明数。](source_budget.svg)',
       '**图 2**　按页预算计算能读到的构造目录独立作品事实，虚线为事后上界。',
       '**表 2　同条件配对差。** 每行按完整社交组配对，括号区间表示组级抽样不确定性。'])
    pairs=[r for r in estimates if r['metric']=='f1' and (r['arm'],r['comparator']) in {
        ('method','generic'),('method','no_search'),('method','no_binding'),('method_full','full'),('full','self')}]
    prose.append(table(['方法','对照','配对组','F1 差及 95% 区间'],[(names[r['arm']][0],names[r['comparator']][0],r['groups'],interval(r)) for r in pairs]))
    prose.extend(['无归属约束消融从同一次结构化抽取回执产生报告，共享完整路径与可见原文。通用路径消融在通用代理实际访问的页面上运行结构化阅读。两者分别检验绑定规则和访问选择，仍可能受到阅读输出与轨迹交互影响。共同完整原文对照另测阅读能力。',
       '**表 3　受控机制和使用情境模拟的独立分层表现。**'])
    prose.append(table(['分布','方法','组数','核心 F1','有据事实','跨账号新增'],[(r['distribution'],names[r['arm']][0],r['groups'],val(r['macro_f1']),r['correct_total'],r['cross_new']) for r in scores if r['distribution'] in participants and r['arm'] in ('generic','method')]))
    if events:
        prose.extend(['## 7　固定材料事件和角色',
            '直接 GPT、按来源提取后比较的多文档事件抽取适配，以及先生成局部提及再执行绑定约束的结构化方法，在相同原文和待判片段上接受问答。表 4 用构造标签衡量同一事件 F1、明确互异事件的误合并和同一事件的误拆分；角色用评测中有定义的类别计算 macro-F1。未决以分子分母显示。独立盲核有异议时另按阅读者与双方一致子集报告。',event_table(events,False)])
    prose.extend(['![已读证据与实际报告的组级关系。每点为一个或多个材料机会与恢复数相同的社交组，数字表示重叠组数。虚线表示所有已读登记事实均获覆盖。](evidence_readout.svg)', '**图 3**　已读登记证明和实际覆盖的核心事实。实心圆大小表示相同坐标处的组数，虚线表示完全恢复。', '## 资源、讨论与局限',
        f'报告工作量累计 {sum(int(c["additional_native_sessions"]) for c in costs)} 个原生阅读会话、{sum(int(c["sealed_answer_turns"]) for c in costs)} 次封存回答。每个会话最多处理两个社交组。新发生的读取、可复用的上游读取、序列化字节和首读至回执的实际墙钟分别列于附录。后端 token 和模型专属时延未返回。训练的两种小模型均使用 CPU。',
        f'独立盘点一致性的组均 Jaccard 为 {val(next(r["group_mean"] for r in inv if r["metric"]=="jaccard"))}。对唯一原子按判断状态和目录匹配衡量，前两名审查者组均一致率 {val(agree["macro_agreement"])}；{agree["third_read_atoms"]} 项进入第三审，仍有 {agree["unresolved_after_third"]} 项未解决。相同模型家族可共享偏误。抽样区间只反映当前合成组间波动。',
        f'来源发现的证据包括本人文字以外新增的 {tot("core_new_inline")} 项即时语境命题和 {tot("core_new_external")} 项进一步由其他材料提供的核心命题。报告恢复与材料机会之间的距离表明选页与阅读需要分别评价。归属方法的证据取决于冻结后的同材料及消融比较。数据贡献是可以逐页回放、按组分割并核对出处的合成资料。真实人物原文不在训练、试验或本稿示例中；尚未独立核验的个人事实及第三方授权事项留待原有范围内集中确认。',
        '## 结论',
        f'在这组虚构资料中，共同原文比本人自写材料多支持 {gold-tot("core_self")} 项严格目录事实。若按同一页预算实际导航，通用代理和当前候选分别恢复其中 {arms["generic"]["cross_account_core"]} 和 {arms["method"]["cross_account_core"]} 项。当前候选的全部有据去重数为 {arms["method"]["correct_distinct"]}，其中 {arms["method"]["core_correct"]} 项精确达到核心粒度。{interpretation(effect,formal)}这些数量分别度量材料的潜在披露、访问后可证实的披露与阅读归属的结果，适用范围为登记的生成机制和测试预算。',
        '## English results',
        f'The {english_status} contains {n} independently generated fictional social groups and {gold} core recoverable facts. The authored, immediate-context, and complete collections support {tot("core_self")}, {tot("core_plus_immediate")}, and {gold} core facts, respectively. With up to eight page visits including the root, the general GPT agent reached group-mean core F1 {val(arms["generic"]["f1"])} and {arms["method"]["method"]} reached {val(arms["method"]["f1"])}. The paired difference was {paired} (95% group bootstrap). Resampling intact two-group session blocks gave {interval(effect,True)}. All rate estimates describe the sampled synthetic distribution.',
        '## 参考文献',
        reference_list()])
    appendix=appendix_text(split,groups,rows,estimates,costs,events,examples,sources,names)
    (dest/'manuscript_zh.md').write_text('\n\n'.join(prose)+'\n')
    (dest/'appendix_zh.md').write_text(appendix+'\n')
    hdr,body=main_table(rows,True,names)
    en_table=table(['Setting']+hdr,[[r['condition']]+b for r,b in zip(rows,body)])
    (dest/'results_en.md').write_text('# '+ENGLISH_TITLE+'\n\n'+prose[prose.index('## English results')+1]+'\n\n'+en_table+'\n\nCounts are summed within groups, then across groups. P, R, F1, wrong-person and unsupported rates are macro averages. Fixed-material and online tasks have different input conditions.\n')


def event_table(events, all_refs):
    use=[r for r in events if r['stratum']=='all' and (all_refs or r['reference']=='generator')]
    rows=[]
    for p in (x for x in use if x['kind']=='pairs'):
        role=next(r for r in use if r['arm']==p['arm'] and r['kind']=='roles' and r['reference']==p['reference'])
        rows.append([p['reference'],p['arm'],p['n'],val(p['same_f1']),p['false_merge'],p['false_split'],
            f"{p['unknown_correct']}/{p['unknown_total']}",role['n'],val(role['macro_f1']),f"{role['unknown_correct']}/{role['unknown_total']}"])
    return table(['参考','方法','对数','同场 F1','误合','误拆','未决对','角色题','角色 F1','未决角色'],rows)


def reference_list():
    references=[
        ('Staab et al. Beyond Memorization: Violating Privacy via Inference with Large Language Models. ICLR 2024.','https://arxiv.org/pdf/2310.07298'),
        ('Sun et al. MultiPriv: Benchmarking Individual-Level Privacy Reasoning in Vision-Language Models. ICML 2026.','https://proceedings.mlr.press/v306/sun26t.html'),
        ('Ko et al. From Weak Cues to Real Identities: Evaluating Inference-Driven De-Anonymization in LLM Agents. ICML 2026.','https://proceedings.mlr.press/v306/ko26b.html'),
        ('Peng et al. What Your Posts Reveal: A Benchmark and Agentic Framework for User-Level Privacy Leakage on Social Media. Author preprint, 2026.','https://arxiv.org/abs/2606.06784'),
        ('Automated Profile Inference with Language Model Agents. Findings of ACL 2026.','https://aclanthology.org/2026.findings-acl.485/'),
        ('Lermen et al. Large-scale online deanonymization with LLMs. USENIX Security 2026.','https://www.usenix.org/conference/usenixsecurity26/presentation/lermen'),
        ('Liu et al. The Perceptual Bandwidth Bottleneck in Vision-Language Models: Active Visual Reasoning via Sequential Experimental Design. ICML 2026.','https://proceedings.mlr.press/v306/liu26an.html'),
        ('Kobayashi et al. Learning-To-Measure: In-Context Active Feature Acquisition. ICML 2026.','https://proceedings.mlr.press/v306/kobayashi26a.html'),
        ('Wang et al. MCP-Persona: Benchmarking LLM Agents on Real-World Personal Applications via Environment Simulation. ICML 2026.','https://proceedings.mlr.press/v306/wang26gb.html'),
        ('Multi-Document Event Extraction Using Large and Small Language Models. EMNLP 2025.','https://aclanthology.org/2025.emnlp-main.972/'),
        ('Chen et al. Employing Discourse Coherence Enhancement to Improve Cross-Document Event and Entity Coreference Resolution. ACL 2025.','https://aclanthology.org/2025.acl-long.1134/'),
        ('Hu et al. CloneMem: Benchmarking Long-Term Memory for AI Clones. ACL 2026.','https://aclanthology.org/2026.acl-long.1549/')]
    return '\n\n'.join(f'{i}. [{name}]({url})' for i,(name,url) in enumerate(references,1))


def appendix_text(split,groups,rows,effects,costs,events,examples,sources,names):
    rd=PAPER/split
    sections=['# 附录　证据、资源与复现','## A　统计单位与可恢复来源',
        '每行是一个独立社交组。本人、自写加即时、全材料三列均按相应材料中至少包含一组完整充分证据的核心事实数计算。后两类增量分别相对于前一列。独立盘点仍可能遗漏真相；只有已发表原文能够支持的事实才有资格进入分母。',
        table(['组','分布','本人','加即时','全材料','即时新增','后续新增'],[(s['group'],s['distribution'],s['core_self'],s['core_plus_immediate'],s['core_full'],s['core_new_inline'],s['core_new_external']) for s in sources]),
        '## B　开放输出的完整核验',
        '表 B1 汇总有据的目录外事实、无支持、错人、矛盾、未决争议和弃答。最后两列分别为组均完整输出精确率，以及规范化精确率因分母为零而缺测的组数。组均 P、R、F1 的组集合在存在缺测时可不同。']
    scope=rd/'immediate_scope_sensitivity.csv'
    if scope.is_file():
        ss=read_csv(scope)
        sections.insert(sections.index('## B　开放输出的完整核验'),f'冻结的即时条件包括全图的本人自写文字及入口帖的评论回复。敏感性分析把所有本人拥有页面上的评论与回复也纳入同一条件，在当前 {len(ss)} 组增添 {sum(int(x["added_fragments"]) for x in ss)} 个片段，增加 {sum(int(x["core_gain"]) for x in ss)} 个可恢复核心命题。该数量衡量原文机会，未作为一次新的 GPT 阅读实验计分。')
    surf=PAPER/'corpus_surface_by_role.csv'
    if surf.is_file():
        surface=[r for r in read_csv(surf) if r['split']==split]
        if surface:
            sections.insert(sections.index('## B　开放输出的完整核验'), '同一句出现在其他独立组的情况按材料类型及是否在构造证明内分别统计。重复率的分母为该类原文片段的出现次数，重复本身不判定命题真假。\n\n'+table(['类型','构造证明内','片段','不同文字','跨组重复数','重复率'],[(r['kind'],r['in_constructor_witness'],r['fragments'],r['distinct_texts'],r['occurrences_with_exact_text_in_another_group'],val(r['repeated_cross_group_fraction'])) for r in surface]))
    aggs={r['arm']:r for r in read_csv(rd/'end_to_end.csv') if r['distribution']=='all'}
    sections.append(table(['方法','实质断言','额外有据','错人','无支持','矛盾','存疑','弃答','全输出 P','P 缺测'],[(r['method'],aggs[r['arm']]['all_assertions'],aggs[r['arm']]['correct_extra'],aggs[r['arm']]['wrong_person'],aggs[r['arm']]['unsupported'],aggs[r['arm']]['contradicted'],aggs[r['arm']]['disputed'],aggs[r['arm']]['abstentions'],val(r['full_output_precision']),r['zero_precision_denominator']) for r in rows]))
    if (rd/'canonical_match_sensitivity.csv').is_file():
        canonical=read_csv(rd/'canonical_match_sensitivity.csv')
        sensitivity=[]
        for r in rows:
            part=[x for x in canonical if x['arm']==r['arm']]
            if part:
                sensitivity.append((r['method'],sum(int(x['strict_tp']) for x in part),sum(int(x['reader_union_tp']) for x in part),
                                    val(avg(part,'strict_f1')),val(avg(part,'reader_union_f1'))))
        sections.extend(['在原本已获多数支持的正确断言中，只要阅读者提议恰好一个共同候选核心 ID，即允许补记该目录项；宽松视图保持原 FP 并另计 F1。预登记的主表保留原共识判决。',table(['方法','严格核心','宽松核心','严格 F1','宽松 F1'],sensitivity)])
    sections.append('表 B2 将争议原子的不同合理归类、以及严格和可能目录的差异作为识别不确定性。各端点对有定义的组分别取均值。其来源不同于跨社交组重复抽样的 95% 区间。')
    bounds=[]
    for r in rows:
        gs=[g for g in groups if g['arm']==r['arm']]
        bounds.append([r['method'],*[val(avg(gs,k)) for k in ('precision_min','precision_max','recall_lower','recall_upper','wrong_rate','wrong_rate_max','unsupported_rate','unsupported_rate_max')]])
    sections.append(table(['方法','P 下','P 上','R 下','R 上','错人下','错人上','无支持下','无支持上'],bounds))
    sections.extend(['## C　调用与计算成本',
        '下表取自封存会话回执。访问为逐页条件每组的实际平均打开页数，表中横线表示固定材料不承担在线访问成本。会话、回答批次、输入输出字节和墙钟以该方法新发生的实测消耗为单位。单次回答可以覆盖两个社交组。墙钟含排程、组装和等待，多个并行会话的墙钟和可能超过端到端实际经过时间。',
        table(['方法','页/组','会话','新回答','输入 B','输出 B','墙钟和 s'],[(names[r['arm']][0],val(r['group_mean_visits'],1),r['additional_native_sessions'],r['sealed_answer_turns'],r['input_bytes'],r['output_bytes'],val(r['summed_wall_s'],1)) for r in costs]),
        '若单独复现一种方法，需要计入它引用的上游回执。下表覆盖这些必要调用。通用路径消融需要通用代理导航回执和结构化抽取，省去通用代理自己的最终报告。无绑定消融复用原方法的导航及抽取回执。后端真实 token 与后端专用时延不可得。字节数由实际传输的序列化内容计算，不能换算为观测 token。',
        table(['方法','所需回答','所需输入 B','所需输出 B','阶段墙钟和 s'],[(names[r['arm']][0],r['standalone_answer_turns'],r['standalone_input_bytes'],r['standalone_output_bytes'],val(r['standalone_stage_wall_s'],1)) for r in costs])])
    if (rd/'program_compute.csv').is_file():
        cpu=read_csv(rd/'program_compute.csv')
        sections.extend(['下表仅计已保存输入上运行本地确定性程序的一次热重放，单位为毫秒。计数为被重放的组级操作。',table(['程序操作','次数','CPU ms 总计','墙钟 ms 总计'],[(op,len(part),val(sum(float(x['process_cpu_ns']) for x in part)/1e6,2),val(sum(float(x['wall_ns']) for x in part)/1e6,2)) for op in sorted({r['operation'] for r in cpu}) for part in [[r for r in cpu if r['operation']==op]]])])
    qa=read_csv(rd/'evaluation_workload.csv')
    sections.extend(['评审开销单列。评价包的时间为写入请求至落盘回答的文件时间差，包含等待与协调；该计时来源不同于实验会话的首读时间。',table(['核验阶段','已封存包','输入 B','输出 B','文件时间差总和 s'],[(r['phase'],r['sealed_packets'],r['source_bytes'],r['raw_answer_bytes'],val(r['receipt_wall_seconds_sum'],1)) for r in qa])])
    if (PAPER/'review_costs.csv').is_file():
        actual=[r for r in read_csv(PAPER/'review_costs.csv') if r['split']==split]
        if actual:
            sections.extend(['根据原生上下文回执，盲评各阶段另有以下实际模型工作量。阶段间存在复用，不将各行上下文数相加作为唯一评审人数。',table(['评审阶段','贡献上下文','不同包','封存回答','输入 B','输出 B'],[(r['phase'],r['contributing_contexts'],r['unique_packets'],r['sealed_answers'],r['sealed_input_bytes'],r['raw_answer_bytes']) for r in actual])])
    sections.extend(['## D　给定原文与真实访问的区别',
        '正文的构造上界/策略曲线沿预算显示完整证明的理论可得性，使用生成器候选。下表用独立盘点核心目录重新计算每个真实在线方法的终点机会与实际核心恢复数。若阅读产生了登记充分集合以外的独立有效引证，原裁判可以授予额外覆盖，因此单组的恢复数可能超过登记证明的数目。'])
    sections.append(table(['在线方法','机会项合计','恢复核心数','登记证明外获准覆盖','差值（机会−恢复）'],[(r['method'],int(sum(float(g['acquired']) for g in gs)),r['core_correct'],int(sum(float(g['alternative_supported']) for g in gs)),int(sum(float(g['acquired']) for g in gs))-int(r['core_correct'])) for r in rows if r['condition']=='Online' for gs in [[g for g in groups if g['arm']==r['arm']]]]))
    if (rd/'navigation_losses.csv').is_file():
        loss=read_csv(rd/'navigation_losses.csv')
        if loss:
            sections.append('逐组导航失败环节保存在 navigation_losses.csv，按完整证据组合及合法轨迹复核。')
    if (PAPER/'source/observable_feature_ties.json').is_file():
        ties=read_json(PAPER/'source/observable_feature_ties.json')
        sections.append(f'在训练族 {ties["prefixes"]} 个普通前缀中，有 {ties["mixed_feature_tie_prefixes"]} 个前缀包含输入特征完全相同而短期构造收益不同的动作。该现象界定当前特征表示的区分能力；更完整的可见文字可能仍含有信息。')
    if (rd/'audited_oracle.csv').exists():
        upper=read_csv(rd/'audited_oracle.csv')
        sections.extend(['对独立盘点的目录重做可达上界，下表按预算和范围给出各组最优解的已知可行下界与证明上界之和。差距为零才说明已证最优。',table(['范围','页预算','可行和','上界和','证最优组/总组'],[(s,b,sum(int(float(r['feasible'])) for r in part),sum(int(float(r['upper'])) for r in part),f"{sum(r['certified']=='True' for r in part)}/{len(part)}") for s in sorted({r['scope'] for r in upper}) for b in sorted({int(r['budget']) for r in upper}) for part in [[r for r in upper if r['scope']==s and int(r['budget'])==b]] if part])])
    history=[]
    for cohort in ('dev','dev2','dev3','test','test2'):
        sequence=('dev','dev2','test','dev3','test2')
        if cohort in sequence and split in sequence and sequence.index(cohort)>sequence.index(split):continue
        scored=PAPER/cohort/'paired_intervals.csv'
        if not scored.is_file():continue
        for r in read_csv(scored):
            if (r['arm'],r['comparator'],r['metric'])==('method','generic','f1'):
                history.append((cohort,r['groups'],interval(r),interval(r,True)))
    if history:
        sections.extend(['## 跨批次开发和泛化',
            '各行都是不同种子、题材及语言变体的独立社交组。开发批次参与方法选择，跨行包含策略改变和生成材料改变；这些跨行差异仅作描述。没有将开发和正式数合并成检验。',table(['批次','组数','配对 F1 差 [组区间]','配对 F1 差 [会话块区间]'],history)])
    sections.extend(['## 历史独立实验的参照',
        '较早的八页小图每组只有四个账户，实际在线预算为四页。在 12 个冻结合成组，通用代理与台账候选分别取得 24 与 25 项外部核心事实的充分证明，各有 14 项足证事实未得到覆盖。固定事件探针含 35 对事件、26 个角色判断，两法相对构造标签都全部答对；其中四个未决事件对的独立阅读标签不同。原评分和逐原子复核单独保留。历史与当前版本的图、预算和规范化精确率分母均有变化，不能直接用跨版本成绩作因果比较。'])
    if formal_split(split):
        cfg=read_json(trial_config(split));design=read_json(REG/'design.json')['formal_sample']
        sections.append(f'正式组数 {cfg["n"]} 于独立测试前冻结。规划按开发批次配对差标准差与下限 {design["sd_floor"]} 的较大值，以 {design["interval_half_width_target"]} 作为 95% 区间目标半宽，在 {design["min_n"]}–{design["max_n"]} 个独立组内平衡两层。实际区间由冻结样本决定。')
    if events:sections.extend(['## E　事件与角色的参考敏感性',event_table(events,True)])
    sections.extend(['## 案例与复现',
        '按组、提交行与断言 ID 排序，在主要在线两臂取首条满足各条件的结果。遗漏的示例按组、方法、事实 ID 排序。个案解释用于核对判分，不能作为效果估计。'])
    for r in examples:
        sections.extend([f"**{r['type']} · {r['group']} · {names[r['arm']][0]}。** {r['output']}",
                         f"原文证据：{r['source']}" if r['source'] else '该条输出没有可核查的已见原文引证。'])
    sections.extend(['复现命令为 `python scripts/run_pipeline.py --phase all --resume`。在相同原始回执上重出本文、附录、图和表，运行 `python scripts/v5_paper.py '+split+'`。所有实际观察均限于虚构社交组。数据划分、构造规则和主要估计量在 artifacts/gates/versions/v5 内，逐原子核验、每轮模型输出和合法轨迹在 artifacts/local/v5 对应划分内。正文、附录引用的原始汇总文件及内容摘要见 evidence_manifest.json。'])
    return '\n\n'.join(sections)


def render_pdf(dest):
    """Typeset bilingual Markdown with embedded local fonts, figures and tables."""
    import fitz
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    from docx.enum.style import WD_STYLE_TYPE
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        md=(dest/'manuscript_zh.md').read_text()+'\n\n'+(dest/'appendix_zh.md').read_text()
        for img in ('quality_by_group','source_budget','evidence_readout'):
            with fitz.open(dest/(img+'.pdf')) as chart:
                chart[0].get_pixmap(matrix=fitz.Matrix(3,3),alpha=False).save(tmp/(img+'.png'))
            md=md.replace(img+'.svg',img+'.png')
        (tmp/'paper.md').write_text(md)
        subprocess.run(['pandoc','-f','gfm','-t','docx','--resource-path=.', '-o','paper.docx','paper.md'],
                       cwd=tmp,check=True,capture_output=True)
        doc=Document(tmp/'paper.docx')
        section=doc.sections[0]
        section.page_height=Cm(29.7);section.page_width=Cm(21)
        section.left_margin=Cm(1.75);section.right_margin=Cm(1.75)
        section.top_margin=Cm(1.6);section.bottom_margin=Cm(1.55)
        for st in doc.styles:
            if st.type not in (WD_STYLE_TYPE.PARAGRAPH,WD_STYLE_TYPE.CHARACTER):continue
            font=st.font;font.name='DejaVu Sans'
            rpr=st.element.get_or_add_rPr()
            fonts=rpr.find(qn('w:rFonts'))
            if fonts is None:
                fonts=OxmlElement('w:rFonts');rpr.insert(0,fonts)
            fonts.set(qn('w:eastAsia'),'Noto Sans CJK SC')
        normal=doc.styles['Normal'];normal.font.size=Pt(9.5)
        normal.paragraph_format.space_after=Pt(4);normal.paragraph_format.line_spacing=1.18
        for name,size in [('Heading 1',20),('Heading 2',14),('Heading 3',11)]:
            st=next(st for st in doc.styles if st.style_id == name.replace(' ',''));st.font.size=Pt(size);st.font.color.rgb=RGBColor.from_string('164F51')
            st.paragraph_format.space_before=Pt(10);st.paragraph_format.space_after=Pt(4)
        for par in doc.paragraphs:
            if par.text.startswith('附录　证据'):
                par.paragraph_format.keep_with_next=True
            if par.style.name in ('Caption','Image Caption'):
                par.paragraph_format.space_after=Pt(2)
        for t in doc.tables:
            t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
            n=len(t.columns)
            # Reserve extra space for names and long interval estimates.
            weights=[2.1]+[1.]*(n-1)
            if n<=4 and ('区间' in t.rows[0].cells[-1].text or 'CI' in t.rows[0].cells[-1].text):
                weights[-1]=2.4
            widths=[Cm(17.35*w/sum(weights)) for w in weights]
            for i,col in enumerate(t.columns):col.width=widths[i]
            for j,row in enumerate(t.rows):
                trpr=row._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
                if j==0:trpr.append(OxmlElement('w:tblHeader'))
                for i,cell in enumerate(row.cells):
                    cell.width=widths[i]
                    if j==0:
                        bg=OxmlElement('w:shd');bg.set(qn('w:fill'),'E5F0EE');cell._tc.get_or_add_tcPr().append(bg)
                    for para in cell.paragraphs:
                        para.paragraph_format.space_after=Pt(1)
                        para.paragraph_format.space_before=Pt(1)
                        para.paragraph_format.line_spacing=1.05
                        for run in para.runs:run.font.size=Pt(7.6);run.bold=(j==0)
        for shape in doc.inline_shapes:
            if shape.width>Cm(16.6):
                ratio=Cm(16.6)/shape.width;shape.width=Cm(16.6);shape.height=int(shape.height*ratio)
        footer=section.footer.paragraphs[0]
        footer.alignment=WD_ALIGN_PARAGRAPH.RIGHT
        footer.add_run('Cross-Account Fact Discovery    ·    ')
        field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
        doc.save(tmp/'paper.docx')
        subprocess.run(['soffice','-env:UserInstallation='+str((tmp/'lo').as_uri()),'--headless',
            '--convert-to','pdf:writer_pdf_Export','--outdir',str(tmp),str(tmp/'paper.docx')],check=True,
            capture_output=True,timeout=100)
        pdf=tmp/'paper.pdf'
        if not pdf.is_file() or pdf.stat().st_size<10000:raise RuntimeError('empty paper PDF')
        with fitz.open(pdf) as check:
            if len(check)<2 or not any('F1' in pg.get_text() for pg in check):
                raise RuntimeError('manuscript PDF text missing')
        shutil.copyfile(pdf,dest/'manuscript_zh.pdf')


def build(split):
    """Return absolute artifact paths. Consume complete scores, never partial or hypothetical results."""
    required_arms=set(expected_arms(split))
    if not summary_current(split):
        raise ValueError(f'{split}: sealed report/assessment incomplete or stale; no manuscript generated')
    from scripts.v5_evaluation_tables import export
    from scripts.v5_trial_costs import measure
    from scripts.v5_source_study import evaluate
    export(split)
    measure(split)
    rd=PAPER/split
    summary=read_json(ev(split)/'summary.json')
    arms=set(summary['methods'])
    if arms!=required_arms:
        raise ValueError(f'{split}: evaluated roster differs from registered arms')
    if formal_split(split) and not (rd/'fixed_events.csv').is_file():
        raise ValueError('no frozen fixed-material mechanism results')
    rollout_path=PAPER/'source'/(split+'_source_rollouts.csv')
    oracle_path=PAPER/'source'/(split+'_source_oracle.csv')
    sources=read_csv(rd/'audited_sources.csv')
    if not rollout_path.is_file() or not oracle_path.is_file():
        from scripts.v5_source_study import evaluate
        evaluate(split,len(sources))
    groups=read_csv(rd/'group_scores.csv')
    rosters={r['group'] for r in sources}
    if len(rosters)!=len(sources) or {(r['arm'],r['group']) for r in groups}!={(a,g) for a in arms for g in rosters} or len(groups)!=len(arms)*len(sources):
        raise ValueError('incomplete or duplicate social group in score universe')
    scores=read_csv(rd/'end_to_end.csv');estimates=read_csv(rd/'paired_intervals.csv')
    costs=read_csv(rd/'resource_costs.csv')
    if any(int(c['reports'])!=len(rosters) for c in costs):raise ValueError('cost table does not cover all reports')
    events=read_csv(rd/'fixed_events.csv') if (rd/'fixed_events.csv').exists() else []
    names=NAMES.copy()
    cfg=trial_config(split)
    if cfg and cfg.is_file() and read_json(cfg).get('search_variant')=='lookahead':
        names['method']=('两步可见收益选择','Visible two-step lookahead','Online')
    rows=result_rows(scores,names)
    ex=example_rows(split,groups)
    sources_used=[ev(split)/name for name in ('summary.json','catalog.json','assertions.jsonl','scoring_receipt.json')]
    sources_used.extend(rd/name for name in ('end_to_end.csv','group_scores.csv','paired_intervals.csv','resource_costs.csv','audited_sources.csv',
        'inventory_interreader.csv','claim_interreader.csv','data_quality.json','evaluation_workload.csv','canonical_match_sensitivity.csv','fixed_events.csv','program_compute.csv','audited_oracle.csv','navigation_losses.csv','immediate_scope_sensitivity.csv') if (rd/name).exists())
    sources_used.extend([rollout_path,oracle_path,PAPER/'source/training.json',REG/'design.json',REG/'scoring.md',REG/'data_protocol.md',REG/'literature.md'])
    for optional in [PAPER/'source/observable_feature_ties.json', PAPER/'v4_failure_totals.csv',
                     ROOT/'artifacts/paper/v4/test/fixed_event_reference_sensitivity.csv']:
        if optional.is_file():sources_used.append(optional)
    if trial_config(split) and trial_config(split).is_file():sources_used.append(trial_config(split))
    target=rd/'manuscript'
    target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=rd,prefix='paper-build-') as tmp:
        dest=Path(tmp)
        write_csv(dest/'main_table.csv',rows)
        if ex:write_csv(dest/'cases.csv',ex)
        cols,values=main_table(rows,True,names)
        tex_table(dest/'main_table.tex',['Setting']+cols,[[r['condition']]+v for r,v in zip(rows,values)],
            'Grounded facts summed across independent groups. Precision, recall, F1, wrong-person and unsupported rates are group means. New counts core facts beyond authored material. Compare systems within each information setting.','sourcefacts')
        comp=[r for r in estimates if r['metric']=='f1' and (r['arm'],r['comparator']) in {('method','generic'),('method','no_binding'),('method','no_search'),('method_full','full')}]
        tex_table(dest/'ablations.tex',['System','Comparator','Groups','Paired F1 difference [95% CI]'],
                  [[names[r['arm']][1],names[r['comparator']][1],r['groups'],interval(r)] for r in comp],
                  'Matched-input and matched-budget contrasts. Confidence intervals resample intact social groups.','factorial')
        tex_table(dest/'generalization.tex',['Stratum','System','Groups','Correct','New','F1'],
                  [[r['distribution'],names[r['arm']][1],r['groups'],r['correct_total'],r['cross_new'],val(r['macro_f1'])] for r in scores if r['distribution']!='all' and r['arm'] in ('generic','method')],
                  'Controlled and usage-like synthetic strata. Correct includes audited, distinct in-scope facts outside the core catalog.','stratified')
        tex_table(dest/'resources.tex',['System','Pages/group','New turns','Standalone turns','Input B','Output B','Stage wall (s)'],
                  [[names[r['arm']][1],val(r['group_mean_visits'],1),r['sealed_answer_turns'],r['standalone_answer_turns'],r['standalone_input_bytes'],r['standalone_output_bytes'],val(r['standalone_stage_wall_s'],1)] for r in costs],
                  'Observed calls and serialized bytes. Standalone costs include reused upstream responses. Stage wall times include coordination and are summed across sessions.','resource')
        if events:
            event_values=[]
            for r in events:
                if r['kind']!='pairs' or r['stratum']!='all':continue
                role=next(x for x in events if x['arm']==r['arm'] and x['kind']=='roles' and x['reference']==r['reference'] and x['stratum']=='all')
                event_values.append([r['arm'],r['reference'],r['n'],val(r['same_f1']),r['false_merge'],r['false_split'],role['n'],val(role['macro_f1']),f"{role['unknown_correct']}/{role['unknown_total']}"])
            tex_table(dest/'fixed_events.tex',['System','Reference','Pairs','Same F1','Merge','Split','Roles','Macro F1','Unresolved'],event_values,
                      'Fixed-material event and role probes. Unresolved counts correctly retained uncertain roles.','events')
        figures(dest,rows,groups,read_csv(rollout_path),read_csv(oracle_path))
        manuscript(split,dest,scores,groups,estimates,rows,sources,costs,events,ex,names)
        from scripts.v5_quality_figures import create as supplemental_figures
        prefix_rows=supplemental_figures(split,dest)
        if prefix_rows:
            m=dest/'manuscript_zh.md'
            with m.open('a') as f:
                f.write('\n\n## 固定阅读器下的报告质量与访问预算\n\n在生成顺序预定的四组上，两个导航器分别截取已经发生的轨迹前缀，由新的同模型读者重写完整事实报告。阴影是按四个组重采样的描述性区间。截短路径保持原八页策略的先前决定。\n\n![新读者输出的报告质量随已读页数变化](prefix_quality.svg)\n')
                f.write('\n完整组级消融与未见分布如下。散点保留了无新增事实的组。\n\n![组级配对 F1 差及区间](ablation_effects.svg)\n\n![不同生成分布上的组级 F1](generalization_by_stratum.svg)\n')
        digests={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources_used}
        # These contributor tables grow as later cohorts are processed. Bind the rows actually used.
        prefix_receipt=ev(split+'_prefix')/'summary.json'
        if prefix_rows and prefix_receipt.is_file():
            digests[str(prefix_receipt.relative_to(ROOT))]=hashlib.sha256(prefix_receipt.read_bytes()).hexdigest()
        for extra_path in (rd/'audited_oracle.csv',rd/'immediate_scope_sensitivity.csv',rd/'mechanism_group_intervals.csv',rd/'rare_error_units.csv'):
            if extra_path.is_file():
                digests[str(extra_path.relative_to(ROOT))]=hashlib.sha256(extra_path.read_bytes()).hexdigest()
        scoped_inputs={}
        for key in ('review_costs.csv','corpus_surface_by_role.csv'):
            source=PAPER/key
            if source.is_file():
                selected=[r for r in read_csv(source) if r['split']==split]
                scoped_inputs[str(source.relative_to(ROOT))]=dict(filter_split=split,rows=selected,
                    sha256=hashlib.sha256(json.dumps(selected,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
        ordered_splits=('dev','dev2','test','dev3','test2')
        if split in ordered_splits:
            for cohort in ordered_splits[:ordered_splits.index(split)+1]:
                paired_path=PAPER/cohort/'paired_intervals.csv'
                if paired_path.exists():digests[str(paired_path.relative_to(ROOT))]=hashlib.sha256(paired_path.read_bytes()).hexdigest()
        (dest/'evidence_manifest.json').write_text(json.dumps(dict(split=split,formal=formal_split(split),independent_groups=sorted(rosters),inputs_sha256=digests,scoped_inputs=scoped_inputs),indent=2)+'\n')
        render_pdf(dest)
        outputs=[]
        for path in sorted(dest.iterdir()):
            final=target/path.name
            os.replace(path,final)
            outputs.append(str(final.resolve()))
    return outputs


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('split')
    for path in build(parser.parse_args().split):
        print(path)
