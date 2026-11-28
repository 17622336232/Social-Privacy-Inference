"""Create three private, checksum-indexed archives and a separate Chinese report."""
import argparse,hashlib,json,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from scripts.paired_diagnosis import WORK,ART
from src.study_tasks import RUN
from src.study_io import load,rows
from scripts.diagnosis_pipeline import verify_public
from scripts.diagnosis_pdf import render

def tree(base,suffix=None):
    if not base.exists():return set()
    return {p for p in base.rglob('*') if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts and (not suffix or p.suffix in suffix)}
def archive(dest,files,extra):
    inventory={}
    with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        def entry(name,b):
            t=zipfile.ZipInfo(name,(2026,11,28,0,0,0));t.compress_type=zipfile.ZIP_DEFLATED;t.external_attr=(0o100755 if name.endswith('.sh') else 0o100644)<<16
            z.writestr(t,b);inventory[name]=hashlib.sha256(b).hexdigest()
        for p in sorted(files):
            if p.is_symlink() or not p.is_relative_to(ROOT):raise ValueError('unexpected release path')
            entry(p.relative_to(ROOT).as_posix(),p.read_bytes())
        for name,val in sorted(extra.items()):entry(name,val if isinstance(val,bytes) else val.encode())
        manifest=''.join(v+'  '+k+'\n' for k,v in sorted(inventory.items()))
        entry('RELEASE_SHA256SUMS',manifest.encode())
    with zipfile.ZipFile(dest) as z:
        if z.testzip():raise ValueError('zip CRC')
    return {'name':dest.name,'bytes':dest.stat().st_size,'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'members':len(inventory)}
def create(out):
    verify_public();out.mkdir(parents=True,exist_ok=True)
    prefix='Social_Privacy_Diagnosis_v2'
    pdf=out/(prefix+'_Conclusions_ZH.pdf');render(pdf)
    lic="""# Data provenance and scope
All new targets in the controlled vignettes and navigable worlds are invented. This release is a development release. No independent test set or real-person social-media snapshot is included.
SynthPAI is provided by Robin Staab and collaborators, 'A Synthetic Dataset for Personal Attribute Inference'. The external database is licensed CC-BY-NC-SA-4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/). Source: https://huggingface.co/datasets/RobinSta/SynthPAI/tree/b572595f543a51db789caddbb81a9fc4edc6c32f . Four conversations were selected by pre-registered SHA-256 ordering, displayed with pseudonymous author IDs and capped visible reply depth/length for this study; the archive retains the exact original source for independent sample verification. Derived external samples are distributed under the same noncommercial share-alike terms. External conversations carry semantic-consensus labels only. See data_registry.json for historical auxiliary datasets.
All study splits in this release are developmental. Hidden answers, inputs shown to models, semantic disagreements, rejected cases and raw receipts are distinct files. Keep this archive out of the public repository.
"""
    data=tree(ART/'generated')|tree(ROOT/'data')|{ROOT/'data_registry.json',ART/'data/synthpai/synthpai.jsonl',ART/'worlds/split_manifest.json',ART/'pilot/pilot4_manifest.json',ART/'pilot/pilot4_revised.json'}|tree(ART/'gates/versions/diagnosis_v2')
    for k in ('authoring','visible','controls_visible'):data|=tree(WORK/k)
    for k in ('pilot4_probe','pilot4_parent','pilot4_dated'):
        data.update(ART/'local'/k/p for p in ('public.jsonl','evaluator.jsonl'))
    for k in ('natural_sampling','quality_all','quality_checked','semantic_rows','controls_scored','truth_consistency','proof_boundaries'):
        data.add(WORK/(k+'.json'))
    qa=load(WORK/'alignment_tickets.json');ct=load(WORK/'control_tickets.json')
    for coll in (qa,ct):
        for m in ('qa1','qa2'):
            for t in coll[m].values():data.update(RUN/t/name for name in ['control.json','input.txt','raw.txt','trace.jsonl'])
    paper=tree(ART/'paper/diagnosis_v2')|tree(WORK/'figures')|{ART/'final_report.md',ROOT/'PROGRESS.md',ART/'gates/formal_launch_review.json'}
    public=tree(ROOT/'src',{'.py'})|tree(ROOT/'scripts',{'.py'})|tree(ROOT/'data')|{ROOT/k for k in ['README.md','CODEX_TASK.md','requirements.txt','example_config.yaml','data_registry.json','PROGRESS.md']}
    for key in ['pilot','worlds','gates','paper','external']:
        public|=tree(ART/key,{'.csv','.tex','.md','.json','.jsonl','.sha256',''})
    public|={ART/name for name in ['final_report.md','status.json','reproduce.sh','authorization_ledger.json','new_protocol_smoke_report.json','model_inventory.json','data/manifest.json']}
    priv=tree(WORK)-tree(WORK/'private_helpers')
    priv|={RUN/'index.json'}
    for receipt in rows(WORK/'new_receipts.jsonl'):
        for name in receipt['files']:priv.add(RUN/receipt['ticket']/name)
    # phase prepare on this bundle can also regenerate the exact old fixture. All registered inputs for the present study are included.
    items=[archive(out/(prefix+'_Paper_Results.zip'),paper,{'Research_Conclusions_ZH.pdf':pdf.read_bytes(),'PAPER_GUIDE.md':'Tables are based on sealed development records. systems.csv and access_curve.csv use four original worlds. alignment.csv reports the separately generated mechanism and empirical synthetic distributions. paired_* and matched_coverage give group-level uncertainty and coverage. Unresolved rows remain in the denominators. No independent test was run.\n'}),
           archive(out/(prefix+'_Synthetic_Data.zip'),data,{'DATA_SOURCES.md':lic,'SPLITS.json':json.dumps({'navigation':'four retained development worlds; eight fixture definitions recoverable from separate historical manifest','mechanism':['M0','M1','M2','M3'],'empirical_synthetic':['N0','N1','N2','N3'],'repair_controls':['R0','R1'],'independent_test':[]},indent=2)}),
           archive(out/(prefix+'_Reproduction.zip'),public|priv|data,{'DATA_SOURCES.md':lic,'START_HERE.md':'# Offline development replay\nRun `python scripts/run_pipeline.py --phase all --resume --offline` from this directory, then `python scripts/run_pipeline.py --phase verify --resume --offline`. To check inputs before replay: `sha256sum -c RELEASE_SHA256SUMS`. Formal test is denied by the scientific gate (exit 3). No subscription or network request is made for a sealed offline replay. Study receipts are indexed by artifacts/local/diagnosis_v2/new_receipts.jsonl and actor_sessions/index.json. The full frozen synthetic conditions, separate program and model QA and all disputes remain in the archive. See README.md for software and packaging.\n'})]
    items.append({'name':pdf.name,'bytes':pdf.stat().st_size,'sha256':hashlib.sha256(pdf.read_bytes()).hexdigest()})
    (out/'private_release.json').write_text(json.dumps(items,indent=2));return items
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--output',type=Path,default=ROOT.parent/'private-delivery-v2')
    print(json.dumps(create(a.parse_args().output.resolve()),indent=2))
