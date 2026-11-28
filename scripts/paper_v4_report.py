"""Build a self-contained results section from the signed independent data and audited outputs."""
import csv
from pathlib import Path
from statistics import mean
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.study_io import load,put
from scripts.v4_mechanisms import BASE,OUT
from scripts.paper_v4_results import export
from scripts.paper_v4_audits import catalog
from scripts.paper_v4_cases import examples,materials,sensitivity
from scripts.paper_v4_navigation import curves
from scripts.paper_adjudication import export as adjudication
from scripts.v4_score import summary_current
NAMES={'self':'仅本人 · GPT','full':'完整材料 · GPT','generic':'在线 · 通用 GPT','relation':'在线 · 关系排序','autoprofiler':'在线 · AutoProfiler 适配','argus':'在线 · Argus 适配','method':'在线 · 本文候选','ablation':'在线 · 去除场次核查','method_full':'完整材料 · 本文候选','ablation_full':'完整材料 · 去除场次核查','method_refined':'在线 · 修订候选'}
def read_csv(path):
    with path.open() as f:return list(csv.DictReader(f))
def f(value):
    return '—' if value in (None,'') else f'{float(value):.3f}'
def interval(d):
    l,h=d['bootstrap_95'];return f"{d['difference']:+.3f}［{l:+.3f}, {h:+.3f}］"
def table(head,rows):
    return '\n'.join(['| '+' | '.join(head)+' |','| '+' | '.join(['---']*len(head))+' |']+
                     ['| '+' | '.join(map(str,row))+' |' for row in rows])
def make():
    for split in ('dev','dev2','test'):
        if not summary_current(split):raise ValueError('missing or stale adjudication: '+split)
        export(split);catalog(split);curves(split);adjudication(split);examples(split,materials(split))
    sensitivity()
    from scripts.paper_v4_figures import main as figures
    figures()
    test=OUT/'test';s=load(BASE/'test/evaluation/summary.json');methods=s['methods']
    counts=read_csv(test/'systems.csv')
    effects={r['metric']:r for r in s['paired_vs_generic']}
    strat=read_csv(test/'group_paired_intervals.csv')
    def parsed_effect(arm,base,metric):
        d=next(x for x in strat if (x['arm'],x['baseline'],x['metric'])==(arm,base,metric))
        return f"{float(d['difference']):+.3f}［{float(d['low']):+.3f}, {float(d['high']):+.3f}］"
    def system_rows():
        for a in NAMES:
            r=next((x for x in counts if x['stratum']=='all' and x['arm']==a),None)
            if r:yield (NAMES[a],r['correct_total'],f(r['precision']),f(r['recall']),f(r['f1']),r['external_total'],f(r['wrong_rate']),f(r['unsupported_rate']))
    channels=read_csv(test/'audited_material_channels.csv')
    qr=read_csv(test/'blind_reader_agreement.csv')
    qsum=lambda k:sum(int(x[k]) for x in qr)
    avail=lambda k:sum(int(r['core_'+k]) for r in channels)
    qo=read_csv(test/'audited_opportunity.csv'); acquired=read_csv(test/'audited_acquired.csv')
    cb=read_csv(test/'legal_budget_sensitivity.csv');c4=[x for x in cb if x['pages']=='4']
    oracle=mean(float(x['oracle_external']) for x in c4)
    unif=mean(float(x['uniform_expected_external']) for x in c4)
    acquire=lambda method:mean(float(x['external']) for x in acquired if x['arm']==method)
    reading=read_csv(test/'fixed_event_reference_sensitivity.csv')
    ex=load(test/'illustrative_cases.json')['cases']
    dc=load(ROOT/'artifacts/gates/versions/v4/freeze.json')
    groups=dc['size']['n']
    zero=lambda k:sum(m[k] for m in methods.values())
    doc=['# 从评论进入关联作者页面，能多恢复哪些有据事实？',
         '独立合成社交组的完整事实报告实验 · 2026 年 11 月',
         f"在封存的 {groups} 个合成社交组上，直接 GPT 阅读本人自写材料得到 {methods['self']['tp']} 项正确有据事实，阅读共同完整材料后得到 {methods['full']['tp']} 项。两者的组均 F1 分别为 {f(methods['self']['macro']['f1'])} 和 {f(methods['full']['macro']['f1'])}。访问比较中，每组都从本人主页出发，最多访问四页。本文候选与通用 GPT 的预登记组均 F1 差为 {interval(effects['f1'])}（95% 组配对区间）。",
         '## 一　正式完整系统比较',
         table(['条件','正确事实','P','R','F1','跨账号新增','误归属率','无支持率'],system_rows()),
         '正确事实和跨账号新增为各组去重后求和。新增列仅计经过盲核、须用本人自写之外材料才能证实并被系统恢复的目录事实。另提供相对实际本人报告的新增覆盖 new_vs_self_report。P、R、F1 和错误率先在每组计算，再对有效组等权平均。组均 F1 可与由组均 P 和 R 直接计算的数值不同。通用 agent 有同样的开页工具、评论上下文与四页上限。',
         '![各条件组均精确率、召回率、F1](test/facts_by_system.png)',
         f"固定全文相对仅本人每组多得有据事实的配对差与区间为 {parsed_effect('full','self','tp')}，召回率差为 {parsed_effect('full','self','recall')}。候选相对通用 agent 的有据事实数差为 {interval(effects['tp'])}，人物误归属率差为 {interval(effects['wrong_rate'])}。固定材料免去在线页面访问，在线条件计入起始页。上述不同实验条件分别回答读取、来源增量和导航三个问题。",
         '## 二　可恢复事实、误差与数据质量',
         f"三批共 28 个独立虚构社交组，112 个互不重复的账号、224 个页面和 500 段原文。开发与复测各八组，正式测试十二组。每批按机制组与使用情境模拟组分别报告。正式材料中的 {avail('all')} 项严格目录事实里，{avail('self')} 项由目标自写内容支持，即时评论语境另增 {avail('added_inline')} 项，其他页面另增 {avail('added_external')} 项。登记的 89 项候选通过两个独立文本盘点和一名不知来源的语义校对者核验；可能或有争议的上界为 104 项。程序真值、严格参考、可能参考及全部审查意见都可复核。",
         '根帖带评论和楼中回复；作者主页可进入其独立作品。材料覆盖日期相近的活动、不同作者的别名绑定、现场分工与事后整理、邀请与缺席、简单爱好与未决归属。不同组的虚构身份完全分离，语体和活动结构仍部分共用模板。“使用情境模拟”描述合成抽样分布，两种分布的比例均不代表真实平台人群。',
         f"测试预测前封存完整参考。对每份报告和未决字段中的实质断言先逐条拆分，再掩去方法名并由两名独立模型阅读所引原文。正确新事实可以计入正确数和 P；精确匹配严格目录才贡献 R。全文直接 GPT 的 {methods['full']['tp']} 项正确输出中，有 {methods['full']['extra_supported']} 项在评分中作为目录外的有据输出或较粗粒度的事实计数。组间置信区间与真值、支持争议造成的上下界分别提供。{qsum('raw_unique_lines')} 行不同的文本和引用组合形成 {qsum('unique_assertions')} 个供双评的原子断言，事实状态一致 {qsum('agree_status')} 个，状态、范围及目录匹配均一致 {qsum('agree_all')} 个。共享同一模型的评审仍可能有共同偏差。未开展独立人工盲核。",
         '## 三　来源选择与事件归属',
         f"以严格目录为准，每组预算为四页时，所有合法选择均匀抽样的期望跨账号证据量为 {unif:.2f} 项，全知最优访问为 {oracle:.2f} 项。通用 agent 实际路径平均到达 {acquire('generic'):.2f} 项，候选为 {acquire('method'):.2f} 项，简单关系排序为 {acquire('relation'):.2f} 项。它们衡量原文是否已到手。报告中的跨账号新增还要求读者正确陈述并给出证据。逐步的页面、未访问的可达证据、各预算下全知上下界及均匀访问期望均单列。",
         '![实际页面的跨账号证据与逐组差值](test/acquisition_and_paired_f1.png)',
         table(['固定材料读者','参考','事件题','同场 F1','误合并 / 误拆分','角色 macro-F1','未决保留'],[(NAMES['full'] if r['arm']=='direct' else '逐场次核查',{'program':'构造','blind':'独立盲核','agreement':'一致子集'}[r['reference']],r['pairs'],f(r['same_f1']),r['false_merge']+' / '+r['false_split'],f(r['role_macro_f1']),r['unknown_role_correct']+' / '+r['unknown_role_n']) for r in reading]),
         '固定题取编号排序前八个正式组，两种读法使用相同的 35 对片段和 26 个角色题。角色指标平均出席、缺席、未决三类，非事件另列。两种读法在预设标签上的同场 F1 与角色 macro-F1 都达到 1.000。4 个事件问题出现独立标签分歧，详情及两套参考下的逐题结果随包保留。明确提问时的高分与无提示完整报告测到不同的能力，当前数据没有证明额外的事件核查带来独立优势。',
         '## 四　候选、消融与跨分布复测',
         '本文候选按可见评论、来源独立性以及仍待判定的人物或场次选择下一页。阅读时核对发言者、被指人物、活动时间、现场角色和可替代解释，每项输出挂接可见原文。消融去掉显式的场次及竞争解释检查，保留相同模型、原文、访问接口与引用任务。关系基线按可见互动和作者作品入口选择，AutoProfiler 将四个角色合并到同一个冻结模型，Argus 在文本范围内执行假设与原文核实。这两种实现都属于适配。',
         '首批开发的完整事实组均 F1 为本人 GPT 0.454、全文 GPT 0.616、在线通用 GPT 0.505、原候选 0.431。第一批有些报告把不确定场次连同较弱事实一并弃答。修订要求拆开确证部分和未决限定，并让搜索考虑剩余路径长度。新独立八组的 F1 为通用 0.394、原候选 0.352、修订候选 0.328，后两者每组分别恢复 2.88 和 3.12 项有据事实。按该复测冻结原候选，将修订失败与早期 B/Q 负结果全部保留。没有训练可泛化的小型模块。',
         table(['正式分布','组数','全文 GPT F1','通用 agent F1','候选 F1','去除核查 F1'],[(dist,6,*[f(next(x for x in counts if x['stratum']==dist and x['arm']==a)['f1']) for a in ('full','generic','method','ablation')]) for dist in ('mechanism','usage')]),
         '先前辅助外部验证中，InferLink 的四个开发场景两种读法均为 4/4；SynthPAI 四位作者的五项带标注属性按严格字面 top-1 命中 2/5。两项均保留各自的数据结构、分母和旧结果。v3 的 24 个合成机制组、120 个事件对和 96 项参与判断的结果也已另行保存。',
         '## 五　成功与失败的原文',
         '以下从正式测试逐条审计表中，按组编号和报告行顺序取每类首个符合条件的案例。仅用于解释计分。',
    ]
    for k,title in [('source_increment','完整材料新增'),('method_external','候选成功归属'),('method_error','候选无支持或错归属'),('missed_by_method','通用 agent 恢复、候选遗漏'),('accessible_omission','取得原文后仍漏报')]:
        if k not in ex:continue
        r=ex[k];parts=' '.join(f"「{x['text']}」" for x in r['sources'])
        if k=='accessible_omission':
            doc.append(f"**{title}（合成组 {r['group']}）** 严格参考为「{r['text']}」。候选已取得足以支持它的原文 {parts}；最终报告未覆盖该项。")
        else:
            doc.append(f"**{title}（{NAMES[r['arm']]}，合成组 {r['group']}）** 报告写道「{r['text']}」。引用的可见原文为 {parts or '缺少能够定位的来源'}。审计状态为 {r['status']}。")
    c=read_csv(test/'costs.csv')
    doc+=['## 六　预算、统计与复现',
          f"正式样本量由八组独立复测的配对 F1 差估算。观测标准差为 {dc['size']['paired_dev_sd']:.3f}，预设保守下限 0.120，双侧 95% 区间目标半宽 0.100，按两种分布平衡取样为 {groups} 组。冻结后才生成新组。候选对通用的主要区间使用按组配对的 5,000 次 bootstrap，附表另给分层配对 10,000 次结果。正文的本人对全文效应使用后者。样本量限制了小差异和罕见误归属的推断。",
          table(['条件','在线页','原生会话','回答批次','输入 / 输出 kB','会话墙钟合计 s'],[(NAMES[r['arm']],r['visits'] if r['mean_visits'] else '固定',r['observed_native_sessions'],r['sealed_response_batches'],f"{int(r['input_packet_bytes'])/1000:.1f} / {int(r['output_response_bytes'])/1000:.1f}",f(r['total_observed_session_wall_s'])) for r in c]),
          '各法使用隔离的 GPT-6.1 Terra、medium 和相同的原文接口，零新增付费。每个正式条件分成 8 组和 4 组两个会话。回答批次按封存的导航决定或终局回复计数。输入输出字节为封存序列化内容。会话墙钟从首次读包到末次交卷，含工具与调度；各会话并行时求和不等于实验经过时间。后台模型内部请求、真实 token、纯推理时延及服务端硬件未返回。未使用 RTX 5060 训练。',
          '## 七　证据支持的论文主张',
          f"**关联来源发现。** 从原文提取的 {avail('added_external')} 项严格目录事实须进入即时语境以外的材料才能获得。导航与报告的贡献可以分别测量。它支持侧向来源的风险测量。候选的 F1 差区间跨过零，且正确事实总数低于通用 agent；正式结果支持材料增量与预算约束的测量，尚未证明独立算法优势。",
          '**共同经历归属。** 具名锚点和明确角色题上，两种强读者都能正确处理明确证据。开放式报告还受到跨文档指代、遗漏、证据引用及事实粒度的影响。当前证据支持开展这类评测，对算法优越性的主张须额外验证。',
          '**数据与授权个案。** 可导航的合成世界、两类抽样分布、可见证据与四页合法路径支持复现。旧抖音组会记录保留一次本人材料与扩展材料的输出差异；过往健身经历和具体一次到场分开标记待核验。真人正式准确率分母为零。已将原始快照、当事人事实确认及第三方同意范围集中列于 real_case_followup.md。公开复现不含真人原文、账号或截图。',
          '复现入口为 python scripts/run_pipeline.py --phase all --resume。运行 python scripts/paper_v4_report.py 可从完整回执和评分表重新生成本文。每个组、原子断言、原文引用、合法访问、争议、弃答和成本均有独立文件。参考工作的实验与附录核读见 artifacts/gates/versions/v4/literature.md。']
    from scripts.paper_v4_resources import run as resource_summary
    resource_summary()
    wall=load(test/'wallclock.json')
    bounds=read_csv(test/'adjudication_bounds_by_group.csv')
    def region(arm,metric):
        r=[x for x in bounds if x['arm']==arm and x['metric']==metric and x['low'] and x['high']]
        return '—' if not r else f"{mean(float(x['low']) for x in r):.3f}–{mean(float(x['high']) for x in r):.3f}"
    from scripts.paper_v4_abstentions import run as uncertainty_audit
    uncertainty_audit()
    decisions=read_csv(test/'abstention_sensitivity.csv')
    adjusted={r['arm']:r for r in decisions if r['mode']=='retain_ambiguous'}
    pos=doc.index('## 三　来源选择与事件归属')
    doc[pos:pos]=[table(['参考或支持有争议时的组均范围','P','R','F1'],
                  [(NAMES[a],region(a,'precision'),region(a,'recall'),region(a,'f1')) for a in ('self','full','generic','method')]),
                  '范围表改变争议项的归类及可恢复分母，反映识别不确定性。组配对 bootstrap 反映跨组抽样波动。两种区间不能互换。']
    pos=doc.index('## 三　来源选择与事件归属')
    doc[pos:pos]=[f"**未决文本的事后盲审。** 原格式要求事实条目附引文、未决栏填文字。冻结评分把未决文字里被评审识别为断言却没有引用的成分计入了无支持。正式在线候选的 27 条及通用 agent 的 18 条无支持记录全部来自该栏。两位新的盲审通读所有方法全部 139 条不同的未决文本，在 103 个原子表述中一致判定 81 个只是弃答、18 个含实质断言，其余 4 个存分歧。对所有方法统一排除双方一致判为纯弃答的部分后，候选 P / F1 为 {f(adjusted['method']['precision'])} / {f(adjusted['method']['f1'])}，通用为 {f(adjusted['generic']['precision'])} / {f(adjusted['generic']['f1'])}；无支持条数分别为 {adjusted['method']['unsupported']} 和 {adjusted['generic']['unsupported']}。该口径下两法组配对 F1 差为 +0.019，分层 bootstrap 95% 区间为 −0.024 至 +0.068。这个误差来源会影响精度和无支持率的解释。原预登记分数和原始断言完整保留。"]
    pos=doc.index('## 七　证据支持的论文主张')
    doc[pos:pos]=[f"全程由正式冻结至最后一份有效模型或审查回执，经过 {wall['elapsed_seconds']/60:.1f} 分钟（含排程和等待）。十种阅读条件合计 {sum(int(x['observed_native_sessions']) for x in c)} 个独立原生会话、{sum(int(x['sealed_response_batches']) for x in c)} 个封存回答批次。盲审的有效输入输出按阶段另外汇总于 evaluator_workload.csv。每条件仅两个独立模型会话，同一批中的各组可能共享会话风格，组级区间没有估计这种批次效应。"]
    put(OUT/'report_zh.md','\n\n'.join(doc)+'\n')
if __name__=='__main__':make()
