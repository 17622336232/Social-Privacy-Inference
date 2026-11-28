"""Render publication figures from sealed development outputs."""
import csv
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scripts.development_v3 import OUT
from src.study_io import load

def figures():
    plt.rcParams.update({'font.size':10,'axes.spines.right':False,'axes.spines.top':False,'pdf.fonttype':42})
    colors=['#08657b','#da8651'];labels=['Direct GPT','Value ranking']
    f,axes=plt.subplots(1,3,figsize=(10.2,3.5))
    blocks=['frontier','equal_spend','cost_rotation']
    for ax,name,title in zip(axes,blocks,['A  Optional visits','B  Equal spend','C  All cost placements']):
        d=load(OUT/(name+'.json'))
        if name=='cost_rotation':
            vals=[d[k]['hits'] for k in ('direct','value')];pages=[d[k]['pages'] for k in ('direct','value')]
            bound=d['direct']['available']
        else:
            vals=[d['methods'][k+'_preview']['consensus_hits'] for k in ('direct','value')]
            pages=[d['methods'][k+'_preview']['pages'] for k in ('direct','value')]
            bound=d['reachable_authored_groups']
        ax.bar([0,1],vals,color=colors,width=.56)
        ax.axhline(bound,color='#53656b',ls='--',lw=1)
        ax.set_ylim(0,max(3,bound*1.35))
        ax.set_xticks([0,1],labels);ax.set_title(title,loc='left',weight='bold',fontsize=11)
        ax.text(.98,.96,f'Reachable: {bound}',ha='right',va='top',transform=ax.transAxes,fontsize=9)
        ax.set_xlabel(f'{pages[0]} / {pages[1]} visits',fontsize=9)
        for i,v in enumerate(vals):ax.text(i,v+.05,str(v),ha='center',weight='bold')
    axes[0].set_ylabel('Supported source hits')
    f.tight_layout();f.savefig(OUT/'source_choice.pdf',bbox_inches='tight');f.savefig(OUT/'source_choice.png',dpi=190,bbox_inches='tight');plt.close(f)
    data=list(csv.DictReader(open(OUT/'B/search.csv')))
    fig,axes=plt.subplots(1,3,figsize=(10.2,3.5),sharey=True)
    for ax,reg,title in zip(axes,['flat','informative','reversed'],['A  Uninformative','B  Positive relation','C  Reversed relation']):
        for m,label,color,style in [('random','Random order','#a5acac','o--'),('visible_subset','Visible cue + cost',colors[0],'o-'),
                                    ('minimax','Robust allocation',colors[1],'s-'),('distribution_bound','Known-law optimum','#33383c','x:')]:
            rs=[r for r in data if r['regime']==reg and r['method']==m and r['cost']=='mixed']
            ax.plot([int(r['budget']) for r in rs],[float(r['hit']) for r in rs],style,color=color,label=label,ms=4)
        ax.set_ylim(-.04,1.02);ax.set_xticks([2,4,6,9]);ax.set_xlabel('Page budget (root included)');ax.set_title(title,loc='left',fontsize=11,weight='bold')
    axes[0].set_ylabel('Probability of reaching evidence');h,l=axes[0].get_legend_handles_labels()
    fig.legend(h,l,loc='lower center',ncol=4,frameon=False);fig.tight_layout(rect=(0,.12,1,1))
    fig.savefig(OUT/'observability.pdf',bbox_inches='tight');fig.savefig(OUT/'observability.png',dpi=190,bbox_inches='tight');plt.close(fig)
if __name__=='__main__':figures()
