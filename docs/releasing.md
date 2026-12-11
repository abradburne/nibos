# Releasing

How a nibOS release is made, in the order it is made, so that every release goes the same way.
The build half is one script, [`tools/release-build.sh`](../tools/release-build.sh); the rest
needs a person: the key, the GitHub account, a device. 0.1.0-alpha4 (2026-10-27) is the first
release made to this page; alpha1 to alpha3 were made by the same steps by hand, and the traps
below are theirs.

Releases come from the **public trees**: this repository, and beside it `dslot-public`,
`nibcase-public`, `inktick-public`, `DSperate` and `inkdot`. Work done in a private tree is
ported first (`git format-patch` | `git am`), and the public trees are what the images and the
source offer are built from.

## 1. The trees

1. **The emulators are up to date with their upstreams.** Before every release, run
   `tools/check-upstream.sh`. It compares every pinned source the DSlot edition builds with its
   upstream (the libretro cores in `nibcase-public`, gba-ds, the DSperate pin, Mesa,
   PortMaster, Pocket Native; nibOS's forks against the branch the release builds, mGBA
   against the commit GBA DS pins, since it moves only with GBA DS) and lists those that have moved on, with a link to what
   changed. For each one `BEHIND`, read what changed and take it unless it is risky for this
   release (a beta is fix-only: a large rewrite can wait for the next one; say so in the
   release notes' known issues if it fixes something players hit). Take it in the **public**
   tree the release is built from, then check it on the device, the old build against the new:
   for a core, `nibcase-test --bench CORE ROM --frames N --state-check --frame PNG` from boot
   and again with `--press` into gameplay, comparing the cost per frame and the video and audio
   hashes (nibcase-public's `docs/validation.md` keeps the results). Commit the pin and the
   results together. Then run the check again: it should list only what you chose to leave.
   DSlot, nibcase, inkdot and inktick are built from their checkouts, so they are whatever is
   committed (step 2); DSperate's pin must also be moved past any packaging commit that should
   ship (0.1.0-beta1 lost its `[achievements]` to a pin left behind).
2. Everything for the release is committed in each tree the images are built from, and pushed
   where it has a remote (the source offer names those commits).
3. `CHANGELOG.md`: the `## Unreleased` section becomes `## <version>`. Commit it. The section
   is also the release's **What's new** on the device: `tools/make-image.sh` writes it, as
   plain text (`tools/whats-new.py`), to `/usr/share/nibos/whats-new.txt`, which DSlot's System
   → Help shows. Nothing is copied by hand, so write it to be read on the touch screen.
4. Tag it, annotated: `git tag -a v<version> -m "nibOS <version>: <one line>"`. The images are
   stamped with this commit (`NIBOS_BUILD`), and the script refuses a tag that isn't at HEAD.

## 2. The build

```
tools/release-build.sh <version>
```

It checks that this tree is clean at the tag and that the project trees are clean checkouts,
then, logged to `out/release-build-<version>.log`:

1. Rebuilds `nibos-hw` in the VM (`hw/out`). `SKIP_BUILD=1` builds take the newest package
   there, so without this a change under `hw/` would not ship (0.1.0-alpha2's `nib update`
   lacked its bad-root refusal for that reason).
2. Builds both images, `VERSION=<version> SKIP_BUILD=1 tools/make-image.sh` and `--dslot`, from
   the public trees (`DSLOT_SRC`, `NIBCASE_SRC`, `INKTICK_SRC`; alpha4's first build took the
   private `nibcase` beside the repository and had to be thrown away).
3. Runs `tools/test-image.sh` on both images, then `tools/test-update.sh` on each, one at a
   time: they share the VM's loop devices, and two at once fail with "Device or resource busy".
4. With `SOURCES=1` only (skipped since 1.0.0-beta1), collects the corresponding source from `out/sources-cache` (shared by every release; only
   what changed is fetched) into `out/sources-<version>` and packs it. It wants
   `out/sources-<version>/SOURCES.md` first: copy the previous release's, change the version,
   and read it through for anything else that changed (the DSlot version, the projects' commits).

Kernel and U-Boot are not rebuilt here: a release that changes them is built once without
`SKIP_BUILD` first ([building.md](building.md)).

## 3. Signing and publishing

1. Release notes: `out/release-notes-<version>.md`, from the previous release's. What changed,
   updating from the earlier releases, installing fresh, the key, known issues.
2. Sign, with the update key (minisign Ed25519, key ID `41B02B0D6ED49D26`; the passphrase is
   asked for):

   ```
   tools/make-release.sh --key ~/.minisign/nibos-update.key --channel stable \
     --notes out/release-notes-<version>.md out/work-nibos-<version>-rgds out/work-nibos-<version>-rgds-dslot
   ```

   The alphas are all on the `stable` channel. It writes `out/release-<version>/`: for each
   edition the `.img.xz`, `.manifest.json`, `.minisig` and `.slot`, then `SHA256SUMS`. The card
   images are `nibos-<version>-rg-ds-plus.img.xz` and `dslot-<version>-rg-ds-plus.img.xz`; the
   update files keep `nibos-<version>-rgds[-dslot].*`, which installed devices look for.
3. Push this tree and the tag (`git push origin main v<version>`), and the project trees.
4. Stage a draft GitHub release, named `nibOS <version>`, not a prerelease:

   ```
   gh release create v<version> --draft --verify-tag --title "nibOS <version>" \
     --notes-file out/release-notes-<version>.md out/release-<version>/*
   gh release upload v<version> out/sources-<version>/nibos-<version>-sources-*.tar.zst \
     out/sources-<version>/nibos-<version>-sources-manifest.tsv out/sources-<version>/SOURCES.md
   ```

5. Run the [Imager catalog workflow](imager-catalog.md#release-sequence) for this
   draft and its planned release date. Inspect its artifact and confirm
   `nibos.rpi-imager-manifest` is attached. Stage any source-offer assets before
   proceeding too: immutable releases cannot accept later uploads.
6. Publish the draft in GitHub after reviewing the complete asset set. A device's
   updater reads the manifests from here, so publication makes the release live
   for every device. Check the catalog download before linking the
   [Imager installation guide](install-imager.md) from the sites.

## 4. Checking it

1. The OTA, on a device on the previous release: `nib update check`, `nib update download`
   (about 370 MB; a few minutes), `nib update apply`, and the restart. `nib update`'s second
   line is the status; the notes follow it, so never search the whole output for a word. After
   the restart: the new version in `/usr/lib/nibos/release`, `nibos-boot-good` confirmed, the
   root check clean, and whatever the release changed.
2. The sites, both: `nibos-site-public` (https://nibos.alanb.dev, nibOS's image) and
   `dslot-site-public` (https://dslot.alanb.dev, DSlot's image). In each, the release block in
   `zola.toml` (version, tag, date, commit, the image's file name, size and sha256 from
   `SHA256SUMS`), `content/download.md` (which releases it updates from, the release notes:
   nibOS's changes on one, DSlot's and the emulators' on the other), and any manual page the
   release changes. Push both, and check both live pages.

## What not to do

- Don't force-move a tag; make a new release instead. (The tool that helps here is refused a
  forced push anyway.)
- Don't run two of the VM's image jobs at once.
- Don't build the DSlot edition with a private tree beside the repository standing in for a
  public one; the source offer must name public commits.
