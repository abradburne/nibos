# The kernel and U-Boot patches

nibOS runs mainline Linux and mainline U-Boot with 31 patches, in three sets each: generic
(any board), SoC (the RK3568) and board (the RG DS+). The build applies them in that order.
Each patch is `git format-patch` output whose message says why it exists, what it was measured
to do and whether it could go upstream; this page puts those reasons side by side.

A patch is named by its tree, set and number: kernel `rk3568/0004` is
[`socs/rk3568/kernel/patches/0004-…`](../../socs/rk3568/kernel/patches/).

"Board-specific hack" means a change that buys boot time on this hardware in a way the upstream
project wouldn't take as it is; each such message says what a general fix would look like.

## Linux (at `KERNEL_COMMIT`, v7.3.6)

| Patch | What | Why, as measured | Upstream |
|---|---|---|---|
| [generic/0001](../../kernel/patches/0001-init-open-the-console-after-mounting-root.patch) | `init/main.c`: open the console after mounting root | fbcon holds the console lock while its modeset powers the panels on (~0.33 s), and the root mount waited for it; now the mount (~85 ms) overlaps the panels and init starts 0.66–0.72 s into the kernel | Board-specific hack |
| [generic/0002](../../kernel/patches/0002-wifi-rtw88-sdio-resume-the-host-interface-before-the.patch) | rtw88 SDIO: resume the host interface before the first MAC access | A cold RTL8821CS has its SDIO host interface suspended, so the chip version read as 0 (set up as the wrong cut), every boot logged `-110` errors, and any later suspend never woke | Candidate |
| [generic/0003](../../kernel/patches/0003-wifi-rtw88-sdio-power-the-card-off-in-suspend-withou.patch) | rtw88 SDIO: power the card off in suspend without WoWLAN | Kept powered through deep sleep, the chip stopped answering; powered off and set up again, Wi-Fi is back ~1.9 s after waking (4/4 cycles) | Candidate |
| [generic/0004](../../kernel/patches/0004-power-supply-rk817-let-userspace-lower-the-charge-vo.patch) | rk817 charger: writable `constant_charge_voltage` (4.1 V up) | Battery protect: charged to 4.1 V the cell stops at about 80-85% with the battery connected; turning charging off instead disconnected it and unplugging cut the power ([battery.md](battery.md)) | Candidate |
| [generic/0005](../../kernel/patches/0005-ASoC-codecs-aw88166-start-the-amp-once-the-stream-ru.patch) | aw88166: start the amp from the DAI trigger too | The DAPM start runs before the I2S clock; at resume every try failed and the speakers stayed silent until the stream was closed. 10/10 suspend cycles with each tuning ([audio.md](audio.md#the-amps-after-suspend)) | Candidate |
| [generic/0006](../../kernel/patches/0006-watchdog-dw_wdt-keep-the-pre-timeout-mode-a-bootload.patch) | dw_wdt: keep the pre-timeout (IRQ) mode a bootloader left running; ping within one stage in it | The RG DS+ never comes back from the watchdog's own reset (a CRU global reset: it hangs before SPL), only from a restart through the RK817 PMIC; in IRQ mode the first stage panics (the panic pre-timeout governor) and the panic restarts through the PMIC. Probe used to switch SPL's IRQ mode back to plain reset | Candidate |
| [generic/0007](../../kernel/patches/0007-power-supply-rk817-refresh-plug-state-in-read-props.patch) | rk817 charger: refresh `plugged_in` from `RK817_SYS_STS` in `rk817_read_props()` | If a plug-in/out IRQ is missed across suspend, `online` and the charging LED trigger stayed stale indefinitely; `rk817_resume()` now reconciles hardware plug state right away | Candidate |
| [generic/0008](../../kernel/patches/0008-power-supply-rk817-check-finished-cell-voltage.patch) | rk817 charger: validate full charge and reseed a drifting counter at protected termination | Prevents `CHARGE_FINISH` from resetting SOC to 100% below the full target and recovers counter drift from the OCV table ([battery.md](battery.md)) | Candidate |
| [generic/0009](../../kernel/patches/0009-power-supply-rk817-cancel-monitor-work-on-shutdown.patch) | rk817 charger: cancel monitor workqueue in `.shutdown` | Prevents the 8 s `rk817_charging_monitor` (which fires at `t_wake + 8 s`, right on top of post-sleep power-off) from holding `i2c-0` or `rk808->regmap->mutex` across `smp_send_stop()` | Candidate |
| [rk3568/0001](../../socs/rk3568/kernel/patches/0001-i2c-mfd-regulator-rk3x-rk8xx-register-at-subsys_init.patch) | rk3x I2C, rk8xx and its regulators at `subsys_initcall` | The SD controllers need the RK817 for their 1.8 V rail and deferred to late initcalls: the root card started at 1.29 s into the kernel, now at 0.26 s | Board-specific hack |
| [rk3568/0002](../../socs/rk3568/kernel/patches/0002-mmc-dw_mmc-rockchip-use-a-short-data-timeout-while-t.patch) | dw_mmc-rockchip: a 10 ms data timeout while tuning | A tuning phase whose block never arrives waited 112 ms; SDR104 tuning took 0.03–0.51 s, now 24–100 ms | Candidate |
| [rk3568/0003](../../socs/rk3568/kernel/patches/0003-drm-rockchip-set-up-the-fbdev-client-from-a-work-ite.patch) | rockchip-drm: set up the fbdev client from a work item | The first modeset (the better part of a second of panel sleeps) ran inside a component bind, holding every probe the root mount waits for | Candidate (RFC) |
| [rk3568/0004](../../socs/rk3568/kernel/patches/0004-clk-rockchip-rk3568-keep-clk_rtc32k_frac-running.patch) | RK3568: keep `clk_rtc32k_frac` running | With the PMU's 32 kHz clock gated, TF-A's power-down never completes and every suspend hangs ([suspend-and-wifi.md](suspend-and-wifi.md)) | Candidate, for discussion |
| [rk3568/0005](../../socs/rk3568/kernel/patches/0005-mfd-rk8xx-skip-SLPPIN_DN_FUN-and-wait-for-DEV_OFF.patch) | rk8xx: disable PMIC IRQ and skip `SLPPIN_DN_FUN` on shutdown, run `DEV_OFF` in `POWER_OFF_PREPARE` (with atomic fallback), and wait 100 ms | Prevents `smp_send_stop()` from stranding `i2c-0` / `regmap->mutex` (which left the RK817 powered on with `OFF_SOURCE=0x04` after power-off) and avoids back-to-back writes to `0xf4` ([deep-sleep.md](../design/deep-sleep.md)) | Candidate |
| [rg-ds-plus/0001](../../boards/rg-ds-plus/kernel/patches/0001-drm-panel-jadard-jd9365da-h3-add-Anbernic-RG-DS-pane.patch) | Jadard driver: the RG DS+'s JD9165 panels | The panels, from the stock device tree's init sequences; the top one flips its scan with MADCTL | Candidate (with a DT binding) |
| [rg-ds-plus/0002](../../boards/rg-ds-plus/kernel/patches/0002-drm-panel-jadard-jd9365da-h3-probe-asynchronously.patch) | Jadard driver: probe asynchronously | Both panels' power-on ran inside the driver's initcall and blocked every initcall after it: 0.81 s of a 2.03 s kernel start | Candidate |
| [rg-ds-plus/0003](../../boards/rg-ds-plus/kernel/patches/0003-drm-panel-jadard-jd9365da-h3-RG-DS-reset-in-probe-sl.patch) | RG DS+ panels: reset in probe, the sleep-out wait in enable | The panels powered on one after the other; now the second initialises while the first waits: on at 0.55 and 0.61 s instead of 0.70 and 0.84 s | Board-specific as written |

## U-Boot (at `UBOOT_TAG`, v2026.10)

| Patch | What | Why, as measured | Upstream |
|---|---|---|---|
| [generic/0001](../../uboot/patches/0001-cmd-bootstage-add-bootstage-mark-name.patch) | `bootstage mark NAME` | Lets the measuring build time each step of its boot command | Candidate |
| [generic/0002](../../uboot/patches/0002-spl-atf-boot-Linux-through-TF-A-Falcon-mode.patch) | SPL boots Linux through TF-A (Falcon mode) | No U-Boot proper: the kernel starts 0.65 s after reset instead of 0.89 s | Candidate |
| [generic/0003](../../uboot/patches/0003-blk-stop-the-partition-scan-at-the-first-unused-entr.patch) | The partition scan stops at the first unused GPT entry | 116 empty entries, each a re-read of the GPT: 0.15 s of every boot | Board-specific hack |
| [generic/0004](../../uboot/patches/0004-lib-build-the-kernel-decompressors-with-O3-and-unali.patch) | The kernel decompressors built with -O3 and unaligned access | With U-Boot's -Os and -mstrict-align, LZ4 ran at 50 MB/s and zstd at 16 MB/s on the RK3568 | Board-specific hack |
| [rk3568/0001](../../socs/rk3568/uboot/patches/0001-board_f-turn-the-data-cache-on-before-relocation-on-.patch) | The data cache on before relocation | With it off, U-Boot spent 0.92 s before relocation; afterwards 0.14 s to its boot command | Board-specific hack |
| [rk3568/0002](../../socs/rk3568/uboot/patches/0002-clk-rk3568-double-the-SD-card-clock-the-controller-d.patch) | The SD clock: ask the CRU for double (the controller halves it) | "50 MHz" was 25 MHz: the 11.75 MB kernel read in 0.98 s instead of 0.50 s | Candidate |
| [rk3568/0003](../../socs/rk3568/uboot/patches/0003-mmc-rockchip_dw_mmc-UHS-SDR104-for-the-RK3568-SD-car.patch) | dw_mmc: UHS SDR104 for the RK3568's SD card | 1.8 V signalling, IO-domain order, CRU phases and tuning: the kernel loads in 107 ms instead of 0.33 s, and Falcon mode pays | Candidate (as a series to split) |
| [rk3568/0004](../../socs/rk3568/uboot/patches/0004-rockchip-rk3568-ungate-clk_rtc32k_frac-in-SPL.patch) | RK3568: ungate `clk_rtc32k_frac` in SPL | Only U-Boot proper opened the gate; under Falcon every suspend hung. 10/10 suspend cycles with it | Candidate |
| [rk3568/0005](../../socs/rk3568/uboot/patches/0005-rockchip-rk3568-make-the-WDT-and-TSADC-trigger-a-fir.patch) | RK3568: the watchdog and the TSADC trigger a first global reset | As on PX30 and as proposed upstream: it resets the pins too. It doesn't bring the RG DS+ back from a watchdog reset (it hangs before SPL after either kind; SPL's log and LED showed it never ran); kernel generic/0006 does that through the PMIC | Candidate (proposed) |
| [rg-ds-plus/0001](../../boards/rg-ds-plus/uboot/patches/0001-rockchip-rk3568-RG-DS-hold-A-at-power-on-to-boot-the.patch) | A held at power-on boots the fallback U-Boot | A kernel or bootloader under test that hangs costs a restart, not a card reader | Board-specific (nibOS's recovery) |
| [rg-ds-plus/0002](../../boards/rg-ds-plus/uboot/patches/0002-rockchip-rk3568-RG-DS-run-the-CPU-at-1608-MHz-to-unp.patch) | The CPU at 1608 MHz to unpack the kernel | gunzip of the kernel took 0.54 s at 816 MHz, 0.28 s at 1608 | Board-specific |
| [rg-ds-plus/0003](../../boards/rg-ds-plus/uboot/patches/0003-rockchip-rk3568-RG-DS-UHS-in-SPL-but-not-while-A-is-.patch) | UHS in SPL, but not while A is held | Falcon's 17.5 MB read: 0.73 s at High Speed, 0.25 s at SDR104; a hanging UHS init can't take the escape hatch with it | Board-specific |
| [rg-ds-plus/0004](../../boards/rg-ds-plus/uboot/patches/0004-rockchip-rk3568-RG-DS-A-B-slots-for-the-Falcon-FIT.patch) | A/B slots: SPL picks slot A's or B's Falcon FIT from a boot control block | An update writes the slot that isn't running; a slot that never reaches its boot UI hands back by itself after three tries ([ab-rollback.md](../design/ab-rollback.md)) | Board-specific (nibOS's scheme) |
| [rg-ds-plus/0005](../../boards/rg-ds-plus/uboot/patches/0005-rockchip-rk3568-RG-DS-a-slot-on-trial-boots-with-the.patch) | A slot on trial boots with the watchdog running (IRQ mode, 2 × 11.2 s) | A hang before systemd took the watchdog over never used up a try; the first stage panics, and the panic restarts through the PMIC | Board-specific (nibOS's scheme) |

Two more sets are for investigation builds only and never installed for normal use:
`uboot/patches/measure/` (`MEASURE=1`: boot-stage marks for initcalls, probes, SD init and
SPL loading, and commands to stash the console log and time decompression, read back by
[`uboot/measure.sh`](../../uboot/measure.sh)) and `uboot/patches/falcon-debug/`
(`FALCON=1 FALCON_DEBUG=1`: SPL leaves breadcrumbs on the SD card at sector 24000, the only
way to see into a Falcon boot without a serial console).

## Changing a patch

Apply the sets in order to a tree at the pinned version (`KERNEL_COMMIT` or `UBOOT_TAG` in
`config.sh`), change or add a commit, and regenerate each set from its range:

```bash
# in a kernel tree: generic, then rk3568, then rg-ds-plus, as one series of commits
git am kernel/patches/*.patch socs/rk3568/kernel/patches/*.patch boards/rg-ds-plus/kernel/patches/*.patch
# ... change ...
git format-patch --zero-commit --no-signature --base=$KERNEL_COMMIT -o kernel/patches $KERNEL_COMMIT..HEAD~7
git format-patch --zero-commit --no-signature --base=HEAD~7 -o socs/rk3568/kernel/patches HEAD~7..HEAD~3
git format-patch --zero-commit --no-signature --base=HEAD~3 -o boards/rg-ds-plus/kernel/patches HEAD~3..HEAD
```

(with the counts adjusted to the sets' sizes; the same for U-Boot with `UBOOT_TAG`). The
patches carry no `Signed-off-by:`: that line is the author's own certification under the
[Developer's Certificate of Origin](https://docs.kernel.org/process/submitting-patches.html#sign-your-work-the-developer-s-certificate-of-origin),
added by the author when a patch is sent upstream.
