#!/usr/bin/env python3
"""Super Hexagon Tools — GTK 4 GUI for Auto-Deafen + Practice Speedhack."""

import json
import os
import socket
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Gtk

CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "superhexagon-tools")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
SPEED_TXT_PATH = os.path.join(CONFIG_DIR, "speed.txt")

DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")), "superhexagon-tools")
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULT_CONFIG = {
    "deafen_enabled": True,
    "target_time": 60.0,
    "deafen_mode": "vesktop",
    "port": 47291,
    "speed": 1.0,
}

MODES = ["vesktop", "pipewire"]
MODE_LABELS = [
    "Vesktop (vesktop --run-shortcut toggleDeafen)",
    "PipeWire (wpctl set-mute) [EXPERIMENTAL]",
]


def find_asset(name: str) -> str:
    local = os.path.join(SCRIPT_DIR, name)
    if os.path.exists(local):
        return local
    return os.path.join(DATA_DIR, name)


def load_config() -> dict:
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                cfg.update(data)
        # Drop settings from removed features (e.g. the old Hyprland shortcut mode)
        for key in ("shortcut_mods", "shortcut_key", "shortcut_window"):
            cfg.pop(key, None)
        if cfg.get("deafen_mode") not in MODES:
            cfg["deafen_mode"] = DEFAULT_CONFIG["deafen_mode"]
    except (OSError, json.JSONDecodeError):
        pass
    return cfg


def atomic_write(path: str, text: str) -> None:
    """Write text to path via a temp file in the same dir, so readers never see a partial file."""
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def save_config(cfg: dict) -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    atomic_write(CONFIG_PATH, json.dumps(cfg, indent=2))
    atomic_write(SPEED_TXT_PATH, f"{cfg['speed']}\n")


def get_vesktop_stream_ids() -> list[str]:
    res = subprocess.run(["wpctl", "status"], capture_output=True, text=True, check=False)
    ids: list[str] = []
    in_streams = False
    for line in res.stdout.splitlines():
        if "Streams:" in line:
            in_streams = True
            continue
        if in_streams and line.strip() and not line.startswith(" ") and not line.startswith("└"):
            break
        if in_streams and "vesktop" in line.lower():
            stripped = line.strip()
            dot = stripped.find(".")
            if dot > 0 and stripped[:dot].isdigit():
                ids.append(stripped[:dot])
    return ids


def trigger_deafen(deafen: bool, cfg: dict) -> None:
    mode = cfg.get("deafen_mode", "vesktop")
    if mode == "vesktop":
        subprocess.run(
            ["vesktop", "--run-shortcut", "toggleDeafen"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    elif mode == "pipewire":
        val = "1" if deafen else "0"
        for sid in get_vesktop_stream_ids():
            subprocess.run(["wpctl", "set-mute", sid, val], check=False, stdout=subprocess.DEVNULL)


class ToolsWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application):
        super().__init__(application=app, title="Super Hexagon Tools")
        self.set_default_size(500, -1)
        self.set_resizable(False)

        self.cfg = load_config()
        save_config(self.cfg)

        self.cfg_lock = threading.Lock()
        self.stop_event = threading.Event()
        self.save_source = 0
        self.deafened = False
        self.deafen_lock = threading.Lock()
        self.test_until = 0.0

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.set_margin_top(16)
        root.set_margin_bottom(16)
        root.set_margin_start(16)
        root.set_margin_end(16)
        self.set_child(root)

        # --- Live Status Banner ---
        status_frame = Gtk.Frame(label="Live Status")
        status_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        status_box.set_margin_top(8)
        status_box.set_margin_bottom(8)
        status_box.set_margin_start(12)
        status_box.set_margin_end(12)
        status_frame.set_child(status_box)

        self.lbl_game = Gtk.Label(label="Game: Waiting for Super Hexagon...")
        self.lbl_game.set_hexpand(True)
        self.lbl_game.set_xalign(0.0)
        self.lbl_deafen = Gtk.Label(label="Discord: Active")
        status_box.append(self.lbl_game)
        status_box.append(self.lbl_deafen)
        root.append(status_frame)

        # --- Auto-Deafen Section ---
        deafen_frame = Gtk.Frame(label="Auto-Deafen")
        deafen_grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        deafen_grid.set_margin_top(10)
        deafen_grid.set_margin_bottom(10)
        deafen_grid.set_margin_start(12)
        deafen_grid.set_margin_end(12)
        deafen_frame.set_child(deafen_grid)

        lbl_en = Gtk.Label(label="Enable Auto-Deafen", xalign=0.0)
        lbl_en.set_hexpand(True)
        self.sw_enabled = Gtk.Switch()
        self.sw_enabled.set_active(bool(self.cfg["deafen_enabled"]))
        self.sw_enabled.set_halign(Gtk.Align.END)
        self.sw_enabled.connect("notify::active", self.on_config_changed)
        deafen_grid.attach(lbl_en, 0, 0, 1, 1)
        deafen_grid.attach(self.sw_enabled, 1, 0, 1, 1)

        lbl_time = Gtk.Label(label="Target Time (seconds)", xalign=0.0)
        adj_time = Gtk.Adjustment(value=float(self.cfg["target_time"]), lower=0.5, upper=3600.0, step_increment=1.0, page_increment=5.0)
        self.spin_time = Gtk.SpinButton(adjustment=adj_time, digits=1)
        self.spin_time.connect("value-changed", self.on_config_changed)
        deafen_grid.attach(lbl_time, 0, 1, 1, 1)
        deafen_grid.attach(self.spin_time, 1, 1, 1, 1)

        lbl_mode = Gtk.Label(label="Deafen Method", xalign=0.0)
        self.dd_mode = Gtk.DropDown.new_from_strings(MODE_LABELS)
        cur_mode = self.cfg.get("deafen_mode", "vesktop")
        self.dd_mode.set_selected(MODES.index(cur_mode) if cur_mode in MODES else 0)
        self.dd_mode.connect("notify::selected", self.on_mode_changed)
        deafen_grid.attach(lbl_mode, 0, 2, 1, 1)
        deafen_grid.attach(self.dd_mode, 1, 2, 1, 1)

        self.btn_test = Gtk.Button(label="Test Deafen (2 seconds)")
        self.btn_test.connect("clicked", self.on_test_deafen)
        deafen_grid.attach(self.btn_test, 0, 3, 2, 1)

        root.append(deafen_frame)

        # --- Practice Speedhack Section ---
        speed_frame = Gtk.Frame(label="Practice Speedhack (applies on next game launch)")
        speed_grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        speed_grid.set_margin_top(10)
        speed_grid.set_margin_bottom(10)
        speed_grid.set_margin_start(12)
        speed_grid.set_margin_end(12)
        speed_frame.set_child(speed_grid)

        lbl_spd = Gtk.Label(label="Game & Audio Speed", xalign=0.0)
        lbl_spd.set_hexpand(True)
        adj_spd = Gtk.Adjustment(value=float(self.cfg["speed"]), lower=0.25, upper=2.0, step_increment=0.05, page_increment=0.25)
        self.spin_speed = Gtk.SpinButton(adjustment=adj_spd, digits=2)
        self.spin_speed.connect("value-changed", self.on_config_changed)
        speed_grid.attach(lbl_spd, 0, 0, 1, 1)
        speed_grid.attach(self.spin_speed, 1, 0, 1, 1)

        self.btn_prep = Gtk.Button(label="Prepare Pitch-Preserved Audio Cache")
        self.btn_prep.connect("clicked", self.on_prepare_audio)
        self.lbl_audio = Gtk.Label(label="", xalign=0.0)
        self.lbl_audio.add_css_class("dim-label")
        speed_grid.attach(self.btn_prep, 0, 1, 2, 1)
        speed_grid.attach(self.lbl_audio, 0, 2, 2, 1)

        css = Gtk.CssProvider()
        css_text = ".speedhack-warning { color: #c77d00; }"
        if hasattr(css, "load_from_string"):
            css.load_from_string(css_text)
        else:
            css.load_from_data(css_text.encode(), -1)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        self.lbl_warn = Gtk.Label(
            label=(
                "Heads up: the speedhack is on. Runs played at this speed will be saved to your "
                "real progress and scores. Consider using arcade mode while the speedhack is on, "
                "and switch the speedhack off when playing at normal speed so your run times "
                "stay accurate."
            ),
            xalign=0.0,
            wrap=True,
            max_width_chars=55,
        )
        self.lbl_warn.add_css_class("speedhack-warning")
        self.lbl_warn.set_visible(False)
        speed_grid.attach(self.lbl_warn, 0, 3, 2, 1)

        root.append(speed_frame)

        # --- Steam Launch Option ---
        launch_frame = Gtk.Frame(label="Steam Launch Options")
        launch_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        launch_box.set_margin_top(8)
        launch_box.set_margin_bottom(8)
        launch_box.set_margin_start(12)
        launch_box.set_margin_end(12)
        launch_frame.set_child(launch_box)

        so_path = find_asset("sh_tools.so")
        self.launch_cmd = f"LD_PRELOAD={so_path} %command%"
        self.ent_launch = Gtk.Entry(text=self.launch_cmd)
        self.ent_launch.set_editable(False)
        self.ent_launch.set_hexpand(True)
        btn_copy = Gtk.Button(label="Copy")
        btn_copy.connect("clicked", self.on_copy_launch)
        launch_box.append(self.ent_launch)
        launch_box.append(btn_copy)
        root.append(launch_frame)

        self.update_audio_status()

        self.connect("close-request", self.on_close)
        self.listener_thread = threading.Thread(target=self.udp_loop, daemon=True)
        self.listener_thread.start()

    def update_audio_status(self) -> None:
        spd = round(self.spin_speed.get_value(), 4)
        spd_str = f"{spd:.4f}".rstrip("0").rstrip(".") or "1"
        self.lbl_warn.set_visible(spd_str != "1")
        if spd_str == "1":
            self.lbl_audio.set_text("1.0x uses original game music (no cache needed).")
            self.btn_prep.set_sensitive(False)
            return
        self.btn_prep.set_sensitive(True)
        cache_dir = os.path.join(
            os.environ.get("XDG_CACHE_HOME", os.path.expanduser("~/.cache")),
            "superhexagon-tools",
            spd_str,
        )
        if os.path.exists(os.path.join(cache_dir, "music1.dat")):
            self.lbl_audio.set_text(f"Audio cache ready for {spd_str}x.")
        else:
            self.lbl_audio.set_text(f"No audio cache for {spd_str}x yet — click above to generate.")

    def on_mode_changed(self, *_args) -> None:
        self.on_config_changed()

    def on_config_changed(self, *_args) -> None:
        with self.cfg_lock:
            self.cfg["deafen_enabled"] = self.sw_enabled.get_active()
            self.cfg["target_time"] = round(self.spin_time.get_value(), 2)
            self.cfg["deafen_mode"] = MODES[self.dd_mode.get_selected()]
            spd = round(self.spin_speed.get_value(), 4)
            self.cfg["speed"] = float(f"{spd:.4f}".rstrip("0").rstrip(".") or "1")
        if self.save_source:
            GLib.source_remove(self.save_source)
        self.save_source = GLib.timeout_add(400, self._flush_config)
        self.update_audio_status()

    def _flush_config(self) -> bool:
        self.save_source = 0
        with self.cfg_lock:
            cfg_copy = dict(self.cfg)
        try:
            save_config(cfg_copy)
        except OSError as err:
            print(f"Failed to save config: {err}", file=sys.stderr)
        return GLib.SOURCE_REMOVE

    def on_test_deafen(self, *_args) -> None:
        with self.cfg_lock:
            cfg_copy = dict(self.cfg)
        self.test_until = time.monotonic() + 2.0

        def run() -> None:
            self.set_deafened(True, cfg_copy)
            time.sleep(2.0)
            if time.monotonic() >= self.test_until:
                self.set_deafened(False, cfg_copy)

        threading.Thread(target=run, daemon=True).start()

    def set_deafened(self, want: bool, cfg: dict) -> None:
        with self.deafen_lock:
            if want == self.deafened:
                return
            self.deafened = want
            trigger_deafen(want, cfg)

    def on_copy_launch(self, btn: Gtk.Button) -> None:
        self.get_clipboard().set(self.launch_cmd)
        btn.set_label("Copied!")

        def reset_label() -> bool:
            btn.set_label("Copy")
            return GLib.SOURCE_REMOVE

        GLib.timeout_add(1500, reset_label)

    def on_prepare_audio(self, *_args) -> None:
        spd = round(self.spin_speed.get_value(), 4)
        spd_str = f"{spd:.4f}".rstrip("0").rstrip(".") or "1"
        prep = find_asset("prep_audio.sh")
        self.btn_prep.set_sensitive(False)
        self.lbl_audio.set_text(f"Generating {spd_str}x pitch-preserved audio (may take ~30s)...")

        def worker() -> None:
            res = subprocess.run([prep, spd_str], capture_output=True, text=True, check=False)
            def finish() -> bool:
                if res.returncode == 0:
                    self.update_audio_status()
                else:
                    msg = (res.stderr or res.stdout or "Failed").strip().splitlines()[-1]
                    self.lbl_audio.set_text(f"Error: {msg}")
                    self.btn_prep.set_sensitive(True)
                return False
            GLib.idle_add(finish)

        threading.Thread(target=worker, daemon=True).start()

    def set_status_ui(self, game_text: str, deafen_text: str) -> None:
        def update() -> bool:
            self.lbl_game.set_text(game_text)
            self.lbl_deafen.set_text(deafen_text)
            return False
        GLib.idle_add(update)

    def udp_loop(self) -> None:
        with self.cfg_lock:
            port = int(self.cfg.get("port", 47291))

        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.bind(("127.0.0.1", port))
            sock.settimeout(0.25)
        except OSError as err:
            if sock is not None:
                sock.close()
            self.set_status_ui(
                f"Game: Error - cannot listen on UDP port {port} ({err.strerror})",
                "Discord: Active",
            )
            return

        last_secs = -1.0
        last_advance_ts = 0.0
        last_packet_ts = 0.0
        last_ui_ts = 0.0

        while not self.stop_event.is_set():
            now = time.monotonic()
            with self.cfg_lock:
                cfg_copy = dict(self.cfg)

            try:
                data, _ = sock.recvfrom(256)
            except socket.timeout:
                if now < self.test_until:
                    continue
                if self.deafened and (now - last_packet_ts > 1.0):
                    self.set_deafened(False, cfg_copy)
                    self.set_status_ui("Game: Waiting for Super Hexagon...", "Discord: Active")
                elif last_packet_ts > 0 and (now - last_packet_ts > 1.5) and (now - last_ui_ts > 0.5):
                    last_ui_ts = now
                    self.set_status_ui("Game: Waiting for Super Hexagon...", "Discord: Active")
                continue

            parts = data.decode("ascii", errors="ignore").strip().split()
            if len(parts) != 4 or parts[0] != "S":
                continue

            try:
                stage = int(parts[1])
                state = int(parts[2])
                secs = float(parts[3])
            except ValueError:
                continue

            last_packet_ts = now
            if stage >= 0 and state == 0 and secs > last_secs + 0.001:
                last_advance_ts = now
            last_secs = secs

            alive = (stage >= 0) and (state == 0) and ((now - last_advance_ts) < 0.15)
            should_deafen = bool(cfg_copy["deafen_enabled"]) and alive and (secs >= float(cfg_copy["target_time"]))
            should_deafen = should_deafen or (now < self.test_until)

            self.set_deafened(should_deafen, cfg_copy)

            if now - last_ui_ts >= 0.10:
                last_ui_ts = now
                if stage < 0:
                    gtxt = "Game: Menu"
                elif alive:
                    gtxt = f"Game: Stage {stage + 1} — {secs:.2f}s"
                else:
                    gtxt = f"Game: Game Over ({secs:.2f}s)"
                dtxt = "Discord: Deafened" if self.deafened else "Discord: Active"
                self.set_status_ui(gtxt, dtxt)

        if self.deafened:
            with self.cfg_lock:
                cfg_copy = dict(self.cfg)
            self.set_deafened(False, cfg_copy)
        sock.close()

    def on_close(self, *_args) -> bool:
        self.stop_event.set()
        if self.save_source:
            GLib.source_remove(self.save_source)
            self._flush_config()
        return False


class ToolsApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="dev.superhexagon.tools")

    def do_activate(self) -> None:
        win = self.props.active_window
        if not win:
            win = ToolsWindow(self)
        win.present()


if __name__ == "__main__":
    ToolsApp().run(None)
