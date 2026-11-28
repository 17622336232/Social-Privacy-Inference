"""Restore a disconnected migration package into a new Git worktree."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_member(member):
    p = PurePosixPath(member)
    if p.is_absolute() or '..' in p.parts or not p.parts or '\\' in member:
        raise ValueError(f'invalid archive member {member}')
    return p


def checked_archive(source):
    manifest = json.loads((source / 'SHA256.json').read_text())
    actual = {p.relative_to(source).as_posix(): p for p in source.rglob('*')
              if p.is_file() and p != source / 'SHA256.json'}
    if set(manifest) != actual.keys():
        raise ValueError('archive extraction differs from the member manifest')
    for rel, expected in manifest.items():
        p = source.joinpath(*safe_member(rel).parts)
        if p.is_symlink() or not p.resolve().is_relative_to(source) or digest(p) != expected:
            raise ValueError(f'archive checksum mismatch: {rel}')
    return len(manifest)


def git(path, *args):
    return subprocess.check_output(['git', '-C', str(path), *args], text=True).rstrip('\n')


def restore(source, destination):
    source = source.resolve()
    destination = destination.resolve()
    if destination.exists():
        raise ValueError('the destination must be a new directory')
    if destination.is_relative_to(source):
        raise ValueError('choose a destination beside or outside the transfer directory')
    checked = checked_archive(source)
    meta = json.loads((source / 'SNAPSHOT.json').read_text())
    subprocess.run(['git','clone','--quiet','--branch',meta['branch'],
                    str(source/'Social-Privacy-Inference.bundle'),str(destination)],check=True)
    head = git(destination, 'rev-parse', 'HEAD')
    if head != meta['head']:
        raise ValueError('bundle head does not match the recorded code version')
    git(destination,'bundle','verify',str(source/'Social-Privacy-Inference.bundle'))
    for rel, mode in meta['working_tree_modes'].items():
        parts = safe_member(rel).parts
        target = destination.joinpath(*parts)
        seed = source.joinpath('research-work',*parts)
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(seed,target)
        target.chmod(mode)
    for rel in meta['deleted_tracked_paths']:
        target=destination.joinpath(*safe_member(rel).parts)
        if target.is_file():
            target.unlink()
    patch=source/'migration/snapshot_index.patch'
    if patch.stat().st_size:
        git(destination, 'apply','--cached','--binary',str(patch))
    if sorted(git(destination,'status','--porcelain=v1','--untracked-files=all').splitlines())!=meta['git_status_lines']:
        raise ValueError('restored Git worktree or staged status differs')
    return {'validated_members':checked,'head':head,'project':str(destination)}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('extracted_package',type=Path)
    p.add_argument('new_directory',type=Path)
    a=p.parse_args()
    print(json.dumps(restore(a.extracted_package,a.new_directory),indent=2,ensure_ascii=False))
