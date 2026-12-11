"""Exercise the actual gh subprocess boundary with a disposable release server stub."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import test_imager_catalog as fixtures

TOOLS = Path(__file__).parent.resolve()
REVISION = 'a' * 40

# Models release ID lookup independently from tag lookup. Never contacts GitHub.
GH = '''#!/usr/bin/env python3
import json, os, pathlib, sys
root = pathlib.Path(os.environ['FAKE_GITHUB'])
state = json.loads((root / 'state.json').read_text())
args = sys.argv[1:]
endpoint = args[1]
with (root / 'calls.jsonl').open('a') as log:
    log.write(json.dumps(args) + '\\n')
release = state['release']
if '/releases/assets/' in endpoint:
    asset_id = int(endpoint.rsplit('/', 1)[1])
    sys.stdout.buffer.write((root / str(asset_id)).read_bytes())
elif endpoint.startswith('https://uploads.github.com/'):
    if state.get('fail_upload'): sys.exit(1)
    assert '/releases/123/assets?' in endpoint
    data = pathlib.Path(args[args.index('--input') + 1]).read_bytes()
    asset = dict(id=200, name='nibos.rpi-imager-manifest', state='uploaded', size=len(data))
    release['assets'].append(asset)
    (root / '200').write_bytes(b'x' * len(data) if state.get('corrupt_upload') else data)
    state['uploads'] = state.get('uploads', 0) + 1
    (root / 'state.json').write_text(json.dumps(state))
    print(json.dumps(asset))
else:
    if state.get('deleted'): sys.exit(1)
    if '/tags/' in endpoint and state.get('tag_replaced'):
        release['id'] = 124
    elif '/tags/' not in endpoint:
        assert endpoint.endswith('/releases/123')
    print(json.dumps(release))
'''


class ImagerReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        release, _ = fixtures.ImagerCatalogTests().fixture(self.root)
        release.update(draft=True, published_at=None)
        for asset in release['assets']:
            asset['browser_download_url'] = asset['browser_download_url'].replace('v1.2.3-beta1/', 'untagged-08a60d545b925373f350/')
        for asset in release['assets']:
            (self.root / str(asset['id'])).write_bytes((self.root / asset['name']).read_bytes())
        self.state = dict(release=release)
        self.save()
        binary = self.root / 'bin'
        binary.mkdir()
        (binary / 'gh').write_text(GH)
        (binary / 'gh').chmod(0o755)
        self.env = os.environ | {'FAKE_GITHUB': str(self.root),
                                'PATH': str(binary) + os.pathsep + os.environ['PATH']}
        self.output = self.root / 'output'

    def save(self):
        (self.root / 'state.json').write_text(json.dumps(self.state))

    def run_cli(self, operation, success=True, revision=REVISION):
        command = [sys.executable, str(TOOLS / 'imager-release.py'), operation,
                   '--repository', 'example/nibos', '--tag', 'v1.2.3-beta1',
                   '--directory', str(self.output), '--revision', revision]
        if operation == 'prepare':
            command += ['--board', 'test-board', '--board-name', 'Test handheld',
                        '--release-date', '2026-12-01', '--release-id', '123']
        run = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(run.returncode == 0, success, run.stderr)
        return run

    def calls(self):
        return [json.loads(line) for line in (self.root / 'calls.jsonl').read_text().splitlines()]

    def test_prepare_attach_and_identical_retry(self):
        self.run_cli('prepare')
        self.run_cli('attach')
        self.run_cli('attach')
        state = json.loads((self.root / 'state.json').read_text())
        self.assertEqual(state['uploads'], 1)
        self.assertTrue(state['release']['draft'])
        record = json.loads((self.output / 'provenance.json').read_text())
        self.assertEqual(record['revision'], REVISION)
        self.assertEqual(len(record['sources']), 3)

    def test_tag_replacement_cannot_redirect_attachment(self):
        self.run_cli('prepare')
        self.state['tag_replaced'] = True
        self.save()
        self.run_cli('attach')
        endpoints = [call[1] for call in self.calls()]
        self.assertEqual(sum('/tags/' in e for e in endpoints), 0)
        self.assertIn('https://uploads.github.com/repos/example/nibos/releases/123/assets?name=nibos.rpi-imager-manifest', endpoints)

    def test_changed_or_published_or_deleted_source_rejects_before_upload(self):
        self.run_cli('prepare')
        original = copy.deepcopy(self.state)
        for case in ('changed', 'published', 'deleted', 'tag'):
            self.state = copy.deepcopy(original)
            if case == 'changed': self.state['release']['assets'][0]['id'] += 1
            elif case == 'published': self.state['release']['draft'] = False
            elif case == 'tag': self.state['release']['tag_name'] = 'v1.2.4'
            else: self.state['deleted'] = True
            self.save()
            self.run_cli('attach', success=False)
        self.assertFalse(any(c[1].startswith('https://uploads.') for c in self.calls()))

    def test_tampered_packet_or_revision_rejects_before_upload(self):
        self.run_cli('prepare')
        self.run_cli('attach', success=False, revision='b' * 40)
        (self.output / 'nibos.rpi-imager-manifest').write_text('{}')
        self.run_cli('attach', success=False)
        self.assertFalse(any(c[1].startswith('https://uploads.') for c in self.calls()))

    def test_upload_failure_is_failure_and_never_publishes(self):
        self.run_cli('prepare')
        self.state['fail_upload'] = True
        self.save()
        self.run_cli('attach', success=False)
        self.assertTrue(json.loads((self.root / 'state.json').read_text())['release']['draft'])

    def test_corrupt_upload_fails_readback_without_publishing(self):
        self.run_cli('prepare')
        self.state['corrupt_upload'] = True
        self.save()
        self.run_cli('attach', success=False)
        self.assertTrue(json.loads((self.root / 'state.json').read_text())['release']['draft'])

    def test_differing_existing_manifest_is_not_replaced(self):
        self.run_cli('prepare')
        self.run_cli('attach')
        (self.root / '200').write_bytes(b'different catalog')
        self.run_cli('attach', success=False)
        self.assertEqual(json.loads((self.root / 'state.json').read_text())['uploads'], 1)

    def test_published_release_or_corrupt_download_never_produces_packet(self):
        self.state['release']['draft'] = False
        self.save()
        self.run_cli('prepare', success=False)
        self.assertFalse(self.output.exists())
        self.state['release']['draft'] = True
        self.save()
        (self.root / '100').write_bytes(b'corrupt')
        self.run_cli('prepare', success=False)
        self.assertFalse((self.output / 'provenance.json').exists())
        self.assertFalse((self.output / 'nibos.rpi-imager-manifest').exists())
