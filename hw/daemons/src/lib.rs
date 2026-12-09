//! The nibOS hardware daemons' logic, kept apart from their device I/O so it
//! can be tested anywhere:
//!
//! - [`ab`]: the A/B slots' boot control block and what SPL decides from it (`nibos-bootctl`);
//! - [`board`]: the board's description, which names the devices and sinks
//!   the daemons work with;
//! - [`gamepad`]: how `nibos-input` turns the raw buttons and stick into one
//!   standard gamepad;
//! - [`keys`]: `nibos-keys`, the console's on-screen keyboard: the gamepad as its buttons,
//!   the Menu + X chord, and the repeat of a held key;
//! - [`controls`]: what `nibos-input` does with every raw event: the gamepad,
//!   the volume keys, and the Menu + volume brightness shortcut;
//! - [`backlight`]: the screens' backlights by name, in percent, with a floor
//!   and saved levels (`nibos-backlight`, `nibos-input`);
//! - [`battery`]: the low battery: warnings, and powering off before it cuts out
//!   (`nibos-battery`);
//! - [`power`]: the power key: a tap sleeps, a hold asks for the power menu;
//! - [`rumble`]: the merged gamepad's force feedback, played on the board's motor
//!   (`nibos-input`);
//! - [`charge`]: charging asleep when the charger switched the device on (`nibos-charge-boot`);
//! - [`audio`]: how `nibos-audio` picks sinks and reads PipeWire's tools;
//! - [`provision`]: checking a downloadable image's `provision.toml`;
//! - [`steps`]: the volume keys' steps, for brightness and volume alike;
//! - [`osd`]: the level the keys just set, announced for the indicator apps draw;
//! - [`update`]: system updates: a release's manifest and signature, and writing it to the
//!   slot that isn't running (`nibos-update`);
//! - [`drop`]: headless LocalSend v2.1 ROM receiver, two-stage ROM classifier and status
//!   reporting (`nibos-drop`);
//! - [`usb_storage`]: the data cards as drives on a computer (`nibos-usb-storage`).
//!
//! The binaries (`src/bin/`) open the devices, run the loops and call these.

pub mod ab;
pub mod audio;
pub mod backlight;
pub mod battery;
pub mod board;
pub mod charge;
pub mod controls;
pub mod drop;
pub mod gamepad;
pub mod keys;
pub mod osd;
pub mod power;
pub mod provision;
pub mod rumble;
pub mod steps;
pub mod update;
pub mod usb_storage;

/// The device `nibos-input` passes the volume keys on through (the raw
/// device is grabbed, so the Menu + volume shortcut doesn't change the volume
/// too). `nibos-audio` and desktops read the volume keys from it.
pub const VOLUME_KEYS_NAME: &str = "nibOS volume keys";
