// SPDX-License-Identifier: GPL-2.0
/*
 * bootlog_raw: diagnostic only.
 * Periodically mirror the kernel log buffer into the last 1 MiB of the
 * unused tail of the logfs partition (/dev/block/sda13), so the log survives
 * a bootloop and can be read from TWRP with a plain dd.
 */
#include <linux/kernel.h>
#include <linux/init.h>
#include <linux/kthread.h>
#include <linux/delay.h>
#include <linux/fs.h>
#include <linux/file.h>
#include <linux/err.h>
#include <linux/string.h>
#include <linux/kmsg_dump.h>
#include <linux/device.h>
#include <linux/vmalloc.h>
#include <linux/mutex.h>
#include <linux/printk.h>

#define BOOTLOG_PART_OFFSET (7 * 1024 * 1024)
#define BOOTLOG_MAX         (1024 * 1024)

static struct file *bootlog_filp;
static struct task_struct *bootlog_task;
static struct kmsg_dumper bootlog_dumper;
static char *bootlog_buf;
static DEFINE_MUTEX(bootlog_mutex);

static int bootlog_try_open(void)
{
	static const char * const paths[] = {
		"/dev/block/sda13",
		"/dev/sda13",
		"/dev/block/by-name/logfs",
		NULL
	};
	int i;

	if (bootlog_filp && !IS_ERR(bootlog_filp))
		return 0;
	for (i = 0; paths[i]; i++) {
		struct file *f = filp_open(paths[i], O_WRONLY | O_LARGEFILE, 0);
		if (!IS_ERR(f)) {
			bootlog_filp = f;
			return 0;
		}
	}
	return -ENOENT;
}

static void bootlog_dump_once(void)
{
	size_t len = 0;
	loff_t pos = BOOTLOG_PART_OFFSET;
	ssize_t ret;

	if (!bootlog_buf)
		return;
	if (bootlog_try_open())
		return;
	if (!mutex_trylock(&bootlog_mutex))
		return;
	kmsg_dump_rewind(&bootlog_dumper);
	if (kmsg_dump_get_buffer(&bootlog_dumper, true, bootlog_buf,
				 BOOTLOG_MAX, &len) && len > 0) {
		ret = kernel_write(bootlog_filp, bootlog_buf, len, &pos);
		(void)ret;
	}
	mutex_unlock(&bootlog_mutex);
}

static void bootlog_panic_cb(struct kmsg_dumper *d,
			     enum kmsg_dump_reason reason)
{
	bootlog_dump_once();
}

static int bootlog_thread(void *data)
{
	while (!kthread_should_stop()) {
		bootlog_dump_once();
		msleep(1000);
	}
	return 0;
}

static int __init bootlog_raw_init(void)
{
	int ret;

	bootlog_buf = vmalloc(BOOTLOG_MAX);
	if (!bootlog_buf)
		return -ENOMEM;
	ret = devtmpfs_mount();
	printk(KERN_INFO "bootlog_raw: init, devtmpfs_mount=%d\n", ret);
	memset(&bootlog_dumper, 0, sizeof(bootlog_dumper));
	bootlog_dumper.dump = bootlog_panic_cb;
	bootlog_dumper.max_reason = KMSG_DUMP_OOPS;
	kmsg_dump_register(&bootlog_dumper);
	bootlog_task = kthread_run(bootlog_thread, NULL, "bootlogd");
	if (IS_ERR(bootlog_task)) {
		printk(KERN_ERR "bootlog_raw: kthread_run failed\n");
		return PTR_ERR(bootlog_task);
	}
	return 0;
}
late_initcall(bootlog_raw_init);
