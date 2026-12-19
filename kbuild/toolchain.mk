# SPDX-License-Identifier: GPL-2.0-only
# Command-line assignments take precedence over these defaults, as in Linux.
export CROSS_COMPILE ?= $(CONFIG_CROSS_COMPILE:"%"=%)
ifneq ($(LLVM),)
ifneq ($(filter %/,$(LLVM)),)
LLVM_PREFIX := $(LLVM)
else ifneq ($(filter -%,$(LLVM)),)
LLVM_SUFFIX := $(LLVM)
else ifneq ($(LLVM),1)
$(error LLVM must be 1, a path ending in /, or a version suffix such as -18)
endif
export HOSTCC = $(LLVM_PREFIX)clang$(LLVM_SUFFIX)
export HOSTCXX = $(LLVM_PREFIX)clang++$(LLVM_SUFFIX)
export CC = $(LLVM_PREFIX)clang$(LLVM_SUFFIX)
export LD = $(LLVM_PREFIX)ld.lld$(LLVM_SUFFIX)
export AR = $(LLVM_PREFIX)llvm-ar$(LLVM_SUFFIX)
export NM = $(LLVM_PREFIX)llvm-nm$(LLVM_SUFFIX)
export STRIP = $(LLVM_PREFIX)llvm-strip$(LLVM_SUFFIX)
export OBJCOPY = $(LLVM_PREFIX)llvm-objcopy$(LLVM_SUFFIX)
export OBJDUMP = $(LLVM_PREFIX)llvm-objdump$(LLVM_SUFFIX)
export READELF = $(LLVM_PREFIX)llvm-readelf$(LLVM_SUFFIX)
else
export HOSTCC = gcc
export HOSTCXX = g++
export CC = $(CROSS_COMPILE)gcc
export LD = $(CROSS_COMPILE)ld
export AR = $(CROSS_COMPILE)ar
export NM = $(CROSS_COMPILE)nm
export STRIP = $(CROSS_COMPILE)strip
export OBJCOPY = $(CROSS_COMPILE)objcopy
export OBJDUMP = $(CROSS_COMPILE)objdump
export READELF = $(CROSS_COMPILE)readelf
endif
export AS = $(CROSS_COMPILE)as
export CPP = $(CC) -E
export LLVM_IAS ?= 1
CC_VERSION_TEXT = $(shell $(CC) --version 2>/dev/null | head -n 1)
cc-is-clang = $(findstring clang,$(CC_VERSION_TEXT))
# Final application linking uses the compiler driver. Honor the selected raw
# linker explicitly for Clang; GCC users select its linker via LINKER_FLAGS.
LINKER_FLAGS ?= $(if $(cc-is-clang),--ld-path=$(LD))
