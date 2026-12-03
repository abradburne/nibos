# The boot UI

Seconds from reset with DSlot as the boot UI, measured with [`bench/boot-ui.sh`](../boot-ui.sh)
(3 boots per row unless marked, the range). Hardware: Anbernic RG DS+, the development card in
TF1, ROMs on the ROMS partition. The older October measurements use kernel v7.3-rc7 and
U-Boot v2026.10 in Falcon mode; other builds are identified in their sections.

## 2026-12-02: interrupted settings restoration, beta3

Hardware: Anbernic RG DS+, official DSlot beta3 build `2cb8642`, root B on ext4,
TF1 data on exFAT, kernel `7.3.6-nibos-dirty`, DSlot `1.0.0beta2-1`, nibos-hw
`0.1.0-55`, Mesa `1:26.3.1-3`. Charger connected; charging policy unchanged.
Three reboots per variant, every run with restoration pending. Both variants include the
mount-readiness correction from [PR #5](https://github.com/abradburne/nibos/pull/5) and
copy-error correction from [PR #7](https://github.com/abradburne/nibos/pull/7).
The candidate additionally serializes saves/restores, recovers interrupted generation
publication, and publishes complete restored files without replacing existing settings.

The real restore service used its normal card/helper path with `HOME_DIR` redirected to a
fresh disposable home. The retained card mirror had a fixture of 100 new 8 KiB files and an
existing destination value; every run checked the restored bytes, UID 1000, preservation of
the existing value, and restore completion before DSlot. Real settings were preserved.
One candidate run began with the canonical mirror renamed to `settings.old`, and recovered
it before restoring. This measures a synthetic first-restoration workload, not ordinary
marker-present boots or every possible settings tree.

Clocks follow [boot-ui.sh](../boot-ui.sh): the arch counter minus CLOCK_BOOTTIME, plus the
U-Boot bootstage stash, converts DSlot's first-frame journal stamp to time from reset.
The restore column uses systemd's monotonic stamp from kernel start, a different origin.

| Variant | Restore finished, seconds from kernel start | Shelf, seconds from reset |
|---|---|---|
| Baseline | 3.216–3.414 | 4.343–4.539 |
| Candidate | 5.837–6.023 | 6.941–7.128 |

The candidate median shelf time was about 2.6 seconds longer for this first-restoration workload.
Neither variant reached the 30-second restore deadline. Baseline ran first; caches were not
controlled. These ranges do not establish a universal latency bound or a speed improvement.
The integrated baseline script SHA-256 was
`7506d6f1b0651ae2a33c6bf2a677610a85edf75c9cab43501c68dd7b4a2a644a`;
the integrated candidate was
`d7e6ced87488ec03d2e4bf1b34a07419aa1c4739253cffcc163935b7b7f41dc3`.
These include PR #5's guards; they are not identities for an independent patch before that
prerequisite is integrated. The restore unit was identical between variants.

A separate real deep-suspend/resume trial recorded an 17.376-second suspended interval,
a new kernel entry/exit pair, unchanged boot identity, newly saved fixture bytes from the actual
pre-sleep hook (the destination was absent before this cycle), and working Wi-Fi/SSH and DSlot afterward. Stock runtime was restored after
testing. No physical power-cut, freshly flashed card, or complete package/release build is
qualified by these runs.

## 2026-12-02: bounded settings mount wait

RG DS+, same 64 GB TF1 card, charger connected, no game running. Image `1.0.0-beta2`
(`4ab1661`), kernel `7.3.6-nibos-dirty`, DSlot `1.0.0beta2-1`, mesa-nibos `1:26.3.1-3`,
nibos-hw `0.1.0-55`. Patch based on `2cb8642`; both affected runtime inputs were unchanged
from beta 2. Three original boots were recorded earlier in the same session, followed by
three boots with the final runtime files; restoration was already complete in all six.

Method: the architectural-counter minus CLOCK_BOOTTIME and SPL bootstage method used by
[`boot-ui.sh`](../boot-ui.sh), using a freestanding AArch64 syscall probe and read-only stash
observations. Endpoint: DSlot's `first frame shown` journal marker, seconds from reset;
these are software observations, not camera measurements.

| Configuration | Run 1 | Run 2 | Run 3 | Median |
|---|---|---|---|---|
| Original | 3.126 | 3.198 | 3.179 | 3.179 |
| Bounded settings mount wait | 3.204 | 3.133 | 3.158 | 3.158 |

The ranges overlap. This sample is too small to distinguish a timing change or establish a
latency bound for other cards. A separate reboot with restoration pending used the real data
mount and an isolated destination: mount finished at 2.127 s, restoration at 3.900 s, DSlot
started at 3.977 s (CLOCK_BOOTTIME). The sentinel was restored as UID 1000 and an existing
destination value was retained. That probe did not rewrite the installed image.

## 2026-10-18: splash and skeleton

Build: kernel v7.3-rc7 (`0fcb05b7`) and U-Boot v2026.10 with this repository's patches, `nibos-hw`
0.1.0-16, `mesa-nibos` 1:26.2.4-2 (Panfrost only, [rootfs/mesa/](../../rootfs/mesa/README.md)).
DSlot as the boot UI, splash off unless marked, no read-ahead, network mode `boot`.

| | Kernel starts | Kernel → init | Skeleton / splash | DSlot's unit | Shelf on GL, both screens |
|---|---|---|---|---|---|
| Skeleton | 0.65 | 0.87–0.91 | skeleton 3.41–3.62 | 2.78–2.82 | **5.11–5.49** |
| Splash on (2 boots) | 0.65 | 0.91–0.93 | splash **1.50–1.52** | 2.84–2.88 | 5.10–5.28 |

## 2026-10-16: splash and shelf

Build: network mode `deferred`, the Panfrost-only Mesa.

| | Picture on both screens | DSlot's unit starts | Shelf on GL, both screens |
|---|---|---|---|
| The splash (`init=`), drawn by a child while PID 1 execs systemd | **1.52–1.53** | 2.82–2.86 | **5.20–5.24** |
| The splash's logo instead of DSlot's last frame | 1.51–1.55 | | 5.2–5.4 (buttons answer at 6.3) |

## 2026-10-16: what each change to the shelf is worth

| How both panels are driven | Shelf on both screens |
|---|---|
| SDL KMSDRM + GLES (Panfrost), Arch's Mesa | 6.77 |
| Direct KMS, software rendering (13.6 fps) | 4.62–4.75 |
| Skeleton in software first, then GL | skeleton 3.35–3.44, GL 6.34–6.44 |
| Skeleton, Mesa without LLVM | skeleton 3.31–3.61, GL 5.39–5.56 |
| Mesa loaded on a thread from DSlot's first instruction, games listed on another | skeleton 3.31–3.42, GL 5.07–5.24 |
| Plus read-ahead of the first frame's 41 MB, idle I/O priority | skeleton 3.32–3.34, GL **4.74–4.85** |
| Splash instead of the skeleton | splash 1.52–1.53, GL 5.20–5.24 |

The last two are different builds of DSlot (the splash build had no read-ahead); with both,
the shelf is at about 5.2 s. What was tried and not kept, with numbers:
[docs/boot-time.md](../../docs/boot-time.md#the-boot-ui-a-picture-at-15-s-the-shelf-at-52-s).
