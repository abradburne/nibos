import copy
import hashlib
import importlib.util
import json
import lzma
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("imager_catalog", Path(__file__).with_name("imager-catalog.py"))
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)


class ImagerCatalogTests(unittest.TestCase):
    def fixture(self, directory):
        release = dict(tag_name="v1.2.3-beta1", draft=False, published_at="2026-12-01T00:00:00Z", id=123, assets=[])
        lines = []
        raw = bytes(range(256)) * 4
        for edition in ("nibos", "dslot"):
            name = f"{edition}-1.2.3-beta1-test-board.img.xz"
            edition_raw = raw if edition == "dslot" else raw[::-1]
            packed = lzma.compress(edition_raw)
            (directory / name).write_bytes(packed)
            digest = hashlib.sha256(packed).hexdigest()
            lines.append(f"{digest}  {name}\n")
            release['assets'].append(dict(id=100+len(release['assets']), name=name, size=len(packed), state="uploaded",
                digest="sha256:" + digest,
                browser_download_url=f"https://github.com/example/nibos/releases/download/v1.2.3-beta1/{name}"))
        sums = ''.join(lines).encode()
        (directory / 'SHA256SUMS').write_bytes(sums)
        release['assets'].append(dict(id=102, name="SHA256SUMS", size=len(sums), state="uploaded",
            digest="sha256:" + hashlib.sha256(sums).hexdigest(),
            browser_download_url="https://github.com/example/nibos/releases/download/v1.2.3-beta1/SHA256SUMS"))
        return release, raw

    def build(self, release, directory):
        return catalog.build(release, directory, "example/nibos", "test-board", "Test handheld")

    def test_both_editions_have_exact_digests_sizes_and_no_customization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release, raw = self.fixture(root)
            result = self.build(release, root)
            self.assertEqual(result, self.build(release, root))
            self.assertTrue(result['os_list'][0]['name'].startswith('nibOS + DSlot'))
            for entry in result['os_list']:
                expected = raw if entry['name'].startswith('nibOS + DSlot') else raw[::-1]
                self.assertEqual(entry['extract_sha256'], hashlib.sha256(expected).hexdigest())
                self.assertEqual(entry['extract_size'], len(raw))
                self.assertEqual(entry['devices'], ['test-board'])
                self.assertEqual(entry['init_format'], 'none')

    def test_incomplete_foreign_duplicated_or_wrong_release_cannot_produce_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release, _ = self.fixture(root)
            for case in range(6):
                bad = copy.deepcopy(release)
                if case == 0: bad['draft'] = True
                elif case == 1: bad['assets'].pop(0)
                elif case == 2: bad['assets'].append(bad['assets'][0])
                elif case == 3: bad['assets'][0]['browser_download_url'] = 'https://foreign.invalid/image'
                elif case == 4: bad['tag_name'] = 'v1.2.4'
                else: bad['assets'][0]['state'] = 'starter'
                with self.assertRaises(ValueError): self.build(bad, root)

    def test_corrupt_truncated_concatenated_and_oversized_streams_reject(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'image.xz'
            packed = lzma.compress(b'x' * 512)
            for content in (packed[:-1], packed + packed, b'not XZ'):
                path.write_bytes(content)
                with self.assertRaises((ValueError, EOFError, lzma.LZMAError)):
                    catalog.image_metadata(path, len(content), hashlib.sha256(content).hexdigest())
            path.write_bytes(packed)
            with self.assertRaises(ValueError): catalog.image_metadata(path, len(packed), '0' * 64)
            from unittest.mock import patch
            with patch.object(catalog, 'LIMIT', len(packed) + 1):
                with self.assertRaises(ValueError): catalog.image_metadata(path, len(packed), hashlib.sha256(packed).hexdigest())

    def test_cli_failure_keeps_previous_catalog_and_leaves_no_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release, _ = self.fixture(root)
            (root / 'release.json').write_text(json.dumps(release))
            output = root / 'nibos.rpi-imager-manifest'
            output.write_text('previous complete catalog')
            (root / release['assets'][0]['name']).write_bytes(b'corrupt')
            before = sorted(p.name for p in root.iterdir())
            run = subprocess.run([sys.executable, str(Path(__file__).with_name('imager-catalog.py')),
                str(root / 'release.json'), str(root), '--repository', 'example/nibos',
                '--board', 'test-board', '--board-name', 'Test handheld', '--output', str(output)],
                capture_output=True, timeout=10)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(output.read_text(), 'previous complete catalog')
            self.assertEqual(sorted(p.name for p in root.iterdir()), before)

    def test_draft_needs_explicit_stable_date(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release, _ = self.fixture(root)
            release.update(draft=True, published_at=None)
            with self.assertRaises(ValueError): self.build(release, root)
            result = catalog.build(release, root, "example/nibos", "test-board", "Test handheld", "2026-12-01")
            self.assertEqual(result, catalog.build(release, root, "example/nibos", "test-board", "Test handheld", "2026-12-01"))
            self.assertEqual(result['os_list'][0]['release_date'], '2026-12-01')
            with self.assertRaises(ValueError):
                catalog.build(release, root, "example/nibos", "test-board", "Test handheld", "2026-02-30")

    def test_draft_temporary_urls_never_escape_into_public_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release, _ = self.fixture(root)
            release.update(draft=True, published_at=None)
            for asset in release['assets']:
                asset['browser_download_url'] = asset['browser_download_url'].replace(
                    'v1.2.3-beta1/', 'untagged-08a60d545b925373f350/')
            def build():
                return catalog.build(release, root, "example/nibos", "test-board", "Test handheld", "2026-12-01")
            result = build()
            self.assertTrue(all('/download/v1.2.3-beta1/' in e['url'] for e in result['os_list']))
            release.update(draft=False, published_at='2026-12-01T00:00:00Z')
            with self.assertRaises(ValueError): build()
            release['draft'] = True
            release['assets'][0]['browser_download_url'] = 'https://github.com/other/nibos/releases/download/untagged-abcdef/image.xz'
            with self.assertRaises(ValueError): build()

    def test_contract_rejects_missing_fields_wrong_types_and_unsafe_customization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            release, _ = self.fixture(root)
            valid = self.build(release, root)
            catalog.validate_catalog(valid)
            # Independent list from Imager v2.0.12's image-leaf required fields,
            # plus nibOS's download hash, website and no-customization contract.
            required = ('name', 'description', 'icon', 'url', 'extract_size',
                        'extract_sha256', 'image_download_size', 'release_date',
                        'devices', 'image_download_sha256', 'website', 'init_format')
            self.assertTrue(set(required) <= valid['os_list'][0].keys())
            for key in required:
                for invalid in (None, [], False):
                    bad = copy.deepcopy(valid)
                    if invalid is None: del bad['os_list'][0][key]
                    else: bad['os_list'][0][key] = invalid
                    with self.subTest(field=key, invalid=invalid):
                        with self.assertRaises(ValueError): catalog.validate_catalog(bad)
            for key, invalid in [('devices', ['other-board']), ('init_format', 'systemd'),
                                 ('extract_size', 513), ('image_download_size', 0),
                                 ('extract_sha256', 'bad'), ('release_date', '2026-02-30'),
                                 ('url', 'http://example.invalid/image')]:
                bad = copy.deepcopy(valid)
                bad['os_list'][0][key] = invalid
                with self.assertRaises(ValueError): catalog.validate_catalog(bad)
            bad = copy.deepcopy(valid)
            bad['os_list'][1]['url'] = bad['os_list'][0]['url']
            with self.assertRaises(ValueError): catalog.validate_catalog(bad)

    def test_missing_duplicate_or_corrupt_checksums_never_authorize_an_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for case in range(3):
                release, _ = self.fixture(root)
                path = root / 'SHA256SUMS'
                lines = path.read_text().splitlines(keepends=True)
                content = ''.join(lines[1:] if case == 0 else lines + [lines[0]] if case == 1 else ['malformed\n'])
                path.write_text(content)
                release['assets'][-1].update(size=len(content.encode()), digest=None)
                with self.assertRaises(ValueError): self.build(release, root)
