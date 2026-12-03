/* SPDX-License-Identifier: GPL-3.0-or-later
 * First-boot format authority: unlike blkid(8)'s exit 2, NONE excludes probe errors.
 * No writes, mounts or cached results. Output is one of blank, own, foreign;
 * anything uncertain fails without output, so the caller cannot authorize mkfs.
 */
#include <blkid/blkid.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc != 2)
        return 1;
    int fd = open(argv[1], O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    struct stat st;
    blkid_probe probe = NULL;
    const char *result = NULL, *type = NULL, *label = NULL;
    if (fd < 0 || fstat(fd, &st) || (!S_ISREG(st.st_mode) && !S_ISBLK(st.st_mode)))
        goto out;
    probe = blkid_new_probe();
    if (!probe || blkid_probe_set_device(probe, fd, 0, 0) ||
        blkid_probe_get_size(probe) <= 0 ||
        blkid_probe_enable_partitions(probe, 1) ||
        blkid_probe_set_superblocks_flags(probe, BLKID_SUBLKS_TYPE | BLKID_SUBLKS_LABEL))
        goto out;
    int rc = blkid_do_safeprobe(probe);
    if (rc == 1)
        result = "blank";
    else if (rc == 0) {
        blkid_probe_lookup_value(probe, "TYPE", &type, NULL);
        blkid_probe_lookup_value(probe, "LABEL", &label, NULL);
        result = type && label && !strcmp(type, "exfat") && !strcmp(label, "NIBOS-DATA")
                     ? "own" : "foreign";
    }
out:
    if (probe)
        blkid_free_probe(probe);
    if (fd >= 0)
        close(fd);
    if (!result) {
        fputs("data-probe: unreadable or ambiguous target; leaving it unchanged\n", stderr);
        return 1;
    }
    return puts(result) < 0 ? 1 : 0;
}
