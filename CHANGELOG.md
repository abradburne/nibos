# Changelog

## Unreleased

- **Seventeen more systems in the DSlot edition**, with nibcase 0.4.0 and DSlot 1.0.0-beta4:
  Virtual Boy, Pokémon Mini, Watara Supervision, Atari 2600 and 7800, ColecoVision,
  Intellivision, Vectrex, SuperGrafx, PC-FX, Neo Geo CD, Dreamcast, Nintendo 64, PICO-8,
  TIC-80, WASM-4 and Arduboy. ColecoVision, Intellivision, PC-FX and Neo Geo CD have not been
  run on the device (each needs a BIOS or a game that wasn't to hand). vecx and NeoCD are
  non-commercial, and the image's notice says so. The Saturn is held back: neither core plays a
  3D game at speed. Four of the cores carry fixes found on the way: Arduboy states are 100 KB
  rather than 17 MB, Atari 7800, PC Engine, SuperGrafx and PC-FX states keep the sound, and
  an N64 program that waits on the RDP no longer stops.
- **nibkit 0.6.2** for the emulators' menus: RetroAchievements knows the new systems' folders.
- Wi-Fi provisioning uses iwd's plain filename for SSIDs containing spaces, and
  preserves leading spaces and literal backslashes in passphrases.
- A new card's first start no longer formats space it couldn't read reliably, and setting up
  the games drive again after an interruption keeps what is already on it. If the games drive
  can't be set up, DSlot says so on the shelf ([recovery](docs/recovery.md#the-games-drive-wasnt-set-up)).
- Settings saves and restores no longer interfere: an interrupted save keeps the last complete
  copy, and an interrupted restore can be retried without leaving half-copied files. Restoring
  after writing a new image is much faster. If the settings on the card can't be put back,
  DSlot says so on the shelf instead of quietly not saving them any more.
- Generate a verified Raspberry Pi Imager catalog on a draft before publication, with a
  fresh-install guide and manual nibOS provisioning.

## 1.0.0-beta5

Rumble, with DSlot 1.0.0-beta3, and the newest emulators.

- **Rumble works.** The gamepad passes games' rumble to the motor, so the DS Rumble Pak in
  DSperate, Game Boy Player rumble in GBA DS and ports that rumble move it now, and it stops
  before the device sleeps. Turn it off for the whole device in DSlot's System → Sound, or for
  one console in that console's Emulator settings (`nib rumble off` and `nib rumble game off`
  do the same from a shell).
- **DSlot 1.0.0-beta3**: the rumble switches, and the GBA DS page lists GBA DS 1.8's 97 games
  with a second screen.
- **Newer emulators.** FinalBurn Neo (arcade): two more days of upstream fixes (sound chips,
  Namco System 22, Atari System 2, Konami GX, Model 2, Neo Geo). Gearsystem (Master System,
  Game Gear) and GBA DS: upstream's latest, with no change on the DS+.

## 1.0.0-beta4

GBA DS 1.8, newer emulators, and fixes for settings after writing a new image.

- **GBA DS 1.8** (from 1.5): 97 games with a second screen instead of 51, among them the
  Pokémon FireRed, LeafGreen, Ruby, Sapphire and Emerald, Final Fantasy I & II and IV, the two
  Kirbys, Mario Pinball Land, WarioWare: Twisted! and Grand Theft Auto Advance, and more
  releases of the games it had (DSlot's GBA DS page lists them once DSlot knows their codes).
  GBA DS's own changes: a slightly faster mGBA, a Faster CPU setting for games that ran slowly
  on a GBA, Game Boy Player rumble, and many second-screen fixes (GBA DS's changelog). nibOS's
  pause menu, Back and Menu work as before (`rootfs/gba-ds`).
- **Newer emulators.** PCSX ReARMed (PlayStation): CD seek and reset fixes, `.pbp` track
  lengths and save-state fixes, and a faster GPU, with smoother frame times in 3D games.
  Gearsystem 3.9.27 (Master System, Game Gear), about 30% faster. FinalBurn Neo (arcade): five
  weeks of upstream fixes. PortMaster 2026.11.17: opening PortMaster offers the new version.
- Mount NIBOS-DATA on an image's first boot when the newly added data partition has no kernel
  partition name yet.
- A failed settings copy leaves the previous mirror intact, including when later files in
  the same batch could be copied successfully.
- Fixed settings restoration after writing a new image: it waits for NIBOS-DATA to mount, retries on a later boot if the card is unavailable, and preserves the older copy until restoration completes.

## 1.0.0-beta3

- Power-off is reliable again. A power-off, including the timed one after a long sleep on battery,
  could leave the device needing a long hold of the power key to start; a short press starts it
  now. (The PMIC's power-off no longer races its charger and interrupt work on Linux 7.3.6.)
- The battery percentage no longer jumps to 100% when Battery Protect is turned off, and a
  percentage that drifted while protection held the charge corrects itself once charging ends.
- An update no longer stops at "couldn't keep /home" when DSlot's picture cache is big (a large
  library's thumbnails): the new system now has its whole slot's room from the start.

## 1.0.0-beta2

- On boot and wake, the device checks for a signed update when Wi-Fi connects. DSlot shows the available version on the shelf. Download it from System → Update.
- Timed power-off on battery now finishes waking before shutdown begins. Closing the lid can no longer start another suspend during that shutdown. In a 15-minute test, the RG DS+ started again on the first one-second power press.

## 1.0.0-beta1

The first beta of nibOS 1.0, with DSlot 1.0.0-beta1: a much faster start, games over Wi-Fi and
over the USB cable, artwork fetched for you, and quicker DS and PSP games.

- **DSlot 1.0.0-beta1.** A Home page with every console's recent games, favourites and
  top-rated games together; Name, Recent, Favourites and Rating on every console's page;
  artwork DSlot fetches itself (Game, Console and System → Artwork); grid sizes from Small to
  Extra large; discs that spin up as a game starts; and "Starting…" or "Resuming…" with the
  game's name on the top screen as it goes in. DSlot's own changelog has the rest.
- **Receive games over Wi-Fi.** Send games from a phone or computer with LocalSend and they
  land in the right console's folder: the device checks what each file is (its header, what
  is in a zip, its CRC-32) and puts it on the card you chose. Off until you turn it on in
  DSlot's Network → Receive games, where a PIN can be set; `nib drop` does the same from a
  shell (`nibos-drop`).
- **Copy games over the USB cable.** Hold Menu and plug a cable from a computer into the port
  marked USB (the one you charge from): DSlot closes, the screens say "Connected to a
  computer", and the cards appear on the computer as drives. Eject them or unplug and the
  device checks the cards and DSlot comes back with the new games. Plugging in without Menu
  just charges, as before. Checked with a Mac; a Windows PC is still to be checked.
- **A faster start.** The CPU runs at full speed from the first stage of the bootloader, the
  kernel loads less before the shelf needs it, both screens' boot picture goes up in one
  step, the files DSlot needs are read ahead while the system starts, and the cards are
  mounted without waiting for the rest of the system. Wi-Fi, Bluetooth and the other
  background services start once the shelf is up.
- **A faster power-off.** The log is saved without a full sync of every card, settings are
  only copied to the card when they changed, and a service that won't stop is given five
  seconds, not ninety.
- **Settings are kept on an exFAT card again** when a port left a symbolic link in its
  settings folder (OpenTyrian did): links are skipped, not fatal to the copy.
- **DS games in high-resolution 3D are faster** (DSperate): the 3D picture is drawn in one
  pass with the GPU's own depth test and smaller vertex data, and put on the screens in fewer
  steps. The 3D resolution setting offers 1x and 2x on the RG DS+.
- **PSP and the other GPU-drawn systems are faster** (nibcase, PPSSPP): the cores are built
  for the Cortex-A55, a frame is copied to the screens from a kept buffer, and the CPU is
  held at speed while a game draws. PSP sound no longer crackles when frames are skipped.
- **Linux 7.3.6** (from 7.3.4), with the same fifteen patches, unchanged. It brings fixes for
  exFAT (the cards' file system), for the GPU driver's resets and for the Wi-Fi driver, and
  the PMIC's power-off now runs at the kernel's last step.
- **Mesa 26.3.1** (from 26.2.4), with nibOS's Panfrost patches and two more for speed, built
  for the Cortex-A55.
- **"Saving your place…"** on the top screen, over the game's last picture and its name, as
  a game saves on the way out: in DS, GBA, GBA DS, Game Boy, Game & Watch and nibcase's
  systems alike.
- **Sleep and power-off are more reliable.** The PMIC's sleep line is no longer switched
  between two jobs, the power-off waits for the PMIC to take it, and a sleep that is under
  way finishes before a power-off queued behind it. The charger going in or out is read
  from the PMIC each time the battery is, not only when it says so.

## 0.1.0-beta4

GBA DS, screen looks for the DS, GBA and Game Boy, a low-battery warning, and powering off
after a long sleep that really happens.

- **GBA DS.** Game Boy Advance games with their map, race HUD or status screen on the second
  screen, on DSlot's new GBA DS page: the games in `Roms/GBA` that
  [GBA DS](https://github.com/kyannon/gba-ds) 1.5 supports (51, with their regional releases).
  Back pauses and opens nibOS's own menu, and Menu saves the resume point and quits. The package
  builds GBA DS 1.5 from nibOS's fork (the `nibos` branch of abradburne/gba-ds), which adds
  that menu and those buttons. Saves and resume points are kept apart
  from the GBA page's, in `Saves/GBADS/` (`rootfs/gba-ds`).
- **Screen looks for DS and GBA games** (DSperate): an LCD look over each pixel (grid,
  scanlines, soft, or light, normal or strong subpixels) and the GBA's own colours, ported from
  GBA DS. Off unless chosen in the emulator's settings.
- **Screen textures for the Game Boy** (inkdot): the *Screen texture* option replaces the LCD
  texture switch: like its screen (the default), pixel grid, colour stripes, bold colour
  stripes, scanlines, soft pixels or none. On the Game Boy, Pocket and Light the gaps between
  pixels show the screen's backing and dark pixels cast a shadow.
- **A low-battery warning and a safe power-off.** At 10% and again at 5% a notice comes up on
  the shelf and the red LED blinks, faster when low; apps can read the level from
  `/run/nibos/battery-alert`. At 2%, or with the cell at or under 3.45 V for three readings in a
  row, the device powers itself off, and a running game saves and quits on the way, as from the
  power menu. Plugging in the charger clears it. The limits are the board's
  (`NIBOS_BATTERY_*`).
- **Linux 7.3.4.** The kernel moves from a 7.3 release candidate to the 7.3.4 stable release,
  with the same patches and settings.
- **Asleep too long, the device really powers off.** With the lid closed it went back to sleep
  about two seconds after each hourly wake, before the power-off logind had to accept could get
  through; the leftover power-off then blocked every later hour's, so the device slept on until
  the power key woke it and it shut down instead of starting. The power-off is now queued in
  systemd directly, where the lid's re-suspend can't replace it.
- **The power key starts the device after a power-off, also after a sleep.** beta3's fix only
  held until the first sleep: waking didn't take the PMIC's sleep line back off, so the
  asleep-too-long power-off still needed a long press. The board's device tree now sets the line
  back each time the device wakes and before it powers off.

## 0.1.0-beta3

Help on the device, folders of games, and fixes for powering off and back on.

- **Help on the device.** DSlot's System → Help shows what's new in this release and short
  topics on the controls, the menu, saves, sleep and charging, Wi-Fi, adding games and the
  console.
- **DSlot 0.7.1**: folders of games on the shelf (A opens one, B comes back out; `_hidden`
  folders stay off it, and a leading `_` isn't shown); Select + A starts a game from the
  beginning, its resume point set aside as `.before-fresh` rather than deleted; B never starts
  a game.
- **nibcase 0.3.2**: a BIOS named another way (`SCPH-5501.BIN`) is found; Clear resume state
  works for every nibcase core; PlayStation playlists that name discs from the card's root
  play.
- **The power key starts the device again after a power-off.** Since beta1 the DS+ often
  stayed dark after powering off (the asleep-too-long power-off included) until the power key
  was held for a long reset. The PMIC's sleep line is now routed only while asleep (kernel
  `rk3568/0005`, with the board's device tree), so a tap starts it.
- **Asleep too long, the device really powers off.** The power-off could be refused while the
  wake that started it was finishing, and the device went back to sleep each hour all night; it
  now retries.

## 0.1.0-beta2

New systems and the on-screen volume and brightness, with fixes from the first beta.

- **The PSP, in DSlot 0.6.0 and nibcase 0.3.0.** A PlayStation Portable page, `Roms/PSP`
  (`.iso`, `.cso`, `.chd`, or a download's `EBOOT.PBP` in a folder of its own), played by the
  PPSSPP core (its ARM64 JIT, drawn on the GPU), the games shown as UMDs on the shelf. Two Panfrost
  fixes in mesa-nibos 26.2.4-4 make GPU-drawn games faster: a Ridge Racer 2 race went from 14.8
  to about 10 ms a frame. RetroAchievements are declared for the PSP; a game's placard on the
  DS+ is still to be seen.
- **Arcade, Mega-CD, 32X and Pico.** An Arcade page, `Roms/ARCADE`, played by FinalBurn Neo, and
  pages for PicoDrive's other systems. PicoDrive is now the Mega Drive's default core (Sonic 5.5
  ms a frame, from BlastEm's 9.7). FinalBurn Neo and PicoDrive are licensed for non-commercial
  use only; the image's NOTICE says so. Played on the DS+ so far: arcade games with MAME's free
  sets, and the Mega Drive; no Mega-CD, 32X or Pico game has been run yet, and achievements
  through PicoDrive are unchecked.
- **Volume and brightness show on screen.** Press the volume keys, or Menu + volume for the
  brightness, and a small panel at the bottom right of the top screen shows the new level, then
  fades: on DSlot's shelf and in every emulator (DSperate, nibcase's cores, inkdot). nibos-hw
  0.1.0-51's daemons announce each step in `/run/nibos/osd/`; nibkit 0.4 draws it.
- **The card images are named for what they are**: `nibos-<version>-rg-ds-plus.img.xz` for
  nibOS, offered on https://nibos.alanb.dev, and `dslot-<version>-rg-ds-plus.img.xz` for DSlot's
  image, offered on its own site, https://dslot.alanb.dev. The update files keep their names, so
  every device already installed finds its updates as before.
- **zip 9.4** in DSlot, nibcase and nibkit 0.4.1's nib-cheevos (from 2.x), for the zip crate's
  security advisories. Zipped games are only ever read into memory.
- **`nib update` says what the updater is doing at every step**: checking, finishing a download
  (its boot files and your settings) and restarting each have their own line, and "up to date"
  means just that.

## 0.1.0-beta1

The first beta: nibOS 0.1.0's features are in, and the betas up to 0.1.0 bring fixes.

- **RetroAchievements on seven more systems.** Game Boy Advance in DSperate, and SNES, NES, Mega
  Drive, Game Gear, Atari Lynx and PlayStation in nibcase 0.2.0, earn achievements (Casual) as
  DS, Game Boy and Game Boy Color do: sign in once from DSlot's Achievements page and play.

- **Mega Drive buttons match the console's pad.** Y, B and A are the pad's A, B and C; X, L and
  R are X, Y and Z; Select is Mode.

- **DSlot 0.5.0.** The menu's longer pages come in sections, under the tabs: L2 / R2 or a tap
  moves between them. System has **Shelf**, **Screen**, **Sound**, **Power**, **Time**,
  **About** and **Update**; Wi-Fi and Bluetooth are one tab, **Network**. Carts flicked on the
  shelf glide on and settle on a cart. **Earned achievements**, on the Achievements page, lists
  every achievement you have unlocked, the latest first, and the shelf finds the
  RetroAchievements sets of every console the service covers.

- **Choose when a sleeping device powers off.** DSlot's System → Power has **Power off when
  asleep** (`nib sleep off-after` over SSH), and with the lid closed the device powers off at
  that time and stays off.

- **Deep sleep draws less.** The RK817 PMIC now enters its own sleep state with the SoC: 49 mA
  asleep, from 52 mA. docs/design/deep-sleep.md has the measurements.

- **Updated systems use their whole partition.** The system file system grows to fill its 3 GB
  partition at every start, so a device updated from an alpha gets its 1.3 GB back on the first
  start of this release.

## 0.1.0-alpha6

- **Which systems earn achievements**, on DSlot 0.4.1's Achievements page: DS, Game Boy and Game
  Boy Color for now, more coming. And DSlot hears the buttons again when nibos-input makes its
  gamepad anew (an update of nibos-hw, or after a crash), rather than only the power key.
- **Writing a new image keeps your settings.** It already kept NIBOS-DATA (games and saves), but
  the settings live in the home folder, which a new image replaces: DSlot's and each emulator's
  settings (a console's screen shape, say), play time and favourites went. nibOS now keeps a
  copy of them in NIBOS-DATA's `nibos/settings/` (every 10 minutes, before sleep, at power-off)
  and puts it back on the first start after an image is written, before DSlot. The
  RetroAchievements sign-in isn't copied (the drive reads on any computer): sign in again.
  Delete `nibos/settings/` on the drive to start with defaults.
- **Wi-Fi left on comes back as soon as usual after an update.** On the first start of a new
  version the 30 s check that confirms it held the start-up open, and the radios, which wait for
  the start-up to finish, came back half a minute late, with DSlot's switch showing Wi-Fi off
  meanwhile; the check no longer holds it (`nibos-boot-good` is a simple unit, like the bootlog's).
- **Wi-Fi left on reads as on while it starts.** Until the driver loads, a few seconds after
  start-up, `nib wifi status` (and so DSlot's switch) said off; it now gives the switch as it was
  left ("on", then "starting"). Switching it off in those seconds loads the driver first and
  blocks it, rather than being undone when the driver appears with the switch it kept.

## 0.1.0-alpha5

- **RetroAchievements.** DSlot 0.4.0 signs in from the menu's new **Achievements** page (the
  password is typed once and never kept; DSlot keeps the token the service answers with) and
  shows each DS, GBA, GB and GBC game's set on the shelf: how many are earned, the points, a bar,
  and the full list with badges from the Game page. DSperate (DS) and inkdot (GB, GBC) earn them
  while you play, signed in through DSlot: a notice with the badge when one unlocks, the
  achievement in progress and any challenge under way in the bottom-left corner, progress kept
  in save states and the resume point, and unlocks earned offline sent at the next start.
  Achievements are Casual (softcore) for now; Hardcore stays off until RetroAchievements approves
  our emulators.
- **Notices look the same everywhere.** DSperate's and inkdot's notices are nibkit's (0.1.4),
  drawn as DSlot draws its own, one after another rather than over each other.
- **DSperate no longer dies starting a game with a big achievement set.** Signed in, a game whose
  set is large (Bubble Bobble Double Shot's is 446 KB) was killed by the RT watchdog a second in:
  the set was read on the emulation thread as a real-time task. It is read as an ordinary one now.
- **Any card in TF2 is read.** The games card had to be exFAT and named `DS`; one named anything
  else was silently ignored. nibOS now mounts whatever card is in the TF2 slot, exFAT or FAT32,
  whatever its name (a udev rule matches the slot, `mmcblk1`, and links its volume to
  `/dev/nibos-games-card` for fstab; on a card with several volumes one named `DS` still wins).
  FAT file names are UTF-8 by default (`CONFIG_FAT_DEFAULT_UTF8`), so a FAT32 card's Japanese
  titles read right. PortMaster puts ports on the TF2 card whenever it is mounted.
- **Asleep too long on battery, the device powers off.** Deep sleep, already the deepest state
  this kernel offers with the memory kept, still draws about 49 mA on the RG DS+ (s2idle 123 mA):
  a full battery in 3.6 days. When it sleeps on battery, a sleep hook now sets the RTC's alarm
  `nib sleep off-after` minutes ahead (default 60, `never` to turn it off, kept across updates),
  and if that alarm is what wakes it and the charger is still out, it powers off cleanly; the
  emulators save the game's resume state at shutdown as for the power menu, so after the ~6 s
  boot the game is a Resume away. On the charger it sleeps on. The measurements, the states the
  board has and what hibernation would cost: docs/design/deep-sleep.md.

## 0.1.0-alpha4

- **The kernel names what it kills.** `kernel.print-fatal-signals` is on (hw's sysctl.d), so a
  program that dies of a signal it did not handle leaves a line with its name in the kernel log,
  and so in a bug report. Found through one: the RT watchdog's kill of DSperate at start-up
  ("RT Watchdog Timeout (hard)"), which DSlot could only report as "signal 9". DSperate's
  start-up now runs as an ordinary task until emulation begins (it reached SDL as a real-time
  task under the 200 ms budget PipeWire leaves in DSlot, and the kernel killed it when that
  stretch took longer than 200 ms of CPU, as on a slow clock).

## 0.1.0-alpha3

- **A bug report carries the kernel's first lines too.** The report `nib bug-report` makes (and
  DSlot's Y: send a bug report) adds the first 150 lines of the boot log to the last 3000: the
  kernel's account of the board, its memory and its command line, which a long session's tail
  left out, and which a crash report needs to make sense of an out-of-memory kill.
- **A DSlot started by hand gets past the safe mode.** Once the safe mode is up it forgets
  DSlot's failures, and a start of `dslot.service` (its menu, `nib boot-ui`, `systemctl start`)
  stops the safe mode first. Until now the start was refused as repeated too quickly, or DSlot
  died at once because the safe mode held the display, and the safe mode came straight back:
  what three quick restarts of a test build did on 27 October. And the safe mode now comes up
  after a crash at all: the package unit's own `OnFailure=getty@tty1` was named beside it and
  won, so a DSlot that kept crashing left a login prompt on the top screen instead.
- **The clock can be seen and set.** `nib clock` shows the time, the zone and whether the time
  came from the network; `nib clock sync` brings Wi-Fi up and waits for the time servers,
  `nib clock zone` sets the zone and keeps it on the state partition so an update doesn't lose
  it (`nibos-provision` puts it back at boot; `provision.toml`'s still wins), `nib clock set`
  sets the time by hand with network time off until `nib clock ntp on`, and the hardware clock
  is written after each. DSlot's System page has it as **Date and time**
  ([using.md](docs/using.md#date-and-time)). Until now a DSlot card showed UTC, and the time
  was hours out until Wi-Fi came up.
- DSlot 0.3.2: **System info** and **Date and time** on the System page, **Network info** on
  the Wi-Fi page ([DSlot's changelog](https://github.com/abradburne/DSlot/blob/main/CHANGELOG.md)).
- `nib update` refuses to update a card whose root check failed, as 0.1.0-alpha2's notes said
  it would: that build's `nibos-hw` was made before the check went in.

## 0.1.0-alpha2

- **A card that wasn't written right says so.** Once per write of the card, about a minute
  after the first start and at idle priority, `nibos-root-verify` checks every file the image
  shipped under `/usr` and `/boot` against the SHA-256 list the build wrote. A mismatch is in
  the journal and `/var/lib/nibos/state/root-verified`, DSlot shows "This card was not written
  correctly" on the shelf, and `nib update` refuses to update over it
  ([recovery.md](docs/recovery.md#a-card-that-wasnt-written-right)). The usual cause is an
  imaging tool writing a `.img.xz` wrongly: one emulator quits at once while another runs.
- **A crash says where it died.** DSperate (DS and GBA) writes one line from its crash handler,
  `dsperate: crashed (SIGBUS) after "displays open", loading X.nds`, names the ROM it was given
  in its first log lines, and its "cannot start" notice is no longer dismissed by a button still
  held from the launch; DSlot's notice quotes that line.


- **Starting without a card in TF2 no longer takes minutes.** `/mnt/ds` was an automount
  whose 5 s device timeout every touch waited out, again and again, with the slot empty; the
  card is now mounted by udev the moment it appears and unmounted when it goes
  (`70-nibos-games-card.rules`), and nibkit 0.1.1 leaves its folders out with no card in.
  Measured: the shelf up 0.6 s after DSlot starts with TF2 out; a hot-plugged card mounted in
  0.25 s.
- **`nib bug-report`**: a copy of this start's log with the private parts taken out (Wi-Fi
  names and passphrases, MAC and IP addresses, the hostname), saved as
  `nibos/bug-report-DATE.txt` on the data partition; `nib bug-report send` also posts it to
  nibOS's bug tracker and prints a code to quote. DSlot 0.3.1 offers it from the notice it
  now shows when a game stops at once ([recovery.md](docs/recovery.md)).
- DSlot 0.3.1: a game that comes straight back says why, on the shelf and in the log.

## 0.1.0-alpha1

The first public release: nibOS on the Anbernic RG DS+ (RK3568), mainline Linux and U-Boot,
Arch Linux ARM, the `nibos-hw` hardware layer, and DSlot as the boot UI.

- **Fast boot**: mainline U-Boot with SPL in Falcon mode starts the kernel ~0.65 s after reset;
  a picture on both screens at 1.5 s, DSlot's game shelf at ~5 s ([boot-time.md](docs/boot-time.md)).
- **The whole board works**: both panels at 59.94 Hz, touch, one gamepad, speakers and
  headphones switched automatically, Wi-Fi, Bluetooth, both microSD slots, USB host, LEDs.
- **Deep sleep** on the lid or a tap of power, with Wi-Fi back after waking
  ([suspend-and-wifi.md](docs/engineering/suspend-and-wifi.md)).
- **Battery**: the level from the PMIC's coulomb counter, battery protect (charge to 4.1 V,
  about 80-85%), charging while switched off or asleep ([battery.md](docs/engineering/battery.md)).
- **Speakers**: nibOS's own redistributable tuning for the AW88166 amps, and
  `nib audio import-tuning` for the official one from your stock firmware
  ([audio.md](docs/engineering/audio.md)).
- **Recovery**: A/B slots with automatic rollback from an unconfirmed slot, DSlot restarted
  after a crash and then a safe mode, the hardware watchdog, panics that restart, and a
  known-good fallback when A is held at power-on ([recovery.md](docs/recovery.md)).
- **System updates**: signed releases written to the slot that isn't running, tried, and kept
  only once the new version comes up; from DSlot's System → Update page or `nib update`
  ([design/updates.md](docs/design/updates.md)). A hang restarts the device by itself (the
  watchdog panics, and the panic restarts through the PMIC).
- **Two image editions**, base (a shell) and DSlot, set up at first boot from
  `provision.toml` with no credentials baked in; the host answers as `nibos.local`, user
  `nibos` ([install.md](docs/install.md), [design/images.md](docs/design/images.md)).
- **Writing a newer image keeps your games and saves**: the data partition (NIBOS-DATA) sits
  past the end of any image, so a card written again keeps it, with either edition.
- **Wi-Fi and Bluetooth off on a fresh card**, then kept as you leave them; `nib wifi`,
  `nib net` and three network modes ([using.md](docs/using.md)).
- **A console with an on-screen keyboard**: the console on the top screen, a touch keyboard on
  the bottom one.
- **PortMaster**, downloaded when you ask for it.
- **Boot logs on the card** (`nibos/log/` on the data partition), written 20 s into each start,
  at power-off and when DSlot fails, readable from a computer when the device can't be reached.
- **`nib`**, one command for device settings (brightness, volume, Wi-Fi, lid, battery, boot UI),
  and a device interface programs use without root
  ([device-interface.md](docs/engineering/device-interface.md)).
- **For developers**: [AGENTS.md](AGENTS.md), a Rust + SDL2 template app, `sdk/run.sh` for the
  dev loop, and [nibkit](https://github.com/abradburne/nibkit) (MIT) as the SDK library.
- **Images you can redistribute**: nothing from the stock firmware; a `NOTICE` lists every
  package with its licence. nibOS's own code is GPL-3.0-or-later ([README](README.md#license)).
