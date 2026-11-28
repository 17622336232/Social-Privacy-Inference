"""Formal source exposure, navigation opportunity and paired full-system results."""
import csv
import sys
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v4_mechanisms import OUT
def read(name):
    with (OUT/'test'/name).open() as f:return list(csv.DictReader(f))
def main():
    prefix=read('observed_prefix_acquisition.csv');u=read('legal_budget_sensitivity.csv')
    def ymean(data,x,key):
        return [np.mean([float(y[key]) for y in data if int(y['pages'])==n]) for n in x]
    fig,axes=plt.subplots(1,2,figsize=(9.2,3.8),layout='constrained')
    ax=axes[0];x=np.arange(1,5)
    ax.plot(x,ymean(u,x,'oracle_external'),'--',label='Oracle ceiling',color='#354d65')
    ax.plot(x,ymean(u,x,'uniform_expected_external'),':',label='Uniform legal',color='#777777')
    for method,style,color in [('generic','o-','#257a79'),('method','s-','#aa6843'),('relation','^-','#697768')]:
        r=[y for y in prefix if y['arm']==method]
        ax.plot(x,ymean(r,x,'external_acquired'),style,label=method.capitalize(),color=color,ms=4)
    ax.set(xticks=x,xlabel='Pages opened, including root',ylabel='External core facts available',title='Evidence reached');ax.legend(fontsize=8,frameon=False)
    ax=axes[1];rr=read('group_metrics.csv')
    g=sorted({v['group'] for v in rr});fv={(v['group'],v['arm']):float(v['f1']) for v in rr if v['f1']}
    strata={v['group']:v['stratum'] for v in read('audited_acquired.csv')} if prefix and 'stratum' in read('audited_acquired.csv')[0] else {v['group']:v['stratum'] for v in u}
    for i,h in enumerate(g):
        yy=fv[h,'method']-fv[h,'generic'];ax.scatter(i,yy,s=34,color='#aa6843' if strata[h]=='mechanism' else '#257a79',marker='o' if strata[h]=='mechanism' else 's')
    ax.axhline(0,color='#666666',lw=.8)
    ax.set(xlabel='Independent groups, fixed ID order',ylabel='Candidate minus generic F1',xticks=[0,3,7,11],xticklabels=[1,4,8,12],title='Paired full-report difference')
    for mk,col,lab in [('o','#aa6843','Mechanism'),('s','#257a79','Usage-like')]:ax.scatter([],[],marker=mk,color=col,label=lab,s=29)
    ax.legend(fontsize=8,frameon=False)
    for a in axes:a.spines[['top','right']].set_visible(False)
    for e in ('pdf','png'):fig.savefig(OUT/'test'/('acquisition_and_paired_f1.'+e),dpi=180)
    plt.close(fig)
if __name__=='__main__':main()
