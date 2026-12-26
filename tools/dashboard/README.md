# Armada Dashboard

A touch dashboard for the bottom screen of dual-screen handhelds, shown in
Game Mode. It has six tabs: Quick Settings, Performance (profile, fan, CPU and
GPU), Lighting, Performance Monitor, Settings, and a keyboard and trackpad for
the top screen. Settings holds what Armada
Control offers: game settings for all games or one (FEX preset and switches,
host thunks, HDR, Turnip, CPU cores, priorities, scheduler), each profile's CPU
and GPU limits, the charging fan minimum, controller emulation, gyro and vibration strength, USB
file transfer, swipe gestures, sleep and desktop modes, restarting Game Mode,
the screen buttons and bottom-screen options.

## Where it lives

| Path | What |
|---|---|
| `system_files/usr/share/armada/dashboard/qml/Armada/Dashboard/` | The UI (QML module `Armada.Dashboard`) |
| `system_files/usr/lib/armada/armada_dashboard/` | Python: entry point, system bridge, virtual input, button remaps |
| `system_files/usr/bin/armada-dashboard` | Launcher |
| `system_files/usr/libexec/armada/bottom-shell` | Runs the dashboard or Plasma Mobile, per `/etc/armada/bottom-shell` |
| `tools/dashboard/` | Development tools and tests that need PySide6 |

The image installs `python3-pyside6`. `armada-bottom-screen.service` runs
`bottom-shell` through `armada-run-bottom`, so the dashboard is a client of the
bottom-screen gamescope like Plasma Mobile was. New installs enable the unit for
the `armada` user, so the bottom screen comes up with Game Mode; Armada
Control's Bottom Screen toggle turns it off, and its Bottom Screen App setting
switches between the dashboard and Plasma Mobile.

## Staying in sync with Steam and Armada Control

The dashboard keeps no device settings of its own. Each value is read from the
place Steam's Quick Access Menu or Armada Control also uses, changes are written
back to that same place, and the screen only shows what the source reports. A
slider ignores the source while it is dragged and shows the source again on
release, so a refused or clamped write snaps back.

| Setting | Source | Follows changes by | Dashboard writes through |
|---|---|---|---|
| Profile, CPU governor, GPU level and manual clock | `org.armada.Power1`; Steam reaches it through steamos-manager | `PropertiesChanged` | powerd's D-Bus properties (`wheel`) |
| Fan PWM, RPM, temperature | `org.armada.Power1` | `PropertiesChanged` | - |
| Fan curve of the current profile | `power-profiles.conf` | file watch | session socket `set_profile_fan_curve` |
| Lighting | `/etc/armada/rgb.json` | file watch | session socket `set_rgb` |
| Bottom screen brightness, with sync off | `/etc/armada/bottom-screen-brightness` | file watch | session socket `set_bottom_screen_brightness` |
| Brightness sync | `/etc/armada/bottom-screen-brightness-sync` | file watch | session socket `set_bottom_screen_brightness_sync` |
| Top screen brightness | Steam, mirrored to `/run/armada/steam-state.json` by Armada Control | file watch | session socket `request_steam_brightness`, applied by Armada Control through Steam |
| Text field selected on the top screen | Steam's on-screen keyboard state, mirrored to `/run/armada/steam-state.json` by Armada Control | file watch | session socket `steam_keyboard`, applied by Armada Control through Steam |
| Screen buttons | `/etc/armada/buttons.json` | file watch | session socket `set_buttons` |
| Bottom screen app | `/etc/armada/bottom-shell` | file watch | session socket `set_bottom_shell` |
| Game settings (all games, or one) | `game-tweaks.json` (factory under `/usr/share`, changes in `/etc`) | file watch | session socket `patch_tweaks`; a running game's cores, priority and scheduler follow through `reapply_perf` |
| Profile limits (governor, underclock, CPU and GPU caps), charging fan minimum | `power-profiles.conf` | file watch | session socket `set_profile_limits`, `set_charging_fan_pwm` |
| Controller type, gyro, vibration strength | `/etc/armada/controller.conf`, `gyro.conf`, `rumble.conf` | file watch, and the daemon's getters when Settings opens | session socket `set_controller_type`, `set_gyro_enabled`, `set_gyro_orientation`, `set_rumble_strength` |
| USB file transfer, swipe gestures, sleep mode, desktop mode, bottom screen on/off | systemd units, `/etc/armada/*.conf`, steamos-manager | file watch, and the daemon's getters when Settings opens | session socket, the same actions Armada Control's backend calls |
| SSH | `sshd` | the daemon's getter | read-only here |
| Overclock tuning (devices with `ARMADA_OVERCLOCK=1`) | `/var/lib/armada/overclock.json`, written by `armada-overclock-tune` | file watch, and the daemon every 2 s while tuning runs | session socket `start_overclock_tune`, `cancel_overclock_tune`, `reset_overclock_tune`; the tuner, not the caller, decides the clocks |
| Frame generation and upscaling, with the Vela plugin installed | Vela's own state for the game on show, mirrored to `/run/armada/vela-state.json` by Armada Control | file watch | session socket `vela`; Armada Control calls Vela's backend and sets the launch options Vela returns |
| Current game | `/run/armada/perf-state.json`, name from the appmanifest | file watch, process check every 2 s | - |
| Wi-Fi, Bluetooth | NetworkManager, BlueZ | `PropertiesChanged` | their D-Bus properties (polkit) |
| Volume, microphone | PipeWire default sink and source (`wpctl`) | poll every 2 s | `wpctl` |
| Clocks, loads, power, memory | sysfs, `/proc`, DRM fdinfo | sampled every second | - |

The session socket (`/run/armada/session.sock`, group `armada`) accepts only the
actions in `SESSION_SETTINGS` in `armada-control`. Each checks its input like
the handler Armada Control uses; game settings, profile limits and the charging
fan take only known keys and values the hardware offers, since any process of
the session user can reach the socket. SSH stays on `control.sock`: from the
session socket, any such process could open a network login.

Not on the dashboard: Steam's own per-game settings (compatibility tool,
resolution, default Proton, low-power downloads), which only Armada Control's
frontend can set through Steam; and stick calibration, refresh-rate calibration
and sleep logs, which Armada Control runs as root and step through
interactively.

Steam owns the top screen's brightness and keeps its own slider value, so the
dashboard never writes that backlight. Armada Control's frontend
(`src/lib/steamBridge.ts`) listens to `SteamClient.System.Display` brightness
changes, reports them, and applies the dashboard's requests with
`SetBrightness`. If Steam lacks that API the top-screen slider stays hidden.
Steam's brightness writes drive both panels unless Sync Brightness is off, so
the dashboard shows a bottom-screen slider only then.

Vela's settings belong to Vela. While its controls are on screen the dashboard
names the game, and Armada Control's frontend (`src/lib/velaBridge.ts`) asks
Vela's backend about it through Decky, as Vela's panel does. A change goes the
same way, so Vela's checks and its refusal of anti-cheat games hold here too.
Vela looks for anti-cheat only near the game's executable; for Epic games
`armada-game-launch` and `armada-epic-launch` look through the whole game folder
and leave Vela out. Without Vela nothing is shown and nothing is asked.

Dashboard preferences (dim timeout, start tab, clock format, temperature unit,
keyboard for text boxes) are the dashboard's own and live in `~/.config/armada/dashboard.json`.

## Keyboard and trackpad

The Keys tab types and points on the top screen through two uinput devices
(`armada_dashboard/virtual_input.py`). Only the top screen's gamescope reads
input devices, so nothing lands on the bottom screen. Keys go down and up with
the finger and use a US layout.

The tab opens by itself when a text field is selected and returns to the
earlier tab afterwards. Steam decides when that is: it opens its on-screen
keyboard for its own fields, for games that ask through Steamworks, and for GTK
and Qt apps, which Game Mode runs with Steam's input method. A program that
does none of these needs the tab opened by hand. Armada Control's frontend
(`src/lib/steamKeyboard.ts`) follows that keyboard's state.

While the dashboard has claimed the keyboard, Steam's is made invisible but
stays open, because closing it ends the text entry. A controller press shows it
again for that field, as does leaving the Keys tab. A claim ends with the
dashboard's process. Enter goes through Steam's keyboard, which submits fields
and ends a game's text entry; other keys are plain key events.

`steamKeyboard.ts` relies on names inside the Steam client:
`VirtualKeyboardManager`, its `IsShowingVirtualKeyboard`,
`HandleVirtualKeyDown` and `SetVirtualKeyboardHidden`, the `data-key-row`
attribute and the `vgp_onbuttondown` event. If the first two change, the tab
only opens by hand.

## Screen buttons

The AYN Thor has a button at each corner of the bottom screen. As seen facing
it: Select (top left), Start (top right), Home (bottom left), Back (bottom
right); this layout is taken from reviews and is not yet checked on a device.
InputPlumber reports them as `Select`, `Start`, `Guide` and `QuickAccess`
(`ayn_type2` capability map).

A remap is an InputPlumber device profile: InputPlumber's `default.yaml` with
the remapped buttons' mappings replaced (`armada_dashboard/buttons.py`).
InputPlumber only lets root load profiles, so `armada-control` saves the choice
in `/etc/armada/buttons.json`, loads the profile into each composite device, and
loads it again within 10 s if InputPlumber recreates one. Other devices get the
feature by adding their corners to `buttons.LAYOUTS`.

## Running off the device

Any Linux with a Wayland or X11 session works, including WSL2 (WSLg). It needs
Python 3, PySide6 6.5 or newer, and PyGObject for the device backend:

```console
$ python3 -m venv --system-site-packages ~/.venvs/armada-dash
$ ~/.venvs/armada-dash/bin/pip install PySide6-Essentials
$ ~/.venvs/armada-dash/bin/python tools/dashboard/run.py            # mock backend
$ ~/.venvs/armada-dash/bin/python tools/dashboard/run.py --page 4   # start on Settings
$ ~/.venvs/armada-dash/bin/python tools/dashboard/run.py --grab out.png
$ ~/.venvs/armada-dash/bin/python tools/dashboard/run.py --page 0 --to 1 --frames frames/
```

`--frames` saves 14 frames while switching tabs. Under WSL without GPU
acceleration, set `LIBGL_ALWAYS_SOFTWARE=1`. The window is shown 1:1 in device
pixels, so on a desktop monitor everything looks about twice its size on the
handheld.

Tests that need PySide6 live here rather than in `tests/`:

- `smoke_test.py` drives the UI with synthesized touch input against the mock
  backend.
- `dbus-run-session -- python3 tools/dashboard/sync_test.py` runs the device
  backend against `fake_powerd.py` (built from `armada-powerd`'s own interface
  XML), the real `armada-control` session handler, and Armada Control's real
  Steam bridge module, with only hardware access stubbed. It changes settings
  the way Steam and Armada Control do and checks the dashboard follows, and the
  other way round.

`tests/armada-dashboard-test.sh`, `tests/armada-dashboard-buttons-test.py` and
`tests/armada-control-session-test.py` run with the rest of `just test`.

## Layout and motion

The AYN Thor bottom panel is 1080x1240 native and its profile rotates it like
the top panel, so it presents as 1240x1080 landscape. Sizes are Steam Deck UI sizes scaled by 1.9, then scaled again to
whatever size the panel reports. Input is touch only, with no hover states.

Motion follows the Steam client: transforms over 300 ms and opacity over
100 ms (out) or 300 ms (in), on Steam's `cubic-bezier(0.16, 0.86, 0.43, 0.99)`
(`Theme.ease`). Colors, control sizes, corner radii and the toggle, slider and
list curves in `Theme.qml` and the controls come from the Steam client's own
stylesheets. Its font, Motiva Sans, is not installed as a file, so text falls
back to Noto Sans. Tabs sit along the bottom; pages slide sideways in the
direction of travel.

Large dark fills use `SoftGradient`, whose shader dithers them: on an 8-bit
surface a slow gradient shows bands on an OLED panel. After changing
`SoftGradient.frag`, rebuild its `.qsb` from the QML folder:

```bash
pyside6-qsb --glsl '100 es,300 es,120,150' --hlsl 50 --msl 12 -o SoftGradient.frag.qsb SoftGradient.frag
```

## Not done yet

- Frame rate: gamescope sends frame times only to mangoapp, through a message
  queue that is consumed on read. A gamescope patch must publish them somewhere
  a second reader can use.
- Only parts of this have been checked on a handheld; see the checklist below.

## First boot on a device

The bottom screen is on by default for every dual-screen device on new
installs. Check, in order:

1. The bottom screen shows the dashboard in Game Mode, full screen, the right
   way up, and responds to touch. If it is black or blank, switch Armada
   Control > Settings > Bottom Screen App to Plasma Mobile and read
   `journalctl --user -u armada-bottom-screen`.
2. It reports about 1240x1080; other sizes scale but may look cramped.
3. Steam's Quick Access Menu and the dashboard follow each other: performance
   profile, top screen brightness, volume.
4. Armada Control and the dashboard follow each other: lighting, fan curve,
   bottom screen brightness.
5. The screen buttons sit where Settings draws them, and a remap takes effect
   and survives switching controller type in Armada Control and a reboot
   (`busctl --system get-property org.shadowblip.InputPlumber
   /org/shadowblip/InputPlumber/CompositeDevice0
   org.shadowblip.Input.CompositeDevice ProfileName`).
6. "Nothing" really disables a button (an empty `target_events`).
7. Wi-Fi, Bluetooth and the microphone toggles work.
8. CPU use of `armada-dashboard` while a game runs stays low.
9. Selecting Steam's search field opens the Keys tab, hides Steam's keyboard,
   types, and returns to the earlier tab on leaving the field. Repeat in a game
   that opens Steam's keyboard.
10. Holding a key repeats it, and the trackpad moves, clicks and scrolls on the
   top screen only.
