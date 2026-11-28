"""Independent-group quality, ablation and distributional effects from observed reports."""
from collections import defaultdict
import csv
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from src.study_io import load
from scripts.v5_trials import BASE,REG
from scripts.v5_score import summary_current
from scripts.v5_navigation_evidence import table
ROOT=Path(__file__).resolve().parents[1]
def read(path):
    with path.open() as f:return list(csv.DictReader(f))
def plot_file(fig,dest,name):
    for ext in ('pdf','svg'):fig.savefig(dest/(name+'.'+ext),bbox_inches='tight')
    plt.close(fig)
def create(split,dest):
    src=ROOT/'artifacts/paper/v5'/split
    group=read(src/'group_scores.csv');effect=read(src/'paired_intervals.csv')
    names={'no_binding':'Without binding','no_search':'General-agent path','generic':'General agent'}
    selected=[r for r in effect if r['arm']=='method' and r['metric']=='f1' and r['comparator'] in names]
    if selected:
        fig,ax=plt.subplots(figsize=(5.8,2.4),layout='constrained')
        ax.axvline(0,color='#777',ls='--',lw=.9)
        for i,r in enumerate(selected):
            lo,m,hi=map(float,(r['group_ci_low'],r['delta'],r['group_ci_high']))
            ax.plot([lo,hi],[i,i],lw=2,color='#206e70');ax.plot(m,i,'o',color='#206e70')
        ax.set(yticks=range(len(selected)),yticklabels=[names[r['comparator']] for r in selected],xlabel='Paired difference in group F1 (candidate minus comparator)')
        ax.spines[['right','top']].set_visible(False);plot_file(fig,dest,'ablation_effects')
    labels=sorted({r['distribution'] for r in group});fig,ax=plt.subplots(figsize=(5.8,2.5),layout='constrained')
    styles={'method':('#157172','Candidate'),'generic':('#ad602d','General agent')}
    for j,(arm,(color,label)) in enumerate(styles.items()):
        for i,dist in enumerate(labels):
            xs=[float(r['f1']) for r in group if r['arm']==arm and r['distribution']==dist]
            if not xs:continue
            y=i+.2*(j-.5);jx=np.linspace(-.05,.05,len(xs))
            ax.scatter(xs,y+jx,s=12,color=color,alpha=.40);ax.plot(np.mean(xs),y,'D',color=color,label=label if i==0 else None)
    ax.set(yticks=range(len(labels)),yticklabels=labels,xlim=(-.04,1.04),xlabel='Core F1 on an unseen social group');ax.legend(frameon=False,ncol=2)
    ax.spines[['right','top']].set_visible(False);plot_file(fig,dest,'generalization_by_stratum')
    lp=BASE/(split+'_prefix')/'evaluation/summary.json';qrows=[]
    if not lp.exists() or not summary_current(split+'_prefix'):return []
    prefix=load(lp)['metric_rows'];groups=sorted({r['group'] for r in prefix});dp=load(REG/'design.json')['inference']
    for pol in ('generic','method'):
        for cap in (4,6,8):
            rs=[r for r in prefix if r['arm']==pol+str(cap)]
            if len(rs)!=len(groups):raise ValueError('incomplete evaluation at registered prefix')
            for key in ('f1','tp','cross_new','unsupported_rate'):
                vals=[r[key] for r in rs if r[key] is not None]
                if not vals:continue
                rng=np.random.default_rng(dp['seed'])
                bd=rng.choice(vals,(dp['bootstrap_draws'],len(vals))).mean(axis=1)
                lo,hi=np.quantile(bd,[.025,.975])
                visits=[len(load(BASE/(split+'_prefix')/'views'/(pol+str(cap))/(r['group']+'.json'))['pages']) for r in rs]
                qrows.append(dict(strategy=pol,cap=cap,mean_observed_pages=np.mean(visits),metric=key,groups=len(vals),mean=np.mean(vals),lo=lo,hi=hi))
    by={(r['group'],r['arm']):r['f1'] for r in prefix}
    equal=[]
    for group in groups:
        floor=by[group,'generic8']
        row=dict(group=group,quality_reference_generic8=floor)
        for pol in ('generic','method'):
            achievable=[len(load(BASE/(split+'_prefix')/'views'/(pol+str(cap))/(group+'.json'))['pages']) for cap in (4,6,8) if by[group,pol+str(cap)]>=floor]
            row[pol+'_smallest_observed_pages']=min(achievable) if achievable else None
        x,y=row['generic_smallest_observed_pages'],row['method_smallest_observed_pages']
        row['observed_fraction_saved']=1-y/x if x and y else None
        equal.append(row)
    table(dest/'equal_quality_observed_budgets.csv',equal)
    table(dest/'prefix_quality.csv',qrows);fig,axes=plt.subplots(1,2,figsize=(8,2.85),layout='constrained')
    for ax,key,yl in zip(axes,['f1','cross_new'],['Core F1','New core facts per group']):
        for name,(color,label) in styles.items():
            rr=[r for r in qrows if r['strategy']==name and r['metric']==key]
            xs=[r['mean_observed_pages'] for r in rr];y=[r['mean'] for r in rr]
            ax.plot(xs,y,'o-',color=color,label=label)
            ax.fill_between(xs,[r['lo'] for r in rr],[r['hi'] for r in rr],color=color,alpha=.12)
        ax.set(xlabel='Observed pages in retained prefix',ylabel=yl);ax.spines[['right','top']].set_visible(False)
    axes[0].legend(frameon=False,fontsize=8);plot_file(fig,dest,'prefix_quality')
    return qrows
