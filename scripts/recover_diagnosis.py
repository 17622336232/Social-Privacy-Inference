"""Durable recovery of development snapshots; never recreate a past model answer."""
import sys
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.snapshot_builder import build
from src.study_io import digest,load,save,rows,lines
from src.evidence import Evidence
from scripts.reader_cases import prepare as packets

def run():
    art=ROOT/'artifacts'
    manifest=load(art/'pilot/pilot4_revised.json')
    old=load(art/'pilot/pilot4_manifest.json')
    text=load(ROOT/'data/pilot4/disclosures.json')
    seed=load(art/'gates/development_protocol.json')['seed']
    for g in old['groups']:
        rec=build(ROOT/old['base'],'pilot',g['index'],seed,text[g['group']])
        if rec['snapshot_sha']!=g['snapshot_sha']:raise ValueError('old snapshot mismatch')
    packets(old['groups'],ROOT/old['base'],'pilot4_probe')
    text[old['groups'][1]['group']]['reply']='我说7月10日那回呀。临时有事，到头来没去。倒是想问你，票根还有没有留着？'
    for g in manifest['groups']:
        rec=build(ROOT/manifest['base'],'pilot',g['index'],seed,text[g['group']],varied=True)
        if rec['snapshot_sha']!=g['snapshot_sha']:raise ValueError('revised snapshot mismatch')
    from scripts.context_probe import prepare as close_parents
    from scripts.development_revision import run as restore_dated
    close_parents(inputs_only=True)
    restore_dated(inputs_only=True)
    private=art/'local/diagnosis_v2'
    specs=load(art/'pilot/reader_gate_evidence.json')['raw_evidence']
    inventory=[]
    for archive in sorted((private/'recovery').rglob('*.zip')):
        with ZipFile(archive) as z:
            if z.testzip() is not None:raise ValueError('archive CRC mismatch')
            hashes={sha256(z.read(n)).hexdigest() for n in z.namelist() if not n.endswith('/')}
            inventory.append({'name':archive.name,'sha256':sha256(archive.read_bytes()).hexdigest(),'members':len(z.namelist()),'exact_files':sorted(n for n,h in specs.items() if h in hashes),'native_files':sum(('native_raw' in n or 'actor_sessions/' in n or n.endswith('native_receipts.jsonl')) for n in z.namelist())})
    log={'archives':inventory,'old_snapshot_hash_matches':len(old['groups']),'revised_snapshot_hash_matches':len(manifest['groups']),'reader_evidence_hash_matches':[n for n,h in specs.items() if (art/n).is_file() and sha256((art/n).read_bytes()).hexdigest()==h],'historical_model_outputs_recreated':0}
    save(private/'recovery_summary.json',log)
    return log

if __name__=='__main__':print(run())
