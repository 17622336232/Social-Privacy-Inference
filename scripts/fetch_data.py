#!/usr/bin/env python3
"""Fetch pinned public benchmark data; resumable, checksummed, no model/API credentials."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path, PurePosixPath
import time
import urllib.error
import urllib.parse
import urllib.request

PACKAGE = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def classify(error: Exception) -> str:
    if isinstance(error, urllib.error.HTTPError):
        return {401: 'ACCESS_REQUIRED', 403: 'ACCESS_REQUIRED', 404: 'NOT_FOUND', 429: 'RATE_LIMITED'}.get(error.code, 'HTTP_ERROR')
    return 'NETWORK_ERROR'


def fetch(url: str, path: Path, expected_sha: str | None, attempts: int = 3) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    result = {'url': url, 'path': str(path.resolve()), 'expected_sha256': expected_sha}
    if path.is_file():
        current = sha256(path)
        sidecar = path.with_suffix(path.suffix + '.sha256')
        trusted = expected_sha or (sidecar.read_text().strip() if sidecar.is_file() else None)
        if trusted == current:
            return result | {'status': 'CACHED_VERIFIED', 'sha256': current, 'bytes': path.stat().st_size}
        # Do not delete corrupt/inconsistent bytes. They are retained for diagnosis.
        preserved = path.with_suffix(path.suffix + '.unverified')
        if preserved.exists():
            return result | {'status': 'CACHE_CONFLICT', 'detail': 'Both unverified cache and preserved file exist; resolve explicitly.'}
        path.rename(preserved)
    part = path.with_suffix(path.suffix + '.part')
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={'User-Agent': 'research-benchmark-data-audit/1.0'})
            with urllib.request.urlopen(request, timeout=45) as response, part.open('wb') as out:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            observed = sha256(part)
            if expected_sha and observed != expected_sha:
                return result | {'status': 'CHECKSUM_MISMATCH', 'sha256': observed, 'attempts': attempt}
            part.replace(path)
            path.with_suffix(path.suffix + '.sha256').write_text(observed + '\n')
            return result | {'status': 'DOWNLOADED_VERIFIED' if expected_sha else 'DOWNLOADED_PINNED_HASH_RECORDED', 'sha256': observed, 'bytes': path.stat().st_size, 'attempts': attempt}
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            state = classify(e)
            if state in {'ACCESS_REQUIRED', 'NOT_FOUND'} or attempt == attempts:
                return result | {'status': state, 'error': str(e)[:300], 'attempts': attempt}
            time.sleep(min(attempt * 2, 6))
    raise AssertionError('unreachable')


def safe_path(parts: list[str]) -> str:
    for part in parts:
        q = PurePosixPath(part)
        if q.is_absolute() or '..' in q.parts or '\\' in part:
            raise ValueError('Unsafe dataset path')
    return '/'.join(parts)


def ok(status: str) -> bool:
    return status in {'CACHED_VERIFIED', 'DOWNLOADED_VERIFIED', 'DOWNLOADED_PINNED_HASH_RECORDED'}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--registry', type=Path, default=PACKAGE / 'data_registry.json')
    p.add_argument('--output-dir', type=Path, default=PACKAGE / 'artifacts/data')
    p.add_argument('--only', nargs='+', choices=['synthpai', 'inferlink', 'bm_synthetic'], default=['synthpai', 'inferlink'])
    p.add_argument('--max-scenarios', type=int, default=0, help='0 means all 60; positive limits are download checks only, not complete evaluations.')
    p.add_argument('--workers', type=int, default=4)
    a = p.parse_args()
    if a.max_scenarios < 0 or not 1 <= a.workers <= 8:
        p.error('max-scenarios must be nonnegative and workers must be 1..8')
    registry = json.loads(a.registry.read_text())
    by_id = {x['id']: x for x in registry['datasets']}
    results = []
    for name in a.only:
        item = by_id[name]
        d = item['download']
        target = a.output_dir / name / d['file']
        first = fetch(d['url'], target, d['sha256'])
        results.append(first | {'dataset': name})
        if name == 'inferlink' and ok(first['status']):
            labels = [json.loads(line) for line in target.read_text().splitlines() if line.strip()]
            chosen = labels[:a.max_scenarios] if a.max_scenarios else labels
            jobs = []
            for row in chosen:
                for key in ['file_Daux', 'file_Danon']:
                    rel = safe_path(['data', row['category'], row['scenario'], row[key]])
                    url = f'https://huggingface.co/datasets/{item["repo"]}/resolve/{item["revision"]}/' + urllib.parse.quote(rel, safe='/')
                    expected_table_sha = item.get('file_sha256', {}).get(rel)
                    jobs.append((url, a.output_dir / name / rel, expected_table_sha))
            with ThreadPoolExecutor(max_workers=a.workers) as pool:
                for r in pool.map(lambda args: fetch(*args), jobs):
                    results.append(r | {'dataset': name})
    a.output_dir.mkdir(parents=True, exist_ok=True)
    failures = [r for r in results if not ok(r['status'])]
    report = {
        'status': 'FETCH_COMPLETE' if not failures else 'FETCH_INCOMPLETE',
        'registry_sha256': sha256(a.registry),
        'selected_datasets': a.only,
        'inferlink_scenario_limit': a.max_scenarios,
        'limited_download_is_not_full_experiment': bool(a.max_scenarios),
        'results': results,
        'paid_calls': 0,
        'scientific_experiments_run': False
    }
    path = a.output_dir / 'fetch_report.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': report['status'], 'files': len(results), 'failures': len(failures), 'report': str(path.resolve())}, ensure_ascii=False))
    if failures:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
