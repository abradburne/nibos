# Sleep, and powering off after a while asleep

Whether the RG DS+ can drop from its normal sleep into something deeper once it has been asleep
for a while, what each state costs, and what nibOS does about it: `nib sleep off-after`
(default 60 minutes), a sleep hook and an RTC alarm. Measured 2026-10-27 on nibOS 0.1.0-alpha4
(kernel 7.3-rc7), the dev card, DSlot on the shelf with no game, Wi-Fi up, charger out, 53% to
49% over the runs.

## What the hardware and this kernel offer

| State | How | Drain | Wakes on | Back in |
|---|---|---|---|---|
| Awake, idle shelf | | 470-520 mA | | |
| s2idle (`/sys/power/mem_sleep` `s2idle`) | CPUs idle in firmware, SoC and PMIC in their normal modes | **123 mA** | lid, power key, RTC, charger | ~1.5 s |
| deep (`mem_sleep` `deep`, the default: `sleep.conf.d`) | TF-A system suspend; the RK817 is put in sleep mode (`rk8xx_suspend` sets its SLEEP pin function), where the device tree's `regulator-state-mem` turns off `vdd_cpu`, `vdd_gpu`, the panels' supplies, the SD and Wi-Fi supplies and the DVP rails, and holds `vdd_logic` at 0.9 V | **49 mA** | lid, power key, RTC, charger | ~1.5 s to `PM: suspend exit`; Wi-Fi 2.2 s after that |
| Hibernation | `CONFIG_HIBERNATION` is off | | | |
| Off | the PMIC off; only the RK817 and its RTC run | not measured (below) | power key, charger | ~6 s to the shelf, 37 s to everything |

The drain is the RK817's coulomb counter (`charge_now`) over one RTC-woken 10 minute sleep per
state, and agrees with the gauge's own `current_avg` read right after waking (-48.7 mA and
-50.6 mA after the two deep sleeps, -119.5 mA after s2idle). The script is
[`sleepmeas.sh`](#how-it-was-measured). A full 4247 mAh battery lasts about 3.6 days in deep
sleep and 1.4 days in s2idle; stock firmware's figure wasn't measured (the card would have to be
swapped), and the user's rule is to measure our own builds.

So: **nibOS already sleeps in the deepest state this kernel offers with the memory kept.**
There is no second, lower suspend state to fall into after ten minutes. The 49 mA is what the
board draws with TF-A's default sleep configuration and the device tree's regulator states;
bringing it down is a different job (see "Open" below), and it would help every sleep, not only
long ones.

### What can wake it

Checked on the device: the lid's hall sensor (`gpio-keys-hall`, `wakeup-source`), the RK817's
interrupt (its power key, its RTC alarm, the charger plugged in or out: all one wake IRQ, 21),
and, by the sleep hooks, nothing else. The RK808 RTC (`/sys/class/rtc/rtc0`) takes a
`wakealarm`; it fired within 2 s of the set time in every run (the alarm has 1 s resolution).
After it fires the kernel clears it, so `wakealarm` reads empty; an alarm the device was woken
before still shows its time. That is how the hook below tells an alarm wake from a lid or key.

Powered off, the lid does nothing (the hall sensor is a GPIO of an unpowered SoC): only the
power key or the charger switches the PMIC on. Whether the RK817 also powers on for its RTC
alarm is untested; nothing here relies on it.

## The deeper states that exist, and what they cost

**Hibernation (suspend to disk).** Possible in principle, not worth it here. It needs
`CONFIG_HIBERNATION`, a swap area on the card (zram is RAM: it goes with the power), of the
order of 300-500 MB written to the card at every hibernation and read back at every resume
(1 GB of RAM, ~500 MB in use on the shelf), a `resume=` path that works without an initramfs on
an SD card whose probe is asynchronous (`resumewait`), and every driver's freeze/thaw/restore to
work: Panfrost, the panels, rtw88, the RK817. Resume would be a boot plus the image read: 10-20
s, longer than a cold boot to the shelf. What it saves over powering off is only that the game
needn't save its state, which the emulators already do on SIGTERM.

**Powering off.** The device draws its "off" current (the PMIC's standby and the RTC; not
measured yet, see below), and comes back by the power key in ~6 s to the shelf. At shutdown
systemd sends `dslot.service` SIGTERM; DSlot passes it to the emulator, which saves its
auto-resume state and quits (the same path as the power menu's Sleep/Power off, up to 10 s),
so after the boot the game is one Resume away. This is what the user asked for in effect: after
N minutes asleep, stop paying 49 mA.

The arithmetic for the default: ten minutes asleep costs about 8 mAh (0.2% of the battery), an
hour about 49 mAh (1.2%), the wake-and-shutdown about 0.5 mAh, and the next boot a few mAh.
Powering off pays off only when the device would otherwise have slept for hours, and it costs
the user a ~6 s boot and the game's reload instead of a ~2 s lid-open. The user first asked for
10 minutes and then chose **60**: a lid closed for a meal still opens on the game, and a device
forgotten overnight loses one hour's 49 mAh instead of a third of its battery. It is one setting
away either way.

## The mechanism

- **The setting:** `nib sleep` shows it, `sudo nib sleep off-after MINUTES|never` sets it
  (1-1440). It is `/var/lib/nibos/state/sleep-off-after` on the state partition, so an update
  keeps it; absent means **60 minutes**. The wheel group may set it with sudo (sudoers
  `nibos-sleep`), for DSlot's System page later.
- **The hook:** `system-sleep/nibos-sleep-off`. Before sleep, on battery and with the setting
  not `never`, it sets the RTC's `wakealarm` that far ahead and records the time in
  `/run/nibos/sleep-off-alarm` (an alarm already set for sooner, e.g. a test's `rtcwake`, is
  left alone and nothing is recorded). After waking, if its recorded alarm has been reached and
  cleared by the kernel (so the alarm woke the device, not a lid or key) and the charger is
  still out, it creates `/run/nibos-sleep-off-pending`. After systemd thaws the user
  session, the suspend service checks the charger again and queues `poweroff.target`
  with `--job-mode=replace-irreversibly`. The pending marker prevents a closed lid
  from starting a second suspend during shutdown. When the device wakes early,
  it clears the alarm so it can't fire later. On the charger it does nothing
  (the device charges asleep, and `nibos-charge-boot`'s own loop sleeps it again after any wake).
  `/run/nibos/sleep-off-dry-run` makes it log instead of powering off.
- **Risk to waking:** none added. The alarm is set only on top of a sleep that already works,
  and a fired alarm leaves the device awake until it decides; a hook failure is logged and the
  hook exits 0, as the others do. The one new state is "off", which the power key leaves. The
  hook never touches the charger, so the charging path is unchanged.
- **Interactions:** `nib lid ignore` doesn't matter (the hook runs on any suspend). The 3 s
  power-key hold-off after waking (`nibos-input`) doesn't matter: nothing presses it. logind
  handles a lid that is still closed by suspending again about 2 s after the wake, its 5 s
  hold-off notwithstanding. The first version queued the power-off on a 2 s timer and lost that
  race every time: on 2026-10-28 the device, lid closed all night, woke each hour, had its
  power-off refused ("Action suspend already in progress") and slept again, from 100% to 26%.
  The inhibitor, taken before logind comes round, keeps it from suspending, and the retries
  wait out the suspend that is finishing. Taking the inhibitor can itself be refused while that
  suspend runs (`Failed to inhibit: The operation inhibition has been requested for is already
  running`): on 2026-11-09 the device woke each hour, the service failed at once, and it slept
  again. The service then retried the inhibitor as well, and lost the same way: on 2026-11-13
  logind suspended again before its retries ran out, the service was frozen mid-loop and stayed
  loaded, and every later hour's `systemd-run` failed with `Unit nibos-sleep-off.service was
  already loaded`; the device slept all day and powered off only when the power key woke it
  (and the stale service's power-off went through), so it looked as if the key had not started
  it. Anything that asks logind loses this race, so the hook now queues the power-off job in
  systemd directly, irreversibly (above).

## Tested

- The irreversible power-off job, 2026-11-13, lid closed, on battery, `nib sleep off-after 1`,
  kernel #9: `suspend entry` 21:19:03 JST, the alarm woke it 21:20:05, the hook queued the
  power-off, logind's re-suspend failed with `result 'dependency'`, `Finished System Power Off`
  21:20:09. A tap of the power key started it again.
- With the lid closed, on battery, `nib sleep off-after 1`, 2026-10-29: the alarm woke the
  device a minute later, the hook's service took the inhibitor, logind accepted the power-off
  at the first asking, in the same second as the wake, and the device shut down cleanly
  (DSlot's resume state, the settings copy and the logs saved). The power key started it again.
- Dry run on the dev card: `nib sleep off-after 2`, `/run/nibos/sleep-off-dry-run`, `systemctl
  suspend`: the device woke 2 minutes later on its own and the journal has
  `nibos-sleep-off: dry run: asleep the set time on battery, would power off`.
- The real run, 2026-10-27 21:45 JST, `nib sleep off-after 2`, the lid open: `suspend entry`
  21:45:08, `nibos-sleep-off: asleep the set time on battery: powering off` 21:47:09.2 (the
  alarm), `PM: suspend exit` 21:47:09.5, `poweroff requested ... (unit nibos-sleep-off.service)`
  21:47:12, DSlot stopped, the goodbye picture, `Journal stopped` 21:47:14.5: off 6.3 s after the
  wake. The power key then booted it: the shelf 5.5 s after the kernel started (`systemd-analyze`:
  6.9 s in all), `nibos-charge-boot: power-on source 0x80` (the key). The gauge's `charge_now`
  across the off time isn't usable for the off drain: at boot the driver re-estimates the count
  (18 mAh "gone" in 5.7 minutes, most of it the re-estimate under the boot's load).

## Open

- **The "off" drain** needs a meter or a long off interval with the voltage read before and after
  (the gauge re-estimates at boot); and whether the RK817's RTC alarm is a power-on source.
- **Why deep sleep draws ~49 mA.** See "Where the drain goes" below: `pmic_sleep` (4-8 mA) was
  dropped because cutting rails under TF-A's default sleep hung deep sleep; the radios aren't it,
  and what is left is the SoC under TF-A's default sleep (PLLs and the 24 MHz oscillator up). The
  stock firmware's deeper TF-A configuration needs a resume path through the loader that mainline
  SPL doesn't have.
- **DSlot's System page**: show and set `nib sleep off-after` (needs `nibkit`), a follow-up in
  dslot.

## Where the drain goes (2026-10-29)

The 49 mA was hunted one change at a time, each measured the same way (below), 10 minute
RTC-woken deep sleeps on nibOS 0.1.0-alpha6, DSlot on the shelf, charger out, battery 26% to
24%. The two columns: the coulomb counter over the sleep (the awake seconds at each end make it
~2 mA high) and the gauge's `current_avg` read right after waking (its average of the last
minutes asleep).

| Change | Coulomb counter | `current_avg` | Kept |
|---|---|---|---|
| Nothing (the alpha6 kernel, the night before) | 52.1 mA | 48.5 mA | |
| The stock firmware's TF-A sleep configuration (`rockchip,sleep-mode-config` 0x5ec, `wakeup-config` 0x10, sent over the vendor SIP call from a test module) | hung: no wake by RTC, power key or lid; a 15 s power-key hold | | no |
| GPIO0_A2 muxed to the PMU's `pmic_sleep` output (the RK817's SLEEP pin and the SYR827's VSEL) | 48.7 mA | 40.6 mA | **dropped** (see below) |
| ... and Wi-Fi and Bluetooth switched off (`nib wifi off`, `nib bluetooth off`) before sleeping | 46.1 mA | 40.4 mA | no change |
| TF-A's sleep mode set to ARMOFF and HW_PLLS_OFF only (0x42, the stock's PLL bit without its logic-off and oscillator bits) | never woke, nor by the power key or lid: a 15 s power-key hold | | no |

**The PMIC never slept.** The device tree's `regulator-state-mem` tables (CPU, GPU, panel, SD,
DVP and OTG rails off, logic at 0.9 V) take effect only when the RK817's SLEEP pin is asserted,
which the PMU does through GPIO0_A2's `pmic_sleep` function during TF-A's suspend. Mainline's
`rk8xx` driver switches the RK817's pin function to "sleep" at every suspend, but the RG DS tree
this board's device tree derives from never muxes the SoC pin (`pinctrl` showed it "MUX
UNCLAIMED"), so the pin stayed a floating GPIO and the whole table was inert. The stock tree muxes
it in its `pmic-sleep` pinctrl state; mainline's PineNote muxes it in its default state, which is
what nibOS did first (the `pmic_sleep` node in the board's pinctrl, in the rk817's `pinctrl-0`).
Worth 4-8 mA, and the regulator table now means what it says.

**Muxed all the time, the power key stopped starting the device after a power-off.** From
2026-10-29 every power-off (seen after the asleep-too-long one, three nights running) left the
DS+ dark and deaf to a press of the power key: only a long press, which resets the RK817, brought
it back. The RK817's `OFF_SOURCE` (0xf6) doesn't tell the two apart: it read 0x08 after a
long press and after a clean power-off alike (0x04 after another long press). Reproduced on
2026-11-10 with `nib sleep off-after 1`: a tap did nothing. The same power-off with GPIO0_A2 left unmuxed
(a test DTB, everything else equal) started again from a tap. The stock tree muxes the pin only
in its `pmic-sleep` state, and at power-off selects `pmic-power-off` (the pin back to a GPIO). So
does nibOS now: the pin is in the rk817's `sleep` pinctrl state (`pinctrl-1`), which
`rk8xx_suspend` selects and `rk8xx_resume` and `rk8xx_shutdown` undo (kernel `rk3568/0005`); in
the default state it is a plain GPIO. Tested 2026-11-10 with kernel #9 (that patch, the board's
`pinctrl-1`): `nib sleep off-after 1`, `systemctl suspend`, the alarm woke it, it powered off
(`poweroff requested ... (unit nibos-sleep-off.service)`), and a tap of the power key started
it (power-on source 0x80). Deep sleep with the pin muxed only in suspend: 48 mA over 606 s by
the coulomb counter, as before (48.7 mA muxed all the time), so the PMIC still sleeps.

**...but only until the first sleep (beta3).** On 2026-11-11 the asleep-too-long power-off after a
60-minute sleep again needed a long press. Reading `PMU_GRF_GPIO0A_IOMUX_L` (0xfdc20000, bits
10:8 for A2) through /dev/mem: 0 (GPIO) after boot, 1 (`pmic_sleep`) after one suspend and
resume, and it stayed 1. Switching pinctrl states only sets the pins the new state names, and
the default state didn't name GPIO0_A2, so `rk8xx_resume` and `rk8xx_shutdown` selecting it
left the pin muxed: every power-off after a sleep was the old one. The 2026-11-10 tap test passing
was luck. The default state now names the pin (`pmic_sleep_gpio`: a GPIO driven low, the stock
tree's `pmic-power-off` setting). Tested 2026-11-11 with kernel #9 and that DTB in slot B: mux 0
after a suspend and resume; `nib sleep off-after 1`, the device powered off by itself and a short
press started it (power-on source 0x80).

**...and dropped altogether (post-beta4).** Even with `pmic_sleep_gpio` in `default`, beta4 still
occasionally got stuck on auto power-off (and when plugged in, the amber charging LED stayed lit
even after unplugging the USB-C cable while the device ignored short presses and needed a long
power-button hold). Because `amber_led` (`GPIO0_C5`, `retain-state-suspended`, not
`retain-state-shutdown`) is turned off unconditionally by `gpio_led_shutdown()` during a kernel
power-off, a stuck-on amber LED with `green_led` off proves the SoC hung inside deep sleep (or
never completed resume/power-off) rather than powering off cleanly. Under TF-A's default sleep
configuration (PLLs still up), asserting `pmic_sleep` cuts `vdda_0v9`, `vccio_sd` and `vdd_cpu`
for only 4-8 mA (~0.1-0.2% of the 4247 mAh battery per 60-minute sleep). Four fixes were applied
together:
- Keep `GPIO0_A2` permanently on `pmic_sleep_gpio` (driven low) and drop `pmic_sleep` from the DTS,
  matching mainline `rk3568-anbernic-rg-ds.dts`.
- Order `systemd-suspend.service` `Before=shutdown.target` (`systemd-suspend.service.d/50-nibos.conf`)
  so `nibos-sleep-off`'s irreversible `poweroff.target` job waits for all `system-sleep` post hooks
  (including `nibos-unbind` USB re-bind) and `user.slice` thaw before tearing down the system;
  use the same irreversible `poweroff.target` queueing in `nibos-charge-boot` on unplug.
- Build `CONFIG_RTC_DRV_RK808=y` and `CONFIG_INPUT_RK805_PWRKEY=y` into the kernel so the RK817's
  RTC and power-key interrupts are unmasked from boot, replace `rk3568/0005` so `rk8xx_shutdown()`
  skips `SLPPIN_DN_FUN` when `DEV_OFF` handles power-off and `rk808_power_off()` waits 100 ms for
  `DEV_OFF` to cut power, and refresh `charger->plugged_in` from `RK817_SYS_STS` in
  `rk817_read_props()` (`generic/0007`) so missed plug IRQs self-correct on resume.

**Timed shutdown after thaw.** On 2026-11-29 the RG DS+ journal showed that queuing
power-off inside the post hook gave `user.slice` a pending stop job before systemd could
thaw it. In one boot logind suspended the device a second time during shutdown. The
RTC post hook now leaves a marker in /run. The suspend service's ExecStartPost queues
shutdown after thaw and checks the charger again. While the marker exists, the unit
condition skips a fresh suspend. A failed shutdown request or charger reconnection
clears the marker. A successful request keeps it until the device powers off.

Tested on the RG DS+ with kernel 7.3.6-nibos-dirty #16, lid closed on battery, with a
one-minute timeout for the test boot. At 14:02:30 JST the session thawed, at 14:02:31
the hook queued power-off, and at 14:02:36 systemd reached the power-off target.
The next boot had a new boot ID and RK817 ON_SOURCE 0x80 (power key). The saved
15-minute setting was active again. This was one cycle.

With the saved 15-minute setting on the same day, lid close was logged at 14:51:51
JST. The session thawed at 15:06:52, power-off was queued one second later, and the
power-off target was reached at 15:06:57. The first brief press had no visible effect.
A second brief press was followed by startup without a long reset. The next journal
began at 15:10:29 and ON_SOURCE was 0x80. Neither records the duration of the presses.

In a repeat with the same 15-minute setting, the lid closed on battery at 15:12:02 JST.
The session thawed at 15:27:03, the hook queued shutdown at 15:27:04, and systemd
reached the power-off target at 15:27:10. The tester held power for about one second
and saw the device start on that first press. The journal began a new boot at 15:47:40
with a different boot ID, and RK817 ON_SOURCE read 0x80 (power key).

**The stock TF-A configuration hangs.** The vendor kernel hands TF-A a sleep mode over
`SIP_SUSPEND_MODE` (0x82000003); the stock DTB's 0x5ec is CENTER_OFF, ARMOFF_LOGOFF, PMIC_LP,
HW_PLLS_OFF, PMUALIVE_32K, OSC_DIS and 32K_PVTM, with GPIO as the only wake source. Sent as is
(TF-A v1.46, the stock's, accepted all three calls), the first sleep never came back: with the
logic domain off, waking goes through the boot ROM and the vendor loader's resume path, which
mainline SPL under Falcon doesn't have. The remaining bits (PLLs off, oscillator off, PMU on the
PVTM 32 kHz) don't need that path and are the likely home of most of the remaining 40 mA. The
first of them, HW_PLLS_OFF with ARMOFF (0x42), was tried with the user's OK: the device went to
sleep and never came back from the RTC alarm, the power key or the lid; the user held the power
key 15 s to reset it (it booted its slot as before). Whether TF-A v1.46 needs more of
the stock's bits together, or a PLL restore the mainline clock driver doesn't expect, isn't
known without TF-A's source; the series stopped there, as agreed. A control run with ARMOFF
alone (0x02), to show the SIP path itself reproduces TF-A's default, wasn't done.

**Not it:** the RTL8821CS (its `vcc_wifi` is `regulator-always-on`, as is the boot card's
`vcc3v3_sd`; with both radios blocked the drain didn't move), the touch controller (the goodix
driver puts it in its screen-off state), the AW88166 amps (powered down between streams), the
hall sensor (a bare GPIO input, nothing to switch), the LEDs (`leds-gpio` turns them off in
suspend; the charging LED is kept only while the charger is in, when the drain doesn't matter).
`/sys/kernel/debug/wakeup_sources` shows nothing holding the device up, and `suspend_stats` no
failed steps.

## How it was measured

`/tmp/sleepmeas.sh deep|s2idle SECONDS LABEL`, run as a `systemd-run` unit so the SSH session's
loss doesn't end it: writes a `sleep.conf.d` drop-in in `/run` for the mode, settles 5 s, reads
`charge_now`, `voltage_avg` and `current_avg`, sets `wakealarm` SECONDS ahead, `systemctl
suspend`, waits for `/run/nibos/resumed` to be touched, settles 3 s, reads again and appends a
line to `/tmp/sleepmeas.log`. The awake seconds at each end (~3 s at ~500 mA, ~0.4 mAh) are in
the 10 minute figures and make them about 2 mA high.
