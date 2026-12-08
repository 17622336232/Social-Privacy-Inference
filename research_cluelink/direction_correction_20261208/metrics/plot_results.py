"""Aggregate figures; no source material or participant identities."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def main():
    here=Path(__file__).resolve().parent
    data=json.loads((here/"OFFLINE_RESULTS.json").read_text())
    fig, axes=plt.subplots(1,2,figsize=(11.5,4.5),layout="constrained")
    rho=np.linspace(0,1,201)
    for key,color,label in (("development","#b45309","Development: 48 pairs"),
                            ("confirmation","#0369a1","Confirmation: 96 pairs")):
        formula=data["point_panels"][key]["decision_sensitivity"]["risk_improvement_self_minus_full_over_c"]
        value=(formula["constant_numerator"]+rho*formula["rho_numerator"])/formula["denominator"]
        axes[0].plot(rho,value,label=label,color=color,lw=2.2)
    axes[0].axhline(0,color="#555",lw=.8)
    axes[0].axvline(.5,color="#b45309",lw=.7,ls=":")
    axes[0].set(xlabel="Abstention / error cost ratio (lambda / c)",
                ylabel="Self minus Full prediction loss, divided by c",
                title="The prediction-loss ranking depends on costs",xlim=(0,1))
    axes[0].legend(frameon=False,fontsize=9)
    r=data["probability_reports"]["primary_unchanged"]["test"]["partial_decision_gain_bounds"]
    labels=["Two marginals\nM","Marginals + joint event\nMJ"]
    widths=[r[k]["mean_width"] for k in ("M","MJ")]
    axes[1].bar(labels,widths,color=["#64748b","#0f766e"],width=.55)
    axes[1].set(ylabel="Mean identified-set width for gain in V_g",
                title="A joint event resolves this 4-state instrument",ylim=(0,.4))
    for i,w in enumerate(widths): axes[1].text(i,w+.012,f"{w:.4f}",ha="center")
    axes[1].text(.5,.92,"32 reused test cases; exact-state guessing\nIdentification bounds, not statistical confidence intervals",
                 transform=axes[1].transAxes,ha="center",va="top",fontsize=8.5)
    for ax in axes:
        ax.spines[["top","right"]].set_visible(False)
        ax.grid(axis="y",alpha=.15)
        ax.set_axisbelow(True)
    target=here/"figures";target.mkdir(exist_ok=True)
    for ext in ("png","svg","pdf"):
        fig.savefig(target/f"paired_metric_validation.{ext}",dpi=180)
    plt.close(fig)
    print("Wrote aggregate validation figure in PNG, SVG and PDF")


if __name__=="__main__": main()
