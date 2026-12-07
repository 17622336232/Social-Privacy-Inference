"""Visualize public aggregate results only; no metric definition or private input."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
r=json.loads((ROOT/"MODEL_RESULTS.json").read_text())
all_results=r["all"]
values=[all_results["exact_channel_cmi_bits"],
        all_results["scoring"]["0.0"]["conditional_expected_log_gain_under_p1_bits_mean"],
        all_results["scoring"]["0.0"]["realized_log_gain_bits_mean"]]
plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,
                     "pdf.fonttype":42,"svg.fonttype":"none"})
fig,axes=plt.subplots(1,2,figsize=(11.5,4.7),gridspec_kw={"width_ratios":[1,1.2]})
bars=axes[0].bar(range(3),values,color=["#315b7d","#5c8d9f","#b87942"],width=.63)
axes[0].set_xticks(range(3),["Exact channel\nCMI","Observed conditional\nexpected gain","Realized gain\nat sampled truth"])
axes[0].set_ylabel("Bits per case")
axes[0].set_ylim(0,.61)
axes[0].set_title("A. Distinct estimands",loc="left",fontweight="bold")
axes[0].bar_label(bars,labels=[f"{x:.6f}"for x in values],padding=4)
axes[0].grid(axis="y",alpha=.18)
axes[0].set_axisbelow(True)
names=["Marginals","Marginals + duplicate","Marginals + parity","Marginals ± 0.02"]
keys=["marginals","marginals_plus_duplicate","marginals_plus_parity","marginals_interval_0_02"]
finite=[r["coarsened_report_identification"][k]["finite_interval_count"]for k in keys]
infinite=[24-x for x in finite]
y=list(range(4))
axes[1].barh(y,finite,color="#5c8d9f",label="Finite interval")
axes[1].barh(y,infinite,left=finite,color="#d5b3a1",hatch="//",label="Infinite endpoint(s)")
for i,(f,u) in enumerate(zip(finite,infinite)):
    if f: axes[1].text(f/2,i,str(f),ha="center",va="center",color="white",fontweight="bold")
    if u: axes[1].text(f+u/2,i,str(u),ha="center",va="center",color="#312920",fontweight="bold")
axes[1].set_yticks(y,names)
axes[1].invert_yaxis()
axes[1].set_xlim(0,24)
axes[1].set_xticks([0,6,12,18,24])
axes[1].set_xlabel("Cases (24 total)")
axes[1].set_title("B. Joint-score identification after coarsening",loc="left",fontweight="bold")
axes[1].legend(loc="upper center",bbox_to_anchor=(.5,-.18),ncol=2,frameon=False,fontsize=9)
fig.suptitle("Known finite-law measurement instrument · 24 cases / 48 joint forecasts",fontsize=12,fontweight="bold")
fig.text(.02,.02,"All four readers used calculation tools. Infinite identification intervals mean insufficient reports, not infinite true leakage.",fontsize=9,color="#444444")
fig.tight_layout(rect=(0,.08,1,.94))
out=ROOT/"figures"
out.mkdir(exist_ok=True)
for extension in ("png","pdf","svg"):
    fig.savefig(out/f"joint_metric_results.{extension}",dpi=180,bbox_inches="tight",facecolor="white")
plt.close(fig)
print("Wrote aggregate-only PNG/PDF/SVG figures.")
