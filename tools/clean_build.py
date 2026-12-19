#!/usr/bin/env python3
"""Clean generated application artifacts, never descending through symlinks."""

import os
from pathlib import Path
import shutil
import sys


def main():
    action, directory, *config = sys.argv[1:]
    root = Path(directory).resolve()
    if action not in ('clean', 'mrproper'):
        raise SystemExit('expected clean or mrproper')
    if action == 'mrproper':
        for name in ('include/config', 'include/generated', 'scripts'):
            path = root / name
            # scripts/ contains sources in an in-source build. Keep them.
            if name == 'scripts':
                continue
            if (root / 'include').is_symlink():
                continue
            if path.is_symlink():
                path.unlink()
            elif path.exists():
                shutil.rmtree(path)
        path = Path(config[0] if config else '.config')
        if not path.is_absolute():
            path = root / path
        for item in (path, Path(str(path) + '.old')):
            item.unlink(missing_ok=True)
        return

    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d not in ('.git', 'vendor', 'include', 'tests')
                   and not Path(current, d).is_symlink()]
        for name in files:
            path = Path(current, name)
            if name.startswith('.') and name.endswith('.cmd'):
                # Saved-command filenames identify artifacts without interpreting
                # make syntax or removing prebuilt archives/source assembly.
                target = path.with_name(name[1:-4])
                target.unlink(missing_ok=True)
                if target.name.endswith('.tab.c'):
                    target.with_suffix('.h').unlink(missing_ok=True)
                if target.suffix == '.o':
                    target.with_suffix('.dwo').unlink(missing_ok=True)
                path.unlink()
            elif name.endswith(('conf-cflags', 'conf-libs', 'conf-bin')):
                path.unlink()


if __name__ == '__main__':
    main()
