# The boot UI

Seconds from reset with DSlot as the boot UI, measured with [`bench/boot-ui.sh`](../boot-ui.sh)
(3 boots per row unless marked, the range). Hardware: Anbernic RG DS+. The October measurements
use the development card in TF1, ROMs on the ROMS partition, kernel v7.3-rc7 and U-Boot v2026.10
in Falcon mode.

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
