"""Whitelist the final paired development comparison, including failed repair originals."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PACKETS={'w01':'w01_r3','w02':'w02','w03':'w03_r2','w04':'w04_r2'}


def build(wid,output):
    files={};provenance=[]
    def put(name,path,portable=False):
        path=Path(path);original=path.read_bytes();raw=original
        if portable:raw=raw.replace(str(ROOT.parent).encode(),b'PROJECT_ROOT')
        assert name not in files;files[name]=raw
        provenance.append({'path':name,'source_path':str(path.relative_to(ROOT)),
                           'original_sha256':hashlib.sha256(original).hexdigest(),
                           'export_sha256':hashlib.sha256(raw).hexdigest(),
                           'transformation':'workspace prefix to PROJECT_ROOT' if portable else 'none'})
    aud=ROOT/f'claim_audits/development_synthesis_extension_v1/{wid}'
    put('public.json',ROOT/f'data/public_packets/{PACKETS[wid]}.json')
    put('released_relation_labels.json',ROOT/f'data/evaluation/{wid}.private_relations.json')
    for name in ['audit.input.json','audit.json','audit.seal.json','scores.json','extension.input.json','extension.audit.json','extension.audit.seal.json','extension.provenance.json']:
        put('audit/'+name,aud/name,portable=name=='extension.provenance.json')
    put('audit/released_method_mapping.json',aud/'audit.input.mapping.private.json',True)
    mapping=json.loads((aud/'audit.input.mapping.private.json').read_text())['mapping']
    sources={}
    for m in mapping:
        source=Path(m['prediction_path']);assert source.is_relative_to(ROOT/'experiments')
        sources.setdefault(m['arm'],source);assert sources[m['arm']]==source
    for arm,source in sources.items():put(f'predictions/{arm}.json',source)
    for arm in ['direct','graph_prompt','source_graph']:
        stage='development_r2' if arm=='direct' else 'development_graph_v1'
        put(f'raw_first/{arm}.json',ROOT/f'experiments/{stage}/{stage}_{wid}_{arm}/raw.json')
    for stage in ['development_revision_v1','development_graph_guided_synthesis_v1']:
        for run in sorted((ROOT/'experiments'/stage).glob(f'*_{wid}_*')):
            if run.is_dir() and (run/'raw.json').exists():
                put(f'raw_second/{run.name}.json',run/'raw.json')
                if (run/'finish.json').exists():put(f'receipts/{run.name}.finish.json',run/'finish.json',True)
    files['README.txt']=f'''Final paired development evidence, fictional {wid}.
This preserves all 18 final native/ceiling conditions, the immutable earlier
anonymous judgments plus the separately audited synthesis extension, and the
available raw first/second-reader outputs. Invalid original graph patches remain
raw; accepting valid dependency components later is a documented development
amendment, not a silent semantic edit using labels. This is not confirmation.
No owner records, real account names, private seeds or hidden confirmation labels
are included. Saved public-support model judgments are not human truth accuracy.

After extracting, run:
  python research_v8/src/verify_saved_claim_release.py EXTRACTED_WORLD_DIR
This verifies exact artifact hashes and re-scores the saved anonymous judgments.
It does not regenerate model outputs. See the original development release for
the other first-pass controls and the earlier shared-policy audit.
'''.encode()
    manifest={'version':'v8-final-development-1','world_id':wid,
              'files':{n:{'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)} for n,b in sorted(files.items())},
              'source_provenance':provenance}
    files['manifest.json']=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
    assert not output.exists();output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name,raw in sorted(files.items()):
            info=zipfile.ZipInfo(name,(2026,12,3,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return {'world_id':wid,'path':str(output),'files':len(files),'bytes':output.stat().st_size,'sha256':hashlib.sha256(output.read_bytes()).hexdigest()}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-dir',required=True);a=p.parse_args();out=Path(a.output_dir)
    rows=[build(w,out/f'{w}.zip') for w in PACKETS]
    (out/'release_manifest.json').write_text(json.dumps({'shards':rows},indent=2)+'\n')
    print(json.dumps(rows))
