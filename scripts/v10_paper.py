"""Generate reusable LaTeX tables and a vector figure from sealed V10 development results."""

from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.study_io import load


RESULTS = ROOT / "artifacts/paper/v10"
DELIVERY = RESULTS / "manuscript"
NAVIGATION = (("generic", "通用 GPT", "General GPT"), ("autoprofiler", "AutoProfiler 改编", "AutoProfiler adaptation"),
              ("interaction", "互动排序", "Interaction ranking"), ("gap", "缺口策略", "Evidence-gap policy"))
EPISODES = (("direct_draft", "直接初读", "Direct draft"), ("direct_review", "直接自审", "Direct review"),
            ("contrast_review", "结构复核", "Structured review"))


def sealed(name):
    result = load(RESULTS / f"{name}.json")
    if result["registered"] != result["verified"]:
        raise ValueError(f"Report condition is not met for {name}")
    return result


def table(name, columns, headings, rows):
    lines = [r"\begin{tabular}{" + columns + "}", r"\toprule", " & ".join(headings) + r" \\", r"\midrule"]
    lines.extend(" & ".join(map(str, row)) + r" \\" for row in rows)
    lines.extend((r"\bottomrule", r"\end{tabular}", ""))
    (DELIVERY / name).write_text("\n".join(lines), encoding="utf-8")


def comparison_figure(nav_rows, event_rows):
    colors = ("#2D6088", "#CE781B", "#329479", "#6860A5")
    matplotlib.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "v10-development"})
    fig, (nav_axis, event_axis) = plt.subplots(1, 2, figsize=(8.0, 3.1), layout="constrained")
    nav_xticks = [row[2].replace(" ", "\n", 1) for row in NAVIGATION]
    event_xticks = [row[2].replace(" ", "\n", 1) for row in EPISODES]
    for axis, rows, ticks, legends, title, upper in (
        (nav_axis, nav_rows, nav_xticks, ("Evidence acquired", "Strictly reported", "Blind semantic check"),
         "A  Navigation pilot", 4),
        (event_axis, event_rows, event_xticks, ("Pilot, strict", "Pilot, semantic roles", "Lifecycle transfer, strict"),
         "B  Open episode reconstruction", 7),
    ):
        axis.set_axisbelow(True)
        axis.yaxis.grid(color="#dddddd", linewidth=0.6)
        for spine in ("top", "right"):
            axis.spines[spine].set_visible(False)
        for index, legend in enumerate(legends):
            offset = (index - 1) * 0.23
            axis.bar([i + offset for i in range(len(rows))], [row[index] for row in rows],
                     width=0.20, label=legend, color=colors[index], edgecolor="white", linewidth=0.3)
        axis.set_xticks(range(len(rows)), ticks)
        axis.set_yticks(range(0, upper + 1))
        axis.set_ylim(0, upper * 1.5)
        axis.set_ylabel("Supported facts" if axis is nav_axis else "Complete episodes")
        axis.set_title(title, loc="left", fontweight="semibold", pad=10)
        axis.legend(frameon=False, loc="upper left", fontsize=8)
    fig.savefig(DELIVERY / "development_comparison.pdf", metadata={"CreationDate": None, "ModDate": None})
    svg = DELIVERY / "development_comparison.svg"
    fig.savefig(svg, metadata={"Date": None})
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
    plt.close(fig)


def paired_text(summary):
    low, high = summary["interval"]
    return f'{summary["estimate"]:.2f} [{low:.2f}, {high:.2f}]'


def crossed_figure(cohorts):
    styles = (("interaction-scope", "Equal routes (6 worlds)", "#2D6088"),
              ("variable-routes", "Unequal routes (4 worlds)", "#CE781B"))
    labels = (("full", "Full system"), ("selection", "Selector only"),
              ("reader_generic", "Reader on generic path"), ("reader_candidate", "Reader on candidate path"))
    fig, axis = plt.subplots(figsize=(7.0, 2.9), layout="constrained")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#e0e0e0", linewidth=0.6)
    axis.axvline(0, color="#656565", linewidth=1)
    for (cohort, legend, color), shift in zip(styles, (-0.13, 0.13)):
        for index, (key, _) in enumerate(labels):
            estimate = cohorts[cohort]["paired"][key]
            low, high = estimate["interval"]
            mean = estimate["estimate"]
            axis.hlines(index + shift, low, high, color=color, linewidth=1.5)
            axis.plot(mean, index + shift, "o", color=color, markersize=4, label=legend if index == 0 else None)
    axis.set_yticks(range(len(labels)), [label for _, label in labels])
    axis.invert_yaxis()
    axis.set_xlabel("Difference in supported new facts per world (paired 95% bootstrap interval)")
    axis.spines[["top", "right"]].set_visible(False)
    axis.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, 1.22), ncol=2)
    fig.savefig(DELIVERY / "crossed_transfer.pdf", metadata={"CreationDate": None, "ModDate": None})
    svg = DELIVERY / "crossed_transfer.svg"
    fig.savefig(svg, metadata={"Date": None})
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
    plt.close(fig)


def new_route_tables():
    path = RESULTS / "variable_route_diagnosis.json"
    if path.is_file():
        data = load(path)
        rows = []
        for arm, label in (("generic", "通用 GPT"), ("interaction", "互动排序"),
                           ("cost_blind", "组合计划去成本"), ("completion", "组合成本计划")):
            row = data["by_arm"][arm]
            rows.append((label, row["total_acquired"], row["total_recovered"],
                         sum(step is not None for step in row["loss_first_step"])))
        table("variable_routes.tex", "lrrr", ("策略", "取得证据", "严格恢复", "失去机会的组"), rows)
        table("variable_route_contrasts.tex", "lll", ("组合成本计划减", "取得证据", "严格恢复"),
              [(label, paired_text(data["paired"][baseline]["acquired"]), paired_text(data["paired"][baseline]["recovered"]))
               for baseline, label in (("generic", "通用 GPT"), ("interaction", "互动排序"), ("cost_blind", "组合计划去成本"))])
    path = RESULTS / "joint_transfer_diagnosis.json"
    if path.is_file():
        cohorts = load(path)["cohorts"]
        table("crossed_transfer.tex", "lll", ("每组正确新事实差", "等长图", "变长图"),
              [(label, *(paired_text(cohorts[track]["paired"][key]) for track in ("interaction-scope", "variable-routes")))
               for key, label in (("full", "完整系统"), ("selection", "仅更换选择器"), ("reader_generic", "通用路径换读者"),
                                  ("reader_candidate", "候选路径换读者"), ("interaction", "差中差"))])
        crossed_figure(cohorts)


def occurrence_figure(run, blind):
    frozen = run["paired"]["separate_minus_direct"]
    semantic = blind["paired"]["direct"]
    contrasts = (
        ("Strict complete record", frozen["frozen_strict_events_f1"]),
        ("Strict, resolving shared citations", frozen["instance_anchored_strict_events_f1"]),
        ("Blind complete record", semantic["complete"]),
        ("Blind participation and role", semantic["target"]),
    )
    fig, axis = plt.subplots(figsize=(7.2, 2.5), layout="constrained")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#e0e0e0", linewidth=0.6)
    axis.axvline(0, color="#666666", linewidth=1)
    for index, (_, summary) in enumerate(contrasts):
        color = "#2D6088" if index < 2 else "#AF4D15"
        low, high = summary["interval"]
        axis.hlines(index, low, high, color=color, linewidth=1.6)
        axis.plot(summary["estimate"], index, "o", color=color, markersize=5)
    axis.set_yticks(range(len(contrasts)), [name for name, _ in contrasts])
    axis.invert_yaxis()
    axis.set_xlim(-0.21, 0.21)
    axis.set_xlabel("Structured minus direct, F1 (paired 95% bootstrap interval)")
    axis.spines[["top", "right"]].set_visible(False)
    fig.savefig(DELIVERY / "open_occurrences_effects.pdf", metadata={"CreationDate": None, "ModDate": None})
    svg = DELIVERY / "open_occurrences_effects.svg"
    fig.savefig(svg, metadata={"Date": None})
    svg.write_text("\n".join(line.rstrip() for line in svg.read_text(encoding="utf-8").splitlines()) + "\n", encoding="utf-8")
    plt.close(fig)


def main():
    DELIVERABLES = ("navigation-pilot", "episode-pilot", "episode-extension", "joint-pilot")
    navigation, pilot, extension, joint = (sealed(stage) for stage in DELIVERABLES)
    semantic_nav = load(RESULTS / "navigation_pilot_semantic_sensitivity.json")["by_arm"]
    semantic_event = load(RESULTS / "episode_pilot_sensitivity.json")["by_arm"]
    nav_rows = []
    event_rows = []
    DELIVERY.mkdir(parents=True, exist_ok=True)
    for arm, name, _ in NAVIGATION:
        raw = navigation["by_policy"][arm]
        semantic = semantic_nav[arm]
        nav_rows.append((name, semantic["acquired_new_facts"], raw["acquired_and_recovered"], semantic["semantic_new_facts"]))
    for arm, name, _ in EPISODES:
        transfer = "scoped_review" if arm == "contrast_review" else arm
        event_rows.append((name, pilot["by_arm"][arm]["strict_events"]["tp"],
                           semantic_event[arm]["independent_semantic_role"]["tp"],
                           semantic_event[arm]["semantic_and_null_annotation_tolerated"]["tp"],
                           extension["strict_by_arm"][transfer]["independent"]["tp"]))
    table("navigation.tex", "lrrr", ("择源策略", "取得证据", "严格恢复", "语义复核"), nav_rows)
    table("episode.tex", "lrrrr", ("经历读法", "首批严格", "角色同义", "另容许空值说明", "生命周期严格"), event_rows)
    cells = joint["supported_new_facts_by_cell"]
    table("joint.tex", "lrrr", ("择源策略", "直接初读", "直接自审", "范围复核"),
          [(name, *(cells[arm][reader] for reader in ("direct_draft", "direct_review", "scoped_review")))
           for arm, name, _ in NAVIGATION])
    semantic_transfer = load(RESULTS / "navigation_extension_semantic_sensitivity.json")["by_arm"]
    transfer_labels = (("generic", "通用 GPT"), ("gap", "缺口策略"), ("gap_without_closure", "缺口策略去补证"), ("interaction", "互动排序"))
    table("navigation_transfer.tex", "lrrr", ("独立开发复测", "取得证据", "严格恢复", "语义复核"),
          [(name, *(semantic_transfer[arm][k] for k in ("acquired_new_facts", "frozen_new_facts", "blind_semantic_new_facts")))
           for arm, name in transfer_labels])
    cue = sealed("signal-exchange")["counts"]
    table("signal_exchange.tex", "lrr", ("择源策略", "线索与证据同侧", "线索与证据反侧"),
          [(name, f"{cue[arm]['aligned']}/{cue[arm]['valid']}", f"{cue[arm]['misaligned']}/{cue[arm]['valid']}")
           for arm, name in (("generic", "通用 GPT"), ("gap", "缺口策略"))])
    interaction = sealed("interaction-scope")["worlds"]
    scope_rows = []
    for arm, label in (("generic", "通用 GPT"), ("gap", "缺口策略"), ("reserve", "缺口加路线预留"), ("interaction", "互动排序")):
        runs = [world["policies"][arm] for world in interaction.values()]
        scope_rows.append((label, sum(run["completed_routes"] for run in runs), sum(len(run["opportunity"]["acquired"]) for run in runs),
                           sum(len(run["acquired_and_recovered"]) for run in runs)))
    table("interaction_scope.tex", "lrrr", ("择源策略", "走到评论的路线", "取得证据", "严格恢复"), scope_rows)
    identity = sealed("identity-bridge")["by_arm"]
    identity_rows = []
    for arm, label in (("direct_draft", "直接初读"), ("direct_review", "直接自审"), ("bridge_review", "身份字段复核")):
        metrics = identity[arm]
        fields = metrics["bridge_fields"]
        identity_rows.append((label, metrics["event_detection"]["tp"], metrics["strict_events"]["tp"],
                              fields["linked_supported"], fields["linked_unsupported"]))
    table("identity_bridge.tex", "lrrrr",
          ("读法", "发现场次", "严格完整", "关联充分时有据", "关联充分时失分"), identity_rows)
    format_audit = load(RESULTS / "data_quality_audit.json")
    format_rows = []
    audit_cohorts = (("navigation_pilot", "导航首批"), ("navigation_extension", "另作者导航"),
                     ("interaction_scope", "等长路线"), ("variable_routes", "变长路线"),
                     ("identity_bridge", "单行身份见证"), ("prefix_transfer", "前缀复测新图"))
    for cohort, label in audit_cohorts:
        row = format_audit[cohort]
        same_page = row["length_auc_matched_single_page"]
        score = same_page["auc"]
        format_rows.append((label, f'{row["pooled_length_only_auc"]:.3f}',
                            f'{row["length_auc_matched_world_and_page_kind"]["auc"]:.3f}',
                            f"{score:.3f}" if score is not None else "--",
                            same_page["comparable_positive_negative_pairs"]))
    table("format_audit.tex", "lrrrr", ("开发语料", "合并 AUC", "同类页", "同一页", "同页配对数"), format_rows)
    comparison_figure([row[1:] for row in nav_rows], [row[1:3] + row[-1:] for row in event_rows])
    new_route_tables()
    evidence_path = RESULTS / "evidence-combination.json"
    if evidence_path.is_file():
        run = sealed("evidence-combination")
        if run["comparison"] == "DEVELOPMENT":
            rows = []
            for arm, label in (("direct_draft", "直接初读"), ("direct_review", "直接自审"),
                               ("joint_witness_review", "联合证据复核")):
                cases = [world[arm] for world in run["worlds"].values()]
                found = sum(row["event_detection"]["tp"] for row in cases)
                complete = sum(row["strict_events"]["tp"] for row in cases)
                joint = sum(row["by_witness"]["joint"].get("supported", 0) for row in cases)
                single = sum(row["by_witness"]["single"].get("supported", 0) for row in cases)
                rows.append((label, found, complete, joint, single))
            table("evidence_combination.tex", "lrrrr",
                  ("读法", "发现场次", "严格完整", "联合来源有据", "单来源有据"), rows)
    withdrawal = RESULTS / "withdrawal-review.json"
    if withdrawal.is_file():
        run = sealed("withdrawal-review")
        rows = []
        for arm, label in (("direct_draft", "直接初读"), ("direct_review", "直接自审"),
                           ("checked_review", "核验撤回"), ("proposal_without_check", "提案原样")):
            worlds = [world[arm] for world in run["worlds"].values()]
            cells = [sum(world[metric][key] for world in worlds) for metric, key in (
                ("event_detection", "tp"), ("event_detection", "fp"), ("strict_events", "tp"),
                ("supported_target_fields", "tp"))]
            rows.append((label, *cells, sum(world["unsupported_target_claims"] for world in worlds)))
        table("withdrawal_review.tex", "lrrrrr", ("读法", "发现场次", "多报场次", "严格完整", "目标有据", "目标未过严评"), rows)
    probe = RESULTS / "visible_length_probe.json"
    if probe.is_file():
        scores = load(probe)
        rows = []
        for index, row in enumerate(scores["worlds"].values(), 1):
            rows.append((index, f'{row["uniform_mean"]:.4f}', f'{row["description_mean"]:.4f}',
                         f'{row["description_minus_uniform"]:+.4f}', row["interaction_acquired"], row["upper_bound"]))
        table("visible_length_probe.tex", "lrrrrr", ("世界", "随机期望", "长度期望", "差", "互动排序", "完整图上界"), rows)
    if (RESULTS / "reading-length.json").is_file():
        run = sealed("reading-length")
        rows = []
        for arm, label in (("background_long", "背景行加长"), ("witness_long", "见证行加长")):
            reading = [world["reading"][arm] for world in run["worlds"].values()]
            navigation = [world["navigation"][arm] for world in run["worlds"].values() if arm in world["navigation"]]
            rows.append((label, sum(r["supported_target_fields"]["tp"] for r in reading),
                         sum(r["unsupported_target_claims"] for r in reading),
                         sum(r["event_detection"]["tp"] for r in reading), sum(r["strict_events"]["tp"] for r in reading),
                         sum(r["acquired_at_budget"] for r in navigation)))
        table("reading_length.tex", "lrrrrr",
              ("同页改写", "目标有据", "目标未过严评", "发现场次", "严格完整", "末步取得"), rows)
    channels_path = RESULTS / "interaction_channels_diagnosis.json"
    if channels_path.is_file():
        run = load(channels_path)
        names = (("frequency", "仅频率 GPT"), ("single_root", "单根帖正文"),
                 ("all_text", "全正文去结构"), ("replies", "全正文加回复"), ("times", "全正文加日期"),
                 ("full", "直接 GPT 全结构"), ("linked", "显式互动索引"), ("frequency_rank", "确定性频率"))
        rows = [(label, *(run["by_arm"][arm][metric] for metric in ("acquired", "reported", "unsupported")))
                for arm, label in names]
        table("interaction_channels.tex", "lrrr", ("决策输入", "取得新增", "严格报告新增", "目标未过严评"), rows)
    if (RESULTS / "open_occurrences_replay.json").is_file():
        run = sealed("open-occurrences")
        rows = []
        for arm, label in (("direct", "直接开放两读"), ("unlinked", "平坦证据两读"), ("separate", "次数与场次分层")):
            levels = [world[arm] for world in run["worlds"].values()]
            rows.append((label, sum(r["frozen"]["event_detection"]["tp"] for r in levels),
                         sum(r["frozen"]["event_detection"]["fp"] for r in levels),
                         sum(r["frozen"]["strict_events"]["tp"] for r in levels),
                         sum(r["instance_anchored"]["strict_events"]["tp"] for r in levels),
                         sum(r["explicit_counts"]["tp"] for r in levels)))
        table("open_occurrences.tex", "lrrrrr", ("读法", "发现场次", "额外场次", "严格完整", "锚点严格", "次数有据"), rows)
        review_path = RESULTS / "open_occurrences_semantic.json"
        if review_path.is_file():
            blind = load(review_path)
            rows = []
            for arm, label in (("direct", "直接开放两读"), ("unlinked", "平坦证据两读"), ("separate", "次数与场次分层")):
                levels = [world[arm] for world in blind["worlds"].values()]
                rows.append((label, sum(r["complete"]["tp"] for r in levels), sum(r["complete"]["fp"] for r in levels),
                             sum(r["target"]["tp"] for r in levels), sum(r["target"]["fp"] for r in levels),
                             sum(r["aggregate_count"]["tp"] for r in levels)))
            table("open_occurrences_semantic.tex", "lrrrrr",
                  ("读法", "完整场次", "额外场次", "目标有据", "无证目标", "次数有据"), rows)
            occurrence_figure(run, blind)


if __name__ == "__main__":
    main()
