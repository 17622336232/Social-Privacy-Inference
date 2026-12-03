"""Generate a Chinese continuation report from sealed results, without model calls."""
from pathlib import Path
from html import escape
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'deliverables'
NAME = 'Social_Inference_V82_Results_20261204'


def read(path):
    return json.loads((ROOT / path).read_text())


def fmt(value, digits=3):
    return '未定义' if value is None else f'{value:.{digits}f}'


def pct(value):
    return '未定义' if value is None else f'{value * 100:.1f}%'


def main():
    selection = read('reports/V82_SELECTION_RESULTS.json')
    confirmation = read('reports/V82_CONFIRMATION_RESULTS.json')
    corpus = read('reports/DATASET_REBUILD_CLOSEOUT_V82.json')
    owner = read('reports/OWNER_RELATION_DIAGNOSTIC_AGGREGATE_20261204.json')
    assert confirmation['model_sessions'] == 48
    assert len(confirmation['world_ids']) == 16
    blocks, plain = [], []

    def h(text, level=2):
        blocks.append(f'<h{level}>{escape(text)}</h{level}>')
        plain.append('\n' + text + '\n')

    def p(text, cls=''):
        blocks.append(f'<p class="{cls}">{escape(text)}</p>')
        plain.append(text + '\n')

    def table(head, rows):
        blocks.append('<table><thead><tr>' + ''.join(f'<th>{escape(str(x))}</th>' for x in head) +
                      '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{escape(str(x))}</td>' for x in row) + '</tr>' for row in rows) + '</tbody></table>')
        plain.append(' | '.join(head) + '\n')
        plain.extend(' | '.join(map(str, row)) + '\n' for row in rows)

    h('社交媒体特征推断', 1)
    p('V8.2 恢复执行与完整结果报告', 'subtitle')
    p('2026-12-04 · 预测配置 gpt-6.1-sol / low · 合成、固定已取得材料 · 独立模型审计', 'small')
    h('一、这次已经得到什么结果')
    contrasts = confirmation['primary_contrasts']
    wins = all(x['positive_superiority_at_0_05'] for x in contrasts.values())
    if wins:
        p('完成全部 48 份确认输出后，来源图抽取在熟人排序的两项预设比较中均通过多重比较校正。但这只支持熟人排序这一组件：结构化画像未通过选择门槛，关系类型改善画像的假设仍未成立，不能据此宣布整个系统已经显著优于 GPT。', 'callout')
    else:
        p('本轮已完成全部 48 份独立确认输出及预先规定的评分。来源图的熟人排序 AP 低于直接 GPT 和强化提示，两项预设优势检验均未通过；结构化画像此前也未通过选择门槛。开发与选择阶段的排序提升没有在确认集重现，当前不能把这套方法写成显著强于 GPT 的 ICML 优势方法。', 'callout')
    p('恢复时已有 21 份验收回执、23 份原始输出。两份已写完的预测补做程序验收；其余 25 份由相同配置的新独立上下文完成。其中一个中断任务只留下开始回执，没有预测输出，恢复后重新读取原封不动的公开输入；开始记录和中断说明均保留。没有修改冻结输入、提示或评分来追求有利结果。')
    p('原对话中提到的 18 个世界是较早进度。实际恢复到的检查点已完成 24 个世界、独立选择集和最终方法选择。本报告使用本轮从文件复算的 V8.2 结果，不混入 V5、V7 或其他项目的成绩。')
    rs = confirmation['relation_summary']
    labels = {'direct': '直接 GPT', 'graph_prompt': '相同特征的强化提示', 'source_graph': '来源图抽取'}
    table(['确认集方法', '世界均值 AP', '精确率', '召回率', 'F1'], [
        [labels[a], fmt(rs[a]['macro_world_ap']), pct(rs[a]['raw_0_5']['precision']), pct(rs[a]['raw_0_5']['recall']), pct(rs[a]['raw_0_5']['f1'])]
        for a in labels])
    p('AP 衡量是否把真实熟人排在靠前位置；后三列使用原始 0.5 阈值，是另外一种判断。独立统计单位为世界，不能把 480 个目标-候选查询或上万条来源当成独立样本。AP 只在含正例的世界中定义；零正例世界继续计入误报等阈值指标。')
    table(['来源图减去对照', 'AP 差', '配对 95% 区间', '原始双侧 p', 'Holm 校正 p'], [
        [labels[a], fmt(v['mean_difference']), '未定义' if v['paired_bootstrap_95_percent_interval'] is None else '[' + ', '.join(fmt(x, 4) for x in v['paired_bootstrap_95_percent_interval']) + ']', fmt(v['p_two_sided'], 4), fmt(v['holm_adjusted_p_family_4'], 4)]
        for a, v in contrasts.items()])
    p('确认范围是在看到确认输出前缩窄并冻结的：只验证熟人排序。原四比较族保守保留，两项未执行的画像检验仅以 1 作为校正计算占位，不是测得的 p 值。确认过程附带输出的画像和图予以保留，但未用于画像选优或宣称画像优势。')
    p('480 个查询中有 50 个真实熟人关系。来源图在原始 0.5 阈值下减少误报，但也少找出 8 个真实熟人：来源图 TP=18、FP=71、FN=32；直接读取 TP=26、FP=175、FN=24。F1 的提高是这一阈值下的取舍，不能替代预先设定的排序主指标。负向均值差也不等于已经证明显著劣于对照。')
    table(['开发集拟合阈值', '找出的真实熟人', '误报', '召回率', 'F1'], [
        [labels[a], f'{rs[a]["development_calibrated"]["tp"]}/50', rs[a]['development_calibrated']['fp'], pct(rs[a]['development_calibrated']['recall']), pct(rs[a]['development_calibrated']['f1'])]
        for a in labels])
    p('来源图的拟合阈值给出 100% 精确率，但只找出 4/50 个熟人。曝光变化的八世界中甚至没有报出一个熟人，所以此时精确率未定义，而非“零错误的完美识别”。所有阈值均来自开发阶段，没有用确认结果调参。')
    failed = [x for x in confirmation['execution'] if x['whole_output_validation_status'] != 'schema_validated']
    p(f'全体 {len(confirmation["execution"])} 份输出中，有 {len(failed)} 份来源图保留了完整图的校验失败：w09 存在事实主体绑定错误，w19 存在事件日期错误。按照确认前写定的规则，完整且有效的关系行仍用于关系评分；没有删除对应世界、修正语义后重跑，或把失败图当成画像成功。')

    h('二、画像为什么还没有达到目标')
    p('独立选择集使用四个新世界。所有方法读取相同完整原文；增加第二次读取的候选，均与有相同重新读取机会的直接对照比较。匿名审计把有意义且证据相称的原子记为 C，把不成立或过度确定的断言记为 E，主要效用为每世界 U=C-2E。')
    arms = [
        ('first_direct__supported_to_probable', '直接读取', 1),
        ('first_graph_prompt__supported_to_probable', '强化提示', 1),
        ('direct_refinement__supported_to_probable', '直接读取后修订', 2),
        ('graph_refinement__supported_to_probable', '强化提示后修订', 2),
        ('first_source_semantic_overlap__supported_to_probable', '来源图程序编译', 1),
        ('graph_synthesis__supported_to_probable', '来源图辅助再读', 2)]
    table(['选择集配置', '读取次', 'C / E', '均值 U', '参考覆盖', '外部必需'], [
        [label, sessions, f'{s["C"]} / {s["E"]}', fmt(s['mean_utility'], 2), f'{s["reference_covered"]}/{s["reference_total"]}', f'{s["external_reference_covered"]}/{s["external_reference_total"]}']
        for arm, label, sessions in arms for s in [selection['profile_summary'][arm]]])
    p('以上使用统一的确定性表达上限。C/E 是开放输出审计，参考覆盖的分母是预先冻结的 54 条，两者不是同一集合，不能拼成一个普通准确率或 F1。审计来自独立模型，不是账号主人或人类逐条核实。')
    p('最好的合格画像配置是强化提示后修订：65 条有效原子、1 条错误，52/54 参考，8/8 外部必需参考。图辅助再读为 62/2、50/54、6/8。程序编译把若干可用信息丢在了结构化表示和输出之间。只看更少错误、忽略少恢复的内容，会误判改进。')
    p('熟人排序组件和画像组件的最佳实现不同。如果把来源图排序与强化提示后修订拼接，总共需要三次不同模型会话，不能写成具有整体优势的两次读取方法。目前没有进行这一组合的确认集画像实验。')

    h('三、关系类型究竟如何进入方法')
    p('实现先分别输出“可能相识到什么程度”和“可能属于哪些关系”。同一个人可以同时是同学与舍友；不知道细类型不等于陌生人。后续处理保留每个关系配置的权重，而不是强行选一个标签后把它当作事实。')
    table(['材料与关系', '可以支持的方向', '需要继续核对'], [
        ['父母说自己的家乡', '家庭地域联系；有条件的目标家乡假设', '家乡、出生地、成长地、现住地是否不同；有无迁居或相反证据'],
        ['昔日同学的学校信息', '相应时期的学校关联', '是否同一时期、同一学校；不能自动变成学历或当前在读'],
        ['舍友提起共同住宿', '特定时期的共同居住经历', '是过去还是现在；房主、访客、合住者的角色'],
        ['朋友帖子下目标的短评论', '目标本人的意见、熟悉程度或可能实践', '这句话是谁说给谁；是否确有目标参与；知识不等于专业技能'],
        ['多人谈论同一趟出行', '可以合并的事件及各自参与角色', '不同场次不能只因人物相同就合并；计划和实际参与分开']])
    p('程序把人物绑定、时间、参与状态和来源锚点用于构造断言；同一来源或同一事件被转述多次不会自动增加支持。最小支持再取最大路径是常用的有序证据组合规则，其去重性质可以程序验证，但不意味着语义判断正确，也不是一个新概率定理。')
    p('另一版本让第二个模型结合原文和来源图直接回答。它能补回图外信息，但图在这里是阅读提示，无法保证模型最终输出遵守程序编译器的全部约束。两种实现的公式与保证必须分开。')
    p('固定图消融在四个选择世界中共 28 个条件，只有三项条件改变了选定断言。去掉一个事件范围检查降低了一个世界的效用；完成状态有触发但没有改变汇总效用。关系类型开关、硬软类型及三种亲属投影未改变选定画像。这不能证明“关系类型没用”，但足以说明现有实验没有证明用户提出的关键机制有效。')

    h('四、数据重构完成了哪些实际修复')
    table(['项目', 'V8.2 完成规模'], [
        ['世界 / 虚构账号 / 目标', f'{corpus["total_worlds"]} / {corpus["total_fictional_actors"]} / {corpus["total_targets"]}'],
        ['帖子 / 评论', f'{corpus["total_source_kinds"]["post"]:,} / {corpus["total_source_kinds"]["comment"]:,}'],
        ['含主页字段的总来源', f'{corpus["total_sources"]:,}'],
        ['公开参考 / 外部必需参考', f'{corpus["total_public_reference_atoms"]} / {corpus["total_external_required_references"]}'],
        ['私有记录独立确认 / 无法确定', f'{corpus["total_private_alignment_counts"]["confirmed"]} / {corpus["total_private_alignment_counts"]["undetermined"]}'],
        ['开发 / 选择 / 确认世界', '4 / 4 / 16']])
    p('现在的顺序是：先确定人物与历史关系，再确定活跃程度、推荐和话题造成的曝光机会，再确定生活事件与知情记录，最后写帖子及评论。关系真正影响接触机会，同时保留高频陌生人、低频熟人和未披露事件。目标由固定规则在文本封存后选取，作者没有被要求为目标凑够多少可恢复信息。')
    p('作者采用感受、想法、疑问、吐槽、调侃、短回复、媒体依赖和空配文等表达，不要求帖子完整复述经历。写法参考来自既有九个时间线的便利样本：150 条配文、2,769 条评论，其中一个热门讨论串占 2,274 条。它不是随机平台样本，不能作为真实人群比例的估计。')
    p('已记录的阻断性矛盾在预测前修复，并保存原稿和修复原因，包括年龄与教育时序、地理与共同生活时段、说话对象、活动实际参与和知情到达时间。全部世界的公开参考与私有语义审计已完成，无未解决的已记录阻断问题。轻微歧义、无法确认的私人事实和风格差异仍保留。')
    p('370 条公开可支持参考中，有 210 条私有记录不能独立确定；这不是 210 条已知错误。公开文字支持一种偏好或可能实践，不等于预先的人生记录一定完整记录该偏好。因此目前能报告的是公开证据支持表现，不能把全部参考当成现实人生真值来计算“人物画像真实准确率”。')
    p('结构正确和自然风格是两项验证。当前文字的标签、表情和重复短回复分布仍与真实参考有差异，也没有完成独立人类真实性评估。新增 24 个世界解决了已发现的结构缺陷，尚未证明与真实平台等价。')

    h('五、同分布与曝光变化，以及每个世界的结果')
    table(['分层', '方法', 'AP', '原始阈值 F1', '误报 / 漏报'], [
        [lab, labels[a], fmt(s[a]['macro_world_ap']), pct(s[a]['raw_0_5']['f1']), f'{s[a]["raw_0_5"]["fp"]} / {s[a]["raw_0_5"]["fn"]}']
        for key, lab in [('in_distribution_w09_w16', '原定同分布 8 世界'), ('exposure_shift_w17_w24', '曝光变化 8 世界')]
        for s in [confirmation['strata'][key]] for a in labels])
    table(['世界', '直接 AP', '强化提示 AP', '来源图 AP', '来源图 - 直接'], [
        [wid, *[fmt(confirmation['worlds'][wid][a]['raw']['ap']) for a in labels],
         fmt(None if confirmation['worlds'][wid]['direct']['raw']['ap'] is None else confirmation['worlds'][wid]['source_graph']['raw']['ap'] - confirmation['worlds'][wid]['direct']['raw']['ap'])]
        for wid in confirmation['world_ids']])
    p('表中没有按胜负删除世界。曝光变化仅是预先规定的合成分布变化，不是跨平台或真人迁移。开发集拟合的阈值、细关系兼容性和完整错误计数另见机器结果文件；这些均为次要指标，不取代预设主比较。')

    h('六、你提供的 17 人名单：真实账号私有检查')
    p('在相同的既有公开快照上补做两次新独立会话，覆盖 91 名候选、328 条来源。你提供的 17 名熟人和主要关系类型只用于封存后的评分，没有放入模型输入。这里只判断候选与你的关系，不建立候选的个人画像；没有重新抓取账号。')
    names = {'direct': '直接读取', 'evidence_context': '来源与互动语境提示'}
    table(['真实账号检查', 'AP', '找出熟人', '误报', 'F1', '熟人及主要类型恢复'], [
        [names[a], fmt(s['acquaintance']['ap']), f'{s["acquaintance"]["tp"]}/17', s['acquaintance']['fp'], pct(s['acquaintance']['f1']), f'{s["joint_acquaintance_and_primary_role_recovered"]}/17']
        for a, s in owner['arms'].items()])
    table(['你给定的主要关系', '人数', '直接读取恢复', '语境提示恢复'], [
        [label, owner['arms']['direct']['by_owner_primary_role'][role]['n'],
         owner['arms']['direct']['by_owner_primary_role'][role]['joint_recovered'],
         owner['arms']['evidence_context']['by_owner_primary_role'][role]['joint_recovered']]
        for role, label in [('parent_of', '父母'), ('roommate', '舍友'), ('classmate', '同学'), ('friend', '朋友'), ('cousin', '表/堂亲')]])
    p('直接读取能找出 16/17 名熟人，但主要关系类型只恢复 7/17；语境提示找出 13/17、主要类型恢复 5/17。两种方法均未在最高配置中恢复父母与表/堂亲的给定主要类型。认识程度与细类型可靠性必须分开：若细类型本身不稳，再让“妈妈、同学、舍友”的属性迁移会把误差向后传。')
    p('你给出的类型不是穷尽的多角色真值，所以这里只统计给定主要类型的恢复，不把额外角色一律判错，也不计算所谓细类型精确率。这是一个账号、一个历史快照的探索性检查；语境提示不是冻结的合成来源图算法，没有显著性检验或跨平台有效性结论。逐人分数、来源编号和原始判断理由保存在单独私有 HTML 明细中，不上传 GitHub。')

    h('七、三项贡献应怎样写，距离 ICML 还差什么')
    table(['当前可以据实组织的内容', '还需要成立的研究主张'], [
        ['C1：区分真实关系、曝光机会、公开互动和可推断事实的数据构造与审计', '与现实互动的对应及独立真实性验证；不能把常规合成流程本身当充分创新'],
        ['C2：保留多关系不确定性、主体和事件范围的可执行证据处理', '自动关系类型确实改善画像，且强同信息基线不能简单达到同样效果'],
        ['C3：相同材料、相同读取次数及错误迁移消融的完整评估', '总体优势或清晰的新实证发现，需要足够的独立证据，而非模块数量']])
    p('SocAoG 已研究关系与属性的相互更新；GraphProfiler 已研究带来源的个人知识图与画像；LLM-BP 已研究由语言模型参与的图参数和信息聚合。因此“使用图、关系和引用”不是足够的新颖性。EgoPrivacy 可以作为任务、访问能力、方法和实证结构的参照，不能为本项目的效果或投稿成熟度背书。[1-4]')
    p('当前最具体的改进方向来自已测失败：完整来源图会增加抽取与编译损失，类型迁移又很少实际激活。后续应先测有明确适用条件的关系证据能否改善直接回答中的具体错误，并保留原文支持的完整候选；同时独立验证从目标主页出发的获取过程。本文的共同全文实验没有验证在线访问政策、访问速度或完整采集效率。')
    p('论文的研究事实、算法步骤和已报告实验必须相互对应。可以重组叙事和贡献，但不能把未测亲属效果、未实现机制、更多会话或选择集结果写成确认集的优势。当前投稿成熟度与严格写作对照是否通过，应依据单独论文审核记录，而不是文件是否能编译。')

    h('八、复现与文件对应')
    table(['文件或目录', '用途'], [
        ['reports/V82_CONFIRMATION_RESULTS.json', '48 份确认输出的聚合、每世界指标、检验和次要结果'],
        ['reports/V82_SELECTION_RESULTS.json', '固定规则选方法的结果与全部画像配置'],
        ['reports/DATASET_REBUILD_CLOSEOUT_V82.json', '24 世界规模、审计与剩余边界'],
        ['experiments/v82_confirmation_first/', '原始预测、输入、开始/结束与结构验收记录'],
        ['claim_audits/v82_selection/', '匿名画像审计、原子对应及逐配置评分'],
        ['release/V82_Public_Histories_20261203.zip', '24 个完整公开合成档案，不含私有生成人生和种子'],
        ['checkpoints/continuation_20261204/', '中断恢复清单与本次独立会话覆盖记录']])
    p('确认集的 16 个可移植分片已经逐文件验证散列，并完整复算每世界指标、汇总、区间、检验与分层，均与封存结果精确一致。它们包含隐藏的合成关系答案，只放入私有复现包，不因目录名含 release 就对外公开；复算只重算既有预测，不产生新的模型输出。')
    p('可移植确认复算命令：python research_v8/src/score_released_confirmation.py research_v8/release/v82_confirmation。选择分片与完整历史也在私有包中。原始会话记录中的绝对路径保留作证据；无需把它们改写成新机器路径。具体入口见随包 README。')
    p('本轮未使用新增付费 API、未申请密钥、未训练或租赁 GPU。实际记录的是配置明确的独立模型会话、文件字节数与包装流程时间；没有把它们写成服务商 token、账单或纯模型延迟。中断前后的包装时长也不用于速度优越性比较。')
    h('主要参考来源')
    for text, url in [
        ('[1] EgoPrivacy，ICML 2025，任务与辅助证据攻击的写作参照。', 'https://proceedings.mlr.press/v267/li25ds.html'),
        ('[2] SocAoG，ACL 2021，社会关系与个人属性的联合推断。', 'https://aclanthology.org/2021.acl-long.54/'),
        ('[3] GraphProfiler，EMNLP 2026，来源关联的画像知识图。', 'https://aclanthology.org/2026.emnlp-main.2136/'),
        ('[4] LLM-BP，ICML 2025，文本属性图上的模型推断。', 'https://proceedings.mlr.press/v267/wang25bq.html'),
        ('[5] ICML 2027 作者须知，官方模板、主文长度和匿名要求。', 'https://icml.cc/Conferences/2027/AuthorInstructions')]:
        p(text + ' ' + url, 'reference')
    css = '''body{font-family:"Noto Sans CJK SC",sans-serif;font-size:10pt;line-height:1.5;color:#172b3a}h1{font-size:25pt;color:#143650;margin:0 0 8pt}h2{font-size:15pt;color:#164b66;margin:20pt 0 9pt}p{margin:5pt 0 9pt}table{width:100%;border-collapse:collapse;font-size:8.2pt;line-height:1.35;margin:9pt 0 12pt}th{background:#e6eef3;color:#183a50}th,td{border:.5pt solid #b9cad4;padding:5pt;vertical-align:top}.subtitle{font-size:14pt;color:#526778}.small{font-size:8pt;color:#60717d}.callout{background:#eef4f6;padding:10pt;border-left:3pt solid #28738a}.reference{font-size:8pt;word-break:break-all}'''
    html = '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>V8.2 完整结果报告</title><style>' + css + '</style></head><body>' + ''.join(blocks) + '</body></html>'
    OUT.mkdir(exist_ok=True)
    (OUT / (NAME + '.html')).write_text(html)
    (OUT / (NAME + '.txt')).write_text('\n'.join(plain))
    (OUT / 'REPORT_BLOCKS_V82.json').write_text(json.dumps(blocks, ensure_ascii=False))
    paths = ['reports/V82_SELECTION_RESULTS.json', 'reports/V82_CONFIRMATION_RESULTS.json', 'reports/DATASET_REBUILD_CLOSEOUT_V82.json', 'reports/OWNER_RELATION_DIAGNOSTIC_AGGREGATE_20261204.json']
    (OUT / 'REPORT_PROVENANCE_V82.json').write_text(json.dumps({'sources': {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in paths}, 'source_numbers_generated_programmatically': True}, indent=2) + '\n')
    print(json.dumps({'html': str(OUT / (NAME + '.html')), 'text': str(OUT / (NAME + '.txt'))}))


if __name__ == '__main__':
    main()
