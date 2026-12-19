# Application policy; independent of the selected Kbuild implementation.
# Use MYAPPINCLUDE when you must reference the include/ directory.
# Needed to be compatible with the O= option
MYAPPINCLUDE    := \
		$(if $(KBUILD_SRC), -I$(srctree)/include) \
		-Iinclude -include include/generated/autoconf.h

KBUILD_CPPFLAGS := -D__MYAPP__


objs-y		:= main
libs-y		:= lib


quiet_cmd_myapp = LD      $@
      cmd_myapp = $(CC) $(LINKER_FLAGS) $(LDFLAGS) -o $@                          \
      -Wl,--start-group $(app-whole-start) $(myapp-objs) $(app-whole-end) $(myapp-libs) -Wl,--end-group $(LDLIBS)

