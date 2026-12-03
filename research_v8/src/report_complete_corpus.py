"""Inventory sealed public histories without fitting, relabeling, or rewriting them."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKETS = {f'w{i:02d}': f'w{i:02d}.json' for i in range(1, 25)}
PACKETS.update(w01='w01_r3.json', w03='w03_r2.json', w04='w04_r2.json')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def surface(texts):
    n = len(texts)
    return {
        'count': n,
        'median_chars': statistics.median(map(len, texts)) if texts else None,
        'blank_fraction': sum(not s.strip() for s in texts) / n if n else None,
        'hashtag_fraction': sum('#' in s for s in texts) / n if n else None,
        'bracket_emoji_fraction': sum(bool(re.search(r'\[[^\]]{1,12}\]', s)) for s in texts) / n if n else None,
        'first_person_fraction': sum('我' in s for s in texts) / n if n else None,
        'exact_unique_fraction': len(set(texts)) / n if n else None,
    }


def build():
    worlds = []
    captions, comments = [], []
    all_ids = set()
    for wid, filename in PACKETS.items():
        path = ROOT / 'data/public_packets' / filename
        packet = json.loads(path.read_text())
        assert packet['world_id'] == wid
        sources = packet['sources']
        ids = {s['id'] for s in sources}
        assert len(ids) == len(sources)
        actors = {a['id'] for a in packet['actors']}
        assert len(actors) == 16 and len(packet['targets']) == 2
        assert all(s['author_id'] in actors and s['host_id'] in actors for s in sources)
        counts = Counter(s['kind'] for s in sources)
        ct = [s.get('text', '') for s in sources if s['kind'] == 'post']
        cm = [s.get('text', '') for s in sources if s['kind'] == 'comment']
        captions.extend(ct); comments.extend(cm)
        phase = 'development' if int(wid[1:]) <= 4 else 'selection' if int(wid[1:]) <= 8 else 'reserved_confirmation'
        worlds.append({'world_id': wid, 'phase': phase,
                       'packet_path': str(path.relative_to(ROOT)), 'packet_sha256': sha(path),
                       'actors': len(actors), 'targets': packet['targets'], 'sources': len(sources),
                       'source_kinds': dict(counts), 'caption_surface': surface(ct),
                       'comment_surface': surface(cm)})
        all_ids.update((wid, sid) for sid in ids)
    totals = {k: sum(w['source_kinds'].get(k, 0) for w in worlds)
              for k in sorted({k for w in worlds for k in w['source_kinds']})}
    return {'worlds': worlds, 'total_worlds': len(worlds), 'total_fictional_actors': sum(w['actors'] for w in worlds),
            'total_targets': sum(len(w['targets']) for w in worlds), 'total_sources': len(all_ids),
            'total_source_kinds': totals, 'caption_surface': surface(captions), 'comment_surface': surface(comments),
            'scope': 'All scheduled histories in the named final public packets. No source filtering or text rewriting is performed by this inventory. Finite synthetic archives, not a claim to full real-platform histories.',
            'validation_boundaries': ['Structural and author self-checks do not establish natural-language realism.',
                                      'Reference annotation, private alignment, prediction and confirmation statuses must be read from their separate receipts.',
                                      'Surface frequencies describe this corpus, not the Douyin population.',
                                      'No real owner labels, real account records, latent biographies or private seeds are included.']}


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--output', required=True); args = p.parse_args()
    out = Path(args.output); assert not out.exists(), 'Preserve prior reports; choose a new version.'
    result = build(); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ['total_worlds', 'total_fictional_actors', 'total_targets', 'total_sources', 'total_source_kinds']}, ensure_ascii=False))
