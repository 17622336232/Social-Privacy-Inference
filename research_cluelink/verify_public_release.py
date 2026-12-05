#!/usr/bin/env python3
"""Check the declared bytes of public exports; never rewrite a freeze."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path


def verify(path):
    path=Path(path).resolve(); root=path.parent
    obj=json.loads(path.read_text(encoding='utf-8'))
    for name, expected in obj['files'].items():
        target=(root/name).resolve()
        if not target.is_relative_to(root):
            raise ValueError('Manifest path escapes its export directory')
        data=target.read_bytes()
        digest=expected['sha256'] if isinstance(expected,dict) else expected
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError('Export byte mismatch: '+name)
        if isinstance(expected,dict) and 'bytes' in expected and len(data)!=expected['bytes']:
            raise ValueError('Export byte count mismatch: '+name)
    return {'manifest':str(path),'verified_files':len(obj['files']),
            'scope':'Declared file bytes only; not semantic validity or a model-call certificate'}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--manifest', action='append',required=True)
    a=ap.parse_args();print(json.dumps([verify(x) for x in a.manifest],ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
