"""Deterministic verification/rescoring of a released V8.2 selection world."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from contextlib import redirect_stdout
import io
import claim_audit_io
from evaluation_metrics import match_relations, relation_metrics
from fit_relation_calibration import score_row


def main():
    p=argparse.ArgumentParser();p.add_argument('release_dir');a=p.parse_args();root=Path(a.release_dir)
    read=lambda path: json.loads(Path(path).read_text())
    manifest=read(root/'manifest.json')
    for name,meta in manifest['files'].items():
        raw=(root/name).read_bytes()
        assert len(raw)==meta['bytes'] and hashlib.sha256(raw).hexdigest()==meta['sha256'], name
    truth=read(root/'released_relation_labels.json');expected=read(root/'expected_relations.json')
    for arm,want in expected.items():
        pred=read(root/f'raw/{arm}.json');raw=match_relations(pred,truth)
        assert raw['relationship']==want['raw'], arm
        fit=read(root/f'calibration/{arm}.json')
        rows=[{**row,'model_score':row['score'],'features':{}} for row in raw['pairs']]
        for row in rows:row['score']=score_row(row,fit)
        assert relation_metrics(rows,fit['deployment_threshold'])==want['development_calibrated'], arm
    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)/'scores.json'
        with redirect_stdout(io.StringIO()):
            claim_audit_io.score(SimpleNamespace(input=str(root/'audit/audit.input.json'),
                mapping=str(root/'audit/released_method_mapping.json'),audit=str(root/'audit/audit.json'),output=str(out)))
        assert read(out)==read(root/'audit/scores.json'), 'Saved judgment scoring mismatch'
    print(json.dumps({'world_id':manifest['world_id'],'verified_files':len(manifest['files']),
        'raw_and_calibrated_relation_arms':len(expected),'profile_arms':len(read(root/'audit/scores.json')['arms']),
        'result':'exact_saved_judgment_rescore','scope':'Not new model generation or human validation.'}))


if __name__=='__main__':main()
