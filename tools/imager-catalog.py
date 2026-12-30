#!/usr/bin/env python3
"""Make an Imager catalog from a release snapshot and its downloaded card images.

    imager-catalog.py RELEASE_JSON DIRECTORY --repository OWNER/REPO
                     --board BOARD --board-name NAME --output FILE

DIRECTORY contains SHA256SUMS and both .img.xz editions. Only metadata is written;
images are read as streams, never mounted, modified or expanded onto disk.
"""
import argparse
import datetime
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import stat
import tempfile

CHUNK = 1024 * 1024
LIMIT = 32 * 1024**3
TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]+)?")


def image_metadata(path, size, digest):
    packed, raw = hashlib.sha256(), hashlib.sha256()
    packed_size = raw_size = 0
    decoder = lzma.LZMADecompressor(memlimit=256 * CHUNK)
    if not stat.S_ISREG(path.lstat().st_mode) or not 0 < size <= LIMIT:
        raise ValueError("expected a regular image of at most 32 GiB")
    with path.open("rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("expected a regular downloaded image")
        while data := source.read(CHUNK):
            packed.update(data)
            packed_size += len(data)
            if packed_size > LIMIT or decoder.eof:
                raise ValueError("oversized image or trailing XZ data")
            while True:
                block = decoder.decompress(data, max_length=CHUNK)
                raw.update(block)
                raw_size += len(block)
                if raw_size > LIMIT:
                    raise ValueError("expanded image exceeds 32 GiB")
                data = b""
                if decoder.eof or decoder.needs_input:
                    break
            if decoder.unused_data:
                raise ValueError("expected one complete XZ stream")
    if not decoder.eof or not raw_size or raw_size % 512:
        raise ValueError("truncated XZ or invalid expanded image size")
    if packed_size != size or packed.hexdigest() != digest:
        raise ValueError("image differs from release size or SHA256SUMS")
    return dict(image_download_size=packed_size, image_download_sha256=packed.hexdigest(),
                extract_size=raw_size, extract_sha256=raw.hexdigest())


def build(release, directory, repository, board, board_name, release_date=None):
    tag = release["tag_name"]
    if not TAG.fullmatch(tag) or type(release.get("draft")) is not bool:
        raise ValueError("expected a versioned release snapshot")
    if release["draft"] and release_date is None:
        raise ValueError("draft releases require an explicit release date")
    date = release_date if release_date is not None else release["published_at"][:10]
    if datetime.date.fromisoformat(date).isoformat() != date:
        raise ValueError("expected a YYYY-MM-DD release date")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("invalid repository")
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", board):
        raise ValueError("invalid board identifier")
    if not board_name or len(board_name) > 128 or any(ord(c) < 32 for c in board_name):
        raise ValueError("invalid board name")
    assets = {}
    for asset in release["assets"]:
        if asset["name"] in assets:
            raise ValueError("duplicate release asset")
        assets[asset["name"]] = asset
    base = f"https://github.com/{repository}"
    def asset_for(name):
        asset = assets.get(name, {})
        url = asset.get("browser_download_url", "")
        # Draft download URLs use GitHub's temporary untagged identifier. The
        # public catalog must still point at the intended post-publication tag.
        draft_url = release["draft"] and re.fullmatch(
            re.escape(base) + r"/releases/download/untagged-[0-9a-f]+/" + re.escape(name), url)
        if ((url != f"{base}/releases/download/{tag}/{name}" and not draft_url)
                or type(asset.get("size")) is not int or asset["size"] <= 0
                or asset.get("state") != "uploaded"):
            raise ValueError(f"missing or incomplete release asset: {name}")
        return asset
    checksums = asset_for("SHA256SUMS")
    with (directory / "SHA256SUMS").open("rb") as source:
        content = source.read(4 * CHUNK + 1)
    if len(content) != checksums["size"] or len(content) > 4 * CHUNK:
        raise ValueError("SHA256SUMS differs from release size")
    if checksums.get("digest") not in (None, "sha256:" + hashlib.sha256(content).hexdigest()):
        raise ValueError("SHA256SUMS differs from GitHub's asset digest")
    sums = {}
    for line in content.decode("utf-8").splitlines():
        match = re.fullmatch(r"([A-Fa-f0-9]{64}) [ *](\S+)", line)
        if not match or match[2] in sums:
            raise ValueError("malformed or duplicate release checksum")
        sums[match[2]] = match[1].lower()
    entries = []
    for edition, title in (("dslot", "nibOS + DSlot — recommended"),
                           ("nibos", "Plain nibOS — advanced")):
        name = f"{edition}-{tag[1:]}-{board}.img.xz"
        asset = asset_for(name)
        url = f"{base}/releases/download/{tag}/{name}"
        if name not in sums:
            raise ValueError(f"missing image checksum: {name}")
        metadata = image_metadata(directory / name, asset["size"], sums[name])
        if asset.get("digest") not in (None, "sha256:" + metadata["image_download_sha256"]):
            raise ValueError(f"image differs from GitHub's asset digest: {name}")
        entries.append(dict(name=f"{title} ({tag[1:]})", url=url, website=base,
                            description="Fresh installation: back up games, saves and settings first.",
                            icon=f"https://raw.githubusercontent.com/{repository}/{tag}/rootfs/splash/pictures/logo.png",
                            release_date=date, devices=[board], init_format="none", **metadata))
    result = {"imager": {"devices": [dict(name=board_name, tags=[board],
                description="TF1 firmware card", matching_type="exclusive", capabilities=[])]},
            "os_list": entries}
    validate_catalog(result)
    return result


# The image-leaf contract is pinned to Imager v2.0.12's os-list-schema.json.
# This checks the narrower nibOS shape, not arbitrary Imager repository documents.
def validate_catalog(value):
    if set(value) != {"imager", "os_list"}:
        raise ValueError("unexpected catalog shape")
    devices = value["imager"]["devices"]
    if not isinstance(devices, list) or len(devices) != 1:
        raise ValueError("expected exactly one device")
    device = devices[0]
    if (not isinstance(device.get("name"), str) or not device["name"]
            or not isinstance(device.get("description"), str)
            or device.get("matching_type") != "exclusive" or device.get("capabilities") != []
            or not isinstance(device.get("tags"), list) or len(device["tags"]) != 1
            or not isinstance(device["tags"][0], str) or not device["tags"][0]):
        raise ValueError("invalid device contract")
    entries = value["os_list"]
    if not isinstance(entries, list) or len(entries) != 2:
        raise ValueError("expected both image editions")
    for entry in entries:
        for key in ("name", "description", "icon", "url", "extract_sha256",
                    "image_download_sha256", "release_date", "website", "init_format"):
            if not isinstance(entry.get(key), str) or not entry[key]:
                raise ValueError(f"missing or invalid image field: {key}")
        for key in ("extract_size", "image_download_size"):
            if type(entry.get(key)) is not int or not 0 < entry[key] <= LIMIT:
                raise ValueError(f"invalid image size: {key}")
        if (entry.get("devices") != device["tags"] or entry["init_format"] != "none"
                or entry["extract_size"] % 512):
            raise ValueError("invalid device linkage or customization contract")
        for key in ("extract_sha256", "image_download_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", entry[key]):
                raise ValueError("invalid SHA256")
        for key in ("url", "icon", "website"):
            if not entry[key].startswith("https://"):
                raise ValueError("expected HTTPS URL")
        if datetime.date.fromisoformat(entry["release_date"]).isoformat() != entry["release_date"]:
            raise ValueError("invalid release date")
    if entries[0]["url"] == entries[1]["url"]:
        raise ValueError("duplicate image URL")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--board", required=True)
    parser.add_argument("--board-name", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--release-date", help="YYYY-MM-DD; required for a draft")
    args = parser.parse_args()
    catalog = build(json.loads(args.release.read_text()), args.directory,
                    args.repository, args.board, args.board_name, args.release_date)
    # Keep a previous complete catalog until both editions have been verified.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent,
                                         delete=False) as output:
            temporary = Path(output.name)
            json.dump(catalog, output, indent=2, ensure_ascii=False)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, args.output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(f"Verified both editions; wrote {args.output}")


if __name__ == "__main__":
    main()
