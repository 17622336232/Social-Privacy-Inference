"""Generate reproducible engineering diagrams and table from public aggregate data."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def generate(folder):
    source = json.loads((folder / "citation_and_alignment_diagnostics.json").read_text())
    arms = source["arms_cited_claims"]
    phases = source["aux_parser_same_receipts"]
    plt.rcParams["svg.hashsalt"] = "profile-lab-dev-20261130"
    fig, ax = plt.subplots(figsize=(6.2, 2.8), layout="constrained")
    labels = [f"Frozen {row['pages']}-page run" for row in phases]
    location = list(range(len(phases)))
    for i, field in enumerate(("before", "after")):
        bars = ax.bar([x + (i * 2 - 1) * .17 for x in location], [row[field] for row in phases],
                      width=.32, label=field.capitalize(), color=("#aec6d1", "#1c6180")[i])
        ax.bar_label(bars, padding=3)
    ax.set_ylim(0, 6)
    ax.set_ylabel("Located exact excerpts")
    ax.set_xticks(location, labels)
    ax.spines[["right", "top"]].set_visible(False)
    ax.legend(frameon=False, loc="upper left")
    vector = folder / "citation_parser_replay.svg"
    fig.savefig(vector, metadata={"Date": None})
    vector.write_text("\n".join(line.rstrip() for line in vector.read_text().splitlines()) + "\n")
    fig.savefig(folder / "citation_parser_replay.pdf", metadata={"CreationDate": None, "ModDate": None})
    table = ["\\begin{tabular}{lrrr}", "\\toprule",
             "Reader & Attributes & Interests & Experiences \\\\", "\\midrule"]
    for key, name in (("direct_gpt", "Direct GPT"), ("j1", "J1"), ("rj", "RJ")):
        cells = [arms[key][field] for field in ("attributes", "interests", "experiences")]
        table.append(name + " & " + " & ".join(str(cell) for cell in cells) + " \\\\")
    table.extend(["\\bottomrule", "\\end{tabular}"])
    (folder / "development_checks.tex").write_text("\n".join(table) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path("artifacts/profile_lab/evaluation"))
    generate(parser.parse_args().folder)
