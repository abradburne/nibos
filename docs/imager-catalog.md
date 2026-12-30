# Maintaining the Imager catalog

The [workflow](../.github/workflows/imager.yml) verifies a draft release's card
images and attaches `nibos.rpi-imager-manifest` **before publication**. The
maintainer publishes the draft after inspection; CI never publishes it. This
sequence also supports immutable releases, which cannot accept later uploads.

## Release sequence

1. Push the reviewed code and release tag. Stage both card images and SHA256SUMS
   on a **draft** ([releasing](releasing.md#3-signing-and-publishing)). Find its ID:

   ```sh
   gh api repos/OWNER/REPO/releases --paginate --jq '.[] | select(.tag_name == "v1.0.0-beta6" and .draft) | .id'
   ```

   Substitute the repository and tag; confirm exactly one matching draft.
2. Open Actions → Imager catalog → Run workflow. Select the reviewed code branch
   or tag; enter the draft's numeric ID, release tag and planned `YYYY-MM-DD` date.
   Reuse the date on retries. Both jobs must succeed.
3. Inspect the attached catalog and the `imager-catalog` artifact. Its
   `provenance.json` records the code revision, board, date, release ID, source
   asset identities and catalog hash. Keep it with the release records.
4. Review the complete draft and publish it yourself. Check the catalog and image
   downloads, then link the [installation guide](install-imager.md) from the sites.

The workflow must exist on the default branch before manual dispatch is available.
A release-building workflow can explicitly dispatch it after staging assets and
wait for success. Do not trigger it after publication. Attachment to an already
published release is refused; use a new draft for the first rollout.

## Integrity and permissions

The [release helper](../tools/imager-release.py) downloads by asset ID and the
[generator](../tools/imager-catalog.py) checks names, repository-bound URLs,
SHA256SUMS, advertised sizes, GitHub digests when present, and complete single XZ
streams. One streaming pass computes compressed and expanded hashes and sizes;
expanded images are never stored. The decoder is limited to 256 MiB and images
to 32 GiB. No card, loop device or mount is involved. Only standard-library Python
and the runner's `gh` are needed. These integrity checks do not add a signature or
change OTA trust.

Draft downloads use temporary `untagged-…` URLs, accepted only for drafts in the
same repository. Catalog URLs always use the intended public release tag.
The generator checks the narrow nibOS contract based on
[Imager v2.0.12's image schema](https://github.com/raspberrypi/rpi-imager/blob/v2.0.12/doc/json-schema/os-list-schema.json):
required fields/types, two distinct images, SHA256 values, positive sizes, device
linkage and `init_format: none`. This is not a generic JSON Schema validator.
Regression controls reject missing fields, wrong types and unsafe customization.

GitHub requires push-capable credentials even to read drafts: **both jobs need
`contents: write`**. Preparation performs no API writes. Tokens are supplied only
to helper steps; checkout retains no credentials. A separate token-free verifier
would require transferring both archives through Actions artifacts; this workflow
avoids that additional storage and machinery.

Before attachment, the helper checks provenance, rereads the verified release ID,
requires the same draft and source identities, and uploads through that ID. Tag
changes cannot redirect the upload. It reads the uploaded catalog back byte for
byte. An identical existing catalog is a no-op; differing or incomplete assets
stop the run. Nothing is deleted or overwritten. Inspect upload failures before
manually removing any incomplete generated asset and retrying.

Both jobs use the dispatch commit (`github.sha`). Rerun the original run to reuse
its revision; reproduce locally from that revision and recorded inputs. GitHub
provides no transaction across source checks and attachment: keep other editors
idle while staging and inspect the final draft before publishing. Never move a
released tag or replace a released image.

## Local generation and scope

For read-only inspection, download release JSON, both images and SHA256SUMS into
one directory. From the repository root:

```sh
. tools/lib.sh
python3 tools/imager-catalog.py out/imager/release.json out/imager \
  --repository OWNER/REPO --board "$NIBOS_BOARD" --board-name "$BOARD_NAME" \
  --output out/imager/nibos.rpi-imager-manifest
```

Drafts additionally need `--release-date YYYY-MM-DD`. Output is replaced atomically
only after both editions pass. The configured board must have modern
`nibos-<version>-<board>.img.xz` and `dslot-<version>-<board>.img.xz` assets.
Legacy filenames, multiple boards, provisioning integration, default-catalog
submission and a hosted latest-release feed are outside this contribution.
