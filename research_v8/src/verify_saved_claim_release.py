"""Verify a hash manifest and exactly rescore a released saved anonymous audit."""
import argparse
import contextlib
import hashlib
import io
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
import claim_audit_io

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('release_dir');a=p.parse_args();root=Path(a.release_dir)
    manifest=json.loads((root/'manifest.json').read_text())
    for name,meta in manifest['files'].items():
        raw=(root/name).read_bytes()
        assert len(raw)==meta['bytes'] and hashlib.sha256(raw).hexdigest()==meta['sha256'],name
    with tempfile.TemporaryDirectory() as td:
        out=Path(td)/'scores.json'
        with contextlib.redirect_stdout(io.StringIO()):
            claim_audit_io.score(SimpleNamespace(input=str(root/'audit/audit.input.json'),
                mapping=str(root/'audit/released_method_mapping.json'),audit=str(root/'audit/audit.json'),output=str(out)))
        expected=json.loads((root/'audit/scores.json').read_text())
        assert json.loads(out.read_text())==expected
    print(json.dumps({'world_id':manifest['world_id'],'verified_files':len(manifest['files']),
        'profile_arms':len(expected['arms']),'result':'exact_saved_judgment_rescore'}))
