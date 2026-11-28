"""Record stage- and candidate-scoped outcomes without terminating unrelated work."""
from pathlib import Path
from scripts.v5_trials import BASE,REG
from src.study_io import load,save
ROOT=Path(__file__).resolve().parents[1]
def observe(stages):
    out=[];training=ROOT/'artifacts/paper/v5/source/training.json'
    if training.exists():
        r=load(training)
        for candidate,mean in r['validation_means'].items():
            if candidate=='cover':continue
            if mean<=r['validation_means']['cover']:
                out.append(dict(scope='training-family candidate',candidate=candidate,status='CANDIDATE_FAILED',metric='mean witnesses at six pages',
                                observed=mean,comparison=r['validation_means']['cover'],evidence=str(training.relative_to(ROOT)),next='Retain weights and inspect independent source transfer.'))
    for split,v in stages.items():
        folders=BASE/split/'reports'
        for p in folders.glob('*'):
            if p.is_dir() and len(list(p.glob('*.json')))==v['groups']:
                out.append(dict(scope='individual experimental arm',split=split,arm=p.name,status='EXPERIMENT_COMPLETE',next='Validate all reported claims against the sealed reference.'))
        if v.get('trials',{}).get('status')=='complete':
            out.append(dict(scope='prediction batch',split=split,status='BATCH_COMPLETE',next='Blind scoring and independent statistical comparison.'))
        if v.get('scoring',{}).get('kind')=='scored' and split.startswith('test'):
            out.append(dict(scope='formal open-report comparison',split=split,status='FORMAL_TEST_COMPLETE',next='Finish fixed-material and prefix results, then evaluate whether another distinct route is warranted.'))
    for p in sorted(REG.glob('freeze*.json')):
        out.append(dict(scope='development version',status='DEVELOPMENT_COMPLETE',evidence=str(p.relative_to(ROOT)),next='Run the independently generated formal cohort.'))
    return out
