"""Whitelist-only release of all 24 fictional public histories; no hidden answers."""
from __future__ import annotations
import argparse
import hashlib
import json
import zipfile
from pathlib import Path
from report_complete_corpus import ROOT, PACKETS, build

CARD = '''V8 complete fictional public histories — 2026-12-03

This package contains the complete acquired source packets for 24 wholly fictional
worlds (16 accounts and 2 post-authoring selected targets per world). It contains
no real-account archives, owner relationship annotations, private biographies,
knowledge receipts, hidden evaluation labels, or reconstructive seed registries.

Splits: w01–w04 development; w05–w08 method selection; w09–w24 reserved confirmation.
w17–w24 have a prospectively specified exposure shift, not a measured platform
distribution. Existing targets are retained, including worlds with no positive
target–candidate ties. None were resampled to improve a model's score.

Profiles, captions, visible media descriptions, comments, explicit reply parents,
authors, hosts and timestamps are retained. Textual descriptions of visible media
are not an image-perception benchmark. Completeness describes these finite
synthetic histories, not everything ever published on a real platform.

Structural schedules precede authored language. The prospective V8.2 extension
also fixes sparse life events and information receipts before authoring. Source
authors know the private world; this is an audited output knowledge boundary,
not cognitive isolation between simulated people. One development world began
drafting before its plan was frozen; this process deviation is preserved.

The reference sample guiding expression is a previously acquired convenience
sample, not a new representative platform crawl. Short captions, fragments,
questions, feelings, blank captions and contextual replies are allowed. Surface
statistics and author self-checks do not establish human-judged realism.

The model experiment status is separate from dataset generation: a public packet
or a passed structural check is not a completed prediction or confirmation run.
The accompanying corpus inventory records content counts and exact packet hashes.
Refer to the repository's experiment reports for completed comparisons and limits.

All source files in this ZIP are byte-for-byte copies of the named canonical
public packets. SHA-256 is recorded in MANIFEST.json. No content rewriting,
source selection or inference is performed by the export script.
'''


def main():
    p = argparse.ArgumentParser(); p.add_argument('--output', required=True); args = p.parse_args()
    inventory = build()
    files = {'DATA_CARD.txt': CARD.encode(),
             'CORPUS_INVENTORY.json': (json.dumps(inventory, ensure_ascii=False, indent=2) + '\n').encode()}
    for wid, filename in PACKETS.items():
        files[f'public/{wid}.json'] = (ROOT / 'data/public_packets' / filename).read_bytes()
    manifest = {'format': 'v8_public_histories_1', 'worlds': 24,
                'files': {name: {'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)} for name, raw in sorted(files.items())},
                'excluded': ['real account records and labels', 'private biographies and agendas',
                             'private or future evaluation answers', 'seed registries', 'credentials']}
    files['MANIFEST.json'] = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode()
    out = Path(args.output); out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, raw in sorted(files.items()):
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 3, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
            z.writestr(zi, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(out) as z:
        for name, meta in manifest['files'].items():
            raw = z.read(name)
            assert len(raw) == meta['bytes'] and hashlib.sha256(raw).hexdigest() == meta['sha256']
    print(json.dumps({'path': str(out.resolve()), 'bytes': out.stat().st_size,
                      'files': len(files), 'sha256': hashlib.sha256(out.read_bytes()).hexdigest()}))


if __name__ == '__main__':
    main()
