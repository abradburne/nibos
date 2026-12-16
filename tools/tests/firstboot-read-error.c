/* SPDX-License-Identifier: GPL-3.0-or-later
 * Inject EIO only for the disposable fixture inode; leave the shell and marker readable.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
static int fault(int fd) {
    struct stat a, b; const char *path = getenv("FAULT_TARGET");
    return path && fstat(fd, &a) == 0 && stat(path, &b) == 0 && a.st_dev == b.st_dev && a.st_ino == b.st_ino;
}
ssize_t read(int fd, void *b, size_t n) {
    if (fault(fd)) { errno = EIO; return -1; }
    ssize_t (*real)(int, void *, size_t) = dlsym(RTLD_NEXT, "read");
    return real(fd, b, n);
}
ssize_t pread(int fd, void *b, size_t n, off_t o) {
    if (fault(fd)) { errno = EIO; return -1; }
    ssize_t (*real)(int, void *, size_t, off_t) = dlsym(RTLD_NEXT, "pread");
    return real(fd, b, n, o);
}
ssize_t pread64(int fd, void *b, size_t n, off64_t o) {
    if (fault(fd)) { errno = EIO; return -1; }
    ssize_t (*real)(int, void *, size_t, off64_t) = dlsym(RTLD_NEXT, "pread64");
    return real(fd, b, n, o);
}
