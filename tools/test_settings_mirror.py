"""Settings saves must preserve the previous copy when any batched operation fails.

Runs the installed script's save entry point with disposable ROOT/HOME_DIR trees.
NIBOS_TEST_SETTINGS_DRIVE may name an existing disposable directory on exFAT;
the home and command fixtures remain on the host's temporary filesystem.
"""

from contextlib import contextmanager
import os
from pathlib import Path
import shutil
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
            # Avoid consulting or syncing the host system during a fixture save.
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


if __name__ == "__main__":
    unittest.main()
