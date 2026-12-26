# FEX for Easy Anti-Cheat

FEX-Emu with the Easy Anti-Cheat fidelity series from
[StonkGuy/FEX](https://github.com/StonkGuy/FEX), at the tag pinned in
`BASE.env`, built the way Steam's FEX compatibility tool is built
(`BUILD_STEAM_SUPPORT`). The image installs it to `/usr/lib/armada/fex-eac`;
nothing uses it until anti-cheat support is turned on in Armada Store.

## Why

EAC's Linux runtime (Steam's *Proton EasyAntiCheat Runtime*) is an x86-64
library. Armada Proton runs Wine as ARM64, so the library cannot load there
(EAC error 206). An EAC game has to run under the x86-64 Proton Experimental,
which Steam runs inside its own FEX tool (app 3127680). Stock FEX does not
emulate `ptrace`, signal delivery, seccomp traps and `/proc` closely enough for
EAC's launcher, which injects its client into the game with `ptrace` (EAC error
210). The fork fixes those; its fixes come with tests in `eac-tests/` that
pass on a real x86-64 kernel. Nothing fakes or skips EAC: the stock EAC client
runs and reports to Epic as usual.

The fork's author reports VRChat on an Apple M2, others report
Rocket League (Epic) online on Apple silicon and EAC games on the Steam Frame.
None of that is on a Snapdragon device yet.

## How it fits together

| piece | what it does |
|---|---|
| `armada-eac` (`/usr/lib/armada/armada_eac.py`) | swaps this build into Steam's FEX tool (backing up Valve's files once per Valve version), puts Valve's back, reports which is installed; refuses while an x86 game runs |
| Armada Store > Epic Games | lists games installed with Heroic, adds them to Steam with the launch options and compatibility tool below, holds the anti-cheat switch, offers Steam's EAC runtime |
| `armada-epic-launch <app> %command%` | gets a one-time Epic login from Heroic's `legendary`, appends the game's arguments, and for games with an `EasyAntiCheat` folder sets `PROTON_EAC_RUNTIME` and `EAC_LAUNCHERDIR` and swaps the EAC build back in if a Steam update replaced it |

A shortcut added from the Store runs
`armada-game-launch armada-epic-launch <app> %command%` with Proton
Experimental. The launch log is `~/.local/state/armada/epic-launch.log`; it
never holds the Epic login.

## Using it

1. Sign in to Epic in Heroic and install the game there.
2. Armada Store > Epic Games: turn on *Easy Anti-Cheat support* (needs Steam's
   FEX tool, which Steam downloads the first time any x86 game starts), install
   Steam's EAC runtime if asked, and add the game to Steam.
3. Start it from the Steam library.

Epic and the game's developer do not support emulation. An account action is
possible: use an account you can afford to lose. Do not hide the emulator from
the anti-cheat (no hypervisor-bit or SMBIOS changes); that is what turns this
into evasion.

## Limits

- Swapping changes the FEX every x86 game uses until the switch is turned off.
  The fork follows upstream FEX closely, but it can be older than Valve's.
- Thunk libraries stay Valve's. A FEX and thunk version mismatch has not been
  tested.
- The fork's CI and Valve build the tool inside the steamrt4 SDK; this package
  builds on Fedora 44, whose glibc is newer than the runtime's. If the tool
  fails with `GLIBC_... not found`, build it in the steamrt4 SDK that
  `armada-proton` pins.
- `armada-game-launch` sets `FEX_APP_CONFIG`, so an EAC game runs with
  Armada's FEX profile (Armada Control > Compatibility) and thunk settings,
  not Steam's own FEX config the reported setups used. The Fast profile turns
  TSO off. If EAC fails, try the Default or Compatible profile first.
- Kernels with 39-bit virtual addresses cannot run EAC's launcher. Armada's
  kernel config takes the mainline default (4K pages, 52-bit VA, which falls
  back to 48 bits on CPUs without LPA2); not checked on a built kernel.
- Rocket League's EAC accepts Proton because Psyonix enabled it; other EAC
  games work only if their developer allows Linux/Proton.
