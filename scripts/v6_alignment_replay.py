"""Diagnose the time-coordinate repair on cached development extractions only."""
import csv
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.v5_corpus_audit import emit
from scripts.v6_alignment_study import metric, PAPER, STORE
from src.study_io import load, save
from src.v6_time_constraints import compare, infer, slot_parts


def assertions():
    a={'status':'actual','coordinates':{'day':'5月2日','venue':'虚构工坊','series':'手作','slot':'第一轮'}}
    def b(slot):
        return dict(a,coordinates=dict(a['coordinates'],slot=slot))
    assert compare(a,b('上午第一轮'))==3
    assert compare(a,b('上午第二轮')) is None
    assert compare(b('上午第一轮'),b('晚上第一轮')) is None
    assert compare(a,b('上午'))==0
    assert slot_parts('头一轮')=={'round':1}


def review():
    assertions()
    table=(STORE/'alignment_scored_rows.csv')
    if not table.exists():
        return {'waiting':'complete initial model and reference receipts'}
    with table.open() as f:
        previous=list(csv.DictReader(f))
    new={}
    for dir in sorted((STORE/'mechanism/extract').glob('batch_*')):
        if not (dir/'receipt.json').exists():
            raise ValueError('an extraction has not been sealed')
        p=load(dir/'request.json')
        raw={x['group']:x for x in load(dir/'answer.json')['groups']}
        for packet in p['groups']:
            g=packet['group']
            new[g]=infer(packet,raw[g])
    audit=[]
    for kind in ('pairs','roles'):
        rows=[r for r in previous if r['kind']==kind and r['arm']=='global_constraint']
        versions={'frozen':[dict(r) for r in rows],
                  'partial_time':[dict(r,prediction=new[r['group']][kind][int(r['index'])]) for r in rows]}
        for name,subset in versions.items():
            for ref in ('construction','reference','agreement'):
                judged=[r for r in subset if ref!='agreement' or r['construction']==r['reference']]
                audit.append(dict(version=name,scope='same dev material and same original extraction; retrospective',
                                  reference=ref,kind=kind,**metric(judged,kind,'construction' if ref=='agreement' else ref,ref)))
    emit(PAPER/'alignment_time_debug_replay.csv',audit)
    return {'cases':len(new),'checked_rules':5,'scope':'retrospective'}
if __name__=='__main__':
    print(review())
