#!/usr/bin/env python3
"""Package the static reader using only the supplied public.json."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    base = Path(__file__).resolve().parent
    parser.add_argument('--source', type=Path, default=base / 'dist' / 'public.json')
    parser.add_argument('--dist', type=Path, default=base / 'built')
    args = parser.parse_args()
    source = args.source.resolve()
    dist = args.dist.resolve()
    dist.mkdir(parents=True, exist_ok=True)
    raw = source.read_bytes()
    data = json.loads(raw)
    profiles = {p['person_id']: p for p in data['profiles']}
    records = {r['id']: r for r in data['records']}
    assert len(profiles) == len(data['profiles']), 'Duplicate person ID'
    assert len(records) == len(data['records']), 'Duplicate record ID'
    roots = [r for r in records.values() if r['reply_to'] is None]
    for record in records.values():
        assert record['author_id'] in profiles and record['host_id'] in profiles
        seen = set()
        current = record
        while current['reply_to']:
            assert current['id'] not in seen, 'Reply cycle'
            seen.add(current['id'])
            current = records[current['reply_to']]
            assert current['host_id'] == record['host_id'], 'Cross-host parent'
    target = dist / 'public.json'
    if source != target:
        shutil.copyfile(source, target)
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    for before, after in [('&', '\\u0026'), ('<', '\\u003c'), ('>', '\\u003e'), ('\u2028', '\\u2028'), ('\u2029', '\\u2029')]:
        payload = payload.replace(before, after)
    data_js = '/* Generated exclusively from public.json; text values are preserved. */\nwindow.SOCIAL_DATA = ' + payload + ';\n'
    (dist / 'data.js').write_text(data_js, encoding='utf-8')
    template_path = Path(__file__).resolve().parent / 'dist' / 'index.html'
    offline = template_path.read_text(encoding='utf-8')
    for token, value in [('{{PEOPLE}}', len(profiles)), ('{{POSTS}}', len(roots)), ('{{COMMENTS}}', len(records)-len(roots))]:
        offline = offline.replace(token, str(value))
    if dist != template_path.parent:
        (dist / 'index.html').write_text(offline, encoding='utf-8')
        for filename in ['styles.css', 'app.js', 'reader-core.js']:
            shutil.copyfile(template_path.parent / filename, dist / filename)
    css = (dist / 'styles.css').read_text(encoding='utf-8')
    assert '</style' not in css.lower()
    offline = offline.replace('<link rel="stylesheet" href="styles.css">', '<style>\n' + css + '\n</style>')
    for filename in ['data.js', 'reader-core.js', 'app.js']:
        code = (dist / filename).read_text(encoding='utf-8')
        assert '</script' not in code.lower()
        offline = offline.replace('<script src="' + filename + '" defer></script>', '<script>\n' + code + '\n</script>')
    (dist / 'offline.html').write_text(offline, encoding='utf-8')
    report = {
        'world_id': data['world_id'],
        'as_of': data['as_of'],
        'public_json_sha256': hashlib.sha256(raw).hexdigest(),
        'profiles': len(profiles),
        'records': len(records),
        'posts': len(roots),
        'first_level_comments': sum(bool(r['reply_to']) and records[r['reply_to']]['reply_to'] is None for r in records.values()),
        'nested_replies': sum(bool(r['reply_to']) and records[r['reply_to']]['reply_to'] is not None for r in records.values()),
        'all_ids_unique': True,
        'all_authors_and_hosts_present': True,
        'all_reply_chains_complete_and_acyclic': True,
        'source_file_copied_byte_for_byte': raw == target.read_bytes(),
        'view_scopes': []
    }
    for person_id in profiles:
        home = [r for r in records.values() if r['host_id'] == person_id]
        commenters = sorted({r['author_id'] for r in home if r['reply_to'] and r['author_id'] != person_id})
        hosts = [person_id] + commenters
        full = [r for r in records.values() if r['host_id'] in hosts]
        report['view_scopes'].append({
            'person_id': person_id,
            'home_posts': sum(r['reply_to'] is None for r in home),
            'home_records': len(home),
            'full_host_ids': hosts,
            'full_posts': sum(r['reply_to'] is None for r in full),
            'full_records': len(full)
        })
    (dist / 'data-integrity.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'profiles': len(profiles), 'posts': len(roots), 'records': len(records), 'sha256': report['public_json_sha256'], 'offline_bytes': (dist / 'offline.html').stat().st_size}, ensure_ascii=False))


if __name__ == '__main__':
    main()
