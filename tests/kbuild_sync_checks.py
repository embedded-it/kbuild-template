#!/usr/bin/env python3
"""Offline regression tests using a tiny synthetic upstream Git repository."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


class SyncChecks(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='kbuild-sync-check-')
        self.addCleanup(self.temporary.cleanup)
        base = Path(self.temporary.name)
        self.upstream = base / 'linux'
        self.consumer = base / 'consumer'
        self.upstream.mkdir()
        (self.consumer / 'tools').mkdir(parents=True)
        shutil.copyfile(ROOT / 'tools/kbuild_sync.py', self.consumer / 'tools/kbuild_sync.py')
        for directory in (self.upstream, self.consumer):
            (directory / 'scripts').mkdir()
        (self.consumer / 'kbuild/licenses').mkdir(parents=True)
        self.sources = {
            'scripts/example.mk': (b'value := upstream\n', False, 'scripts/example.mk'),
            'scripts/helper.sh': (b'#!/bin/sh\nexit 0\n', True, 'scripts/helper.sh'),
            'COPYING': (b'Fixture notice\n', False, 'kbuild/licenses/COPYING'),
        }
        self.git('init', '-q')
        records = {}
        for source, (data, executable, path) in self.sources.items():
            upstream = self.upstream / source
            upstream.write_bytes(data)
            upstream.chmod(0o755 if executable else 0o644)
            active = data.replace(b'value := upstream', b'value := standalone')
            target = self.consumer / path
            target.write_bytes(active)
            target.chmod(0o755 if executable else 0o644)
            records[source] = dict(path=path, upstream_sha256=sha(data),
                                  sha256=sha(active), executable=executable)
        self.git('add', '.')
        self.git('commit', '-qm', 'upstream fixture')
        self.revision = self.git('rev-parse', 'HEAD').strip()
        self.patch = self.consumer / 'kbuild/standalone.diff'
        self.patch.write_text('--- a/scripts/example.mk\n+++ b/scripts/example.mk\n'
                              '@@ -1 +1 @@\n-value := upstream\n+value := standalone\n')
        self.manifest = self.consumer / 'kbuild/upstream.json'
        self.manifest.write_text(json.dumps(dict(repository='local fixture', revision=self.revision,
            patch_sha256=sha(self.patch.read_bytes()), files=records), indent=2) + '\n')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.upstream),
            '-c', 'user.name=Build Test', '-c', 'user.email=build-test@example.invalid',
            '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', *args], text=True)

    def sync(self, *args, success=True):
        result = subprocess.run(['python3', 'tools/kbuild_sync.py', *map(str, args)],
            cwd=self.consumer, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        self.assertEqual(result.returncode == 0, success, result.stdout)
        return result.stdout

    def snapshot(self):
        return {str(p.relative_to(self.consumer)): (p.read_bytes(), p.stat().st_mode & 0o777)
                for p in self.consumer.rglob('*') if p.is_file()}

    def test_check_and_noop_update(self):
        self.sync('check')  # No upstream checkout needed for this operation.
        self.sync('check', self.upstream)
        before = self.snapshot()
        self.sync('update', self.upstream)
        self.assertEqual(self.snapshot(), before)

    def test_dirty_active_file_is_preserved_unless_force_is_explicit(self):
        active = self.consumer / 'scripts/example.mk'
        active.write_text('local edit\n')
        self.sync('check', success=False)
        before = self.snapshot()
        self.sync('update', self.upstream, success=False)
        self.assertEqual(self.snapshot(), before)
        self.sync('update', self.upstream, '--force')
        self.assertEqual(active.read_text(), 'value := standalone\n')
        self.sync('check', self.upstream)

    def test_mode_change_is_detected_and_can_be_repaired(self):
        helper = self.consumer / 'scripts/helper.sh'
        helper.chmod(0o644)
        self.sync('check', success=False)
        self.sync('update', self.upstream, '--force')
        self.assertTrue(helper.stat().st_mode & 0o111)

    def test_bad_patch_or_revision_cannot_partially_update_files(self):
        self.patch.write_text('invalid patch\n')
        self.sync('check', success=False)
        before = self.snapshot()
        self.sync('update', self.upstream, success=False)
        self.assertEqual(self.snapshot(), before)
        self.sync('update', self.upstream, '--revision', 'missing-revision', success=False)
        self.assertEqual(self.snapshot(), before)

    def test_revision_update_is_pinned_and_reconstructible(self):
        (self.upstream / 'scripts/helper.sh').write_text('#!/bin/sh\n# new revision\nexit 0\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'update helper')
        self.sync('update', self.upstream, '--revision', 'HEAD')
        current = json.loads(self.manifest.read_text())
        self.assertEqual(current['revision'], self.git('rev-parse', 'HEAD').strip())
        self.assertNotEqual(current['revision'], self.revision)
        self.assertIn('new revision', (self.consumer / 'scripts/helper.sh').read_text())
        self.sync('check', self.upstream)


if __name__ == '__main__':
    unittest.main()
