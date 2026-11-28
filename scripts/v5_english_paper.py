"""Compose and locally typeset the English empirical paper from the same sealed tables."""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from src.study_io import load
from scripts.v5_score import ev,summary_current
from scripts.v5_trials import formal_split
def rows(p):
    with p.open() as f:return list(csv.DictReader(f))
def render_tex(p):
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp);env=os.environ.copy()
        if not shutil.which('pdflatex'):raise RuntimeError('pdflatex is required for the English manuscript')
        check=subprocess.run(['kpsewhich','pdflatex.fmt'],capture_output=True,text=True)
        if not check.stdout.strip():
            tex=Path('/usr/share/texlive/texmf-dist')
            for k,sub in [('TEXINPUTS','tex'),('TFMFONTS','fonts/tfm'),('T1FONTS','fonts/type1'),('TEXFONTMAPS','fonts/map'),('ENCFONTS','fonts/enc')]:env[k]='.:'+str(tex/sub)+'//'
            env['TEXFORMATS']=str(tmp)
            subprocess.run(['pdftex','-ini','-jobname=pdflatex','-progname=pdflatex','-etex','-interaction=nonstopmode','-halt-on-error','pdflatex.ini'],env=env,cwd=tmp,check=True,stdout=subprocess.DEVNULL)
        for i in range(2):
            cmd=['pdflatex','-interaction=nonstopmode','-halt-on-error','-output-directory',str(tmp),p.name]
            cp=subprocess.run(cmd,cwd=p.parent,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            if cp.returncode:raise RuntimeError(cp.stdout.decode(errors='replace')[-2300:])
        shutil.copy2(tmp/(p.stem+'.pdf'),p.with_suffix('.pdf'))
def build(split):
    if not summary_current(split):raise ValueError('sealed full scores required')
    base=ROOT/'artifacts/paper/v5'/split;dest=base/'manuscript'
    if not (dest/'main_table.tex').exists():raise ValueError('build the manuscript data and LaTeX tables first')
    s=load(ev(split)/'summary.json')['methods'];inv=rows(base/'audited_sources.csv')
    effect=next(r for r in rows(base/'paired_intervals.csv') if (r['arm'],r['comparator'],r['metric'])==('method','generic','f1'))
    n=len(inv);a=s['method'];g=s['generic'];delta,lo,hi=(float(effect[k]) for k in ['delta','group_ci_low','group_ci_high'])
    claim=('The estimated group interval excluded zero in favor of the candidate.' if lo>0 else 'The estimated group interval favored the general agent.' if hi<0 else 'The interval included zero, leaving the sign of the candidate advantage unresolved.')
    facts={k:sum(int(x[k]) for x in inv) for k in ['core_self','core_plus_immediate','core_full']}
    full=s.get('full');structured=s.get('method_full')
    results=f"Across the {n} groups, core F1 averaged {a['macro']['f1']:.3f} for our system and {g['macro']['f1']:.3f} for the general agent. The two-group-block sensitivity interval for the paired difference was {float(effect['batch_ci_low']):+.3f} to {float(effect['batch_ci_high']):+.3f}. Their numbers of correct facts requiring more than target-authored evidence were {a['cross_new']} and {g['cross_new']}, respectively. Counts of wrong-person assertions were {a['wrong_person']} and {g['wrong_person']}; counts lacking adequate support were {a['unsupported']} and {g['unsupported']}. "
    if full and structured:results+=f"The direct full-material reader matched {full['tp']} core facts, compared with {structured['tp']} for the structured full-material reader. Both readers saw the same text."
    mech=''
    ep=base/'fixed_events.csv'
    if ep.exists():
        records=rows(ep);mes=[]
        for x in ('direct','local','structured'):
            p=next(r for r in records if r['arm']==x and r['kind']=='pairs' and r['reference']=='agreement' and r['stratum']=='all')
            h=next(r for r in records if r['arm']==x and r['kind']=='roles' and r['reference']=='agreement' and r['stratum']=='all')
            mes.append((x,float(p['same_f1']),float(h['macro_f1']),int(p['n']),int(h['n'])))
        names=['direct','two-stage','graph']
        mech='For cases with matching program and independent-reader labels, '+', '.join(f'the {name} comparison yielded same-event F1 {q[1]:.3f} and role macro-F1 {q[2]:.3f}' for name,q in zip(names,mes))+f". The comparison used {mes[0][3]} event and {mes[0][4]} role items across the same groups. All items, disagreements and false merges and splits appear in the supplement."
    else:mech='The companion material separates unresolved and clearly negative event and role questions from the open reports.'
    cf={r['arm']:r for r in rows(base/'resource_costs.csv')}
    cost=f"Under the online condition, observed mean visits were {float(cf['method']['group_mean_visits']):.2f} for the candidate and {float(cf['generic']['group_mean_visits']):.2f} for the general agent. Their standalone application-answer turns totaled {cf['method']['standalone_answer_turns']} and {cf['generic']['standalone_answer_turns']}. The supplements give measured bytes and elapsed wall time. Provider token counts and model-only latency were unavailable."
    route='The follow-up candidate obtains grounded scores for two or three legal alternatives, computes cost-adjusted marginal returns from one additional possible acquisition, and then uses an unconstrained final reader.' if split in ('test2','dev3') else ''
    fig=r'\begin{figure}[tb]\centering\includegraphics[width=0.88\linewidth]{quality_by_group.pdf}\caption{Core F1 on each independent group. Each input condition uses its registered available material.}\end{figure}' if (dest/'quality_by_group.pdf').exists() else ''
    vals=dict(N=n,STAGE='independent test' if formal_split(split) else 'development',SELF=facts['core_self'],INLINE=facts['core_plus_immediate'],FULL=facts['core_full'],METHODTP=a['tp'],GENTP=g['tp'],
        DIFF=f'{delta:+.3f}',LO=f'{lo:+.3f}',HI=f'{hi:+.3f}',CLAIM=claim,RESULTS=results,ROUTE=route,FIG=fig,MECHANISM=mech,COST=cost)
    quality=load(base/'data_quality.json')
    vals.update(ACCOUNTS=quality['accounts'],POSTS=quality['posts'],PAGES=quality['pages'],FRAGS=quality['fragments'])
    template=(ROOT/'manuscript/v5_en.tex.in').read_text();content=re.sub(r'@([A-Z]+)@',lambda m:str(vals[m[1]]),template)
    p=dest/'manuscript_en.tex';p.write_text(content);render_tex(p);return p.with_suffix('.pdf')
if __name__=='__main__':
    for split in sys.argv[1:]:print(build(split))
