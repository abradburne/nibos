//! Rumble: the merged gamepad's force feedback, played on the board's motor.
//!
//! `nibos-input` declares `FF_RUMBLE` on the merged gamepad when the board has a motor
//! (`NIBOS_RUMBLE_DEVICE`, the RG DS+'s `pwm-vibrator`). A game uploads its effects to the
//! gamepad (SDL: an `FF_RUMBLE` effect per rumble call, the strong and weak motors' magnitudes),
//! plays and stops them, and erases them, or the kernel erases them when it closes the gamepad.
//! uinput hands each of those to `nibos-input`, and [`Rumble`] mirrors it, effect for effect,
//! onto the motor's own input device, whose driver (`ff-memless`) times each effect's length and
//! delay and mixes the ones playing.
//!
//! The RG DS+ has one motor. Its driver plays the strong magnitude, or the weak one when the
//! strong is 0; a game that asks for a strong 0x2000 and a weak 0xffff would get the gentle
//! one. So the motor gets the larger of the two ([`for_motor`]).
//!
//! Rumble can be turned off for the whole system ([`SYSTEM_OFF`], `nib rumble off`, kept across
//! restarts) and for the game being played ([`GAME_OFF`], which the launcher sets for a console
//! whose rumble the player turned off, `nib rumble game off`). Either one off stops the motor at
//! once and keeps it still; the gamepad still declares rumble, so games behave as they would
//! with it on.

use evdev::{FFEffectData, FFEffectKind};
use std::{collections::HashMap, io, path::Path};

/// Where the switches are: a directory the `input` group may write (the login user is in it).
pub const SYSTEM_DIR: &str = "/var/lib/nibos/rumble";
/// The system's switch: rumble is off while this file exists. Kept across restarts.
pub const SYSTEM_OFF: &str = "/var/lib/nibos/rumble/off";
/// The runtime switches' directory, as [`SYSTEM_DIR`].
pub const GAME_DIR: &str = "/run/nibos/rumble";
/// The game's switch: rumble is off while this file exists. The launcher writes it before it
/// starts a game of a console with rumble off, and removes it when the game exits.
pub const GAME_OFF: &str = "/run/nibos/rumble/game-off";

/// Whether the switches let rumble play now.
pub fn switched_on() -> bool {
    !Path::new(SYSTEM_OFF).exists() && !Path::new(GAME_OFF).exists()
}

/// How many effects the merged gamepad holds at once: the same as the motor's `ff-memless`
/// (`FF_MEMLESS_EFFECTS`), so every effect a game uploads has a place on the motor.
pub const EFFECTS_MAX: u16 = 16;

/// The effect the motor plays for one a game uploaded: a rumble at the larger of the two
/// magnitudes, timed as the game asked. Not a rumble: `None` (the gamepad declares only
/// `FF_RUMBLE`, so the kernel turns anything else away first).
pub fn for_motor(effect: FFEffectData) -> Option<FFEffectData> {
    match effect.kind {
        FFEffectKind::Rumble {
            strong_magnitude,
            weak_magnitude,
        } => Some(FFEffectData {
            kind: FFEffectKind::Rumble {
                strong_magnitude: strong_magnitude.max(weak_magnitude),
                weak_magnitude: 0,
            },
            ..effect
        }),
        _ => None,
    }
}

/// The device that plays the effects: the motor's input device ([`evdev::Device`]), or a
/// stand-in in tests.
pub trait Motor {
    type Effect: MotorEffect;
    /// Gives the device a new effect.
    fn upload(&mut self, effect: FFEffectData) -> io::Result<Self::Effect>;
}

/// An effect on the motor's device. Dropping it erases it there (and stops it, if playing).
pub trait MotorEffect {
    /// Replaces the effect, keeping its place (and playing on, if it plays).
    fn update(&mut self, effect: FFEffectData) -> io::Result<()>;
    /// Plays it `count` times; 0 stops it.
    fn play(&mut self, count: i32) -> io::Result<()>;
}

impl Motor for evdev::Device {
    type Effect = evdev::FFEffect;
    fn upload(&mut self, effect: FFEffectData) -> io::Result<evdev::FFEffect> {
        self.upload_ff_effect(effect)
    }
}

impl MotorEffect for evdev::FFEffect {
    fn update(&mut self, effect: FFEffectData) -> io::Result<()> {
        evdev::FFEffect::update(self, effect)
    }
    fn play(&mut self, count: i32) -> io::Result<()> {
        if count > 0 {
            evdev::FFEffect::play(self, count)
        } else {
            self.stop()
        }
    }
}

/// The gamepad's effects, by the id the kernel gave each on the gamepad, and their copies on
/// the motor.
pub struct Rumble<M: Motor> {
    motor: M,
    effects: HashMap<i16, M::Effect>,
    on: bool,
}

impl<M: Motor> Rumble<M> {
    pub fn new(motor: M) -> Self {
        Rumble {
            motor,
            effects: HashMap::new(),
            on: true,
        }
    }

    /// The switches changed: off stops every effect on the motor, and keeps later plays off it
    /// (effects stay uploaded, so the game's next rumble after turning it on again plays).
    pub fn set_on(&mut self, on: bool) {
        if self.on && !on {
            for on_motor in self.effects.values_mut() {
                let _ = on_motor.play(0);
            }
        }
        self.on = on;
    }

    pub fn is_on(&self) -> bool {
        self.on
    }

    /// A game uploaded effect `id` to the gamepad, new or in place of the one it had there.
    pub fn upload(&mut self, id: i16, effect: FFEffectData) -> io::Result<()> {
        if !(0..EFFECTS_MAX as i16).contains(&id) {
            return Err(io::Error::from_raw_os_error(libc::EINVAL));
        }
        let effect = for_motor(effect).ok_or(io::Error::from_raw_os_error(libc::EINVAL))?;
        match self.effects.get_mut(&id) {
            Some(on_motor) => on_motor.update(effect),
            None => {
                let on_motor = self.motor.upload(effect)?;
                self.effects.insert(id, on_motor);
                Ok(())
            }
        }
    }

    /// Effect `id` was erased from the gamepad: erase it from the motor (which stops it).
    pub fn erase(&mut self, id: i16) {
        self.effects.remove(&id);
    }

    /// A game played effect `id` `count` times, or stopped it (0). An effect the motor
    /// doesn't have (its upload failed) is ignored, and so is a play while rumble is off.
    pub fn play(&mut self, id: i16, count: i32) -> io::Result<()> {
        match self.effects.get_mut(&id) {
            Some(on_motor) if self.on || count == 0 => on_motor.play(count),
            _ => Ok(()),
        }
    }

    /// How many effects the motor holds for the gamepad.
    pub fn len(&self) -> usize {
        self.effects.len()
    }

    pub fn is_empty(&self) -> bool {
        self.effects.is_empty()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use evdev::{FFReplay, FFTrigger};
    use std::{cell::RefCell, rc::Rc};

    type Log = Rc<RefCell<Vec<String>>>;

    struct FakeMotor {
        log: Log,
        next: u16,
    }

    struct FakeEffect {
        log: Log,
        id: u16,
    }

    fn describe(e: &FFEffectData) -> String {
        match e.kind {
            FFEffectKind::Rumble {
                strong_magnitude,
                weak_magnitude,
            } => format!(
                "{strong_magnitude:#x}/{weak_magnitude:#x} {}ms",
                e.replay.length
            ),
            _ => "other".into(),
        }
    }

    impl Motor for FakeMotor {
        type Effect = FakeEffect;
        fn upload(&mut self, effect: FFEffectData) -> io::Result<FakeEffect> {
            let id = self.next;
            self.next += 1;
            self.log
                .borrow_mut()
                .push(format!("upload {id} {}", describe(&effect)));
            Ok(FakeEffect {
                log: self.log.clone(),
                id,
            })
        }
    }

    impl MotorEffect for FakeEffect {
        fn update(&mut self, effect: FFEffectData) -> io::Result<()> {
            self.log
                .borrow_mut()
                .push(format!("update {} {}", self.id, describe(&effect)));
            Ok(())
        }
        fn play(&mut self, count: i32) -> io::Result<()> {
            self.log
                .borrow_mut()
                .push(format!("play {} {count}", self.id));
            Ok(())
        }
    }

    impl Drop for FakeEffect {
        fn drop(&mut self) {
            self.log.borrow_mut().push(format!("erase {}", self.id));
        }
    }

    fn rumble(strong: u16, weak: u16, ms: u16) -> FFEffectData {
        FFEffectData {
            direction: 0,
            trigger: FFTrigger {
                button: 0,
                interval: 0,
            },
            replay: FFReplay {
                length: ms,
                delay: 0,
            },
            kind: FFEffectKind::Rumble {
                strong_magnitude: strong,
                weak_magnitude: weak,
            },
        }
    }

    fn fake() -> (Rumble<FakeMotor>, Log) {
        let log = Log::default();
        let motor = FakeMotor {
            log: log.clone(),
            next: 0,
        };
        (Rumble::new(motor), log)
    }

    fn take(log: &Log) -> Vec<String> {
        log.borrow_mut().drain(..).collect()
    }

    #[test]
    fn the_motor_gets_the_larger_magnitude() {
        let m = |e: Option<FFEffectData>| e.map(|e| describe(&e));
        assert_eq!(
            m(for_motor(rumble(0x2000, 0xffff, 100))),
            Some("0xffff/0x0 100ms".into())
        );
        assert_eq!(
            m(for_motor(rumble(0xc000, 0x4000, 100))),
            Some("0xc000/0x0 100ms".into())
        );
        assert_eq!(
            m(for_motor(rumble(0, 0x8000, 100))),
            Some("0x8000/0x0 100ms".into())
        );
        assert_eq!(
            m(for_motor(rumble(0, 0, 100))),
            Some("0x0/0x0 100ms".into())
        );
        let constant = FFEffectData {
            kind: FFEffectKind::Constant {
                level: 1,
                envelope: evdev::FFEnvelope {
                    attack_length: 0,
                    attack_level: 0,
                    fade_length: 0,
                    fade_level: 0,
                },
            },
            ..rumble(0, 0, 0)
        };
        assert_eq!(m(for_motor(constant)), None);
    }

    /// What SDL does for each rumble call: upload (the first time) or update the one effect,
    /// play it, and to stop, update it to zero magnitudes and play that.
    #[test]
    fn sdl_rumble_calls() {
        let (mut r, log) = fake();
        r.upload(0, rumble(0xffff, 0xffff, 0xffff)).unwrap();
        r.play(0, 1).unwrap();
        r.upload(0, rumble(0, 0, 0xffff)).unwrap();
        r.play(0, 1).unwrap();
        assert_eq!(
            take(&log),
            [
                "upload 0 0xffff/0x0 65535ms",
                "play 0 1",
                "update 0 0x0/0x0 65535ms",
                "play 0 1",
            ]
        );
        assert_eq!(r.len(), 1);
    }

    #[test]
    fn effects_keep_their_own_places() {
        let (mut r, log) = fake();
        r.upload(3, rumble(0x1000, 0, 50)).unwrap();
        r.upload(5, rumble(0x2000, 0, 50)).unwrap();
        r.play(5, 2).unwrap();
        r.play(3, 1).unwrap();
        r.play(3, 0).unwrap();
        r.erase(5);
        r.play(5, 1).unwrap();
        assert_eq!(
            take(&log),
            [
                "upload 0 0x1000/0x0 50ms",
                "upload 1 0x2000/0x0 50ms",
                "play 1 2",
                "play 0 1",
                "play 0 0",
                "erase 1",
            ]
        );
        assert_eq!(r.len(), 1);
    }

    #[test]
    fn ids_outside_the_gamepad_are_refused_and_unknown_plays_ignored() {
        let (mut r, log) = fake();
        assert!(r.upload(-1, rumble(1, 1, 1)).is_err());
        assert!(r.upload(EFFECTS_MAX as i16, rumble(1, 1, 1)).is_err());
        // FF_GAIN's code arrives as an EV_FF event too; it isn't an effect.
        r.play(0x60, 0xffff).unwrap();
        r.erase(7);
        assert!(take(&log).is_empty());
        assert!(r.is_empty());
    }

    #[test]
    fn switched_off_stops_and_stays_still() {
        let (mut r, log) = fake();
        r.upload(0, rumble(0xffff, 0, 0xffff)).unwrap();
        r.upload(1, rumble(0x8000, 0, 0xffff)).unwrap();
        r.play(0, 1).unwrap();
        take(&log);
        r.set_on(false);
        let mut stopped = take(&log);
        stopped.sort();
        assert_eq!(stopped, ["play 0 0", "play 1 0"]);
        // The game keeps rumbling: nothing reaches the motor but stops and updates.
        r.play(1, 1).unwrap();
        r.upload(0, rumble(0x1000, 0, 100)).unwrap();
        r.play(0, 0).unwrap();
        assert_eq!(take(&log), ["update 0 0x1000/0x0 100ms", "play 0 0"]);
        // Off again changes nothing; on lets the next play through.
        r.set_on(false);
        assert!(take(&log).is_empty());
        r.set_on(true);
        assert!(take(&log).is_empty());
        r.play(0, 1).unwrap();
        assert_eq!(take(&log), ["play 0 1"]);
    }

    /// The daemon going away drops its effects, which erases (and stops) them on the motor.
    #[test]
    fn dropping_erases_everything() {
        let (mut r, log) = fake();
        r.upload(0, rumble(1, 0, 1)).unwrap();
        r.upload(1, rumble(1, 0, 1)).unwrap();
        take(&log);
        drop(r);
        let mut erased = take(&log);
        erased.sort();
        assert_eq!(erased, ["erase 0", "erase 1"]);
    }
}
