#!/usr/bin/env python3
"""Two-panel aggregate figure; never loads individual answers or audit paths."""
import argparse
import json
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();d=json.loads(a.report.read_text())
    if d.get('schema')!='sol100-independent-evidence-conditioned-recovery-v1':
        raise ValueError('Expected the locked first100 evidence report')
    r=d['cohorts']['first100']
    if r['fixed_questions']!=3200 or d['quality']['unreviewed_view_assessments']:
        raise ValueError('Incomplete100-person evidence audit')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    import numpy as np
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.titlesize':12,
                         'svg.fonttype':'none','pdf.fonttype':42})
    fig,axes=plt.subplots(1,2,figsize=(12.2,5.2),gridspec_kw={'width_ratios':[1.1,1]})
    ax=axes[0]
    states=['supported','partial','not_located','audit_uncertain']
    colors=['#278C85','#E0B66A','#CED5DF','#917AA7']
    labels=['Supported','Partial clues','Not located','Audit uncertain']
    left=np.zeros(2)
    for state,color in zip(states,colors):
        values=np.array([r['availability'][view][state] for view in ['Home','Full']])
        ax.barh([1,0],values,left=left,color=color,height=.48)
        for y,v,l in zip([1,0],values,left):
            if v>=85:ax.text(l+v/2,y,str(v),ha='center',va='center',fontsize=10,
                             color='white' if state=='supported' else '#25303F')
        left+=values
    ax.set_yticks([1,0],['Home','Full']);ax.set_xlim(0,3200)
    ax.set_xlabel('Target-field questions (3,200 per view)')
    ax.set_title('A  Public evidence availability',loc='left',fontweight='bold',pad=17)
    ax.set_xticks([0,800,1600,2400,3200]);ax.set_ylim(-.7,1.8)
    ax.spines[['top','right','left']].set_visible(False);ax.tick_params(axis='y',length=0)
    ax.legend(handles=[Patch(facecolor=c,label=l) for c,l in zip(colors,labels)],
              loc='upper left',bbox_to_anchor=(-.02,-.19),frameon=False,ncol=2,fontsize=9)
    ax=axes[1];arms=['DirectHome','DirectFull','ClueFull'];pnl=r['common_full_supported'];n=pnl['n']
    if not n:raise ValueError('No supported questions; recovery plot is undefined')
    vals=[100*pnl['methods'][arm]['C']/n for arm in arms]
    unknown=[100*pnl['methods'][arm]['U']/n for arm in arms]
    x=np.arange(3)
    ax.bar(x,vals,color=['#788698','#25867E','#7154A1'],width=.58,zorder=3)
    ax.bar(x,unknown,bottom=vals,width=.58,facecolor='none',edgecolor='#424A55',hatch='////',linewidth=.7,zorder=3)
    for i,(v,u) in enumerate(zip(vals,unknown)):
        ax.text(i,v+u+1.5,f'{v:.2f}%',ha='center',fontweight='bold')
    ax.set_ylim(0,105);ax.set_yticks([0,20,40,60,80,100])
    ax.set_xticks(x,['Direct\nHome','Direct\nFull','ClueLink\nFull'])
    ax.set_ylabel('Recovery on the shared supported set (%)')
    ax.set_title(f'B  Conditional recovery (N = {n:,})',loc='left',fontweight='bold',pad=17)
    ax.grid(axis='y',color='#E1E5EB',linewidth=.7,zorder=0)
    ax.spines[['top','right','left']].set_visible(False);ax.tick_params(axis='y',length=0)
    ax.legend(handles=[Patch(facecolor='#788698',label='Confirmed correct C/N'),
                       Patch(facecolor='none',edgecolor='#424A55',hatch='////',label='Unresolved semantics U/N')],
              loc='upper left',bbox_to_anchor=(-.02,-.19),frameon=False,fontsize=9)
    fig.text(.5,.035,'Evidence is audited independently. Hatched segments are semantic completion bounds, not confidence intervals.',
             ha='center',fontsize=9,color='#4D5664')
    fig.subplots_adjust(left=.06,right=.985,top=.84,bottom=.29,wspace=.27)
    a.out.mkdir(parents=True,exist_ok=True);paths=[]
    for ext in ['png','svg','pdf']:
        out=a.out/('evidence_recovery100.'+ext)
        fig.savefig(out,dpi=220,facecolor='white');paths.append(str(out.resolve()))
    plt.close(fig);print(json.dumps({'figures':paths,'new_model_calls':0}))


if __name__=='__main__':main()
