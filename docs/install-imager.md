# Install nibOS with Raspberry Pi Imager

This guide is for a **fresh installation on an Anbernic RG DS+ TF1 card**.
**Back up games, saves and settings first.** Treat the card's contents as
expendable. For an existing installation, use the [update instructions](design/updates.md).

You need a microSD card of at least 16 GB, a reader, and a Windows, macOS or Linux
computer with [Raspberry Pi Imager 2.0.12 or newer](https://www.raspberrypi.com/software/).
Anbernic's stock firmware is not needed. Your computer may request authorization
for Imager or access to removable media.

## 1. Get the nibOS manifest

Download **[nibos.rpi-imager-manifest](https://github.com/abradburne/nibos/releases/latest/download/nibos.rpi-imager-manifest)**
for the latest non-prerelease, or choose that asset from another
[official release](https://github.com/abradburne/nibos/releases).
If it is missing, use the [manual instructions](install.md#writing-an-image);
older releases may not include it.

This small catalog describes one release. Download a fresh copy for a new
installation; a saved copy does not update itself. Imager downloads the selected
image from the official release and verifies its checksum. nibOS does not appear
automatically in Imager's default Raspberry Pi catalog.

## 2. Open the manifest and choose the edition

Open the manifest with Imager, or select it as a custom repository in Imager's
settings. Where the command is available, the equivalent is:

```sh
rpi-imager --repo /full/path/to/nibos.rpi-imager-manifest
```

Choose **Anbernic RG DS+**, then an operating system:

- **nibOS + DSlot — recommended**: the game shelf, emulators and nibOS underneath.
  Start here to play games; you can also use SSH and contribute to the projects.
- **Plain nibOS — advanced**: the operating system without the game shelf and
  bundled emulator setup, for people who specifically want that smaller base.

The displayed version is the nibOS image release. The bundled DSlot application
may have a different version, listed in the release notes. These images are for
the RG DS+, not a Raspberry Pi. Imager customization is disabled; use step 4 for
nibOS's Wi-Fi and SSH setup.

## 3. Select and write the TF1 card

Insert the intended card. Check its capacity and identity in Imager's storage
selection; disconnect other removable drives if that helps avoid a mistake.
Never select a backup disk or another USB drive.

Review the erase warning and start writing. Let **writing and verification**
finish before removing the card. If either fails or is cancelled, correct the
reported problem and rewrite the card before putting it in the handheld.

## 4. Optional: set Wi-Fi and SSH

Open the card's **NIBOS** partition. If Imager ejected it, remove and reinsert it.
Ignore offers to format or initialize other partitions; some use Linux filesystems.

Copy `provision.toml.example` to `provision.toml` and edit the copy in a plain-text
editor. Uncomment and fill in `[wifi]` for your network name and password, and
`[ssh]` for your **public** SSH key. Never copy a private key. Keep the exact
filename, without an added `.txt`. All settings are optional; the example's
comments describe the accepted form. Imager does not create this nibOS file.

## 5. Safely remove and boot

Save and close the file, then eject through the file manager or safe-removal
control. With the handheld off, put the card in **TF1** and start it. First boot
creates NIBOS-DATA in the remaining space. DSlot opens the game shelf; plain nibOS
opens a shell.

A valid `provision.toml` is applied and erased. If rejected, nothing in it is
applied: `provision.error.txt` explains why and `provision.rejected-N.toml` keeps
the input. See [installation](install.md#writing-an-image) and
[recovery](recovery.md) for errors, or [using nibOS](using.md) for the next steps.
