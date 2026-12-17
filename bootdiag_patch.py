#!/usr/bin/env python3
"""Boot-loop diagnostics: add BOOTPROBE printk points to init/main.c and
extend CONFIG_CMDLINE for verbose initcall tracing + pstore console."""
from pathlib import Path

p = Path("common/init/main.c")
s = p.read_text()


def sub(old, new):
    global s
    n = s.count(old)
    if n != 1:
        raise SystemExit("BOOTPROBE patch anchor count %d for %r" % (n, old[:70]))
    s = s.replace(old, new, 1)


# start_kernel: first marker after basic setup vars
sub("\tchar *command_line;\n\tchar *after_dashes;\n\n\tset_task_stack_end_magic(&init_task);",
    "\tchar *command_line;\n\tchar *after_dashes;\n\n\tpr_err(\"BOOTPROBE:00 start_kernel entry\\n\");\n\tset_task_stack_end_magic(&init_task);")

# initcall level boundaries
sub("\ttrace_initcall_level(initcall_level_names[level]);\n\tfor (fn = initcall_levels[level]; fn < initcall_levels[level+1]; fn++)\n\t\tdo_one_initcall(initcall_from_entry(fn));\n}",
    "\tpr_err(\"BOOTPROBE:20 initcall level %d (%s) begin\\n\", level, initcall_level_names[level]);\n\ttrace_initcall_level(initcall_level_names[level]);\n\tfor (fn = initcall_levels[level]; fn < initcall_levels[level+1]; fn++)\n\t\tdo_one_initcall(initcall_from_entry(fn));\n\tpr_err(\"BOOTPROBE:21 initcall level %d end\\n\", level);\n}")

# do_basic_setup
sub("static void __init do_basic_setup(void)\n{\n\tcpuset_init_smp();\n\tdriver_init();\n\tinit_irq_proc();\n\tdo_ctors();\n\tusermodehelper_enable();\n\tdo_initcalls();\n}",
    "static void __init do_basic_setup(void)\n{\n\tpr_err(\"BOOTPROBE:30 do_basic_setup begin\\n\");\n\tcpuset_init_smp();\n\tdriver_init();\n\tpr_err(\"BOOTPROBE:31 driver_init done\\n\");\n\tinit_irq_proc();\n\tdo_ctors();\n\tusermodehelper_enable();\n\tpr_err(\"BOOTPROBE:32 do_initcalls begin\\n\");\n\tdo_initcalls();\n\tpr_err(\"BOOTPROBE:33 do_initcalls done\\n\");\n}")

# kernel_init
sub("\tint ret;\n\n\tkernel_init_freeable();\n\t/* need to finish all async __init code before freeing the memory */\n\tasync_synchronize_full();",
    "\tint ret;\n\n\tpr_err(\"BOOTPROBE:01 kernel_init enter\\n\");\n\tkernel_init_freeable();\n\tpr_err(\"BOOTPROBE:02 kernel_init_freeable returned\\n\");\n\t/* need to finish all async __init code before freeing the memory */\n\tasync_synchronize_full();\n\tpr_err(\"BOOTPROBE:03 async_synchronize_full done\\n\");")
sub("\tsystem_state = SYSTEM_RUNNING;\n\tnuma_default_policy();", "\tsystem_state = SYSTEM_RUNNING;\n\tpr_err(\"BOOTPROBE:04 system_state=SYSTEM_RUNNING\\n\");\n\tnuma_default_policy();")
sub("\tdo_sysctl_args();\n\n\tif (ramdisk_execute_command) {", "\tdo_sysctl_args();\n\tpr_err(\"BOOTPROBE:05 do_sysctl_args done\\n\");\n\n\tif (ramdisk_execute_command) {")

# kernel_init_freeable
sub("\twait_for_completion(&kthreadd_done);\n", "\twait_for_completion(&kthreadd_done);\n\tpr_err(\"BOOTPROBE:10 kernel_init_freeable start\\n\");\n")
sub("\tdo_pre_smp_initcalls();\n\tlockup_detector_init();", "\tdo_pre_smp_initcalls();\n\tpr_err(\"BOOTPROBE:11 pre_smp_initcalls done\\n\");\n\tlockup_detector_init();")
sub("\tsmp_init();\n\tsched_init_smp();", "\tsmp_init();\n\tpr_err(\"BOOTPROBE:12 smp_init done\\n\");\n\tsched_init_smp();")
sub("\tdo_basic_setup();\n\n\tkunit_run_all_tests();", "\tdo_basic_setup();\n\tpr_err(\"BOOTPROBE:13 do_basic_setup returned\\n\");\n\n\tkunit_run_all_tests();")
sub("\tconsole_on_rootfs();\n", "\tconsole_on_rootfs();\n\tpr_err(\"BOOTPROBE:14 console_on_rootfs done\\n\");\n")
sub("\tif (init_eaccess(ramdisk_execute_command) != 0) {\n\t\tramdisk_execute_command = NULL;\n\t\tprepare_namespace();\n\t}\n",
    "\tif (init_eaccess(ramdisk_execute_command) != 0) {\n\t\tramdisk_execute_command = NULL;\n\t\tprepare_namespace();\n\t}\n\tpr_err(\"BOOTPROBE:15 prepare_namespace block done\\n\");\n")
sub("\tintegrity_load_keys();\n}", "\tintegrity_load_keys();\n\tpr_err(\"BOOTPROBE:16 kernel_init_freeable return\\n\");\n}")

p.write_text(s)

# command line: verbose kernel log + initcall_debug + panic_print
cfg = Path("common/arch/arm64/configs/gki_defconfig")
cs = cfg.read_text()
needle = 'CONFIG_CMDLINE="'
for line in cs.splitlines():
    if line.startswith(needle) and line.endswith('"'):
        val = line[len(needle):-1]
        extra = " loglevel=8 ignore_loglevel initcall_debug printk.time=1 panic_print=0x1f pstore.compress=none devtmpfs.mount=1"
        if "initcall_debug" not in val:
            cs = cs.replace(line, needle + val + extra + '"', 1)
        break
else:
    raise SystemExit("CONFIG_CMDLINE line not found")
import re
cs = re.sub(r'^CONFIG_LOCALVERSION=.*$', 'CONFIG_LOCALVERSION="-android12-phantom-gki"', cs, flags=re.M)
cs = cs.replace('CONFIG_LOCALVERSION_AUTO=y', '# CONFIG_LOCALVERSION_AUTO is not set')
cs = cs.replace('CONFIG_MODULE_SCMVERSION=y', '# CONFIG_MODULE_SCMVERSION is not set')
cfg.write_text(cs)
Path("common/.scmversion").write_text("")
print("BOOTPROBE patch applied: init/main.c markers + cmdline + localversion")
