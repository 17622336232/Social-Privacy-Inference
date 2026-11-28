"""Build a public-summary data audit from per-group reachability, source and validation records."""
import csv
from collections import Counter
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load,put
from scripts.v5_score import ev,catalog_ready
from scripts.v5_trials import BASE
from scripts.v5_corpus_audit import audit
PAPER=ROOT/'artifacts/paper/v5'
def rows(path):
    with path.open() as f:return list(csv.DictReader(f))
def build():
    ss=[s for s in ('train','dev','dev2','test','dev3','test2') if (BASE/s/'worlds_sealed.json').exists()]
    ident=audit(ss);out=['# 虚构多账号语料与独立核验报告','',
      f'当前发布包含 {ident["groups"]} 个独立社交组和 {ident["distinct_public_author_strings"]} 个不同显示名。跨组重用的显示名数为 {ident["author_strings_spanning_multiple_groups"]}。抽样单位为整组，单篇作品、成本设置和同一正文的片段均保留在原组内。','',
      '| 划分 | 独立组 | 账号 | 独立作品 | 全部页面 | 原文片段 | 无新增作品事实组¹ | 八页最优新增¹ | 均匀导航新增¹ |',
      '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for s in ss:
        q=load(PAPER/s/'data_quality.json')
        nums=[q[k] for k in ('groups','accounts','posts','pages','fragments','zero_external')]
        out.append('| '+s+' | '+' | '.join(map(str,nums))+f' | {q["mean_oracle_external_at_eight"]:.3f} | {q["mean_uniform_external_at_eight"]:.3f} |')
    out+=['','¹ 以构造器标出的独立作品证据为准。合法最优值由有向导航图上的精确求解取得。均匀策略在每组重复 512 次；这些轨迹合计只代表一个社交组。',
          '', '## 原文独立盲核','',
          '| 划分 | 严格核心 | 角色等存在歧义 | 本人可证 | 加入口讨论可证 | 完整材料可证 | 必须进一步查阅新增 |',
          '|---|---:|---:|---:|---:|---:|---:|']
    for s in ss:
        if s=='train' or not catalog_ready(s):continue
        cat=load(ev(s)/'catalog.json');fac=[f for c in cat.values() for f in c.values()]
        rr=rows(PAPER/s/'audited_sources.csv')
        out.append('| '+s+' | '+' | '.join(map(str,[sum(f['core'] for f in fac),sum(f['validity']=='ambiguous' for f in fac)]+[sum(int(v[k]) for v in rr) for k in ('core_self','core_plus_immediate','core_full','core_new_external')]))+' |')
    out+=['','每组先由两位隔离模型读者盘点完整原文，第三位读者再核验乱序的两份提名和构造器候选。严格目录要求可指认的充分出处，且至少一位独立盘点者提名。联合证明的一组片段需同时取得；替代证明只需满足任一组。构造器中的潜在参与和无法确定执行人的角色保留在私有标签与争议记录内。核验由模型完成。正式冻结和参考封存顺序见版本回执。','',
          '## 文本和适用范围','',
          '每个账号有 2–5 篇独立作品，网页含作者主页、作品页、分页、评论和嵌套回复。两类分布在生成时固定；使用情境模拟仍由程序构造，其比例不能解释为真实平台频率。不同读者看到的原文切片由统一入口生成。本人基线包括目标在其他页面写下的评论；即时材料增加入口讨论，并另行报告所有本人页面评论的材料敏感性。','',
          '| 正式划分 | 片段类型 | 构造证明中 | 片段数 | 不同原文数 | 与另一组完全相同的片段占比 |','|---|---|---|---:|---:|---:|']
    surface=rows(PAPER/'corpus_surface_by_role.csv')
    kinds={'post_body':'作品正文','comment_reply':'作品评论/回复','account_index':'主页/索引文字'}
    for r in surface:
        if r['split'].startswith('test'):
            out.append(f'| {r["split"]} | {kinds[r["kind"]]} | {r["in_constructor_witness"]} | {r["fragments"]} | {r["distinct_texts"]} | {float(r["repeated_cross_group_fraction"]):.1%} |')
    out+=['','大量无关寒暄复用相同句式。证据正文和干扰正文的重复程度分别报告；主题与人物分组独立不能消除共同生成语法。支持集受原文盘点和阅读者共识限制。未进行独立人工抽查。受限预算曲线分别使用已审目录与构造参考，读者实际恢复数以独立逐断言评分为准。','',
          '## 私有复现内容','',
          '每个划分在 artifacts/local/v5 下保存 public 原文、gold 构造标签、worlds_sealed 清单和质量检查。评价目录包含隔离原始回答、充分证据和盲审映射。证据目录和正式答案用于本项目私有复现。合成数据不包含本人或第三方真实作品。既有授权案例待确认清单单独保存，实际真人准确率的分母为零。']
    path=PAPER/'DATA_AUDIT_ZH.md';put(path,'\n'.join(out)+'\n');return path
if __name__=='__main__':print(build())
