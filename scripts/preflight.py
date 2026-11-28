#!/usr/bin/env python3
"""Read-only resource and artifact inventory. Never reads credentials."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

PACKAGE = Path(__file__).resolve().parents[1]
DOUYIN_HINT = Path('/home/tdszy/Documents/Codex/2026-11-17/new-chat/douyin_self_audit')
SKIP_DIRS = {'.git', '.venv', 'venv', 'node_modules', '__pycache__', '.cache', 'raw', 'data'}
ARTIFACT_NAMES = {'report.md', 'douyin_self_audit_extended_results.zip', 'evidence.jsonl', 'posts.jsonl', 'comments.jsonl'}


def command(args: list[str], timeout: int = 15) -> dict:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
        return {'returncode': r.returncode, 'stdout': r.stdout.strip()[:12000], 'stderr': r.stderr.strip()[:2000]}
    except FileNotFoundError:
        return {'status': 'NOT_INSTALLED'}
    except subprocess.TimeoutExpired:
        return {'status': 'TIMEOUT'}


def bounded_inventory(root: Path, max_depth: int = 3, max_entries: int = 2000) -> dict:
    result = {'root': str(root), 'exists': root.exists(), 'matches': [], 'scanned_entries': 0, 'truncated': False}
    if not root.is_dir():
        return result
    queue = [(root, 0)]
    while queue and result['scanned_entries'] < max_entries:
        folder, depth = queue.pop(0)
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name)
        except OSError:
            continue
        for path in entries:
            if result['scanned_entries'] >= max_entries:
                result['truncated'] = True
                break
            result['scanned_entries'] += 1
            if path.is_symlink() or path.name.startswith('.'):
                continue
            if path.is_dir():
                if depth < max_depth and path.name not in SKIP_DIRS:
                    queue.append((path, depth + 1))
            elif path.name in ARTIFACT_NAMES or ('douyin' in path.name.lower() and path.suffix in {'.zip', '.jsonl', '.json', '.md'}):
                # Metadata only: contents are not opened, credentials are never inspected.
                result['matches'].append({'path': str(path.resolve()), 'bytes': path.stat().st_size})
    if queue:
        result['truncated'] = True
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', type=Path, default=PACKAGE / 'artifacts/preflight.json')
    p.add_argument('--workspace', type=Path, default=Path.cwd())
    p.add_argument('--douyin-path', type=Path, default=DOUYIN_HINT)
    a = p.parse_args()
    a.output.parent.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(a.output.parent)
    gpu = command(['nvidia-smi', '--query-gpu=name,memory.total,memory.free,driver_version', '--format=csv,noheader,nounits'])
    toolkit = command(['nvcc', '--version'])
    try:
        torch_version = importlib.metadata.version('torch')
        torch_info = command([sys.executable, '-c', 'import json,torch; print(json.dumps({"version":torch.__version__,"cuda_build":torch.version.cuda,"cuda_available":torch.cuda.is_available(),"device_count":torch.cuda.device_count()}))'], 30)
    except importlib.metadata.PackageNotFoundError:
        torch_version, torch_info = None, {'status': 'NOT_INSTALLED'}
    result = {
        'status': 'INVENTORY_COMPLETE',
        'python': sys.version.split()[0],
        'platform': platform.platform(),
        'cpu_count': os.cpu_count(),
        'disk': {'total_gib': round(disk.total / 2**30, 2), 'free_gib': round(disk.free / 2**30, 2)},
        'nvidia_smi': gpu,
        'nvidia_smi_columns': ['name', 'memory.total MiB', 'memory.free MiB', 'driver_version'],
        'cuda_toolkit': toolkit,
        'torch_installed_version': torch_version,
        'torch_probe': torch_info,
        'artifact_inventory': [bounded_inventory(a.douyin_path), bounded_inventory(a.workspace)],
        'credential_access': 'NOT_ATTEMPTED',
        'paid_model_calls': 0,
        'scientific_experiments_run': False,
        'notes': [
            'GPU model name does not establish usable VRAM or training feasibility.',
            'Artifact filenames indicate candidates only; evidence content is not verified.',
            'No model ID, API key, account, subscription, or external service entitlement was inferred.'
        ]
    }
    a.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'report': str(a.output.resolve()), 'gpu_probe': gpu.get('status', gpu.get('returncode')), 'free_gib': result['disk']['free_gib']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
