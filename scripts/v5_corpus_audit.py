"""Audit group independence, repeated surface forms and known-proof vs distractor text."""
from collections import Counter,defaultdict
import csv
from io import StringIO
import re
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.v5_trials import BASE
from src.study_io import load,put,save
PAPER=ROOT/'artifacts/paper/v5'
def emit(p,rows):
    if rows:
        f=StringIO();c=csv.DictWriter(f,fieldnames=list(rows[0]));c.writeheader();c.writerows(rows);put(p,f.getvalue())
def audit(splits):
    seen={};text_groups=defaultdict(set);items=[];identities=defaultdict(set);groups=[]
    for s in splits:
        for file in sorted((BASE/s/'public').glob('*.json')):
            w=load(file);g=w['group'];gold=load(BASE/s/'gold'/file.name)
            if g in seen:raise ValueError('group reused across splits')
            seen[g]=s
            pages=w['pages'];authors={p['author'] for p in pages.values()}
            for a in authors:identities[a].add((s,g))
            fproof={z for q in gold['facts'] for v in q['supports'] for z in v}
            edges={(p['author'],f['author']) for p in pages.values() for f in p['fragments'] if f['author']!=p['author']}
            alias=re.compile('|'.join(re.escape(n) for n in sorted(authors,key=len,reverse=True)))
            for p in pages.values():
                for f in p['fragments']:
                    text=f['text'];norm=alias.sub('{NAME}',re.sub(r'\d+','{N}',text))
                    cat='account_index' if p['kind']!='post' else 'post_body' if not f.get('parent') else 'comment_reply'
                    items.append((s,g,cat,f['id'] in fproof,text,norm));text_groups[text].add(g)
            groups.append(dict(split=s,group=g,authors=len(authors),interaction_edges=len(edges),directed_author_density=len(edges)/(len(authors)*(len(authors)-1)),group_source=gold['distribution']))
    aggregate=[]
    for s in splits:
        for cat in ('account_index','post_body','comment_reply'):
            for pf in (False,True):
                r=[e for e in items if e[0]==s and e[2]==cat and e[3]==pf]
                if not r:continue
                C=Counter(x[4] for x in r);N=Counter(x[5] for x in r)
                aggregate.append(dict(split=s,kind=cat,in_constructor_witness=pf,fragments=len(r),distinct_texts=len(C),distinct_after_name_number_normalization=len(N),largest_exact_frequency=max(C.values()),
                                occurrences_with_exact_text_in_another_group=sum(len(text_groups[x[4]])>1 for x in r),repeated_cross_group_fraction=sum(len(text_groups[x[4]])>1 for x in r)/len(r)))
    report=dict(groups=len(seen),distinct_public_author_strings=len(identities),author_strings_spanning_multiple_groups=sum(len(gs)>1 for gs in identities.values()),
                split_counts={s:sum(t==s for t in seen.values()) for s in splits},comment='Public display-string overlap is a dataset check; account identity is namespaced by group. Occurrence, template and real-world validity are different questions. Both naturalistic and controlled synthetic data use the same authored generation grammar.')
    emit(PAPER/'corpus_surface_by_role.csv',aggregate);emit(PAPER/'corpus_structure_by_group.csv',groups);save(PAPER/'corpus_independence.json',report);return report
if __name__=='__main__':print(audit(sys.argv[1:] or ['train','dev','dev2','test']))
