"""Export paper media from the archived six-world audit without model requests."""

import argparse
from pathlib import Path

from src.study_io import load, put


EXITS = (
    ("visible_but_not_citable_repaired", "Recovered with corrected preview citation"),
    ("visible_but_not_citable_still_unresolved", "Fully visible, unresolved by strict scoring"),
    ("no_four_page_detail_route", "No detail route within four pages"),
    ("missed_feasible_route", "Feasible detail route, evidence missed"),
)


def export(root):
    audited = load(root / "six_group_funnel_v1" / "funnel.json")
    hist = load(root / "historical_interest_sensitivity.json")
    render(audited["summary"], hist["semantic_matches_by_arm"], root / "paper")


def render(summary, semantic_matches, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    one = summary["direct_gpt"]
    if one != summary["one_step_verify"]:
        raise ValueError("The per-arm display requires a common result across both historical arms")
    semantics = semantic_matches["direct_gpt"]
    if semantics != semantic_matches["one_step_verify"]:
        raise ValueError("The per-arm display requires common semantic replay counts")
    out.mkdir(parents=True, exist_ok=True)
    attrs = [one["attribute"]["primary_exits"].get(key, 0) for key, _ in EXITS]
    interests = [one["interest"]["primary_exits"].get(key, 0) for key, _ in EXITS]
    if sum(attrs) != one["attribute"]["supported_reference"] or sum(interests) != one["interest"]["supported_reference"]:
        raise ValueError("The scope of the two strict outcome rows has changed")
    fig, ax = plt.subplots(figsize=(8.0, 3.55), layout="constrained")
    locations = list(range(len(EXITS)))
    for where, counts, color, name in (
        ([i - 0.17 for i in locations], attrs, "#2a5280", f"Attributes ({sum(attrs)})"),
        ([i + 0.17 for i in locations], interests, "#b75830", f"Interests ({sum(interests)})"),
    ):
        bars = ax.barh(where, counts, height=0.28, color=color, label=name)
        ax.bar_label(bars, padding=4, fontsize=9)
    ax.set_yticks(locations, [label for _, label in EXITS])
    ax.invert_yaxis()
    ax.set_xlim(0, max(*attrs, *interests) + 1.75)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, steps=[1, 2, 5, 10]))
    ax.set_xlabel("Supported reference facts per arm")
    ax.set_title("Why the original reports scored zero", loc="left", fontweight="semibold", pad=12)
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    ax.grid(axis="x", alpha=0.16)
    ax.set_axisbelow(True)
    ax.spines[["left", "top", "right"]].set_visible(False)
    ax.tick_params(axis="y", length=0)
    for suffix in ("pdf", "svg"):
        fig.savefig(out / f"visible_evidence_funnel.{suffix}")
    plt.close(fig)
    svg = out / "visible_evidence_funnel.svg"
    put(svg, "\n".join(line.rstrip() for line in svg.read_text().splitlines()) + "\n")
    table = [r"\begin{tabular}{lrr}", r"\toprule",
             r"Strict-score diagnosis & Attributes & Interests \\", r"\midrule"]
    table.extend(f"{label} & {a} & {b} " + r"\\" for (_, label), a, b in zip(EXITS, attrs, interests))
    table.extend((r"\midrule", f"Supported reference facts & {sum(attrs)} & {sum(interests)} " + r"\\",
                  f"Interest matches in separate blind semantic replay & -- & {semantics} " + r"\\",
                  r"\bottomrule", r"\end{tabular}"))
    put(out / "visible_evidence_funnel.tex", "\n".join(table) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study_root", nargs="?", type=Path, help="Private current_study artifact directory")
    parser.add_argument("--summary", type=Path, help="Public aggregate development summary")
    parser.add_argument("--out", type=Path, help="Output directory for regeneration from the public summary")
    args = parser.parse_args()
    if args.summary is not None and args.out is not None and args.study_root is None:
        public = load(args.summary)["historical_funnel"]
        render(public["summary"], public["semantic_matches_by_arm"], args.out)
    elif args.study_root is not None and args.summary is None and args.out is None:
        export(args.study_root)
    else:
        parser.error("Pass a study root or both --summary and --out.")
