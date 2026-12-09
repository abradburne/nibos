"""First-boot format authority, using only disposable regular files and guarded commands.

Run on Linux with cc, libblkid headers, exfatprogs and e2fsprogs installed:
    python3 -m unittest discover -s tools -p test_firstboot_data.py -v
Actual partition creation/mounting is covered separately by tools/test-image.sh.
"""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SOURCE = REPO / "rootfs/image/files/usr/lib/nibos/firstboot-data"


class FirstbootData(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="nibos-firstboot-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.part = self.root / "partition"
        with self.part.open("wb") as target:
            target.truncate(64 * 1024 * 1024)
        self.marker = self.root / "progress"
        self.log = self.root / "commands"
        self.probe = self.root / "data-probe"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-O2",
                        str(REPO / "rootfs/data-probe/data-probe.c"), "-lblkid",
                        "-o", str(self.probe)], check=True)
        self.env = dict(os.environ, PATH=str(self.bin) + ":" + os.environ["PATH"],
                        DISK=str(self.root / "not-a-device"), MARKER=str(self.marker),
                        DATA_PROBE=str(self.probe), FIXTURE_PART=str(self.part),
                        COMMAND_LOG=str(self.log))
        self.stub("lsblk", 'printf "%s nibos-data\\n" "$FIXTURE_PART"')
        for name in ("sfdisk", "partx", "mkfs.exfat", "mount", "umount"):
            self.stub(name, f'echo "{name}" >> "$COMMAND_LOG"; exit 73')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)
        return path

    def digest(self):
        with self.part.open("rb") as target:
            return hashlib.file_digest(target, "sha256").hexdigest()

    def run_fb(self, state=b"creating\n"):
        self.marker.unlink(missing_ok=True)
        if state is not None:
            self.marker.write_bytes(state)
        return subprocess.run(["sh", str(SOURCE)], env=self.env,
                              capture_output=True, timeout=10)

    def test_invalid_progress_never_succeeds_or_touches_target(self):
        for state in (None, b"", b"unknown\n", b"done\nextra\n", b"d\0one\n",
                      b"done\n\n", b"factory\r\n"):
            with self.subTest(state=state):
                result = self.run_fb(state)
                self.assertNotEqual(result.returncode, 0, result.stderr)
                self.assertFalse(self.log.exists())

    def test_failure_leaves_a_shelf_notice_and_success_does_not(self):
        notices = self.root / "notice"
        self.env["NOTICE_DIR"] = str(notices)
        self.env["DATA_PROBE"] = str(self.stub("probe", "exit 1"))
        self.assertNotEqual(self.run_fb(b"creating\n").returncode, 0)
        self.assertIn("could not be set up", (notices / "firstboot-data").read_text())
        shutil.rmtree(notices)
        self.assertEqual(self.run_fb(b"done\n").returncode, 0)
        self.assertFalse(notices.exists())

    def test_done_needs_no_probe_or_disk(self):
        self.probe.unlink()
        self.assertEqual(self.run_fb(b"done\n").returncode, 0)
        self.assertFalse(self.log.exists())

    def test_unmounted_default_state_cannot_complete(self):
        self.env.pop("MARKER")
        self.stub("mountpoint", "exit 1")
        self.stub("sleep", "exit 0")
        result = subprocess.run(["sh", str(SOURCE)], env=self.env,
                                capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"state partition unavailable", result.stderr)
        self.assertFalse(self.log.exists())

    def test_failed_or_invalid_probe_preserves_progress_and_bytes(self):
        before = self.digest()
        for state in (b"creating\n", b"formatting\n"):
            for body in ("exit 1", "exit 127", "echo blank; exit 1", "echo unknown"):
                with self.subTest(state=state, body=body):
                    self.env["DATA_PROBE"] = str(self.stub("probe", body))
                    self.assertNotEqual(self.run_fb(state).returncode, 0)
                    self.assertEqual(self.marker.read_bytes(), state)
                    self.assertFalse(self.log.exists())
                    self.assertEqual(self.digest(), before)

    def test_blank_can_request_format_and_failed_format_stays_pending(self):
        before = self.digest()
        result = self.run_fb()
        self.assertEqual(result.returncode, 73)
        self.assertEqual(self.log.read_text(), "mkfs.exfat\n")
        self.assertEqual(self.marker.read_bytes(), b"formatting\n")
        self.assertEqual(self.digest(), before)

    def test_real_format_then_mount_failure_can_retry_without_reformat(self):
        formatter = shutil.which("mkfs.exfat")
        self.stub("mkfs.exfat", '[ "$4" = "$FIXTURE_PART" ] && [ -f "$4" ] || exit 91\n'
                  'echo mkfs.exfat >> "$COMMAND_LOG"\n'
                  f'exec "{formatter}" "$@"')
        self.assertEqual(self.run_fb().returncode, 73)  # mount is still guarded
        self.assertEqual(self.marker.read_bytes(), b"formatting\n")
        subprocess.run(["fsck.exfat", "-n", str(self.part)], check=True, capture_output=True)
        before = self.digest()
        self.assertEqual(self.run_fb(b"formatting\n").returncode, 73)
        self.assertEqual(self.log.read_text(), "mkfs.exfat\nmount\nmount\n")
        self.assertEqual(self.digest(), before)

    def test_termination_after_mount_cleans_up_without_completing(self):
        mount = self.root / "mount"
        mount.mkdir()
        mounted = self.root / "mounted"
        self.env.update(FIXTURE_MOUNT=str(mount), FIXTURE_MOUNTED=str(mounted),
                        DATA_PROBE=str(self.stub("probe", "echo own")))
        self.stub("mktemp", 'printf "%s\\n" "$FIXTURE_MOUNT"')
        self.stub("mount", 'touch "$FIXTURE_MOUNTED"; kill -TERM "$PPID"; exit 0')
        self.stub("mountpoint", 'test -e "$FIXTURE_MOUNTED"')
        self.stub("umount", 'echo umount >> "$COMMAND_LOG"; rm "$FIXTURE_MOUNTED"')
        self.assertNotEqual(self.run_fb(b"formatting\n").returncode, 0)
        self.assertFalse(mounted.exists())
        self.assertFalse(mount.exists())
        self.assertEqual(self.log.read_text(), "umount\n")
        self.assertEqual(self.marker.read_bytes(), b"formatting\n")

    def test_existing_filesystems_are_never_reformatted(self):
        for kind in ("own", "foreign"):
            command = ["mkfs.exfat", "-q", "-L", "NIBOS-DATA"] if kind == "own" else [
                "mkfs.ext4", "-q", "-F"]
            subprocess.run(command + [str(self.part)], check=True, capture_output=True)
            before = self.digest()
            for state in (b"creating\n", b"formatting\n"):
                with self.subTest(kind=kind, state=state):
                    self.log.unlink(missing_ok=True)
                    result = self.run_fb(state)
                    if kind == "own" and state == b"formatting\n":
                        self.assertEqual(result.returncode, 73)  # guarded mount fails
                        self.assertEqual(self.log.read_text(), "mount\n")
                        self.assertEqual(self.marker.read_bytes(), state)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(self.marker.read_bytes(), b"done\n")
                        self.assertFalse(self.log.exists())
                    self.assertEqual(self.digest(), before)

    def test_partition_discovery_error_or_duplicates_cannot_mutate(self):
        for body in ('echo "$FIXTURE_PART nibos-data"; exit 1',
                     'printf "%s nibos-data\\n" "$FIXTURE_PART" "$FIXTURE_PART"'):
            self.stub("lsblk", body)
            for state in (b"factory\n", b"creating\n", b"formatting\n"):
                self.assertNotEqual(self.run_fb(state).returncode, 0)
                self.assertEqual(self.marker.read_bytes(), state)
                self.assertFalse(self.log.exists())

    def test_progress_write_failure_cannot_authorize_format(self):
        self.stub("sync", "exit 1")
        self.assertNotEqual(self.run_fb().returncode, 0)
        self.assertEqual(self.marker.read_bytes(), b"creating\n")
        self.assertFalse(self.log.exists())

    def test_progress_directory_sync_failure_cannot_authorize_format(self):
        self.env["FIXTURE_DIRECTORY"] = str(self.root)
        self.stub("sync", '[ "$1" != "$FIXTURE_DIRECTORY" ] || exit 1\n'
                  'exec /usr/bin/sync "$@"')
        self.assertNotEqual(self.run_fb().returncode, 0)
        self.assertEqual(self.marker.read_bytes(), b"formatting\n")
        self.assertFalse(self.log.exists())

    def test_unreadable_or_empty_table_cannot_authorize_creation(self):
        self.stub("lsblk", "exit 0")
        for body in ('[ "$1" = -d ] && exit 1; echo mutation >> "$COMMAND_LOG"; exit 73',
                     '[ "$1" = -d ] && exit 0; echo mutation >> "$COMMAND_LOG"; exit 73'):
            self.stub("sfdisk", body)
            self.assertNotEqual(self.run_fb().returncode, 0)
            self.assertEqual(self.marker.read_bytes(), b"creating\n")
            self.assertFalse(self.log.exists())

    def test_real_read_error_cannot_authorize_format(self):
        library = self.root / "read-error.so"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
                        str(REPO / "tools/tests/firstboot-read-error.c"), "-ldl",
                        "-o", str(library)], check=True)
        self.env.update(LD_PRELOAD=str(library), FAULT_TARGET=str(self.part))
        for kind in ("blank", "own", "foreign"):
            if kind != "blank":
                command = ["mkfs.exfat", "-q", "-L", "NIBOS-DATA"] if kind == "own" else [
                    "mkfs.ext4", "-q", "-F"]
                subprocess.run(command + [str(self.part)], check=True, capture_output=True)
            before = self.digest()
            # The same helper must distinguish this fixture without the injected error.
            control = subprocess.run([str(self.probe), str(self.part)], capture_output=True)
            self.assertEqual(control.returncode, 0)
            self.assertEqual(control.stdout.decode().strip(), kind)
            for state in (b"creating\n", b"formatting\n"):
                with self.subTest(kind=kind, state=state):
                    self.assertNotEqual(self.run_fb(state).returncode, 0)
                    self.assertEqual(self.marker.read_bytes(), state)
                    self.assertFalse(self.log.exists())
                    self.assertEqual(self.digest(), before)

    def test_probe_rejects_missing_empty_directory_symlink(self):
        empty = self.root / "empty"
        empty.touch()
        link = self.root / "link"
        link.symlink_to(self.part)
        fifo = self.root / "fifo"
        os.mkfifo(fifo)
        for path in (self.root / "absent", empty, self.root, link, fifo):
            result = subprocess.run([str(self.probe), str(path)], capture_output=True,
                                    timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b"")


if __name__ == "__main__":
    unittest.main()
