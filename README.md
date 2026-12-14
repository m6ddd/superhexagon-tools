# Super Hexagon Tools (Linux)

A small desktop app and helper library for the native Linux Steam version of Super Hexagon that automatically deafens you in Discord during long runs and lets you practice at a different game speed.

> Unofficial fan-made tool, not affiliated with Terry Cavanagh or Distractionware. It targets the final native Linux Steam build of Super Hexagon: the game is no longer updated, and the tool reads fixed memory addresses from that build, so it only works with it.

## Install guide

### 1. Check requirements

You need the **Linux version** of Super Hexagon in Steam (not the Windows version through Proton), plus Python 3 with GTK 4 and a C compiler (the installer builds the helper library from source). Optional: `ffmpeg` + `rubberband` (keeps the music's pitch when you change the game speed) and Vesktop (for the default deafen method). Check everything at once:

```bash
for c in python3 gcc ffmpeg rubberband vesktop; do command -v "$c" >/dev/null && echo "OK       $c" || echo "MISSING  $c"; done
python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Gdk','4.0'); from gi.repository import Gtk, Gdk" 2>/dev/null && echo "OK       GTK 4 for Python" || echo "MISSING  GTK 4 for Python"
```

`python3`, `gcc` and `GTK 4 for Python` must say OK; the rest only matter for the optional features. Example install lines (package names may differ; Vesktop comes from its own website or your app store):

```bash
sudo pacman -S python python-gobject gtk4 base-devel ffmpeg rubberband               # Arch family
sudo apt install python3 python3-gi gir1.2-gtk-4.0 build-essential ffmpeg rubberband-cli   # Debian / Ubuntu family
sudo dnf install python3 python3-gobject gtk4 gcc glibc-devel rubberband            # Fedora (ffmpeg needs RPM Fusion)
```

### 2. Install

Put the project folder (the one containing `install.sh`) somewhere, open a terminal in the folder, and run:

```bash
./install.sh
```

If it says "Permission denied", use `bash install.sh`. No sudo needed; it compiles the helper library and then only writes to your home folder. It ends with:

```
Building sh_tools.so...

Installed superhexagon-tools!

1. Add this to Super Hexagon's Steam Launch Options:
   LD_PRELOAD=/home/yourname/.local/share/superhexagon-tools/sh_tools.so %command%
...
```

### 3. Add the Steam launch option

This makes Steam start the game together with the tool.

1. In Steam: **Library** → right-click **Super Hexagon** → **Properties…** → **General** → **Launch Options**.
2. Paste the `LD_PRELOAD=… %command%` line the installer printed (or click **Copy** in the app's **Steam Launch Options** box and paste that). Keep `%command%` exactly as written.

### 4. Run it

Open **Super Hexagon Tools** from your app menu (or run `superhexagon-tools`), leave it open, **then** start the game from Steam. The **Live Status** box should change from `Game: Waiting for Super Hexagon...` to `Game: Menu`, then `Game: Stage 3 — 12.34s` while you play, and `Game: Game Over (12.34s)` when you die.

Press **Test Deafen (2 seconds)** to check your deafen method: Discord should deafen for two seconds, then undeafen. If anything doesn't match, see [Troubleshooting](#troubleshooting).

---

## Uninstall

1. Close the app and the game, then run in the project folder:
   ```bash
   ./uninstall.sh
   ```
   It removes the installed files and menu entry, then asks two questions (`y` = delete, anything else = keep): your **config** (saved settings) and the **audio cache** (slowed-down music copies, can be large).
2. Remove the Steam launch option by hand: **Library** → right-click **Super Hexagon** → **Properties…** → **General** → **Launch Options**, delete the `LD_PRELOAD=…` part (keep any other options). Leaving it can stop the game from starting.

Left behind: the project folder, and your game and saves (never touched). `./install.sh --uninstall` also exists; it removes the installed files without asking and always keeps config and cache.

---

## What this does

- **Auto-Deafen:** deafens you in Discord (through Vesktop) when your run passes a target time, and undeafens you when the run ends. Live game status is shown in the app, and a **Test Deafen (2 seconds)** button lets you check that it works.
- **Practice Speedhack:** changes the game's speed from `0.25x` to `2.0x`, and can use pitch-preserved copies of the music so slowed-down or sped-up music keeps its normal pitch.
- For the **native 64-bit Linux Steam build** of Super Hexagon only.

## Using the app

### Auto-Deafen

- **Enable Auto-Deafen** — the master switch.
- **Target Time (seconds)** — when to deafen (from 0.5 to 3600).
- **Deafen Method** — **Vesktop** runs `vesktop --run-shortcut toggleDeafen`; it is a pure *toggle* and doesn't read Discord's real state (see [Known limitations](#known-limitations)). **PipeWire** mutes Vesktop's streams with `wpctl set-mute` and is **experimental and untested**.
- **Test Deafen (2 seconds)** — deafens, waits two seconds, undeafens. It shares the same deafened/undeafened state as the real thing, so it won't flip Discord twice. While a test runs, the normal Auto-Deafen decisions are paused.
- Undeafening happens on **Game Over**, **restart**, **menu**, and **game exit** (no data for over one second).

### Practice Speedhack

- **Game & Audio Speed** — `0.25` to `2.0`. Applies the **next time the game is launched**.
- **Prepare Pitch-Preserved Audio Cache** — builds the music copies for the chosen speed (needs `ffmpeg` and `rubberband`). It reads the original music from `~/.local/share/Steam/steamapps/common/Super Hexagon/data/music`. At speed `1.0` no cache is needed and the button is disabled.
- **Amber warning** — shown when the speed isn't 1.0: runs at that speed will be saved to your real progress and scores. Consider arcade mode while the speedhack is on, and switch the speedhack off when playing at normal speed.

### Steam Launch Options box

Shows the exact line to paste into Steam; **Copy** puts it on your clipboard (the button briefly says "Copied!").

## Files and settings locations

| What | Where |
|---|---|
| Installed app and library | `~/.local/share/superhexagon-tools/` |
| `superhexagon-tools` command | `~/.local/bin/superhexagon-tools` |
| Menu entry | `~/.local/share/applications/superhexagon-tools.desktop` |
| Settings | `~/.config/superhexagon-tools/config.json` |
| Speed value read by the game | `~/.config/superhexagon-tools/speed.txt` |
| Pitch-preserved music cache | `~/.cache/superhexagon-tools/<speed>/` (for example `0.5/`) |

If you have set `XDG_DATA_HOME`, `XDG_CONFIG_HOME` or `XDG_CACHE_HOME`, those are used instead of `~/.local/share`, `~/.config` and `~/.cache` (the command in `~/.local/bin` always stays there).

Settings are saved about 0.4 seconds after you stop changing something, and are written to a temporary file first and then moved into place, so a crash can't leave a half-written file. Closing the app saves any pending change.

## How it works

1. Steam starts the game with the helper library **`sh_tools.so`** loaded first (that's the `LD_PRELOAD` launch option).
2. The library reads a few values from the game's memory — the stage, whether you're alive, and the run timer — about 20 times per second, and sends them as small **UDP** messages to `127.0.0.1` port `47291` (UDP is a simple way for programs to send messages; `127.0.0.1` means your own computer, so nothing leaves it).
3. The app listens on that port. If Auto-Deafen is enabled and you're alive and the timer is at or past your target, it deafens you. If you die, restart, go to the menu, or the messages stop for more than one second, it undeafens you.
4. **Speedhack:** the library scales the time the game gets from SDL's timer functions (`SDL_GetTicks`, `SDL_GetTicks64`, `SDL_GetPerformanceCounter`) by your chosen speed. It reads the speed from the environment variable `SH_SPEED` if set, otherwise from `speed.txt`.
5. **Music:** when the speed isn't 1.0, if the game opens a file named `music<number>.dat` inside a folder named exactly `music`, the library gives it the matching file from the cache instead, if that cached file exists. Anything else is left alone.

## Troubleshooting

**The status stays on "Game: Waiting for Super Hexagon..."**
- Did you paste the launch option (Install guide, Step 3) and **restart the game** afterwards? Re-open Properties → General → Launch Options and compare the line with the one the installer printed.
- Does the library file exist? `ls ~/.local/share/superhexagon-tools/sh_tools.so`
- Was the app open *before* the game started? Restart the game.
- Is the game really the native Linux build, not the Windows version through Proton? (In Steam: Properties → Compatibility; no compatibility tool should be forced on for this game.)
- Is it the final build of the game? The library reads fixed memory addresses (see [Known limitations](#known-limitations)).

**The status says `Game: Error - cannot listen on UDP port 47291 (…)`**
Another program, or a second copy of this app, is already using that port. Close it, then restart this app. The app does not retry on its own.

**Nothing happens when it should deafen**
- Is **Enable Auto-Deafen** switched on, and did you reach the target time?
- Click **Test Deafen (2 seconds)**. If that doesn't work either, the method itself is the problem.
- Vesktop method: is Vesktop running? Does `vesktop --run-shortcut toggleDeafen` work when typed in a terminal?

**Discord ends up deafened when it should be active (or the opposite)**
The Vesktop method only sends a toggle and can't read Discord's real state. If your deafen status was changed by something else, the app and Discord disagree. Toggle Discord by hand once to re-sync.

**"No audio cache for … yet" or the cache button shows an error**
- Install `ffmpeg` and `rubberband` (see [Requirements in detail](#requirements-in-detail)).
- The button only looks in `~/.local/share/Steam/steamapps/common/Super Hexagon/data/music`. If your game is in another **Steam library** (a folder where Steam keeps games, possibly on another drive), run the script by hand with the real music folder:
  ```bash
  ~/.local/share/superhexagon-tools/prep_audio.sh 0.5 "/path/to/Super Hexagon/data/music"
  ```
  Replace `0.5` with your speed.
- Start the game again after the cache is ready.

**The installer or the app won't start**

| What you saw | What to do |
|---|---|
| `Permission denied` when running `./install.sh` | Run `bash install.sh` instead, or `chmod +x install.sh uninstall.sh` once (makes the files runnable) and try again. |
| `No such file or directory` | You're not in the project folder. Open the terminal inside the project folder (the one containing `install.sh`). |
| `Error: no C compiler found ('gcc')` | Install a compiler as the message says (Arch `base-devel`, Debian/Ubuntu `build-essential`, Fedora `gcc glibc-devel`), then run `./install.sh` again. Nothing is installed when this happens. |
| `Error: building sh_tools.so failed` (with compiler errors above it) | The C library development headers are probably missing; install the packages above and try again. Nothing is installed when this happens. |
| `ModuleNotFoundError: No module named 'gi'` or `Namespace Gtk not available for version 4.0` | Python GTK 4 isn't installed. Install it as in Install guide Step 1 and re-run the check. |
| `superhexagon-tools: command not found` in a terminal | Open the app from your app menu (**Super Hexagon Tools**) instead, or see "Running `superhexagon-tools` from any terminal" below. |
| Test Deafen does nothing | Vesktop isn't installed, isn't running, or isn't available as the `vesktop` command (`command -v vesktop`). |

**Running `superhexagon-tools` from any terminal**
The installer puts the command in `~/.local/bin`. If a new terminal says `command not found`, that folder isn't on your PATH (the list of folders the terminal searches). You can always run it as `~/.local/bin/superhexagon-tools`, or add the folder: for **bash** add the line `export PATH="$HOME/.local/bin:$PATH"` to the end of `~/.bashrc`; for **zsh** add it to `~/.zshrc`; for **fish** run `fish_add_path ~/.local/bin`. Then open a new terminal (some desktops need a logout/login).

**The Steam Launch Options box already had something in it**
Steam's general rule is that settings like `LD_PRELOAD=…` go *before* `%command%` and game options go *after* it, e.g. `LD_PRELOAD=/path/sh_tools.so %command% -some-option`. If you already use another `LD_PRELOAD=`, combine them into one list separated by `:`. This tool doesn't check or merge existing options for you.

**The game won't start (after uninstalling)**
The Steam launch option is still set. Remove it as described in [Uninstall](#uninstall).

**Rebuilding `sh_tools.so`**
`./install.sh` builds the library from `sh_tools.c` every time you run it, so after editing the source just run it again. To build it in the project folder without installing: `make` (and `make clean` to remove it).

### Requirements in detail

| Needed for | Program | Check (prints a path / version when installed) | Example install |
|---|---|---|---|
| The app | Python 3 | `python3 --version` | `sudo pacman -S python` / `sudo apt install python3` / `sudo dnf install python3` |
| The app window | PyGObject + GTK 4 | `python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Gdk','4.0'); from gi.repository import Gtk, Gdk; print('ok')"` | `sudo pacman -S python-gobject gtk4` / `sudo apt install python3-gi gir1.2-gtk-4.0` / `sudo dnf install python3-gobject gtk4` |
| Installer | bash and `install` (normally preinstalled) | `bash --version`, `command -v install` | part of every standard system |
| Building `sh_tools.so` (required to install) | C compiler + C library headers (`make` only for manual builds) | `command -v gcc` | `sudo pacman -S base-devel` / `sudo apt install build-essential` / `sudo dnf install gcc glibc-devel` |
| Pitch-preserved music | ffmpeg, rubberband | `command -v ffmpeg rubberband` | `sudo pacman -S ffmpeg rubberband` / `sudo apt install ffmpeg rubberband-cli` / `sudo dnf install rubberband` |
| Vesktop deafen method | Vesktop (a `vesktop` command) | `command -v vesktop` | from Vesktop's website or your app store |
| PipeWire deafen method (experimental) | wpctl (WirePlumber/PipeWire) | `command -v wpctl` | usually preinstalled on PipeWire systems |

Package names are examples and can differ between distribution versions.

## Known limitations

- **Final game build only.** The library reads the game's memory at fixed addresses taken from the last Linux build of Super Hexagon. The game is no longer being updated, so this should stay valid, but a different build would give wrong values or stay on "Waiting…".
- **Vesktop deafen is a pure toggle** and can end up inverted if Discord's state changes behind the app's back.
- **PipeWire mode is experimental and untested.**
- **The speedhack only scales SDL's timers.** Anything in the game that tells time another way is not sped up or slowed down; it is not verified which other timing sources the game uses.
- **Speedhack runs may be saved.** Runs at a speed other than 1.0 can count toward your real progress and scores. What Steam saves or uploads (progress, leaderboards, achievements) is not controlled by this tool.
- Only the native 64-bit Linux build is supported.

## License

MIT – see [LICENSE](LICENSE).
