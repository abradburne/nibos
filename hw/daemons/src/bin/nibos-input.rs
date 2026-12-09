//! nibos-input: one standard gamepad from the board's controls.
//!
//! The kernel exposes the controls as separate devices, named in the board's
//! description ([`nibos_hw::board`]): on the RG DS+ `gpio-keys-control` (face,
//! shoulder and D-pad buttons, Menu) and `adc-joystick` (the stick, as raw ADC
//! values). Games and SDL want a single gamepad, laid out as the kernel's
//! gamepad spec describes. This grabs both devices and re-emits them as one
//! uinput device, named by the board ("Anbernic RG DS+ Gamepad"); the layout
//! is [`nibos_hw::gamepad`].
//!
//! It also grabs the volume keys and passes them on through a device of its
//! own, "nibOS volume keys", except when Menu is held: Menu + volume up/down
//! changes both screens' brightness ([`nibos_hw::controls`]). Back, power,
//! the lid and touch stay on their own devices for the desktop or shell. The
//! board's udev rules (70-nibos-board.rules) hide the raw devices from games
//! and libinput.
//!
//! When the board has a rumble motor (`NIBOS_RUMBLE_DEVICE`), the gamepad
//! declares `FF_RUMBLE`, and the effects games upload and play on it are
//! played on the motor ([`nibos_hw::rumble`]), unless the system's or the
//! game's switch has rumble off. `nibos-input stop-rumble` stops
//! the motor's effects without erasing them: the sleep hook runs it before the
//! system sleeps, since the motor's driver starts it again on waking.

use evdev::{
    uinput::{VirtualDevice, VirtualDeviceBuilder},
    AbsInfo, AbsoluteAxisType, AttributeSet, BusType, Device, EventType, FFEffectType, InputEvent,
    InputEventKind, InputId, Key, UInputEventType, UinputAbsSetup,
};
use nibos_hw::{
    backlight::{Backlights, Target},
    board::Board,
    controls::{Action, Controls, Source},
    gamepad::{Axis, Mapper, AXIS_FLAT, AXIS_MAX, PASS_THROUGH, STICK_AXES},
    power::{time_asleep, PowerKey, Press, Wake, RESUMED_MARK, RESUME_HOLDOFF},
    rumble::{switched_on, Rumble, EFFECTS_MAX, GAME_DIR, SYSTEM_DIR},
    VOLUME_KEYS_NAME,
};
use std::{
    io,
    os::fd::AsRawFd,
    process::{exit, Command},
    sync::{
        mpsc::{self, RecvTimeoutError},
        Arc, Mutex, MutexGuard,
    },
    thread,
    time::{Duration, Instant, SystemTime},
};

// pid.codes test range; no real vendor is implied.
const PAD_VENDOR: u16 = 0x1209;
const PAD_PRODUCT: u16 = 0x0001;

fn fail(what: &str, e: impl std::fmt::Display) -> ! {
    eprintln!("nibos-input: {what}: {e}");
    exit(1);
}

/// The input device with this name, waiting up to 30 s for it to appear (the
/// devices can come up a moment after the service starts).
fn open(name: &str) -> Device {
    for _ in 0..600 {
        if let Some((_, dev)) = evdev::enumerate().find(|(_, d)| d.name() == Some(name)) {
            return dev;
        }
        thread::sleep(Duration::from_millis(50));
    }
    fail("no input device named", name);
}

/// The rumble motor's device, if the board names one and it is there and plays `FF_RUMBLE`.
/// It is a built-in driver, so it is waited for only briefly: a gamepad without rumble is
/// better than a late one.
fn open_motor(name: &str) -> Option<Device> {
    for _ in 0..40 {
        if let Some((_, dev)) = evdev::enumerate().find(|(_, d)| d.name() == Some(name)) {
            let rumble = dev
                .supported_ff()
                .is_some_and(|ff| ff.contains(FFEffectType::FF_RUMBLE));
            if !rumble {
                eprintln!("nibos-input: {name} doesn't play FF_RUMBLE: no rumble");
                return None;
            }
            return Some(dev);
        }
        thread::sleep(Duration::from_millis(50));
    }
    eprintln!("nibos-input: no input device named {name}: no rumble");
    None
}

fn build_pad(
    name: &str,
    sticks: &[AbsoluteAxisType],
    rumble: bool,
) -> std::io::Result<VirtualDevice> {
    let mut keys = AttributeSet::<Key>::new();
    for key in PASS_THROUGH {
        keys.insert(*key);
    }
    keys.insert(Key::BTN_MODE);

    let mut builder = VirtualDeviceBuilder::new()?
        .name(name)
        .input_id(InputId::new(
            BusType::BUS_VIRTUAL,
            PAD_VENDOR,
            PAD_PRODUCT,
            0x0100,
        ))
        .with_keys(&keys)?;
    for &axis in sticks {
        let info = AbsInfo::new(0, -AXIS_MAX - 1, AXIS_MAX, 16, AXIS_FLAT, 0);
        builder = builder.with_absolute_axis(&UinputAbsSetup::new(axis, info))?;
    }
    for hat in [AbsoluteAxisType::ABS_HAT0X, AbsoluteAxisType::ABS_HAT0Y] {
        let info = AbsInfo::new(0, -1, 1, 0, 0, 0);
        builder = builder.with_absolute_axis(&UinputAbsSetup::new(hat, info))?;
    }
    if rumble {
        let mut ff = AttributeSet::<FFEffectType>::new();
        ff.insert(FFEffectType::FF_RUMBLE);
        builder = builder
            .with_ff(&ff)?
            .with_ff_effects_max(EFFECTS_MAX.into());
    }
    builder.build()
}

/// The gamepad, shared by the main loop (which writes the controls to it) and the rumble
/// thread (which reads the games' effects from it). Neither holds it for long.
type Pad = Arc<Mutex<VirtualDevice>>;

fn lock(pad: &Pad) -> MutexGuard<'_, VirtualDevice> {
    pad.lock().unwrap_or_else(|e| e.into_inner())
}

/// An inotify descriptor watching the switches' directories (made here if they aren't there
/// yet; tmpfiles gives them their group), or -1 if that failed: then the switches are read
/// only as rumble plays.
fn watch_switches() -> i32 {
    // SAFETY: plain syscalls with owned, NUL-terminated paths.
    unsafe {
        let fd = libc::inotify_init1(libc::IN_NONBLOCK | libc::IN_CLOEXEC);
        if fd < 0 {
            eprintln!(
                "nibos-input: watching the rumble switches: {}",
                io::Error::last_os_error()
            );
            return -1;
        }
        for dir in [SYSTEM_DIR, GAME_DIR] {
            if let Err(e) = std::fs::create_dir_all(dir) {
                eprintln!("nibos-input: {dir}: {e}");
            }
            let path = std::ffi::CString::new(dir).unwrap();
            let mask = libc::IN_CREATE | libc::IN_DELETE | libc::IN_MOVED_FROM | libc::IN_MOVED_TO;
            if libc::inotify_add_watch(fd, path.as_ptr(), mask) < 0 {
                eprintln!(
                    "nibos-input: watching {dir}: {}",
                    io::Error::last_os_error()
                );
            }
        }
        fd
    }
}

/// Reads the switches into `rumble`, saying so when they changed.
fn follow_switches(rumble: &mut Rumble<Device>) {
    let on = switched_on();
    if on != rumble.is_on() {
        eprintln!("nibos-input: rumble {}", if on { "on" } else { "off" });
        rumble.set_on(on);
    }
}

/// Plays the games' rumble on the motor, for as long as the daemon runs: it must answer every
/// upload, or the game waits in its rumble call (for 30 s, uinput's limit).
fn serve_rumble(pad: Pad, mut rumble: Rumble<Device>) -> ! {
    let switches = watch_switches();
    follow_switches(&mut rumble);
    let fd = lock(&pad).as_raw_fd();
    // Never wait for the gamepad's events with it locked: wait here, then read what is there.
    // SAFETY: fcntl on a descriptor the gamepad keeps open for the life of the process.
    unsafe {
        let flags = libc::fcntl(fd, libc::F_GETFL);
        libc::fcntl(fd, libc::F_SETFL, flags | libc::O_NONBLOCK);
    }
    loop {
        let mut pfds = [fd, switches].map(|fd| libc::pollfd {
            fd,
            events: libc::POLLIN,
            revents: 0,
        });
        // SAFETY: the array's pollfds, as the count says (a negative fd is skipped).
        if unsafe { libc::poll(pfds.as_mut_ptr(), 2, -1) } < 0 {
            let e = io::Error::last_os_error();
            if e.kind() != io::ErrorKind::Interrupted {
                eprintln!("nibos-input: waiting for rumble: {e}");
                thread::sleep(Duration::from_secs(1));
            }
            continue;
        }
        if pfds[1].revents != 0 {
            let mut buf = [0u8; 4096];
            // SAFETY: reads into the buffer, at most its length. Only that something changed
            // matters; the switches are read again.
            while unsafe { libc::read(switches, buf.as_mut_ptr().cast(), buf.len()) } > 0 {}
            follow_switches(&mut rumble);
        }
        if pfds[0].revents == 0 {
            continue;
        }
        let mut pad = lock(&pad);
        let fetched = pad.fetch_events().map(Iterator::collect::<Vec<_>>);
        let events = match fetched {
            Ok(events) => events,
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => continue,
            Err(e) => {
                eprintln!("nibos-input: reading rumble: {e}");
                drop(pad);
                thread::sleep(Duration::from_secs(1));
                continue;
            }
        };
        for ev in events {
            match ev.kind() {
                InputEventKind::UInput(code) if code == UInputEventType::UI_FF_UPLOAD.0 => {
                    match pad.process_ff_upload(ev) {
                        // Dropping the request answers it.
                        Ok(mut upload) => {
                            if let Err(e) = rumble.upload(upload.effect_id(), upload.effect()) {
                                eprintln!("nibos-input: rumble effect {}: {e}", upload.effect_id());
                                upload.set_retval(-e.raw_os_error().unwrap_or(libc::EIO));
                            }
                        }
                        Err(e) => eprintln!("nibos-input: rumble upload: {e}"),
                    }
                }
                InputEventKind::UInput(code) if code == UInputEventType::UI_FF_ERASE.0 => {
                    match pad.process_ff_erase(ev) {
                        Ok(erase) => rumble.erase(erase.effect_id() as i16),
                        Err(e) => eprintln!("nibos-input: rumble erase: {e}"),
                    }
                }
                InputEventKind::ForceFeedback(id) => {
                    if switches < 0 {
                        follow_switches(&mut rumble);
                    }
                    if let Err(e) = rumble.play(id as i16, ev.value()) {
                        eprintln!("nibos-input: playing rumble effect {id}: {e}");
                    }
                }
                _ => {}
            }
        }
    }
}

/// `nibos-input stop-rumble`: stop every effect playing on the motor, whoever uploaded it,
/// leaving them uploaded (the kernel lets anyone stop an effect). For the sleep hook: the
/// motor's driver stops it for the sleep but starts it again on waking if an effect still
/// plays, and a game paused by the sleep can't stop it. Waits a moment after, for the driver's
/// work that turns the motor off (a sleep that came first would cancel it).
fn stop_rumble() -> ! {
    let board = Board::load().unwrap_or_else(|e| fail("the board's description", e));
    let Some(name) = board.rumble_device else {
        exit(0);
    };
    let Some((_, mut motor)) = evdev::enumerate().find(|(_, d)| d.name() == Some(name.as_str()))
    else {
        fail("no input device named", name);
    };
    let max = motor.max_ff_effects().clamp(1, 64) as u16;
    let stops: Vec<_> = (0..max)
        .map(|id| InputEvent::new(EventType::FORCEFEEDBACK, id, 0))
        .collect();
    if let Err(e) = motor.send_events(&stops) {
        fail("stopping the rumble", e);
    }
    thread::sleep(Duration::from_millis(50));
    exit(0);
}

/// The stick axes the device has, with their range and resting value. Read
/// before anyone touches the stick.
fn stick_axes(sticks: &Device) -> Vec<(AbsoluteAxisType, Axis)> {
    let state = sticks
        .get_abs_state()
        .unwrap_or_else(|e| fail("reading stick state", e));
    let present: Vec<_> = sticks
        .supported_absolute_axes()
        .map(|s| s.iter().collect())
        .unwrap_or_default();
    STICK_AXES
        .iter()
        .filter(|a| present.contains(a))
        .map(|&a| {
            let s = state[a.0 as usize];
            let axis = Axis {
                min: s.minimum,
                centre: s.value,
                max: s.maximum,
            };
            eprintln!(
                "nibos-input: {a:?} {}..{}..{}",
                axis.min, axis.centre, axis.max
            );
            (a, axis)
        })
        .collect()
}

/// The volume keys device: the raw volume device's keys, passed on unless they
/// are the brightness shortcut.
fn build_volume_keys(raw: &Device) -> std::io::Result<VirtualDevice> {
    let mut keys = AttributeSet::<Key>::new();
    for key in raw.supported_keys().into_iter().flat_map(|k| k.iter()) {
        keys.insert(key);
    }
    VirtualDeviceBuilder::new()?
        .name(VOLUME_KEYS_NAME)
        .input_id(InputId::new(
            BusType::BUS_VIRTUAL,
            PAD_VENDOR,
            PAD_PRODUCT + 1,
            0x0100,
        ))
        .with_keys(&keys)?
        .build()
}

/// Run a command without waiting for it (reaped by a thread of its own).
fn spawn(args: &[&str]) {
    match Command::new(args[0]).args(&args[1..]).spawn() {
        Ok(mut child) => {
            thread::spawn(move || child.wait());
        }
        Err(e) => eprintln!("nibos-input: {}: {e}", args[0]),
    }
}

/// Whether the sleep hook says the device woke just now (the press that woke it comes next).
fn hook_says_woke() -> bool {
    std::fs::metadata(RESUMED_MARK)
        .and_then(|m| m.modified())
        .ok()
        .and_then(|t| SystemTime::now().duration_since(t).ok())
        .is_some_and(|age| age < RESUME_HOLDOFF)
}

/// A tap of power sleeps; a hold asks the boot UI for its power menu, or, with no boot UI (the
/// base image's console, a program started from SSH), powers off cleanly: otherwise the only
/// way off was the PMIC's cut-off after a long hold, which loses what isn't written yet and
/// the power-off's log on the card.
fn power(press: Press) {
    match press {
        Press::Tap => spawn(&["systemctl", "suspend"]),
        Press::Hold => {
            let dslot = Command::new("systemctl")
                .args(["-q", "is-active", "dslot.service"])
                .status()
                .is_ok_and(|s| s.success());
            if dslot {
                spawn(&[
                    "systemctl",
                    "kill",
                    "--kill-whom=main",
                    "--signal=SIGUSR1",
                    "dslot.service",
                ]);
            } else {
                eprintln!("nibos-input: power held, and no boot UI for a power menu: powering off");
                spawn(&["systemctl", "poweroff"]);
            }
        }
    }
}

fn main() {
    match std::env::args().nth(1).as_deref() {
        None => {}
        Some("stop-rumble") => stop_rumble(),
        Some(other) => fail("unknown command (only stop-rumble)", other),
    }
    let board = Board::load().unwrap_or_else(|e| fail("the board's description", e));
    let mut devices = vec![(open(&board.buttons_device), Source::Buttons)];
    if let Some(name) = &board.stick_device {
        devices.push((open(name), Source::Sticks));
    }
    if let Some(name) = &board.volume_device {
        devices.push((open(name), Source::Volume));
    }
    // The power key is read, not grabbed: logind ignores it (the board's logind.conf.d), and a
    // desktop may want to see it.
    let power_device = board.power_device.as_deref().map(open);
    let mut power_key = PowerKey::new(Duration::from_millis(board.power_long_press_ms.into()));
    let mut wake = Wake::default();
    wake.observe(time_asleep(), Instant::now());

    let find = |source| devices.iter().find(|(_, s)| *s == source).map(|(d, _)| d);
    let axes = find(Source::Sticks).map(stick_axes).unwrap_or_default();
    let mut volume_keys = find(Source::Volume).map(|raw| {
        build_volume_keys(raw).unwrap_or_else(|e| fail("creating the volume keys device", e))
    });
    let mut controls = Controls::new(Mapper::new(axes));
    let motor = board.rumble_device.as_deref().and_then(open_motor);
    let pad = build_pad(
        &board.pad_name,
        &controls.mapper().stick_axes(),
        motor.is_some(),
    )
    .unwrap_or_else(|e| fail("creating the virtual gamepad", e));
    let pad: Pad = Arc::new(Mutex::new(pad));
    if let Some(motor) = motor {
        let pad = pad.clone();
        thread::spawn(move || serve_rumble(pad, Rumble::new(motor)));
    }
    let backlights = Backlights::for_board(&board);
    // Only the merged gamepad and the volume keys device should be visible to
    // programs.
    for (dev, _) in &mut devices {
        if let Err(e) = dev.grab() {
            eprintln!("nibos-input: grabbing {}: {e}", dev.name().unwrap_or("?"));
        }
    }

    // One reader thread per device; the main thread keeps the state and
    // writes the virtual devices.
    let (tx, rx) = mpsc::channel::<(Source, Vec<InputEvent>)>();
    let readers = devices
        .into_iter()
        .chain(power_device.map(|dev| (dev, Source::Power)));
    for (mut dev, source) in readers {
        let tx = tx.clone();
        thread::spawn(move || loop {
            match dev.fetch_events() {
                Ok(events) => {
                    if tx.send((source, events.collect())).is_err() {
                        return;
                    }
                }
                Err(e) => fail("reading", e),
            }
        });
    }
    drop(tx);

    loop {
        // Wake for the power key's long-press time while it is down.
        let received = match power_key.deadline() {
            Some(t) => rx.recv_timeout(t.saturating_duration_since(Instant::now())),
            None => rx.recv().map_err(|_| RecvTimeoutError::Disconnected),
        };
        // Whatever woke us, see first whether the system slept: the waking press must not be a
        // tap that sleeps it again, nor a press left down from before.
        if wake.observe(time_asleep(), Instant::now()) {
            power_key.reset();
            eprintln!(
                "nibos-input: woke from sleep: the power key is ignored for {RESUME_HOLDOFF:?}"
            );
        }
        let (source, events) = match received {
            Ok(r) => r,
            Err(RecvTimeoutError::Timeout) => {
                if let Some(press) = power_key.tick(Instant::now()) {
                    power(press);
                }
                continue;
            }
            Err(RecvTimeoutError::Disconnected) => break,
        };
        if source == Source::Power {
            for ev in events {
                if ev.event_type() == evdev::EventType::KEY
                    && ev.code() == Key::KEY_POWER.code()
                    && !wake.just_woke(Instant::now())
                    && !hook_says_woke()
                {
                    if let Some(press) = power_key.event(ev.value(), Instant::now()) {
                        power(press);
                    }
                }
            }
            continue;
        }
        for ev in events {
            for action in controls.handle(source, ev) {
                let written = match action {
                    // Each its own report: a held-back Menu's press and release
                    // must reach readers as two.
                    Action::Pad(out) => lock(&pad).emit(&out),
                    Action::Volume(ev) => match &mut volume_keys {
                        Some(keys) => keys.emit(&[ev]),
                        None => Ok(()),
                    },
                    Action::Brightness(dir) => {
                        match backlights.step(&Target::All, dir) {
                            Ok(now) => announce_brightness(&now),
                            Err(e) => eprintln!("nibos-input: brightness: {e}"),
                        }
                        Ok(())
                    }
                };
                if let Err(e) = written {
                    fail("writing", e);
                }
            }
        }
    }
}

/// Says what the shortcut set, for the indicator the program on the screens draws
/// ([`nibos_hw::osd`]): both screens move together, so the top's level.
fn announce_brightness(now: &[nibos_hw::backlight::Backlight]) {
    let Some(b) = now.iter().find(|b| b.screen == "top").or(now.first()) else {
        return;
    };
    if let Err(e) = nibos_hw::osd::announce(nibos_hw::osd::BRIGHTNESS, b.percent()) {
        eprintln!("nibos-input: announcing the brightness: {e}");
    }
}
