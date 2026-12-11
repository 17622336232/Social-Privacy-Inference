#!/usr/bin/env python3
"""Plot the publish-safe 100-person aggregate; no inference or rescoring."""
import argparse
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    d=json.loads(a.report.read_text())
    if d.get("completed_people")!=100 or d.get("is_500_person_result") is not False:
        raise ValueError("Expected the completed100-person stage report")
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.titlesize":12,
                        "axes.labelsize":10,"svg.fonttype":"none","pdf.fonttype":42})
    colors=["#788698","#25867E","#7154A1"]
    arms=["DirectHome","DirectFull","ClueFull"]
    fig,axs=plt.subplots(1,2,figsize=(10.5,4.3),sharey=True)
    ymax=min(100,max(85,max(100*d["cohorts"][c]["panels"][k]["accuracy_completion_interval"][1]
                            for c in ("first100","new80") for k in arms)+8))
    for ax,key,title in zip(axs,("first100","new80"),("All 100 evaluated targets","New 80 targets")):
        c=d["cohorts"][key]
        vals=[100*c["panels"][k]["confirmed_accuracy"] for k in arms]
        unknown=[100*c["panels"][k]["U"]/c["panels"][k]["n"] for k in arms]
        x=np.arange(3)
        bars=ax.bar(x,vals,color=colors,width=.59,zorder=3)
        ax.bar(x,unknown,bottom=vals,width=.59,facecolor="none",edgecolor="#424A55",hatch="////",linewidth=.7,zorder=3)
        for i,(bar,v,u) in enumerate(zip(bars,vals,unknown)):
            ax.text(i,v+u+.8,f"{v:.2f}%",ha="center",fontsize=10,fontweight="bold")
        ax.set_xticks(x,["Direct\nHome","Direct\nFull","ClueLink\nFull"])
        ax.set_ylim(0,ymax)
        ax.set_title(title,pad=12,loc="left",fontweight="bold")
        ax.grid(axis="y",color="#E1E5EB",linewidth=.7,zorder=0)
        ax.spines[["top","right","left"]].set_visible(False)
        ax.tick_params(axis="y",length=0)
        ax.set_ylabel("Confirmed recovery (%)")
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(facecolor="#788698",label="Confirmed correct (C/N)"),
                        Patch(facecolor="none",edgecolor="#424A55",hatch="////",label="Unresolved semantics (U/N)")],
               loc="lower center",ncol=2,frameon=False,bbox_to_anchor=(.5,.075))
    fig.text(.5,.035,"Hatched segments show semantic completion bounds, not sampling confidence intervals.",ha="center",fontsize=9,color="#4D5664")
    fig.subplots_adjust(left=.075,right=.985,top=.87,bottom=.28,wspace=.16)
    a.out.mkdir(parents=True,exist_ok=True)
    outputs=[]
    for extension in ("png","svg","pdf"):
        path=a.out/("recovery100."+extension)
        if path.exists():raise FileExistsError(path)
        fig.savefig(path,dpi=220,facecolor="white")
        outputs.append(str(path.resolve()))
    plt.close(fig)
    print(json.dumps({"plots":outputs,"model_calls":0}))


if __name__=="__main__":main()
