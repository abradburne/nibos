# First-boot data initialization

## 2026-12-02: preserve probe and progress errors

RG DS+, installed beta3 based on `2cb8642d`, Arch Linux ARM, util-linux/libblkid 2.42.4-1
and glibc 2.43. The candidate's ARM helper was compiled against the device's headers and
linked on the device with its native GNU ld 2.46 and libraries. The full native GCC image
builder was not run.

Initializer latency, three alternating samples per implementation, seconds:

| Implementation | Samples | Median | Range |
|---|---|---|---|
| Stock beta3 | 0.2998, 0.3286, 0.3054 | 0.3054 | 0.2998–0.3286 |
| Candidate | 0.2996, 0.2958, 0.3078 | 0.2996 | 0.2958–0.3078 |

Each run used the actual initializer against an independently checked 128 MiB disposable
file-backed loop, an ext4 progress marker and an existing data partition. It included probing,
formatting exFAT, mounting, directory creation, unmounting and progress publication. DSlot
was idle. These are initializer measurements, excluding partition creation and reset/boot;
the small sample does not establish a speed improvement. Physical-card results follow below;
physical power loss was not tested.

The Linux host's focused regression tests are run with:

```sh
python3 -m unittest discover -s tools -p test_firstboot_data.py -v
```

Device tests exercised real blank/exFAT/ext4 probes, injected read failures, invalid progress,
actual systemd completion postconditions and genuine loop-image formatting/mounting. Both
`creating` and `formatting` retries retained an independently written save without another
format. Termination immediately after a real mount cleaned it up and left progress pending.
`fsck.exfat -n` passed. During these isolated tests, the live initializer and its real
progress/completion markers were unchanged.

The whole-image integration entry point is
[`tools/test-image.sh`](../../tools/test-image.sh), run as root on Linux against a disposable
copy of a compressed image. A beta3 root-A overlay containing this initializer, helper and
updated integrity list is a test artifact, not a full rebuilt or signed release.

The final on-device run passed all 81 checks, including partition creation, both resume
states, foreign-filesystem preservation, reimaging with a retained save, integrity checks and
booted-container settings/radio checks. The containers had private networking and bounded
memory. The installed image lacks `cmp`, so this run supplied a read-only `cmp -s` adapter;
equal, different, empty and missing-file controls passed before the suite. No production
script was replaced during that isolated run. Test loops, mounts, fixture files and the device lock
were released, prior sleep masks restored and DSlot left active.

The same candidate was then installed in Fresh mode on a 59.5 GiB TF1 card through the
desktop installer's headless write helper in an MXT USB reader. The helper wrote and read
back all 7,265,583,104 image bytes, verified SSH public-key provisioning and exited successfully;
the reader was safely powered off. This exercised the shared writer, not the graphical flow.
The root-A overlay test image's SHA-256 was
`204b87e773e19f719ef81278221c0c43deea0812c630a4fbb79a5e64c85f4df4`.

The genuine first-boot journal recorded `NIBOS-DATA ready` and successful initializer
completion before an owner-initiated clean power-off. After the owner restarted it, the
data partition was mounted as exFAT with the expected directories; the initializer and
helper hashes matched the tested image. Root verification checked 44,536 files, zero failures.
The initial boot's ordinary data mount was not independently observed before that manual
power-off; successful mounting was checked on the subsequent boots.

Before/after reset measurements used the unmodified
[`bench/boot-ui.sh`](../boot-ui.sh), three runs each. DSlot's first frame on both panels,
seconds from reset:

| Installation | Samples | Median | Range |
|---|---|---|---|
| Stock beta3 | 3.23, 3.16, 3.14 | 3.16 | 3.14–3.23 |
| Candidate | 3.25, 3.09, 3.12 | 3.12 | 3.09–3.25 |

The ranges overlap; no speed improvement is claimed. On all three candidate resets, Wi-Fi
returned, the data filesystem and GPT partition identities stayed constant, an independently
written sentinel retained its exact bytes, and progress/completion/integrity marker hashes
were unchanged. The temporary sentinel and benchmark probes were removed, the device lock
released and DSlot/iwd left active with the candidate installed. Interrupted-operation and
read-error controls were confined to disposable fixtures; no physical power-cut qualification
or full native GCC image build is claimed.
