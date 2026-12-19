#!/usr/bin/env python3
"""Check installed Kbuild files or reconstruct/update them from local Linux Git."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'kbuild/upstream.json'
PATCH = ROOT / 'kbuild/standalone.diff'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(source, *args):
    return subprocess.check_output(['git', '-C', str(source), *args], stderr=subprocess.PIPE)


def checked_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or str(path) != name:
        raise ValueError(f'Invalid managed path: {name}')
    if not name.startswith(('scripts/', 'kbuild/licenses/')):
        raise ValueError(f'Managed destination outside scripts/licenses: {name}')
    for parent in (ROOT / name).parents:
        if parent == ROOT:
            break
        if parent.is_symlink():
            raise ValueError(f'Managed path traverses a symlink: {name}')
    return ROOT / name


def load_manifest():
    manifest = json.loads(MANIFEST.read_text())
    destinations = set()
    for source, record in manifest['files'].items():
        path = PurePosixPath(source)
        if path.is_absolute() or '..' in path.parts or str(path) != source:
            raise ValueError(f'Invalid upstream path: {source}')
        checked_path(record['path'])
        if record['path'] in destinations:
            raise ValueError(f'Duplicate managed destination: {record["path"]}')
        destinations.add(record['path'])
    return manifest


def installed_changes(manifest):
    changed = []
    for record in manifest['files'].values():
        path = checked_path(record['path'])
        if (path.is_symlink() or not path.is_file()
                or digest(path.read_bytes()) != record['sha256']
                or bool(path.stat().st_mode & 0o111) != record['executable']):
            changed.append(record['path'])
    return changed


def reconstruct(linux, revision, manifest, directory, verify_source):
    """Export only selected Git blobs; patch in /tmp without touching checkout."""
    modes, upstream = {}, {}
    for source, record in manifest['files'].items():
        data = git(linux, 'show', f'{revision}:{source}')
        entry = git(linux, 'ls-tree', revision, '--', source).decode().split()
        if not entry or entry[0] not in ('100644', '100755'):
            raise ValueError(f'Upstream entry is not a regular file: {source}')
        executable = entry[0] == '100755'
        if verify_source and (digest(data) != record['upstream_sha256']
                              or executable != record['executable']):
            raise ValueError(f'Upstream content/mode mismatch: {source}')
        destination = directory / record['path']
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        destination.chmod(0o755 if executable else 0o644)
        modes[source], upstream[source] = executable, digest(data)

    if PATCH.exists():
        # Do not let ambient Git state redirect patching out of the temp tree.
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        for options in (['--check'], []):
            subprocess.run(['git', '-C', str(directory), 'apply', *options, str(PATCH)],
                           env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    expected = {record['path'] for record in manifest['files'].values()}
    actual = {str(path.relative_to(directory)) for path in directory.rglob('*') if path.is_file()}
    if actual != expected or any(path.is_symlink() for path in directory.rglob('*')):
        raise ValueError('Adaptation patch changed the managed file set or introduced symlinks')
    records = {}
    for source, record in manifest['files'].items():
        path = directory / record['path']
        executable = bool(path.stat().st_mode & 0o111)
        if executable != modes[source]:
            raise ValueError(f'Adaptation unexpectedly changed executable mode: {source}')
        records[source] = dict(path=record['path'], upstream_sha256=upstream[source],
                               sha256=digest(path.read_bytes()), executable=executable)
    return records


def replace_file(destination, data, executable=False):
    """Replace each file atomically; write the manifest after all artifacts."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(data)
        temporary.chmod(0o755 if executable else 0o644)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'update'])
    parser.add_argument('linux', nargs='?', type=Path, help='local Linux Git repository; never fetched')
    parser.add_argument('--revision', help='new upstream commit/ref (update only)')
    parser.add_argument('--force', action='store_true', help='replace locally modified managed files (update only)')
    args = parser.parse_args()
    if args.action == 'update' and args.linux is None:
        parser.error('update requires a local Linux Git repository')
    if args.action == 'check' and (args.revision or args.force):
        parser.error('--revision and --force are update options')

    manifest = load_manifest()
    changed = installed_changes(manifest)
    if changed and not (args.action == 'update' and args.force):
        raise ValueError('Managed files differ from recorded checksums/modes: '
                         + ', '.join(changed) + '. Preserve edits in the adaptation diff before updating.')
    patch_digest = digest(PATCH.read_bytes() if PATCH.exists() else b'')
    if args.action == 'check' and patch_digest != manifest['patch_sha256']:
        raise ValueError('Adaptation diff differs from the recorded patch checksum')
    if args.linux is None:
        print('Installed Kbuild files, modes and adaptation checksum verified (no Linux checkout needed)')
        return

    requested = args.revision or manifest['revision']
    if requested.startswith('-'):
        raise ValueError('Upstream revision must be a Git commit/ref')
    revision = git(args.linux, 'rev-parse', '--verify', requested + '^{commit}').decode().strip()
    with tempfile.TemporaryDirectory(prefix='kbuild-upstream-') as name:
        staged = Path(name)
        records = reconstruct(args.linux.resolve(), revision, manifest, staged,
                              verify_source=revision == manifest['revision'])
        if args.action == 'check':
            if records != manifest['files']:
                raise ValueError('Temporary upstream + adaptation differs from the recorded installed files')
            print('Temporary upstream reconstruction matches installed Kbuild files')
            return

        updated = dict(manifest, revision=revision, patch_sha256=patch_digest, files=records)
        if revision != manifest['revision']:
            updated.pop('description', None)
        # Complete extraction, patching and validation before writing anything.
        for record in records.values():
            destination = checked_path(record['path'])
            data = (staged / record['path']).read_bytes()
            if (destination.is_symlink() or not destination.is_file()
                    or destination.read_bytes() != data
                    or bool(destination.stat().st_mode & 0o111) != record['executable']):
                replace_file(destination, data, record['executable'])
        data = (json.dumps(updated, indent=2) + '\n').encode()
        if MANIFEST.read_bytes() != data:
            replace_file(MANIFEST, data)
    print(f'Updated managed Kbuild files from {revision}; changes left uncommitted for review')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, 'stderr', None)
        if isinstance(detail, bytes):
            detail = detail.decode(errors='replace').strip()
        raise SystemExit(f'kbuild_sync: {detail or error}')
