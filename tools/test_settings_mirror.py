"""Settings saves must preserve the previous copy when any batched operation fails.

Runs the installed script's save entry point with disposable ROOT/HOME_DIR trees.
NIBOS_TEST_SETTINGS_DRIVE may name an existing disposable directory on exFAT;
the home and command fixtures remain on the host's temporary filesystem.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import signal
import time
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "rootfs/image/files/usr/lib/nibos/settings-mirror"


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


class SettingsMirrorTests(unittest.TestCase):
    @contextmanager
    def fixture(self):
        with tempfile.TemporaryDirectory(prefix="settings-home-") as h, \
                tempfile.TemporaryDirectory(prefix="settings-drive-",
                                           dir=os.environ.get("NIBOS_TEST_SETTINGS_DRIVE")) as d:
            base, drive = Path(h), Path(d)
            home, binary = base / "home", base / "bin"
            binary.mkdir()
            for name in ("a", "b", "c"):
                (home / ".config" / name).mkdir(parents=True)
            for name in ("one", "two with spaces", ".three"):
                (home / ".config" / name).write_text("new " + name)
            stats = home / ".local/share/dslot/stats.tsv"
            stats.parent.mkdir(parents=True)
            stats.write_text("play time")
            copy = drive / "nibos/settings"
            (copy / "config").mkdir(parents=True)
            (copy / "config/previous").write_bytes(b"previous complete settings\n")
            (copy / ".stamp").write_bytes(b"previous fingerprint\n")
            old = drive / "nibos/settings.old"
            old.mkdir()
            (old / "previous").write_bytes(b"earlier generation\n")
            (binary / "getent").write_text(
                "#!/bin/sh\nprintf 'nibos:x:1000:1000::/unused:/bin/sh\\n'\n")
            # Avoid consulting the host system during a fixture save.
            (binary / "systemctl").write_text("#!/bin/sh\necho stopping\n")
            wrapper = '''#!/bin/sh
set -eu
tool=${0##*/}
case "$tool" in cp) real=$TEST_CP ;; mkdir) real=$TEST_MKDIR ;; esac
if [ "$tool" = "$TEST_TOOL" ]; then
    case "${2:-}" in "$TEST_PREFIX"*)
        n=0
        [ ! -f "$TEST_COUNT" ] || n=$(cat "$TEST_COUNT")
        n=$((n + 1))
        echo "$n" > "$TEST_COUNT"
        if [ "$n" = "$TEST_AT" ]; then
            echo "$tool $n" > "$TEST_FAULT"
            [ "$tool" != cp ] || printf partial > "$2"
            echo "injected $tool failure" >&2
            exit 1
        fi ;;
    esac
fi
exec "$real" "$@"
'''
            for tool in ("cp", "mkdir"):
                (binary / tool).write_text(wrapper)
            for command in binary.iterdir():
                command.chmod(0o755)
            env = dict(os.environ, ROOT=str(drive), HOME_DIR=str(home),
                       PATH=str(binary) + os.pathsep + os.environ["PATH"],
                       TEST_CP=shutil.which("cp"), TEST_MKDIR=shutil.which("mkdir"),
                       TEST_PREFIX=str(drive / "nibos/settings.new/config") + "/.",
                       TEST_COUNT=str(base / "count"), TEST_FAULT=str(base / "fault"),
                       TEST_TOOL="none", TEST_AT="0")
            yield base, home, copy, old, env

    def save(self, env):
        return subprocess.run(["sh", str(SCRIPT), "save"], env=env,
                              capture_output=True, text=True, timeout=15)

    def failures(self, tool, positions):
        for position in positions:
            with self.subTest(tool=tool, position=position), self.fixture() as fixture:
                base, home, copy, old, env = fixture
                before, earlier = snapshot(copy), snapshot(old)
                env.update(TEST_TOOL=tool, TEST_AT=str(position))
                result = self.save(env)
                self.assertEqual((base / "fault").read_text().strip(), f"{tool} {position}")
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(snapshot(copy), before)
                self.assertEqual(snapshot(old), earlier)
                # A subsequent complete attempt must replace the failed staging copy.
                env.update(TEST_TOOL="none")
                retry = self.save(env)
                self.assertEqual(retry.returncode, 0, retry.stdout + retry.stderr)
                self.assertEqual(snapshot(copy / "config"), snapshot(home / ".config"))
                for name in ("a", "b", "c"):
                    self.assertTrue((copy / "config" / name).is_dir())
                self.assertEqual((copy / "dslot/stats.tsv").read_text(), "play time")
                self.assertFalse(copy.with_name("settings.new").exists())

    def test_failed_file_copy_preserves_previous_copy(self):
        self.failures("cp", (1, 2, 3))

    def test_failed_directory_creation_preserves_previous_copy(self):
        self.failures("mkdir", (1, 2, 4))

    def test_success_keeps_the_copy_filters(self):
        with self.fixture() as (_, home, copy, _, env):
            (home / ".config/dslot").mkdir()
            (home / ".config/dslot/retroachievements.token").write_text("test token")
            (home / ".config/pulse").mkdir()
            (home / ".config/pulse/machine").write_text("test machine")
            (home / ".config/link").symlink_to(home / ".config/one")
            result = self.save(env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((copy / "config/two with spaces").read_text(), "new two with spaces")
            self.assertEqual((copy / "config/.three").read_text(), "new .three")
            self.assertFalse((copy / "config/dslot/retroachievements.token").exists())
            self.assertFalse((copy / "config/pulse").exists())
            self.assertFalse((copy / "config/link").is_symlink())
            self.assertFalse((copy / "config/link").exists())


class SettingsTransactionTests(unittest.TestCase):
    fixture = SettingsMirrorTests.fixture
    @contextmanager
    def transaction(self):
        with self.fixture() as fixture:
            base, home, copy, old, env = fixture
            binary = base / "bin"
            # Exercise real filesystem operations without needing host root.
            (binary / "runuser").write_text("#!/bin/sh\nshift 3\nexec \"$@\"\n")
            (binary / "runuser").chmod(0o755)
            wrapper = r'''#!/usr/bin/env python3
import os
from pathlib import Path
import signal
import subprocess
import sys
name = Path(sys.argv[0]).name
args = sys.argv[1:]
key = name
if name == "rm":
    key = "rm-old" if args[-1].endswith("settings.old") else "rm-other"
countfile = Path(os.environ["GATE_DIR"]) / (key + ".count")
n = int(countfile.read_text()) + 1 if countfile.exists() else 1
countfile.write_text(str(n))
selected = os.environ.get("GATE", "") == key + ":" + str(n)
def gate(when):
    if selected and os.environ.get("GATE_WHEN") == when:
        Path(os.environ["GATE_DIR"], "reached").write_text(key + ":" + str(n))
        while True:
            signal.pause()
gate("before")
if selected and os.environ.get("GATE_WHEN") == "partial":
    target = Path(args[-1])
    if target.is_dir():
        target = target / Path(args[-2]).name
    target.write_bytes(b"incomplete copy")
    gate("partial")
if selected and os.environ.get("GATE_WHEN") == "fail":
    Path(os.environ["GATE_DIR"], "reached").write_text("failed " + key)
    sys.exit(1)
rc = subprocess.run([os.environ["REAL_" + name.upper()], *args]).returncode
if rc == 0:
    gate("after")
sys.exit(rc)
'''
            for name in ("mv", "rm", "sync", "ln", "cp"):
                env["REAL_" + name.upper()] = shutil.which(name)
                (binary / name).write_text(wrapper)
                (binary / name).chmod(0o755)
            env["GATE_DIR"] = str(base)
            yield fixture

    def invoke(self, env, action):
        return subprocess.run(["sh", str(SCRIPT), action], env=env,
                              capture_output=True, text=True, timeout=15)

    def reset_gate(self, base, env):
        env.pop("GATE", None)
        env.pop("GATE_WHEN", None)
        for p in base.glob("*.count"):
            p.unlink()
        (base / "reached").unlink(missing_ok=True)

    def pause(self, base, env, action, gate, when):
        self.reset_gate(base, env)
        env.update(GATE=gate, GATE_WHEN=when)
        proc = subprocess.Popen(["sh", str(SCRIPT), action], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, start_new_session=True)
        deadline = time.monotonic() + 8
        while not (base / "reached").exists():
            if proc.poll() is not None or time.monotonic() > deadline:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                out, err = proc.communicate(timeout=3)
                self.fail(f"boundary {gate}/{when} was not reached: {out} {err}")
            time.sleep(0.01)
        return proc

    def kill(self, proc):
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate(timeout=3)
        self.assertEqual(proc.returncode, -signal.SIGKILL)

    def test_save_recovers_every_publication_boundary(self):
        for gate, when in (("cp:1", "partial"), ("sync:1", "before"),
                           ("sync:1", "after"), ("rm-old:1", "after"),
                           ("mv:1", "after"), ("mv:2", "after"),
                           ("sync:2", "after"), ("rm-old:2", "after")):
            with self.subTest(gate=gate, when=when), self.transaction() as f:
                base, home, copy, old, env = f
                previous = snapshot(copy)
                expected = snapshot(home / ".config")
                self.kill(self.pause(base, env, "save", gate, when))
                self.reset_gate(base, env)
                # Restore into a genuinely empty home before any save can hide the gap.
                restored = base / "restored"
                restored.mkdir()
                result = self.invoke(dict(env, HOME_DIR=str(restored)), "restore")
                self.assertEqual(result.returncode, 0, result.stderr)
                actual = snapshot(restored / ".config")
                self.assertIn(actual, (snapshot_from(previous, "config/"), expected))
                retry = self.invoke(env, "save")
                self.assertEqual(retry.returncode, 0, retry.stderr)
                self.assertEqual(snapshot(copy / "config"), expected)

    def test_flush_failure_keeps_committed_generation_recoverable(self):
        for n in (1, 2):
            with self.subTest(sync=n), self.transaction() as f:
                base, _, copy, old, env = f
                previous = snapshot(copy)
                env.update(GATE=f"sync:{n}", GATE_WHEN="fail")
                result = self.invoke(env, "save")
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue((base / "reached").exists())
                self.assertEqual(snapshot(copy if n == 1 else old), previous)
                self.reset_gate(base, env)
                self.assertEqual(self.invoke(env, "save").returncode, 0)

    def test_competing_save_and_restore_cannot_change_locked_copy(self):
        with self.transaction() as f:
            base, _, copy, old, env = f
            proc = self.pause(base, env, "save", "cp:1", "partial")
            try:
                before = snapshot(copy), snapshot(old), snapshot(copy.with_name("settings.new"))
                contender = dict(env)
                contender.pop("GATE")
                for action in ("save", "restore"):
                    result = self.invoke(contender, action)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("another save or restore", result.stderr)
                    self.assertEqual((snapshot(copy), snapshot(old),
                                      snapshot(copy.with_name("settings.new"))), before)
            finally:
                self.kill(proc)
            self.reset_gate(base, env)
            self.assertEqual(self.invoke(env, "save").returncode, 0)

    def test_restore_interruption_is_retryable_without_mirroring_staging(self):
        # cp:1 stages the part, sync:1 flushes it, cp:2 publishes it as hard links.
        for gate, when in (("cp:1", "partial"), ("cp:1", "after"),
                           ("sync:1", "after"), ("cp:2", "before"), ("cp:2", "after")):
            with self.subTest(gate=gate, when=when), self.transaction() as f:
                base, home, copy, _, env = f
                (copy / "config/previous").write_bytes(b"complete restored bytes")
                # Existing settings win, and unrelated hidden files survive.
                (copy / "config/one").write_bytes(b"must not replace")
                (home / ".config/.nibos-restore.personal").write_bytes(b"keep me")
                self.kill(self.pause(base, env, "restore", gate, when))
                target = home / ".config/previous"
                if target.exists():
                    self.assertEqual(target.read_bytes(), b"complete restored bytes")
                self.reset_gate(base, env)
                result = self.invoke(env, "restore")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(target.read_bytes(), b"complete restored bytes")
                self.assertEqual((home / ".config/one").read_text(), "new one")
                self.assertEqual((home / ".config/.nibos-restore.personal").read_bytes(), b"keep me")
                self.assertEqual(target.stat().st_mode & 0o777, 0o644)
                self.assertFalse((home / ".local/state/nibos/settings-restore").exists())
                self.assertEqual((home / ".local").stat().st_mode & 0o777, 0o755)
                self.assertEqual(self.invoke(env, "save").returncode, 0)
                self.assertFalse(any("settings-restore" in p for p in snapshot(copy)))

    def test_restore_copy_and_link_errors_are_retryable(self):
        for gate in ("cp:1", "cp:2"):
            with self.subTest(gate=gate), self.transaction() as f:
                base, home, _, _, env = f
                env.update(GATE=gate, GATE_WHEN="fail")
                result = self.invoke(env, "restore")
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue((base / "reached").exists())
                self.assertFalse((home / ".config/previous").exists())
                self.reset_gate(base, env)
                result = self.invoke(env, "restore")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual((home / ".config/previous").read_bytes(),
                                 b"previous complete settings\n")

    def test_existing_destination_directory_symlink_is_rejected(self):
        with self.transaction() as (base, home, copy, _, env):
            (copy / "config/app").mkdir()
            (copy / "config/app/settings").write_text("restored")
            outside = base / "outside"
            outside.mkdir()
            (outside / "settings").write_text("existing")
            (home / ".config/app").symlink_to(outside, target_is_directory=True)
            notices = base / "notice"
            result = self.invoke(dict(env, NOTICE_DIR=str(notices)), "restore")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(snapshot(outside), {"settings": b"existing"})
            # Saving waits for restoration, so the failure must reach the shelf.
            self.assertIn("could not be put back", (notices / "settings").read_text())

    def test_successful_restore_leaves_no_notice(self):
        with self.transaction() as (base, _, _, _, env):
            notices = base / "notice"
            result = self.invoke(dict(env, NOTICE_DIR=str(notices)), "restore")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((notices / "settings").exists())

    def test_unexpected_generation_type_is_not_empty_or_disposable(self):
        for name in ("settings", "settings.old", "settings.new"):
            for action in ("save", "restore"):
                with self.subTest(name=name, action=action), self.transaction() as f:
                    _, _, copy, _, env = f
                    unexpected = copy.parent / name
                    if unexpected.exists():
                        shutil.rmtree(unexpected)
                    unexpected.write_bytes(b"unexpected retained data")
                    before = snapshot(copy.parent)
                    result = self.invoke(env, action)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("not a settings directory", result.stderr)
                    after = snapshot(copy.parent)
                    after.pop(".settings.lock", None)
                    self.assertEqual(after, before)

    def test_uncommitted_first_save_is_set_aside_not_restored(self):
        with self.transaction() as (_, home, copy, old, env):
            shutil.rmtree(copy)
            shutil.rmtree(old)
            staging = copy.with_name("settings.new")
            (staging / "config").mkdir(parents=True)
            (staging / "config/partial").write_bytes(b"unfinished save")
            result = self.invoke(env, "restore")
            # Restoration completes (so saving resumes) without restoring the staging copy.
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("set aside", result.stderr)
            self.assertFalse((home / ".config/partial").exists())
            self.assertFalse(staging.exists())
            aside = copy.with_name("settings.incomplete")
            self.assertEqual((aside / "config/partial").read_bytes(), b"unfinished save")
            self.assertEqual(self.invoke(env, "save").returncode, 0)
            self.assertEqual(snapshot(copy / "config"), snapshot(home / ".config"))


def snapshot_from(files, prefix):
    return {p.removeprefix(prefix): data for p, data in files.items() if p.startswith(prefix)}


if __name__ == "__main__":
    unittest.main()
