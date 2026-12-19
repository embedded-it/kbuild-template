#!/usr/bin/env python3
"""Exercise the standalone build in disposable source/output trees, offline."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def run(args, cwd, ok=True):
    result = subprocess.run(args, cwd=cwd, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=120)
    if ok and result.returncode:
        raise AssertionError(f"{args} failed in {cwd}:\n{result.stdout}")
    return result


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def exercise(source, output, config, baseline, options):
    def make(*args, ok=True):
        location = [] if output == source else [f'O={output}']
        return run(['make', '-j4', *options, *location, *args], source, ok)

    named = make(config, ok=False)
    if named.returncode:
        check(baseline and 'arch/' in named.stdout and 'configs/' in named.stdout,
              f"named defconfig failed:\n{named.stdout}")
        print(f'KNOWN BASELINE: {config} searches arch/ instead of configs/')
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / 'configs' / config, output / '.config')
        make('olddefconfig')
    make('all')
    binary = output / 'myapp'
    result = run([str(binary.resolve())], output)
    check('sample application... Done!' in result.stdout, 'sample did not finish')
    enabled = config == 'all_y_defconfig'
    check(('\t- Foo' in result.stdout) == enabled, 'wrong conditional sample output')
    check(('This is a LOG_INFO' in result.stdout) == enabled, 'wrong logging output')
    logging_object = output / 'lib/logmsg.o'
    check(logging_object.exists() == enabled, 'wrong conditional object selection')

    before = binary.stat().st_mtime_ns
    make('all')
    unchanged = before == binary.stat().st_mtime_ns
    if baseline and not unchanged:
        print('KNOWN BASELINE: no-op build relinks myapp')
    else:
        check(unchanged, 'no-op build relinked myapp')

    make('main/main.o')
    make('savedefconfig')
    check((output / 'defconfig').exists(), 'savedefconfig missing')
    make('olddefconfig')
    if not baseline:
        obj = output / 'main/my_functions.o'
        before = obj.stat().st_mtime_ns
        header = source / 'include/logmsg.h'
        stamp = max(header.stat().st_mtime_ns, before) + 1_000_000
        os.utime(header, ns=(stamp, stamp))
        make('all')
        check(obj.stat().st_mtime_ns != before, 'header change did not rebuild consumer')
        before = obj.stat().st_mtime_ns
        make('all', 'KCFLAGS=-DBUILD_CHECK=1')
        check(obj.stat().st_mtime_ns != before, 'flag change did not rebuild consumer')
        (output / 'include/generated/autoconf.h').unlink()
        make('all')
        check((output / 'include/generated/autoconf.h').exists(), 'generated header not recovered')

    sentinel = output.parent / 'keep.txt'
    sentinel.write_text('outside output\n')
    make('clean')
    check(not binary.exists(), 'clean left executable')
    check((output / '.config').exists(), 'clean removed configuration')
    make('all')
    make('mrproper')
    check(not (output / '.config').exists(), 'mrproper left configuration')
    check(sentinel.read_text() == 'outside output\n', 'clean escaped output tree')
    print(f'PASS: {config} ({"in-source" if output == source else "O="})')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--modern', action='store_true', help='test staged modern adapters')
    parser.add_argument('--baseline', action='store_true', help='allow recorded old-engine failures')
    parser.add_argument('make_options', nargs='*', help='make assignments, e.g. LLVM=1')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='kbuild-checks-') as name:
        temp = Path(name)
        for config in ('all_n_defconfig', 'all_y_defconfig'):
            for in_source in (False, True):
                case = temp / (config + ('-in' if in_source else '-out'))
                source = case / 'source'
                shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(
                    '.git', '__pycache__', '*.pyc'))
                if args.modern:
                    run(['python3', 'tools/kbuild_sync.py', 'update', os.environ['KBUILD_UPSTREAM'], '--force'], source)
                    (source / 'Makefile').write_text('include $(dir $(lastword $(MAKEFILE_LIST)))kbuild/Makefile\n')
                output = source if in_source else case / 'output'
                exercise(source, output, config, args.baseline, args.make_options)


if __name__ == '__main__':
    main()
