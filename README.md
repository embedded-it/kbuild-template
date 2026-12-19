# kbuild-template

A standalone C application template using a pinned subset of Linux Kbuild and
Kconfig. It builds the small `myapp` example; projects customize application
policy without acquiring the Linux kernel build or a dependency on Spine.

The current import is Linux development snapshot
`b8aedefa151e1ed1e9bfae116f751307173fa179`
(`v7.4-rc7-361-gb8aedefa151e`). This is not a final 7.4 release. The source
revision, required file list, and upstream/installed checksums are recorded in
[`kbuild/upstream.json`](kbuild/upstream.json).

## Build

Required: GNU Make 4.0+, a native host C compiler, a target C compiler and
binutils, Flex, Bison, and Python 3.8+. Git is needed for upstream reconstruction
and updates, not local checksum checks or ordinary application builds. Tested locally with GCC 13.3,
Make 4.3, Flex 2.6.4, and Bison 3.8.2 on Ubuntu 24.04. Host utilities use GNU
C11; the sample application uses C99 with POSIX interfaces enabled.

```sh
make O=build defconfig
make O=build -j4
./build/myapp
```

The default configuration is `configs/all_n_defconfig`. To enable all sample
features, use `make O=build all_y_defconfig`. Both named configurations now read
from `configs/`. `make menuconfig` requires pkg-config and ncurses development
headers; `nconfig`, `xconfig`, and `gconfig` have their corresponding UI library
requirements. `build_menuconfig` and `build_nconfig` compile those frontends
without opening an interactive menu.

Both in-source builds and separate output directories are supported. `O=` takes
precedence over `KBUILD_OUTPUT`, including when both are command-line assignments.
Relative output paths are relative to the invocation directory. A separate
output directory gets a generated Makefile, so `make -C build` also works.
Use different output directories for different toolchains/configurations.

Other useful targets: `oldconfig`, `olddefconfig`, `alldefconfig`, `savedefconfig`
(writes `defconfig` in the output directory), `main/main.o`, `main/main.i`, and
`main/main.s`. Mixed config/build goals run in order. `V=1` shows commands;
`V=2` shows rebuild reasons. `clean` keeps configuration; `mrproper` also removes
configuration/generated headers. `distclean` is an alias for `mrproper` and
intentionally does not search the source tree for editor backups.

## Tools and LLVM

Command-line assignments override defaults, for example `CC=gcc HOSTCC=gcc`.
Without LLVM selection, target tools use `CROSS_COMPILE`; host tools remain native.
The saved `CONFIG_CROSS_COMPILE` value is a fallback when a prefix is not supplied.
Compiler/assembler flags are set through `KCFLAGS`, `KCPPFLAGS`, and `KAFLAGS`;
application driver link flags and libraries use `LDFLAGS` and `LDLIBS`.

```sh
make O=build-clang LLVM=1 defconfig all
make O=build-clang18 LLVM=-18 defconfig all
make O=build-custom LLVM=/path/to/llvm/bin/ defconfig all
```

Supply the same tool settings at configuration and build time. Individual
`CC`, `HOSTCC`, `HOSTCXX`, `AR`, `LD`, `NM`, and other tool assignments still win.
The native target remains native; a Clang cross build must explicitly supply
`CLANG_TARGET`, architecture/ABI flags, and runtime/sysroot/linker policy.
`LLVM_IAS=0` selects external assembly, with `CROSS_COMPILE` used to locate the
cross assembler when supplied.

Final executable linking uses the compiler driver. Clang is given the selected
`LD` through `--ld-path`; GCC users select a linker with `LINKER_FLAGS` (for
example `-fuse-ld=bfd`). `LD` alone does not select the GCC driver's linker.
`KBUILD_LDFLAGS` is reserved for raw linker rules, separate from driver flags.

**Validation status:** GCC native builds, GCC plus LLVM's archiver, and a bare
RV32 compile/link fixture passed locally. LLVM selector/override checks passed,
but Clang itself is not installed here, so actual Clang and LLD builds remain
unverified locally. The added CI matrix includes GCC and Clang 18; it has not
been run from this workspace. No Spine or CORE-V Clang compatibility is claimed.

## Customize a project

- Edit `application.mk` for include paths, top-level object/library directories,
  preprocessor settings, and final application linking.
- Edit `Kconfig` and `configs/` for the project's choices and defaults.
- Use ordinary Kbuild `obj-y`, `obj-$(CONFIG_...)`, `lib-y`, nested directories,
  `<name>-y` composite objects, `ccflags-y`, and per-object flags in leaf files.
- Keep firmware memory maps, startup, package loading, and post-link processing
  in project-owned fragments, outside the imported build scripts.

Host tools and target compilation are independent. Upstream optional kernel
rules remain in the imported files but kernel modules, Rust, objtool, BTF,
device trees, kernel sanitizers, and kernel packaging are outside this template's
supported contract. The old kernel-only helper targets and shipped 4.7 parser
sources have been removed. The Linux-specific compiler header is not imported.
Always use fresh outputs when migrating from the original template; old `.cmd`
formats and configuration marker paths are incompatible.

## Verify and refresh offline

```sh
python3 tests/build_checks.py
python3 tools/kbuild_sync.py check
# When Clang/LLVM 18 is installed:
python3 tests/build_checks.py LLVM=-18
```

The regression suite operates in temporary copies, including its clean checks.
It checks conditional sample output and objects, nested/composite/assembly
builds, no-op rebuilds, header/config/flag invalidation, recovery of generated
headers, output precedence, tool overrides, and clean boundaries.

Only the active `scripts/` are stored. `kbuild/upstream.json` records the Linux
commit, required source paths, executable modes, and checksums before and after
adaptation. `kbuild/standalone.diff` records the standalone changes. The owned
`kbuild/Makefile` and `kbuild/toolchain.mk` provide application orchestration.

There are two verification modes:

```sh
# Check installed files, executable modes, and adaptation checksum without Linux:
python3 tools/kbuild_sync.py check
# Also reconstruct upstream + adaptation temporarily and compare the result:
python3 tools/kbuild_sync.py check /path/to/linux
```

To regenerate the active files from the pinned local Linux Git repository:

```sh
python3 tools/kbuild_sync.py update /path/to/linux
python3 tools/kbuild_sync.py check /path/to/linux
```

The updater extracts just the manifest's required Git blobs into a temporary
directory, applies the adaptation diff there, and validates the complete result
before replacing any managed files. The temporary upstream files are discarded;
no vendored source tree or full kernel copy is kept in this repository. A no-op
update leaves the installed files untouched. Licensing notices are retained
under `kbuild/licenses/`.

For an upstream refresh, supply an explicit revision:

```sh
python3 tools/kbuild_sync.py update /path/to/linux --revision <commit-or-tag>
python3 tools/kbuild_sync.py check /path/to/linux
python3 tests/kbuild_sync_checks.py
python3 tests/build_checks.py
```

The revision is resolved to a full commit ID and recorded with the new checksums.
If the diff does not apply, update it against the chosen upstream revision and
retry; failed extraction/patch validation leaves the installed files and manifest
unchanged. Preserve local script edits in the adaptation diff before updating.
The updater refuses to overwrite locally changed managed files unless `--force`
is explicitly supplied. Review the required file list when helper dependencies
change; removal of obsolete installed files is an explicit reviewed change,
not a recursive cleanup by the updater.

All changes are left uncommitted for review. The script never fetches sources,
changes the Linux checkout, or runs during a normal application build. The
self-contained sync tests use a tiny synthetic local Git repository and cover
checks, no-op updates, dirty-file protection, executable modes, failure before
updates, and pinning a new upstream revision.

Kbuild licensing notices remain in `COPYING.kbuild` and `kbuild/licenses/`;
sample code retains its existing `COPYING.myapp` license.
