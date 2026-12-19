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
        location = [] if output == source else [f'O={os.path.relpath(output, source)}']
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


def exercise_nested(source, options):
    output = source.parent / 'output'

    def make(*args):
        return run(['make', '-j4', *options, 'O=../output', *args], source)

    nested = source / 'main/nested'
    nested.mkdir()
    (source / 'main/Makefile').write_text('obj-y := main.o nested/\n')
    (source / 'main/main.c').write_text('''
int pair_value(void);
#ifdef CONFIG_FOO
int feature_value(void);
#endif
int main(void)
{
#ifdef CONFIG_FOO
    if (feature_value() != 7) return 1;
#endif
    return pair_value() != 42;
}
''')
    (nested / 'Makefile').write_text('''obj-y := combined.o empty.o
combined-y := left.o right.o
obj-$(CONFIG_FOO) += feature.o
ccflags-y := -DNESTED_VALUE=40
''')
    (nested / 'left.c').write_text('int right_value(void);\nint pair_value(void) { return NESTED_VALUE + right_value(); }\n')
    (nested / 'right.c').write_text('int right_value(void) { return 2; }\n')
    (nested / 'feature.c').write_text('int feature_value(void) { return 7; }\n')
    (nested / 'empty.S').write_text('''#ifndef __ASSEMBLY__
#error Missing assembly flags
#endif
.text
.section .note.GNU-stack,"",@progbits
''')
    make('all_y_defconfig', 'all')
    run([str(output / 'myapp')], output)
    check((output / 'main/nested/empty.o').exists(), 'assembly object missing')
    pair = output / 'main/nested/left.o'
    main_obj = output / 'main/main.o'
    pair_before = pair.stat().st_mtime_ns
    main_before = main_obj.stat().st_mtime_ns
    config = output / '.config'
    config.write_text(config.read_text().replace('CONFIG_FOO=y', '# CONFIG_FOO is not set')
                      .replace('CONFIG_BAR=y', '# CONFIG_BAR is not set'))
    make('olddefconfig', 'all')
    run([str(output / 'myapp')], output)
    check(main_obj.stat().st_mtime_ns != main_before, 'config consumer was not rebuilt')
    check(pair.stat().st_mtime_ns == pair_before, 'unrelated config change rebuilt composite part')
    symbols = run(['nm', str(output / 'main/nested/built-in.a')], output).stdout
    check('feature_value' not in symbols, 'disabled object remained in archive')
    make('main/main.i', 'main/main.s')
    check((output / 'main/main.i').exists(), 'single-file preprocessing failed')
    make('help', 'KBUILD_OUTPUT=../must-not-exist')
    check(not (source.parent / 'must-not-exist').exists(), 'KBUILD_OUTPUT overrode O=')
    # Cleaning must preserve source assembly, prebuilt inputs, and other outputs.
    (source / 'prebuilt.a').write_text('prebuilt input\n')
    outside = source.parent / 'other-build'
    outside.mkdir()
    (outside / '.keep.o.cmd').write_text('external\n')
    (outside / 'keep.o').write_text('external\n')
    (output / 'linked-output').symlink_to(outside, target_is_directory=True)
    make('clean')
    check((outside / 'keep.o').exists(), 'clean followed an output symlink')
    check((nested / 'empty.S').exists() and (source / 'prebuilt.a').exists(), 'clean removed source inputs')
    print('PASS: nested/composite/assembly/config invalidation/output precedence/clean boundaries')


def exercise_tool_selection(source):
    rule = '''help: report-tools
.PHONY: report-tools
report-tools:
\t@printf 'TOOLS:%s|%s|%s|%s\\n' '$(CC)' '$(HOSTCC)' '$(AR)' '$(LD)'
'''
    cases = [([], 'gcc|gcc|ar|ld'),
             (['LLVM=1'], 'clang|clang|llvm-ar|ld.lld'),
             (['LLVM=-18'], 'clang-18|clang-18|llvm-ar-18|ld.lld-18'),
             (['LLVM=/example/'], '/example/clang|/example/clang|/example/llvm-ar|/example/ld.lld'),
             (['LLVM=1', 'CC=gcc', 'HOSTCC=gcc', 'AR=ar', 'LD=ld'], 'gcc|gcc|ar|ld')]
    for assignments, expected in cases:
        result = run(['make', '-s', '--eval=' + rule, 'help', *assignments], source)
        check('TOOLS:' + expected in result.stdout, 'tool override/LLVM selection failed')
    result = run(['make', '-s', 'help', 'LLVM=invalid'], source, ok=False)
    check(result.returncode != 0 and 'LLVM must be' in result.stdout, 'invalid LLVM selector accepted')
    print('PASS: LLVM path/suffix/defaults and command-line tool overrides (selection only)')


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
        if not args.baseline:
            source = temp / 'nested/source'
            shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns('.git', '__pycache__', '*.pyc'))
            if args.modern:
                run(['python3', 'tools/kbuild_sync.py', 'update', os.environ['KBUILD_UPSTREAM'], '--force'], source)
                (source / 'Makefile').write_text('include $(dir $(lastword $(MAKEFILE_LIST)))kbuild/Makefile\n')
            exercise_nested(source, args.make_options)
            exercise_tool_selection(source)


if __name__ == '__main__':
    main()
