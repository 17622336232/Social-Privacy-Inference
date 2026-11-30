"""Export aggregate-only tables and vector figures for the Terra development studies."""

from argparse import ArgumentParser
from pathlib import Path

from src.study_io import load, put, save


METHODS = {
    "frequency": "Interaction frequency", "low": "Terra Low", "max": "Terra Max",
    "low_without_reply_metadata": "Low, masked reply metadata", "direct": "Direct GPT", "gpt_self_review": "GPT self-review",
    "local_residual": "Local residual", "joint_extraction": "Joint extraction", "j1": "J1 projection", "rj": "RJ projection",
}


def collect(root):
    studies = {}
    for name, folder, path in (
        ("screen_seed", root, "source_metrics.json"), ("screen_transfer", root / "source_transfer", "source_metrics.json"),
        ("screen_ablation", root / "source_transfer", "source_ablation_metrics.json"), ("events_seed", root, "event_metrics.json"),
        ("screen_format_control", root / "source_format_control", "source_metrics.json"),
        ("screen_format_control_v2", root / "source_format_control_v2", "source_metrics.json"),
        ("events_transfer", root / "event_transfer", "event_metrics.json"),
        ("report_seed", root, "source_downstream_metrics.json"),
        ("report_transfer", root / "source_transfer", "source_downstream_metrics.json"),
    ):
        if not (folder / path).is_file():
            continue
        value = load(folder / path)
        studies[name] = {"worlds": len(value["groups"]), **{key: value[key] for key in (
            "arms", "references", "by_prior_interaction", "paired_delta", "paired_complete",
            "local_minus_budget_matched_gpt", "paired_supported")
            if key in value}}
    out = {"scope": "isolated fictional development only", "formal_confirmation": "locked", "studies": studies}
    if (root / "event_joint_span_replay_metrics.json").is_file():
        replay = load(root / "event_joint_span_replay_metrics.json")
        out["joint_replay"] = {"totals": replay["totals"], "groups": len(replay["groups"]), "new_model_requests": 0}
    for name, path in (("initial", root), ("transfer", root / "event_transfer")):
        file = path / "event_date_sensitivity.json"
        if file.is_file():
            results = load(file)
            out.setdefault("date_evidence_sensitivity", {})[name] = {k: results[k] for k in ("scope", "new_model_requests", "arms")}
    for mode in ("source_format_control", "source_format_control_v2"):
        controls = root / mode / "frozen_local_results.json"
        if controls.is_file():
            out.setdefault("local_format_controls", {})[mode] = {
                arm: {k: v for k, v in scores.items() if k != "predictions"} for arm, scores in load(controls).items()}
    calibration = root / "calibration_metrics.json"
    if calibration.is_file():
        result = load(calibration)
        out["profile_calibration"] = {key: v for key, v in result.items() if key != "private_rows"}
    for output, filename in (("data_audit", "data_audit.json"), ("data_audit_extended", "data_audit_extended.json")):
        if not (root / filename).is_file():
            continue
        audit = load(root / filename)
        worlds = audit["worlds"]
        counts = {key: sum(row[key] for row in worlds.values()) for key in
                  ("users", "posts", "comments", "replies", "candidate_pages", "independent_exact_quotes")}
        out[output] = {"worlds": len(worlds), **counts, **{key: audit[key] for key in
                             ("exact_cross_world_bodies_len30", "near_cross_world_body_pairs", "model_blind_semantic_review",
                              "human_review", "graph_sha")}}
    if (root / "local_selection_diagnostic.json").is_file():
        local = load(root / "local_selection_diagnostic.json")
        out["local_probe"] = {key: local[key] for key in ("state", "train_pages", "held_out_pages")}
        if "arms" in local:
            out["local_probe"]["arms"] = {arm: {split: {k: v for k, v in output[split].items() if k != "predictions"}
                                           for split in ("held_out", "leave_one_world_out")}
                                         for arm, output in local["arms"].items()}
    return out


def tex_table(folder, file, header, rows):
    column_rule = "ll" + "r" * (len(header) - 2)
    table = [f"\\begin{{tabular}}{{{column_rule}}}", "\\toprule", " & ".join(header) + r" \\", "\\midrule"]
    table.extend(" & ".join(row) + r" \\" for row in rows)
    table.extend(("\\bottomrule", "\\end{tabular}", ""))
    put(folder / file, "\n".join(table))


def export(root, folder):
    from matplotlib import use
    use("Agg")
    from matplotlib import pyplot as plt

    out = collect(root)
    save(folder / "summary.json", out)
    studies = out["studies"]
    labels = {"seed": "Initial", "transfer": "Transfer", "format_control": "Format preflight", "format_control_v2": "Format redesign"}
    sources, events, reports = [], [], []
    for track, display in labels.items():
        if f"screen_{track}" in studies:
            comparison = studies[f"screen_{track}"]
            for method in ("frequency", "low", "max"):
                row = comparison["arms"][method]
                sources.append((display, METHODS[method], f"{row['tp']}/{comparison['worlds']}",
                                f"{row['recall']:.2f}", f"{row['cost']['measured_call_seconds']:.1f}"))
        if f"events_{track}" in studies:
            for method in ("direct", "gpt_self_review", "local_residual", "joint_extraction", "j1", "rj"):
                comparison = studies[f"events_{track}"]["arms"]
                if method in comparison:
                    row = comparison[method]
                    events.append((display, METHODS[method], str(row["occurrence"]["tp"]), str(row["complete"]["tp"]),
                                   f"{row['complete']['f1']:.2f}", str(row["cost"]["calls"])))
        if f"report_{track}" in studies:
            report_names = {"prefix_only": "Prefix only", "all_sources": "All sources", "frequency": "Frequency + Max",
                            "low": "Low + Max", "max": "Max + Max"}
            for arm, name in report_names.items():
                row = studies[f"report_{track}"]["arms"].get(arm)
                if row:
                    panels = tuple(f"{x.get('supported', 0)}/{x['assertions']}" for x in
                                   (row["panels"][part] for part in ("attributes", "interests", "experiences")))
                    reports.append((display, name, *panels, f"{row['cost']['measured_call_seconds']:.1f}"))
    if sources:
        tex_table(folder, "source_screening.tex", ("Panel", "Selector", "Top-one hits", "Page recall", "Call seconds"), sources)
    if events:
        tex_table(folder, "public_events.tex", ("Panel", "Method", "Occurrences", "Complete", "Complete F1", "Calls"), events)
    if reports:
        tex_table(folder, "profile_reports.tex", ("Panel", "Method", "Attributes", "Interests", "Experiences", "Call seconds"), reports)

    def save_plot(figure, name):
        for extension, metadata in (("svg", {"Date": None}), ("pdf", {"CreationDate": None, "ModDate": None})):
            figure.savefig(folder / f"{name}.{extension}", metadata=metadata)
        plt.close(figure)

    with plt.rc_context({"font.family": "DejaVu Sans", "font.size": 10, "svg.fonttype": "none",
                         "svg.hashsalt": "profile-lab-terra-development", "pdf.fonttype": 42}):
        for prefix, ylabel, metric in (("screen", "Fraction of worlds with a top-one hit", None),
                                       ("events", "Complete-record F1", "complete")):
            options = [(track, studies[f"{prefix}_{track}"]) for track in ("seed", "transfer") if f"{prefix}_{track}" in studies]
            if not options:
                continue
            fig, plots = plt.subplots(1, len(options), figsize=(3.6 * len(options), 3.4), squeeze=False, layout="constrained")
            for ax, (track, comparison) in zip(plots[0], options):
                if prefix == "screen":
                    arms = ["frequency", "low", "max"]
                    vals = [comparison["arms"][arm]["tp"] / comparison["worlds"] for arm in arms]
                    ticks = ("Frequency", "Low", "Max")
                else:
                    arms = [arm for arm in ("direct", "gpt_self_review", "local_residual", "joint_extraction", "j1", "rj")
                            if arm in comparison["arms"]]
                    vals = [comparison["arms"][arm][metric]["f1"] for arm in arms]
                    names = dict(zip(("direct", "gpt_self_review", "local_residual", "joint_extraction", "j1", "rj"),
                                     ("Direct", "Self-review", "Residual", "Extraction", "J1", "RJ")))
                    ticks = [names[arm] for arm in arms]
                bars = ax.bar(range(len(arms)), vals, color=["#476784", "#328575", "#A66C37", "#687D99", "#9F9F9F", "#797B80"][:len(arms)])
                ax.bar_label(bars, fmt="%.2f", fontsize=9, padding=4)
                ax.set(ylim=(0, 1.14), title=f"{labels[track]} ({comparison['worlds']} groups)")
                ax.set_xticks(range(len(ticks)), ticks, rotation=25 if prefix == "events" else 0, ha="right" if prefix == "events" else "center")
                ax.set_yticks([0, .25, .5, .75, 1.])
                ax.spines[["top", "right"]].set_visible(False)
            plots[0][0].set_ylabel(ylabel)
            save_plot(fig, f"{prefix}_development")
        controls = out.get("local_format_controls", {})
        if "format_only" in out.get("local_probe", {}).get("arms", {}) and controls:
            cv = out["local_probe"]["arms"]["format_only"]["leave_one_world_out"]
            variants = [("Leave one world out", cv)]
            variants.extend((label, controls[mode]["format_only"]) for label, mode in (
                ("Format preflight", "source_format_control"), ("Format redesign", "source_format_control_v2")) if mode in controls)
            fig, ax = plt.subplots(figsize=(6.5, 3.3), layout="constrained")
            bars = ax.bar(range(len(variants)), [row["auc"] for _, row in variants], color="#476784", width=.57)
            ax.bar_label(bars, fmt="%.3f", padding=3)
            ax.axhline(.5, color="#6E7275", linestyle="--", linewidth=1)
            ax.set(ylabel="AUC of the format-only probe", ylim=(0, 1.07))
            ax.set_xticks(range(len(variants)), [f"{label}\n({row['worlds']} worlds)" for label, row in variants])
            ax.spines[["top", "right"]].set_visible(False)
            save_plot(fig, "format_control_probe")
    return out


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(args.study, args.out)


if __name__ == "__main__":
    main()
