"""Publish counts, denominators, scope and recovery instructions for this development study."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK,ART
from scripts.diagnosis_outputs import OUT,HIST
from src.study_io import put,save,load

def write(s):
    a=s['anchored'];f=s['free'];x=s['repair']['unprompted'];h=s['fresh_controls']
    search=s['search'];n=search['navigation'];g=n['general'];z=n['priority'];b=search['boundary'];early=search['early'];card=s['card_diagnostic'];struct=s['navigation_structure'];cost=s['cost'];rec=s['recovery']
    def val(table,d,k,m):return str(table[d][k]['methods'][m]['correct'])+'/'+str(table[d][k]['resolved'])
    ndis=sum(q['total']-q['resolved'] for q in a['natural'].values())
    rdis=sum(q['total']-q['resolved'] for q in h.values())
    pm=n['paired'];q=load(WORK/'quality_all.json');aggregate='paper/diagnosis_v2'
    out=f"""# 跨账号证据搜索与经历归属 · 开发实验结论

**研究决策（2026-11-28）**　四组合成社交图中，新排序与通用 GPT 各访问 {g['visits']} 页，最终分别恢复 {z['external_correct']} 和 {g['external_correct']} 条外部新增事实。两种方法读取相同的事件材料时，修正后的事件对齐可以追平直接 GPT。当前证据不足以支持整体优势或 20% 访问节省，正式测试保持关闭。人工抽查登记为 HUMAN_VALIDATION_PENDING，自动合成开发已实际完成。

## 1. 找证据卡在哪里

一个账号值得点开，和已经拿到能证实结论的几句话，是两个不同的观察量。四组里合计有 {g['possible']} 项登记事实必须借助目标自写内容之外的材料。

| 开发条件 | 总页数 | 有据登记事实 | 其中外部新增 | 登记错误 | 此外待另核的断言 |
|---|---:|---:|---:|---:|---:|
| 此前的通用 GPT | 64 | 8 | 1 | 0 | 10 |
| 此前的来源表加联合阅读 | 64 | 9 | 2 | 0 | 6 |
| 此前的整条路径预测 | 64 | 6 | 0 | 0 | 9 |
| 本轮通用 GPT 加共享读者 | {g['visits']} | {g['correct']} | {g['external_correct']} | {g['errors']} | {g['other_claims']} |
| 本轮可见线索排序加共享读者 | {z['visits']} | {z['correct']} | {z['external_correct']} | {z['errors']} | {z['other_claims']} |

前三行来自既有开发检查点，完整的旧模型原始回答尚未找回。后两行来自新封存的逐页轨迹。每条新轨迹从同一个目标主页开始，预算含起始页，每组 16 页，规划模型和独立终读模型均为 gpt-6.1-terra / medium。排序方法只重排已暴露的合法入口。两种方法自由选页，终读提示相同。登记错误列覆盖预先定义的事实，整句还可能包含未登记的细节。

- **数据能在多早提供线索。** 四组首次出现两个以上可选评论者时，总共 {early['branch_count']} 个候选，涉及所需证据的账号为 {early['useful_owners_at_initial_forks']} 个。枚举每个候选主页内部合法的「作品＋评论或另一作品」三步续读，有充分新增证据的为 {early['oracle_positive_local_branches_at_3']} 个。保留和遮掉评论措辞都无法在这一时刻选出有用账号，因为它还没有出现。换成先读完整个目标帖子评论的规则，得到的是同一批前缀，未重复计算。
- **访问成本在哪里。** 六项事实各有一条经过合法重放的证据路径，长度从 {min(early['witness_costs'])} 到 {max(early['witness_costs'])} 页。{struct['paths_with_external_pagination']}/{struct['registered_paths']} 条路径包含关联主页的作品翻页。作品首次出现在关联主页时，四组条件诊断中可选的 {card['options']} 张卡片有 {card['useful_options']} 张通向当前定义的必要原句。这个子集没有正例，无法估计评论措辞或卡片标题的独立价值。见证路径给出可达成本上界。
- **强模型是否读得懂。** 对每一项事实，把材料固定到证据即将完整的一步。接着取得关键页，共享强读者从原文答对 {b['arms']['proof']['reader_correct']}/{b['eligible']} 项。换同一前缀下的另一合法入口，答对 {b['arms']['alternative']['reader_correct']}/{b['eligible']} 项。这是评价器定位的诊断位置，不能当作搜索器自己找到了关键页。
- **策略本身的问题。** 新策略依据已见互动、时间词和话题词排序。四组中有 {z['exposed_owner']} 组出现过有用账号的入口，实际进入 {z['visited_owner']} 组，必要页进入过前沿的有 {struct['modes']['priority']['groups_with_required_page_exposed']} 组。通用 GPT 对应为 {g['exposed_owner']}、{g['visited_owner']} 和 {struct['modes']['general']['groups_with_required_page_exposed']} 组。排序偏爱当前就有语义提示的作品，给「下一页作品」的优先级很低。新策略的已读材料能支持的外部事实数已降为 {z['external_sufficient']}，损失发生在终读之前。这个解释与轨迹吻合，单项排序权重的因果效应仍待另测。

新方法相对通用 GPT 的外部新增事实组均差为 {pm['mean_delta']:+.2f}，四组重抽样描述区间 [{pm['group_bootstrap_95'][0]:.2f}, {pm['group_bootstrap_95'][1]:.2f}]。两种新方法同时达到该覆盖水平的小组数为 {len(pm['first_sufficient_general_then_priority'])}，不能由这批轨迹估计节省 20% 的访问量。本轮两法的规划接口时间四组合计为 {g['planner_seconds']:.1f} 与 {z['planner_seconds']:.1f} 秒，终读为 {g['reader_seconds']:.1f} 与 {z['reader_seconds']:.1f} 秒。并发作业的接口时间总和不同于整批运行的墙钟时间。

## 2. 判断是不是同一场，以及谁真的在场

四组机制材料由独立会话编写，覆盖旧照、邀约撤回、别称共用、冲突证言。另从固定版本 SynthPAI 的 103 个既有合成话题中按预登记哈希抽取 4 个话题入口，每个入口按父回复顺序取最多 6 条原文。选取材料时不检查是否出现共同经历。这个分布代表该合成语料的抽样条件，对真实平台普遍性的主张仍需独立材料。

每项机制题比较出题时锁定的答案和两位隔离模型复核者的判断。外部语料没有真实出席标签，只使用两位复核者一致的文本可判定性。全部争议保留并另报上下界。报告分别给出在提供待比较片段编号和撤去编号后的成绩。

| 分布与任务 | 可裁决／登记数 | 给定待比片段：直接／联合 | 自行找事件：直接／联合初版／修正版 |
|---|---:|---|---|
| 机制样本，事件对应 | {a['mechanism']['pairs']['resolved']}/{a['mechanism']['pairs']['total']} | {val(a,'mechanism','pairs','direct')} ／ {val(a,'mechanism','pairs','graph')} | {val(f,'mechanism','pairs','direct')} ／ {val(f,'mechanism','pairs','graph')} ／ {val(x,'mechanism','pairs','graph')} |
| 机制样本，参与状态 | {a['mechanism']['roles']['resolved']}/{a['mechanism']['roles']['total']} | {val(a,'mechanism','roles','direct')} ／ {val(a,'mechanism','roles','graph')} | {val(f,'mechanism','roles','direct')} ／ {val(f,'mechanism','roles','graph')} ／ {val(x,'mechanism','roles','graph')} |
| 语料抽样，事件对应 | {a['natural']['pairs']['resolved']}/{a['natural']['pairs']['total']} | {val(a,'natural','pairs','direct')} ／ {val(a,'natural','pairs','graph')} | {val(f,'natural','pairs','direct')} ／ {val(f,'natural','pairs','graph')} ／ {val(x,'natural','pairs','graph')} |
| 语料抽样，参与状态 | {a['natural']['roles']['resolved']}/{a['natural']['roles']['total']} | {val(a,'natural','roles','direct')} ／ {val(a,'natural','roles','graph')} | {val(f,'natural','roles','direct')} ／ {val(f,'natural','roles','graph')} ／ {val(x,'natural','roles','graph')} |

语料抽样中有 {ndis} 项分歧。可裁决的 {a['natural']['pairs']['resolved']} 个事件对子全部被判为至少一段没有具体事件，因此这一行的满分主要来自识别普通讨论。机制组的证据更丰富，在相同的 {x['mechanism']['pairs']['matched_assertions']} 次确定事件判断、{x['mechanism']['roles']['matched_assertions']} 次确定参与判断的覆盖下，直接 GPT 和修正版仍持平。两者都正确还原有明确原文的 {x['mechanism']['roles']['methods']['graph']['duties_correct']} 项分工。

**实际修复的错误。** 两位证人都说的是同一场露天电影，却对目标是否到场给出相反说法。局部模型已经给了明确的同场证据。原联合求解器为满足人物状态约束，连同场关系也退回了未决。修正版先用事件线索确定场次，再把相反证词留在同一场内评估参与者。沿用完全相同的模型输出，修复了这一处事件对应，未增加模型调用。只取最优解释的消融在机制组多作出了 {f['mechanism']['roles']['methods']['best_only']['false_assertions']} 次错误断言。

另由独立作者生成 2 组新开发复测，涵盖同场证词矛盾与连续两场人员重叠。直接、原联合与修正版在可裁决事件上都答对 {h['pairs']['scores']['direct']['correct']}/{h['pairs']['resolved']}，在可裁决参与状态上均答对 {h['roles']['scores']['direct']['correct']}/{h['roles']['resolved']}。共有 {rdis} 项参与判断保留争议。程序发现其中一组原先同时把同场的目标登记为在场和缺席，盲核也产生分歧，两项均保留在完整分母。修正对已定位的实现缺陷有效，尚未显示独立强于直接 GPT 的收益。

## 3. 训练、数据与资源决策

普通早期决策点中，可区分动作价值的组数为 {early['program_distinguishable_groups_at_3']}/{early['groups']}。接近证据链终点时，{b['informative_by_reader']}/{b['eligible']} 组成对阅读出现差异，说明监督信号高度依赖前缀分布。用评价器先挑出关键一步再大量训练，会把终点附近的收益误当成部署时常见的收益。本阶段保留冻结读者和规划基线，暂缓 B、Q 训练。后续若重新研究搜索，优先验证只凭可见材料能否找到值得花一次作品翻页的时刻，并在新登记的独立开发组测能否超过通用 GPT。

本轮有 {cost['responses']} 份带原始输入、回答和轨迹的模型任务回执，对应 {cost['native_contexts']} 个独立启动的实验会话，模型自主选择了 {cost['chosen_visits']} 次导航动作。另有 {cost['independent_author_contexts_separate']} 个独立出题会话。实验仅使用已有订阅，新增付费 API 支出为零。接口没有提供内部 token、实际后端调用数或构建号。不同响应的字节数与耗时单列，不将同一档推理强度等同于实际推理量完全相同。

已检查 {len(rec['archives'])} 个历史私有包，原版、修订版分别恢复 {rec['old_snapshot_hash_matches']} 组、{rec['revised_snapshot_hash_matches']} 组，均与既有快照哈希一致。三版阅读诊断的输入、评分材料有 {len(rec['reader_evidence_hash_matches'])} 份哈希吻合，历史模型原始回答仍未找回。新回执单独保存，不用于冒充上一次运行。本人真实账号材料本轮未导入，真实案例仍待授权快照与独立确认。

**论文可以写的结论。** 这批开发材料实际展示了外部证据可以在合法导航中取得、关键页能显著改变阅读器的有据输出，以及事件身份和人物证词需要分别建模。与通用强 GPT 的端到端优势、20% 节页和学习选择器的优势仍无足够证据。当前适合报告机制与负结果，正式测试没有启动。

[机器可读结果]({aggregate}/results.json) · [各方法匹配覆盖率]({aggregate}/matched_coverage.csv) · [成本与会话数]({aggregate}/costs.csv) · [早期开发记录]({HIST})
"""
    # Prior studies retain their original metric values; read archived aggregates for the three historical rows.
    hist=load(ART/'pilot/system_comparison.json')
    for title,key,placeholder in [('此前的通用 GPT','focus16-general-raw','| 此前的通用 GPT | 64 | 8 | 1 | 0 | 10 |'),('此前的来源表加联合阅读','focus16-structured-RJ','| 此前的来源表加联合阅读 | 64 | 9 | 2 | 0 | 6 |'),('此前的整条路径预测','plan16-structured-RJ','| 此前的整条路径预测 | 64 | 6 | 0 | 0 | 9 |')]:
        y=hist[key];out=out.replace(placeholder,f"| {title} | {y['pages']} | {y['C']} | {y['external_C']} | {y['E']} | {y['extra']} |")
    put(ART/'final_report.md',out)
    progress=f"""# 社交媒体跨账号证据研究进展

## 2026-11-28 · 同预算导航与事件归属复测

**正式独立测试维持关闭。** 在每组 16 页的新配对导航中，通用 GPT 与可见线索排序分别取得 {g['external_correct']} 和 {z['external_correct']} 条有据的外部新增事实。旧来源表取得过 2 条，本轮排序没有重复这一优势。两种新条件各 {g['visits']} 页，终读由同一配置的独立模型完成。[逐条件成绩](artifacts/paper/diagnosis_v2/systems.csv)

- **来源与成本。** 首次出现竞争的 {early['branch_count']} 个合法来源中，可在后续三步读全外部证据的有 {early['program_positive_branches_at_3']} 个。在评价器定位的成对前缀，打开最后一张关键页，阅读器找对 {b['arms']['proof']['reader_correct']}/{b['eligible']} 项，改开另一页为 {b['arms']['alternative']['reader_correct']}/{b['eligible']}。{struct['paths_with_external_pagination']}/{struct['registered_paths']} 条已知证据路径涉及关联账号的作品翻页。早期没有可用入口、后期没有打开需要的页面和拿到材料后的阅读效果已分别记录。[分支对照](artifacts/paper/diagnosis_v2/branches.csv) · [访问漏斗](artifacts/paper/diagnosis_v2/source_funnel.csv)
- **事件与人物。** 撤去待比较的片段编号后，在机制组的可裁决事件对上，直接 GPT、原联合、修正版依次为 {val(f,'mechanism','pairs','direct')}、{val(f,'mechanism','pairs','graph')} 和 {val(x,'mechanism','pairs','graph')}。一次错配来自把证人对出席的分歧传递到了场次身份。修复沿用原始模型输出。额外两组和语料哈希抽样均已保留分歧与无事件材料。[对齐与消融](artifacts/paper/diagnosis_v2/alignment.csv) · [独立开发复测](artifacts/paper/diagnosis_v2/new_controls.csv)
- **质量与学习。** 合成实验按程序检查、独立强 GPT 盲核、第二会话交叉核验执行。真人抽查为 `HUMAN_VALIDATION_PENDING`。现有普通前缀无法区分可训练动作收益，训练 B、Q 暂缓。正式数据规模、核心效果、冻结与成本控制仍按原门槛检查。[执行协议](CODEX_TASK.md) · [启动审查](artifacts/gates/formal_launch_review.json)
- **本轮可复核范围。** {cost['responses']} 份新实验原始回执、{cost['native_contexts']} 个实验会话和 {cost['chosen_visits']} 次自主选页，附独立出题记录。先前模型的逐例回答没有从旧交付包中找回。新旧轮次单独存档。未新增付费 API，也没有使用真人账号材料。[成本](artifacts/paper/diagnosis_v2/costs.csv) · [历史检查点]({HIST})

## 恢复位置

公开仓库可运行 `python scripts/run_pipeline.py --phase verify --resume --offline` 校验脱敏结果。完整私有复现包解压后，从项目根目录运行 `python scripts/run_pipeline.py --phase all --resume --offline`，可从本轮封存的输入、输出和轨迹重新评分、生成图表并复核启动决定。后续研究优先在独立开发数据上检验可见信号能否预告作品翻页的价值，当前决策保留冻结方案和负结果。

[中文结论报告](artifacts/final_report.md) · [完整研究汇总](artifacts/paper/diagnosis_v2/results.json)
"""
    put(ROOT/'PROGRESS.md',progress)
