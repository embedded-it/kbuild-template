# SPDX-License-Identifier: GPL-2.0-only
# Standalone application orchestration around the pinned Linux build scripts.
.DEFAULT_GOAL := all
abs_srctree := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
MAKEFLAGS += -rR --no-print-directory
ifeq ($(filter output-sync,$(.FEATURES)),)
$(error GNU Make >= 4.0 is required)
endif

ifneq ($(origin O),undefined)
KBUILD_OUTPUT := $(O)
endif
output := $(if $(KBUILD_OUTPUT),$(abspath $(KBUILD_OUTPUT)),$(CURDIR))
ifneq ($(output),$(CURDIR))
.PHONY: all $(MAKECMDGOALS) __output
all $(MAKECMDGOALS): __output ;
__output:
	+@mkdir -p $(output)
	+$(MAKE) -C $(output) -f $(abs_srctree)/Makefile $(MAKECMDGOALS)
else

srctree := $(abs_srctree)
srcroot := $(srctree)
objtree := .
VPATH := $(srcroot)
KBUILD_SRC := $(if $(filter-out $(srctree),$(CURDIR)),$(srctree))
building_out_of_srctree := $(if $(KBUILD_SRC),1)
export srctree srcroot objtree VPATH KBUILD_SRC building_out_of_srctree
unexport LC_ALL
export LC_COLLATE := C
export LC_NUMERIC := C
export CONFIG_SHELL := /bin/sh
export KCONFIG_CONFIG ?= .config
export KBUILD_KCONFIG ?= Kconfig
export KBUILD_DEFCONFIG ?= all_n_defconfig
export HOSTCC = gcc
export HOSTCXX = g++
export HOSTPKG_CONFIG ?= pkg-config
export KBUILD_HOSTCFLAGS = -Wall -O2 -std=gnu11 -I $(srctree)/scripts/include $(HOSTCFLAGS)
export KBUILD_HOSTCXXFLAGS = -Wall -O2 $(HOSTCXXFLAGS)
export KBUILD_HOSTLDFLAGS = $(HOSTLDFLAGS)
export KBUILD_HOSTLDLIBS = $(HOSTLDLIBS)
export LEX = flex
export YACC = bison
export AWK = awk
export PERL = perl
export PYTHON3 = python3
export KBUILD_BUILTIN := 1
export KBUILD_CHECKSRC := $(if $(C),$(C),0)
export CHECK ?= sparse
export quiet := $(if $(findstring s,$(firstword x$(MAKEFLAGS))),silent_,quiet_)
export KBUILD_VERBOSE := $(if $(V),$(V),0)
ifneq ($(findstring 1,$(KBUILD_VERBOSE)),)
quiet :=
endif
export Q := $(if $(filter 1,$(V)),,@)

include $(srctree)/scripts/Kbuild.include
include $(srctree)/scripts/Makefile.compiler

PHONY := all FORCE scripts_basic prepare clean mrproper distclean help
FORCE:

scripts_basic:
	+$(Q)$(MAKE) $(build)=scripts/basic

config-goals := $(filter %config,$(MAKECMDGOALS))
ifneq ($(config-goals),)
ifneq ($(words $(MAKECMDGOALS)),1)
PHONY += $(MAKECMDGOALS) __sequence
$(MAKECMDGOALS): __sequence ;
__sequence:
	+$(Q)set -e; $(foreach goal,$(MAKECMDGOALS),$(MAKE) -f $(srctree)/Makefile $(goal);)
else
PHONY += $(config-goals)
$(config-goals): scripts_basic
	+$(Q)$(MAKE) $(build)=scripts/kconfig $@
endif
else

no-config := clean mrproper distclean help kernelversion
ifneq ($(strip $(filter-out $(no-config),$(or $(MAKECMDGOALS),all))),)
include include/config/auto.conf
include include/config/auto.conf.cmd

$(KCONFIG_CONFIG):
	@echo 'Configuration missing; run make defconfig or make menuconfig first.' >&2
	@false

# Match upstream's multi-target pattern rule: only one sync under parallel make.
%/config/auto.conf %/config/auto.conf.cmd %/generated/autoconf.h %/generated/rustc_cfg: $(KCONFIG_CONFIG)
	+$(Q)$(MAKE) -f $(srctree)/Makefile syncconfig
endif

export CROSS_COMPILE ?= $(CONFIG_CROSS_COMPILE:"%"=%)
export AS = $(CROSS_COMPILE)as
export LD = $(CROSS_COMPILE)ld
export CC = $(CROSS_COMPILE)gcc
export CPP = $(CC) -E
export AR = $(CROSS_COMPILE)ar
export NM = $(CROSS_COMPILE)nm
export STRIP = $(CROSS_COMPILE)strip
export OBJCOPY = $(CROSS_COMPILE)objcopy
export OBJDUMP = $(CROSS_COMPILE)objdump
export READELF = $(CROSS_COMPILE)readelf

include $(srctree)/application.mk
export KBUILD_CPPFLAGS MYAPPINCLUDE
export LINUXINCLUDE := $(MYAPPINCLUDE)
export KBUILD_CFLAGS := -Wall -Wundef -Wstrict-prototypes -fno-common -std=c99
export KBUILD_AFLAGS := -D__ASSEMBLY__
KBUILD_CPPFLAGS += -D_POSIX_C_SOURCE=200809L $(KCPPFLAGS)
KBUILD_CFLAGS += $(if $(filter y,$(CONFIG_CC_OPTIMIZE_FOR_SIZE)),-Os,-O2)
ifeq ($(CONFIG_DEBUG_INFO),y)
KBUILD_CFLAGS += -g
endif
ifeq ($(CONFIG_DEBUG_INFO_SPLIT),y)
KBUILD_CFLAGS += $(call cc-option,-gsplit-dwarf)
endif
ifeq ($(CONFIG_DEBUG_INFO_DWARF4),y)
KBUILD_CFLAGS += $(call cc-option,-gdwarf-4)
endif
ifeq ($(CONFIG_DEBUG_INFO_REDUCED),y)
KBUILD_CFLAGS += $(call cc-option,-femit-struct-debug-baseonly)
endif
KBUILD_CFLAGS += $(KCFLAGS)
KBUILD_AFLAGS += $(KAFLAGS)
export KBUILD_LDFLAGS

# An upstream built-in archive is thin and unindexed; retain all its members.
app-whole-start := -Wl,--whole-archive
app-whole-end := -Wl,--no-whole-archive
myapp-dirs := $(objs-y) $(libs-y)
myapp-objs := $(addsuffix /built-in.a,$(objs-y))
myapp-libs := $(addsuffix /lib.a,$(libs-y))
myapp-all := $(myapp-objs) $(myapp-libs)

all: myapp
prepare: scripts_basic include/generated/autoconf.h include/generated/version.h
define filechk_version.h
	echo '#define MYAPP_VERSION_CODE 65536'; \
	echo '#define MYAPP_VERSION(a,b,c) (((a) << 16) + ((b) << 8) + (c))'
endef
include/generated/version.h: FORCE
	$(call filechk,version.h)

PHONY += $(myapp-dirs)
$(myapp-dirs): prepare
	+$(Q)$(MAKE) $(build)=$@ need-builtin=1 $(if $(filter $@,$(libs-y)),$@/lib.a)
$(myapp-all): $(myapp-dirs) ;
myapp: $(myapp-all) $(srctree)/application.mk FORCE
	+$(call if_changed,myapp)
targets := myapp
-include .myapp.cmd

single-goals := $(filter %.o %.i %.s %.ll,$(MAKECMDGOALS))
ifneq ($(single-goals),)
PHONY += $(single-goals)
$(single-goals): prepare
	+$(Q)$(MAKE) $(build)=$(patsubst %/,%,$(dir $@)) $@
endif

clean:
	$(Q)$(PYTHON3) $(srctree)/tools/clean_build.py clean $(CURDIR)
mrproper: clean
	$(Q)$(PYTHON3) $(srctree)/tools/clean_build.py mrproper $(CURDIR) $(KCONFIG_CONFIG)
distclean: mrproper

help:
	@echo 'Configure: defconfig, <name>_defconfig, oldconfig, olddefconfig, savedefconfig'
	@echo 'Menus: menuconfig, nconfig, xconfig, gconfig (require host UI packages)'
	@echo 'Build: all, myapp, main/main.o (also .i, .s); O=dir or KBUILD_OUTPUT=dir'
	@echo 'Tools: CC=compiler, HOSTCC=compiler, CROSS_COMPILE=prefix; V=1 for commands'
	@echo 'Clean: clean (keep config), mrproper (remove config), distclean'
kernelversion:
	@echo 1.0
endif
.PHONY: $(PHONY)
endif
