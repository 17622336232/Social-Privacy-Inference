"""Release completed fictional selection evidence in small independently verifiable shards."""
from __future__ import annotations
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORLDS = [f'w{i:02d}' for i in range(5, 9)]


def sha(b): return hashlib.sha256(b).hexdigest()


def build(wid, output):
    files, provenance = {}, []
    def put(name, path, portable=False):
        original = Path(path).read_bytes(); raw = original
        if portable: raw = raw.replace(str(ROOT.parent).encode(), b'PROJECT_ROOT')
        assert name not in files
        files[name] = raw
        provenance.append({'path': name, 'source_path': str(Path(path).relative_to(ROOT)),
                           'original_sha256': sha(original), 'export_sha256': sha(raw),
                           'transformation': 'absolute workspace prefix to PROJECT_ROOT' if portable else 'none'})
    put('public.json', ROOT / f'data/public_packets/{wid}.json')
    put('public_reference.json', ROOT / f'annotations/v82_selection/{wid}/public_reference.json')
    put('public_reference.seal.json', ROOT / f'annotations/v82_selection/{wid}/public_reference.seal.json')
    put('released_relation_labels.json', ROOT / f'data/evaluation/{wid}.private_relations.json')
    for arm in ['direct','graph_prompt','source_graph','direct_refinement','graph_refinement','graph_synthesis']:
        stage = 'v82_selection_first' if arm in ['direct','graph_prompt','source_graph'] else 'v82_selection_second'
        run = ROOT / f'experiments/{stage}/{stage}_{wid}_{arm}'
        put(f'raw/{arm}.json', run / 'raw.json')
        put(f'receipts/{arm}.finish.json', run / 'finish.json', True)
        fit = ROOT / f'experiments/development_final_calibration_v1/fits/{arm}__score_only.fit.json'
        put(f'calibration/{arm}.json', fit, True)
    audit = ROOT / f'claim_audits/v82_selection/{wid}'
    definitions = json.loads((audit / 'predictions.private.json').read_text())['predictions']
    output_mapping = []
    for e in definitions:
        name = f'predictions/{e["arm"]}.json'; put(name, Path(e['path']))
        output_mapping.append({'arm': e['arm'], 'path': name})
    files['predictions.json'] = (json.dumps({'predictions': output_mapping}, ensure_ascii=False, indent=2)+'\n').encode()
    for name in ['audit.input.json','audit.json','audit.seal.json','scores.json','configured_execution_receipt.json']:
        put('audit/'+name, audit/name)
    put('audit/released_method_mapping.json', audit/'audit.input.mapping.private.json', True)
    whole = json.loads((ROOT/'reports/V82_SELECTION_RESULTS.json').read_text())
    files['expected_relations.json'] = (json.dumps(whole['worlds'][wid]['relations'], indent=2)+'\n').encode()
    files['README.txt'] = f'''Completed fictional method-selection evidence: {wid}

All accounts and records here are fictional. The relation labels are released
only after the selection experiment is complete. No confirmation labels, private
seeds, author biographies, real records or owner labels are included.

All six pipeline outputs, common-policy variants, fixed-graph diagnostics,
public references and the sealed method-anonymous public-support model audit are
preserved. Saved judgments are not human truth. Possible claims remain excluded
under the registered scoring rule. The method mapping was hidden from auditors
and is released here after sealing. Its absolute workspace prefix, and those of
execution receipts/calibrators, are replaced with PROJECT_ROOT; all numerical
and semantic values are unchanged. Manifest records original/export hashes.

The main profile candidates are the 16 declared native/ceiling variants; seven
ablations are diagnostic only. Raw relation outcomes retain every pair, including
all-negative worlds. A missing method cannot be silently omitted from reporting.

After extracting this world shard, run from the repository root:
    python research_v8/src/score_released_selection.py EXTRACTED_WORLD_DIR

This re-scores saved judgments and raw predictions, not fresh model generation.
'''.encode()
    forbidden = ['v.douyin.com/', 'douyin.com/user/', 'owner_relation_labels']
    assert not [(name, term) for name, raw in files.items() for term in forbidden if term.encode() in raw], 'Public content scan failed'
    manifest = {'version': 'v82-selection-evidence-1', 'world_id': wid,
                'files': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in sorted(files.items())},
                'source_provenance': provenance,
                'scope': 'Wholly fictional completed selection; no hidden confirmation answers or real-account information.'}
    files['manifest.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2)+'\n').encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    assert not output.exists(), 'Do not silently replace a released evidence shard'
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name, raw in sorted(files.items()):
            zi = zipfile.ZipInfo(name, date_time=(2026,12,3,0,0,0)); zi.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(zi, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return {'world_id': wid, 'path': str(output), 'files': len(files), 'bytes': output.stat().st_size, 'sha256': sha(output.read_bytes())}


if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output-dir',required=True); a=p.parse_args()
    out=Path(a.output_dir)
    rows=[build(w,out/f'{w}.zip') for w in WORLDS]
    (out/'release_manifest.json').write_text(json.dumps({'shards':rows},indent=2)+'\n')
    print(json.dumps(rows))
