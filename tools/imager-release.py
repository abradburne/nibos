#!/usr/bin/env python3
"""Prepare or attach an Imager catalog to a draft. Never publish a release.

imager-release.py prepare|attach --repository OWNER/REPO --tag TAG --directory DIR
    --revision COMMIT [--release-id ID --board BOARD --board-name NAME --release-date YYYY-MM-DD]

Needs gh authentication. prepare reads release assets; attach writes only the
catalog asset, by verified release ID. Failed uploads need manual inspection.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

catalog = runpy.run_path(str(Path(__file__).with_name('imager-catalog.py')))
NAME = 'nibos.rpi-imager-manifest'
FIELDS = ('id', 'name', 'size', 'digest', 'state', 'browser_download_url')


def api(endpoint, destination=None, upload=None):
    command = ['gh', 'api', endpoint]
    if destination is not None:
        command += ['-H', 'Accept: application/octet-stream']
        with destination.open('wb') as output:
            subprocess.run(command, stdout=output, check=True, timeout=1200)
        return None
    if upload is not None:
        command += ['--method', 'POST', '-H', 'Content-Type: application/json', '--input', str(upload)]
    return json.loads(subprocess.check_output(command, timeout=120))


def require_draft(release, tag):
    if (release.get('draft') is not True or release.get('tag_name') != tag
            or type(release.get('id')) is not int or release['id'] <= 0):
        raise ValueError('expected the requested draft release; published releases are refused')


def selected_assets(release, names):
    result = {}
    for asset in release['assets']:
        if asset['name'] in result:
            raise ValueError('duplicate release asset')
        result[asset['name']] = {key: asset.get(key) for key in FIELDS}
    if not names <= result.keys():
        raise ValueError('missing source asset')
    return {name: result[name] for name in names}


def prepare(repository, tag, directory, revision, board, board_name, release_date, release_id):
    if not board or not board_name or not release_date or not release_id or release_id <= 0:
        raise ValueError('prepare requires board, board name, release date and numeric release ID')
    release = api(f'repos/{repository}/releases/{release_id}')
    require_draft(release, tag)
    if release['id'] != release_id:
        raise ValueError('unexpected release ID')
    names = {'SHA256SUMS'} | {f'{e}-{tag[1:]}-{board}.img.xz' for e in ('nibos', 'dslot')}
    assets = selected_assets(release, names)
    directory.mkdir(parents=True, exist_ok=False)
    for name, asset in assets.items():
        if (type(asset['id']) is not int or asset['id'] <= 0
                or asset['state'] != 'uploaded' or Path(name).name != name
                or type(asset['size']) is not int
                or not 0 < asset['size'] <= (4 * 1024**2 if name == 'SHA256SUMS' else catalog['LIMIT'])):
            raise ValueError('invalid source asset identity')
        api(f"repos/{repository}/releases/assets/{asset['id']}", directory / name)
    result = catalog['build'](release, directory, repository, board, board_name, release_date)
    content = (json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode()
    (directory / NAME).write_bytes(content)
    record = dict(repository=repository, tag=tag, revision=revision, release_id=release['id'],
                  release_date=release_date, board=board, board_name=board_name,
                  sources=assets, manifest_sha256=hashlib.sha256(content).hexdigest())
    (directory / 'provenance.json').write_text(json.dumps(record, indent=2) + '\n')
    print(f"Verified draft {release['id']}; catalog ready for attachment")


def attach(repository, tag, directory, revision):
    record = json.loads((directory / 'provenance.json').read_text())
    content = (directory / NAME).read_bytes()
    if (record['repository'] != repository or record['tag'] != tag
            or record['revision'] != revision
            or hashlib.sha256(content).hexdigest() != record['manifest_sha256']
            or type(record['release_id']) is not int or record['release_id'] <= 0):
        raise ValueError('catalog provenance mismatch')
    manifest = json.loads(content)
    catalog['validate_catalog'](manifest)
    release_id = record['release_id']
    release = api(f'repos/{repository}/releases/{release_id}')
    require_draft(release, tag)
    if selected_assets(release, set(record['sources'])) != record['sources']:
        raise ValueError('source assets changed after verification')
    existing = [a for a in release['assets'] if a['name'] == NAME]
    if existing:
        asset = existing[0]
        if len(existing) != 1 or asset['state'] != 'uploaded' or type(asset['id']) is not int:
            raise ValueError('incomplete or duplicate catalog; inspect the release manually')
        previous = directory / 'existing-manifest'
        api(f"repos/{repository}/releases/assets/{asset['id']}", previous)
        if previous.read_bytes() != content:
            raise ValueError('existing catalog differs; no asset was overwritten')
        print('Existing catalog matches; release left unchanged')
        return
    # Bind the upload to the verified ID. Never resolve a tag again to choose a destination.
    uploaded = api(
        f'https://uploads.github.com/repos/{repository}/releases/{release_id}/assets?name={NAME}',
        upload=directory / NAME)
    if (type(uploaded.get('id')) is not int or uploaded['id'] <= 0
            or uploaded.get('name') != NAME or uploaded.get('state') != 'uploaded'
            or uploaded.get('size') != len(content)):
        raise ValueError('upload incomplete; inspect the release manually before retrying')
    if uploaded.get('digest') not in (None, 'sha256:' + record['manifest_sha256']):
        raise ValueError('uploaded digest differs; do not publish this release')
    readback = directory / 'uploaded-manifest'
    api(f"repos/{repository}/releases/assets/{uploaded['id']}", readback)
    if readback.read_bytes() != content:
        raise ValueError('uploaded catalog failed readback; do not publish this release')
    print(f'Attached and read back catalog on draft {release_id}; inspect it before publishing')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('prepare', 'attach'))
    parser.add_argument('--repository', required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--revision', required=True, help='reviewed generator commit SHA')
    parser.add_argument('--board')
    parser.add_argument('--board-name')
    parser.add_argument('--release-date')
    parser.add_argument('--release-id', type=int)
    args = parser.parse_args()
    if (not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', args.repository)
            or not catalog['TAG'].fullmatch(args.tag)
            or not re.fullmatch(r'[0-9a-f]{40}', args.revision)):
        parser.error('invalid repository, tag or revision')
    if args.operation == 'prepare':
        prepare(args.repository, args.tag, args.directory, args.revision,
                args.board, args.board_name, args.release_date, args.release_id)
    else:
        attach(args.repository, args.tag, args.directory, args.revision)


if __name__ == '__main__':
    main()
