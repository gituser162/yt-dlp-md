"""Feaky Downloader - a minimal dark desktop front-end for yt-dlp.

Set your options once (they are saved automatically), then just paste a link
and press Download. yt-dlp and ffmpeg are bundled in the "bin" folder.
"""

import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

APP_NAME = "Feaky Downloader"
__version__ = "1.0.0"
EXE = ".exe" if os.name == "nt" else ""
_APPDATA = os.environ.get("APPDATA") or os.path.expanduser("~")
CONFIG_DIR = os.path.join(_APPDATA, "FeakyDownloader")
OLD_CONFIG_PATH = os.path.join(_APPDATA, "YtDlpGui", "config.json")  # pre-rename location
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
ARCHIVE_PATH = os.path.join(CONFIG_DIR, "archive.txt")
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

QUALITIES = ["Best", "2160p", "1440p", "1080p", "720p", "480p", "360p"]
CONTAINERS = ["mp4", "mkv", "webm"]
AUDIO_FORMATS = ["mp3", "m4a", "opus", "wav", "flac"]
AUDIO_QUALITIES = [str(i) for i in range(10)]
BROWSERS = ["none", "chrome", "edge", "firefox", "brave", "opera", "vivaldi"]

# Every user-facing option, with its default value (type of default = type of value).
OPTION_DEFAULTS = {
    "output_dir": os.path.join(os.path.expanduser("~"), "Downloads"),
    "mode": "video",
    "quality": "Best",
    "container": "mp4",
    "audio_format": "mp3",
    "audio_quality": "0",
    "playlist": False,
    "subs": False,
    "sub_langs": "en",
    "thumbnail": True,
    "metadata": True,
    "archive": False,
    "restrict": False,
    "template": "%(title)s [%(id)s].%(ext)s",
    "cookies": "none",
    "rate_limit": "",
    "extra_args": "",
    "auto_paste": True,
    "auto_start": False,
}
# Options that a preset captures (not folder / convenience toggles).
PRESET_FIELDS = [k for k in OPTION_DEFAULTS if k not in ("output_dir", "auto_paste", "auto_start")]

BUILTIN_PRESETS = {
    "Best video (mp4)": {"mode": "video", "quality": "Best", "container": "mp4"},
    "1080p mp4": {"mode": "video", "quality": "1080p", "container": "mp4"},
    "720p mp4": {"mode": "video", "quality": "720p", "container": "mp4"},
    "Audio - mp3": {"mode": "audio", "audio_format": "mp3", "audio_quality": "0"},
    "Audio - m4a": {"mode": "audio", "audio_format": "m4a", "audio_quality": "0"},
}
CUSTOM = "Custom"

PROGRESS_RE = re.compile(r"^\[download\]\s+(\d+(?:\.\d+)?)%\s*(.*)$")
ITEM_RE = re.compile(r"^\[download\] Downloading (?:item|video) (\d+) of (\d+)")
URL_RE = re.compile(r"https?://\S+")

# ---------------------------------------------------------------- theme

BG = "#0F0F12"
SURFACE = "#18181D"
INPUT = "#202027"
BORDER = "#2A2A33"
HOVER = "#2C2C36"
TEXT = "#EDEDF0"
MUTED = "#8B8B96"
FAINT = "#5A5A66"
ACCENT = "#7C5CFF"
ACCENT_HOVER = "#6A4AF0"
SUCCESS = "#3DDC97"
ERROR = "#FF5C7A"
STATUS_COLORS = {"muted": MUTED, "ok": SUCCESS, "err": ERROR, "text": TEXT}
UI_FONT = "Segoe UI"
MONO_FONT = "Cascadia Mono"


# ---------------------------------------------------------------- helpers

def base_dir():
    if getattr(sys, "frozen", False):
        return sys._MEIPASS  # PyInstaller bundle (the _internal folder)
    return os.path.dirname(os.path.abspath(__file__))


def find_tools():
    """Return (yt-dlp path or None, ffmpeg folder or None). Bundled copies win."""
    bin_dir = os.path.join(base_dir(), "bin")
    ytdlp = os.path.join(bin_dir, "yt-dlp" + EXE)
    if not os.path.isfile(ytdlp):
        ytdlp = shutil.which("yt-dlp")
    if os.path.isfile(os.path.join(bin_dir, "ffmpeg" + EXE)):
        ffmpeg_dir = bin_dir
    else:
        found = shutil.which("ffmpeg")
        ffmpeg_dir = os.path.dirname(found) if found else None
    return ytdlp, ffmpeg_dir


def load_config():
    cfg = dict(OPTION_DEFAULTS)
    cfg.update(preset="Best video (mp4)", user_presets={}, options_open=False,
               log_open=False, geometry="")
    try:
        path = CONFIG_PATH if os.path.exists(CONFIG_PATH) else OLD_CONFIG_PATH
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        for key, value in saved.items():
            if key in OPTION_DEFAULTS and type(value) is not type(OPTION_DEFAULTS[key]):
                continue  # ignore corrupted values
            cfg[key] = value
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = CONFIG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CONFIG_PATH)


def split_args(text):
    """Split the 'extra arguments' field Windows-friendly (backslashes kept)."""
    if os.name == "nt":
        return [a[1:-1] if len(a) > 1 and a[0] == a[-1] and a[0] in "\"'" else a
                for a in shlex.split(text, posix=False)]
    return shlex.split(text)


def build_command(o, urls, ytdlp, ffmpeg_dir):
    cmd = [ytdlp, "--newline", "--progress"]
    if ffmpeg_dir:
        cmd += ["--ffmpeg-location", ffmpeg_dir]

    if o["mode"] == "audio":
        cmd += ["-f", "ba/b", "-x", "--audio-format", o["audio_format"],
                "--audio-quality", o["audio_quality"]]
    else:
        q = o["quality"]
        if q == "Best":
            fmt = "bv*+ba/b"
        else:
            h = q.rstrip("p")
            fmt = f"bv*[height<={h}]+ba/b[height<={h}]/bv*+ba/b"
        cmd += ["-f", fmt, "--merge-output-format", o["container"]]
        if o["container"] == "mp4":
            cmd += ["-S", "res,ext:mp4:m4a"]  # keep top resolution, prefer mp4-native streams
        if o["subs"]:
            cmd += ["--embed-subs", "--sub-langs", o["sub_langs"].strip() or "en"]

    cmd.append("--yes-playlist" if o["playlist"] else "--no-playlist")
    if o["thumbnail"]:
        cmd.append("--embed-thumbnail")
    if o["metadata"]:
        cmd.append("--embed-metadata")
    if o["archive"]:
        cmd += ["--download-archive", ARCHIVE_PATH]
    if o["restrict"]:
        cmd.append("--restrict-filenames")
    if o["cookies"] != "none":
        cmd += ["--cookies-from-browser", o["cookies"]]
    if o["rate_limit"].strip():
        cmd += ["-r", o["rate_limit"].strip()]
    cmd += ["-P", o["output_dir"], "-o", o["template"].strip() or OPTION_DEFAULTS["template"]]
    if o["extra_args"].strip():
        cmd += split_args(o["extra_args"])
    cmd.append("--")
    cmd += urls
    return cmd


# ---------------------------------------------------------------- app

class App:
    def __init__(self, root):
        self.root = root
        self.ytdlp, self.ffmpeg_dir = find_tools()
        self.cfg = load_config()
        self.user_presets = dict(self.cfg.get("user_presets") or {})
        self.queue = queue.Queue()
        self.proc = None
        self.running = False
        self.cancelled = False
        self.ok_clears_urls = False
        self._save_job = None
        self._applying = False
        self._last_clip = None
        self._item_prefix = ""
        self.options_open = bool(self.cfg.get("options_open"))
        self.log_open = bool(self.cfg.get("log_open"))

        root.title(APP_NAME)
        icon = os.path.join(base_dir(), "assets", "icon.ico")
        if os.path.isfile(icon):
            try:
                root.iconbitmap(icon)
            except tk.TclError:
                pass
        root.configure(fg_color=BG)
        root.minsize(560, 300)

        self.f_title = ctk.CTkFont(UI_FONT, 22, "bold")
        self.f_body = ctk.CTkFont(UI_FONT, 13)
        self.f_small = ctk.CTkFont(UI_FONT, 12)
        self.f_section = ctk.CTkFont(UI_FONT, 11, "bold")
        self.f_button = ctk.CTkFont(UI_FONT, 15, "bold")
        self.f_mono = ctk.CTkFont(MONO_FONT, 11)

        self._build_vars()
        self._build_ui()
        self._update_mode_state()
        self._update_folder_chip()
        self._check_preset()
        self._show_options(self.options_open, fit=False)
        self._show_log(self.log_open, fit=False)
        self._restore_geometry()

        self._log(f"yt-dlp: {self.ytdlp or 'NOT FOUND'}")
        self._log(f"ffmpeg: {self.ffmpeg_dir or 'NOT FOUND (merging / audio conversion will fail)'}")
        self._log(f"Settings: {CONFIG_PATH}")
        self._idle_status()

        root.bind("<FocusIn>", self._on_focus)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(100, self._poll_queue)
        self.url_box.focus_set()

    # ---------- variables & persistence

    def _build_vars(self):
        self.vars = {}
        for key, default in OPTION_DEFAULTS.items():
            var = tk.BooleanVar() if isinstance(default, bool) else tk.StringVar()
            var.set(self.cfg[key])
            var.trace_add("write", lambda *_, k=key: self._on_var_change(k))
            self.vars[key] = var
        self.preset_var = tk.StringVar(value=self.cfg.get("preset") or CUSTOM)

    def options(self):
        return {k: v.get() for k, v in self.vars.items()}

    def _on_var_change(self, key):
        if key == "mode":
            self._update_mode_state()
        elif key == "output_dir":
            self._update_folder_chip()
            if not self.running:
                self._idle_status()
        if key in PRESET_FIELDS and not self._applying:
            self._check_preset()
        self._schedule_save()

    def _schedule_save(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(500, self._save_now)

    def _save_now(self):
        self._save_job = None
        cfg = self.options()
        cfg.update(preset=self.preset_var.get(), user_presets=self.user_presets,
                   options_open=self.options_open, log_open=self.log_open,
                   geometry=self.root.wm_geometry())
        try:
            save_config(cfg)
        except OSError as e:
            self._log(f"Could not save settings: {e}")

    # ---------- presets

    def _preset_names(self):
        return list(BUILTIN_PRESETS) + sorted(self.user_presets)

    def _preset_values(self, name):
        return BUILTIN_PRESETS.get(name) or self.user_presets.get(name)

    def _check_preset(self):
        """Show 'Custom' if the current options no longer match the selected preset."""
        values = self._preset_values(self.preset_var.get())
        if not values or any(k in self.vars and self.vars[k].get() != v for k, v in values.items()):
            self.preset_var.set(CUSTOM)

    def apply_preset(self, *_):
        values = self._preset_values(self.preset_var.get())
        if not values:
            return
        self._applying = True
        try:
            for k, v in values.items():
                if k in self.vars:
                    self.vars[k].set(v)
        finally:
            self._applying = False
        self._schedule_save()

    def save_preset(self):
        dialog = ctk.CTkInputDialog(
            title="Save preset", text="Name for the current options:", font=self.f_body,
            fg_color=BG, text_color=TEXT, button_fg_color=ACCENT, button_hover_color=ACCENT_HOVER,
            entry_fg_color=INPUT, entry_border_color=BORDER, entry_text_color=TEXT)
        name = (dialog.get_input() or "").strip()
        if not name:
            return
        if name in BUILTIN_PRESETS or name == CUSTOM:
            messagebox.showerror("Save preset", f'"{name}" is a built-in name. Choose another.')
            return
        self.user_presets[name] = {k: self.vars[k].get() for k in PRESET_FIELDS}
        self.preset_menu.configure(values=self._preset_names())
        self.preset_var.set(name)
        self._schedule_save()

    def delete_preset(self):
        name = self.preset_var.get()
        if name not in self.user_presets:
            messagebox.showinfo("Delete preset", "Select one of your own saved presets first.")
            return
        if messagebox.askyesno("Delete preset", f'Delete preset "{name}"?'):
            del self.user_presets[name]
            self.preset_menu.configure(values=self._preset_names())
            self.preset_var.set(CUSTOM)
            self._schedule_save()

    def reset_defaults(self):
        if not messagebox.askyesno("Reset", "Reset all options to defaults? (Save folder is kept.)"):
            return
        self._applying = True
        try:
            for k, v in OPTION_DEFAULTS.items():
                if k != "output_dir":
                    self.vars[k].set(v)
        finally:
            self._applying = False
        self.preset_var.set("Best video (mp4)")
        self._schedule_save()

    # ---------- widget factories

    def _option(self, parent, key_or_var, values, width=130, command=None):
        var = self.vars[key_or_var] if isinstance(key_or_var, str) else key_or_var
        return ctk.CTkOptionMenu(
            parent, variable=var, values=values, width=width, height=32, corner_radius=8,
            fg_color=INPUT, button_color=INPUT, button_hover_color=HOVER, text_color=TEXT,
            text_color_disabled=FAINT, dropdown_fg_color=SURFACE, dropdown_hover_color=HOVER,
            dropdown_text_color=TEXT, font=self.f_body, dropdown_font=self.f_body,
            dynamic_resizing=False, command=command)

    def _entry(self, parent, key, width=140):
        return ctk.CTkEntry(parent, textvariable=self.vars[key], width=width, height=32,
                            corner_radius=8, border_width=1, fg_color=INPUT,
                            border_color=BORDER, text_color=TEXT, font=self.f_body)

    def _switch(self, parent, key, text):
        return ctk.CTkSwitch(parent, text=text, variable=self.vars[key], onvalue=True,
                             offvalue=False, font=self.f_body, text_color=TEXT,
                             text_color_disabled=FAINT, fg_color=BORDER, progress_color=ACCENT,
                             button_color=TEXT, button_hover_color="#FFFFFF",
                             switch_width=36, switch_height=18)

    def _ghost(self, parent, text, command, width=0, color=MUTED, font=None):
        return ctk.CTkButton(parent, text=text, command=command, width=width, height=30,
                             corner_radius=8, fg_color="transparent", hover_color=HOVER,
                             text_color=color, font=font or self.f_small)

    def _section(self, parent, text):
        return ctk.CTkLabel(parent, text=text.upper(), font=self.f_section, text_color=FAINT,
                            anchor="w")

    def _field(self, parent, label, widget_factory):
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        ctk.CTkLabel(frame, text=label, font=self.f_small, text_color=MUTED,
                     anchor="w").pack(anchor="w")
        widget = widget_factory(frame)
        widget.pack(anchor="w", pady=(2, 0))
        return frame, widget

    # ---------- UI

    def _build_ui(self):
        main = ctk.CTkFrame(self.root, fg_color="transparent")
        main.pack(fill="both", expand=True, padx=24, pady=(18, 20))
        main.grid_columnconfigure(0, weight=1)
        self.main = main

        # Header
        header = ctk.CTkFrame(main, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew")
        self.title_lbl = ctk.CTkLabel(header, text=APP_NAME, font=self.f_title, text_color=TEXT)
        self.title_lbl.pack(side="left")
        self.settings_btn = ctk.CTkButton(
            header, text="⚙", width=36, height=36, corner_radius=10, fg_color="transparent",
            hover_color=HOVER, text_color=MUTED, font=ctk.CTkFont(UI_FONT, 18),
            command=self.toggle_options)
        self.settings_btn.pack(side="right")

        # Settings card (hidden by default)
        self.opt_card = self._build_options(main)
        self.opt_card.grid(row=1, column=0, sticky="ew", pady=(12, 0))

        # Link box
        self.url_box = ctk.CTkTextbox(
            main, height=92, corner_radius=12, border_width=1, border_color=BORDER,
            fg_color=INPUT, text_color=TEXT, font=self.f_body, wrap="none",
            scrollbar_button_color=BORDER, scrollbar_button_hover_color=HOVER)
        self.url_box.grid(row=2, column=0, sticky="ew", pady=(14, 0))
        tb = self.url_box._textbox
        tb.configure(insertbackground=TEXT, padx=6, pady=6, undo=True)
        tb.bind("<Return>", lambda e: (self.start_download(), "break")[1])
        tb.bind("<Shift-Return>", lambda e: (tb.insert("insert", "\n"), "break")[1])
        tb.bind("<FocusIn>", lambda e: self.url_box.configure(border_color=ACCENT), add=True)
        tb.bind("<FocusOut>", lambda e: self.url_box.configure(border_color=BORDER), add=True)
        self.placeholder = ctk.CTkLabel(
            self.url_box, text="Paste a link   ·   Enter to download", font=self.f_body,
            text_color=FAINT, fg_color=INPUT, height=20)
        self.placeholder.bind("<Button-1>", lambda e: self.url_box.focus_set())

        # Controls row: mode · preset · folder
        row = ctk.CTkFrame(main, fg_color="transparent")
        row.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.mode_seg = ctk.CTkSegmentedButton(
            row, values=["Video", "Audio"], height=32, corner_radius=8, font=self.f_body,
            fg_color=INPUT, selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            unselected_color=INPUT, unselected_hover_color=HOVER, text_color=TEXT,
            command=lambda v: self.vars["mode"].set(v.lower()))
        self.mode_seg.pack(side="left")
        self.preset_menu = self._option(row, self.preset_var, self._preset_names(), width=170,
                                        command=lambda _v: self.apply_preset())
        self.preset_menu.pack(side="left", padx=(10, 0))
        self._ghost(row, "↗", self.open_folder, width=32, font=self.f_body).pack(side="right")
        self.folder_chip = ctk.CTkButton(
            row, text="", height=32, corner_radius=8, fg_color=INPUT, hover_color=HOVER,
            text_color=TEXT, font=self.f_body, anchor="w", command=self.browse)
        self.folder_chip.pack(side="right", padx=(10, 4))

        # Main action
        self.action_btn = ctk.CTkButton(
            main, text="Download", height=46, corner_radius=12, font=self.f_button,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#FFFFFF", border_width=0,
            command=self._on_action)
        self.action_btn.grid(row=4, column=0, sticky="ew", pady=(16, 0))

        # Progress
        pg = ctk.CTkFrame(main, fg_color="transparent")
        pg.grid(row=5, column=0, sticky="ew", pady=(16, 0))
        pg.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(pg, height=4, corner_radius=2, fg_color=INPUT,
                                           progress_color=ACCENT)
        self.progress.set(0)
        self.progress.grid(row=0, column=0, sticky="ew")
        self.percent = ctk.CTkLabel(pg, text="", width=44, anchor="e", font=self.f_small,
                                    text_color=MUTED)
        self.percent.grid(row=0, column=1, padx=(10, 0))
        self.status = ctk.CTkLabel(pg, text="", anchor="w", justify="left", font=self.f_small,
                                   text_color=MUTED, height=20)
        self.status.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        # Log
        self.log_btn = self._ghost(main, "", self.toggle_log, color=FAINT)
        self.log_btn.grid(row=6, column=0, sticky="w", pady=(8, 0))
        self.log = ctk.CTkTextbox(
            main, height=170, corner_radius=10, border_width=0, fg_color=SURFACE,
            text_color=MUTED, font=self.f_mono, wrap="word", scrollbar_button_color=BORDER,
            scrollbar_button_hover_color=HOVER)
        self.log.grid(row=7, column=0, sticky="nsew", pady=(4, 0))
        self.log.configure(state="disabled")
        main.grid_rowconfigure(7, weight=1)
        self.download_view = [self.url_box, row, self.action_btn, pg, self.log_btn]

    def _build_options(self, parent):
        card = ctk.CTkFrame(parent, fg_color=SURFACE, corner_radius=14)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=16)
        self.video_widgets, self.audio_widgets = [], []

        def grid_row(r, pady=(4, 12)):
            fr = ctk.CTkFrame(inner, fg_color="transparent")
            fr.grid(row=r, column=0, sticky="ew", pady=pady)
            return fr
        inner.grid_columnconfigure(0, weight=1)

        # Quality
        self._section(inner, "Quality").grid(row=0, column=0, sticky="w")
        fr = grid_row(1)
        for label, key, values, group, w in [
                ("Video quality", "quality", QUALITIES, self.video_widgets, 110),
                ("Container", "container", CONTAINERS, self.video_widgets, 90),
                ("Audio format", "audio_format", AUDIO_FORMATS, self.audio_widgets, 90),
                ("Audio quality (0 = best)", "audio_quality", AUDIO_QUALITIES, self.audio_widgets, 70)]:
            f, w_ = self._field(fr, label, lambda p, k=key, v=values, w=w: self._option(p, k, v, w))
            f.pack(side="left", padx=(0, 18))
            group.append(w_)

        # Extras
        self._section(inner, "Extras").grid(row=2, column=0, sticky="w")
        fr = grid_row(3)
        for i, (key, text) in enumerate([
                ("thumbnail", "Embed thumbnail"), ("metadata", "Embed metadata"),
                ("playlist", "Whole playlist"), ("archive", "Skip already downloaded"),
                ("restrict", "Safe filenames")]):
            self._switch(fr, key, text).grid(row=i // 3, column=i % 3, sticky="w",
                                             padx=(0, 22), pady=4)
        subs = self._switch(fr, "subs", "Subtitles")
        subs.grid(row=1, column=2, sticky="w", pady=4)
        langs = self._entry(fr, "sub_langs", width=110)
        langs.grid(row=1, column=3, sticky="w", padx=(4, 0))
        self.video_widgets += [subs, langs]

        # Advanced
        self._section(inner, "Advanced").grid(row=4, column=0, sticky="w")
        fr = grid_row(5)
        f, _ = self._field(fr, "Filename template", lambda p: self._entry(p, "template", width=420))
        f.grid(row=0, column=0, columnspan=3, sticky="w")
        f, _ = self._field(fr, "Cookies from browser",
                           lambda p: self._option(p, "cookies", BROWSERS, 120))
        f.grid(row=1, column=0, sticky="w", pady=(8, 0))
        f, _ = self._field(fr, "Speed limit (e.g. 2M)", lambda p: self._entry(p, "rate_limit", 110))
        f.grid(row=1, column=1, sticky="w", padx=(18, 0), pady=(8, 0))
        f, _ = self._field(fr, "Extra yt-dlp arguments", lambda p: self._entry(p, "extra_args", 420))
        f.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))

        # Behaviour
        self._section(inner, "Behaviour").grid(row=6, column=0, sticky="w")
        fr = grid_row(7)
        self._switch(fr, "auto_paste", "Auto-paste copied links").pack(side="left", padx=(0, 22))
        self._switch(fr, "auto_start", "Start downloading right away").pack(side="left")

        # Footer actions
        foot = grid_row(8, pady=(4, 0))
        self._ghost(foot, "Save as preset", self.save_preset).pack(side="left")
        self._ghost(foot, "Delete preset", self.delete_preset).pack(side="left", padx=(4, 0))
        self._ghost(foot, "Reset", self.reset_defaults).pack(side="left", padx=(4, 0))
        self.update_btn = self._ghost(foot, "Update yt-dlp", self.update_ytdlp, color=ACCENT)
        self.update_btn.pack(side="right")
        return card

    # ---------- view state

    def _update_mode_state(self):
        audio = self.vars["mode"].get() == "audio"
        self.mode_seg.set("Audio" if audio else "Video")
        for w in self.video_widgets:
            w.configure(state="disabled" if audio else "normal")
        for w in self.audio_widgets:
            w.configure(state="normal" if audio else "disabled")

    def _update_folder_chip(self):
        path = self.vars["output_dir"].get().strip()
        name = os.path.basename(path.rstrip("\\/")) or path or "Choose folder"
        if len(name) > 22:
            name = name[:21] + "…"
        self.folder_chip.configure(text=f"↓  {name}")

    def _update_placeholder(self):
        empty = not self.url_box.get("1.0", "end").strip()
        if empty and not self.placeholder.winfo_ismapped():
            self.placeholder.place(x=16, y=14)
        elif not empty and self.placeholder.winfo_ismapped():
            self.placeholder.place_forget()

    def _show_options(self, show, fit=True):
        """Settings is its own page: it replaces the download view while open."""
        self.options_open = show
        if show:
            self.opt_card.grid()
            for w in self.download_view + [self.log]:
                w.grid_remove()
        else:
            self.opt_card.grid_remove()
            for w in self.download_view:
                w.grid()
            if self.log_open:
                self.log.grid()
        self.title_lbl.configure(text="Settings" if show else APP_NAME)
        self.settings_btn.configure(text="✕" if show else "⚙",
                                    text_color=ACCENT if show else MUTED)
        if fit:
            self._fit_height()

    def toggle_options(self):
        self._show_options(not self.options_open)
        self._schedule_save()

    def _show_log(self, show, fit=True):
        self.log_open = show
        if show and not self.options_open:
            self.log.grid()
        else:
            self.log.grid_remove()
        self.log_btn.configure(text=("Hide log  ▴" if show else "Show log  ▾"))
        if fit:
            self._fit_height()

    def toggle_log(self):
        self._show_log(not self.log_open)
        self._schedule_save()

    def _fit_height(self):
        """Resize the window height to its content (keeps width and position)."""
        self.root.update_idletasks()
        h = min(self.root.winfo_reqheight(), self.root.winfo_screenheight() - 80)
        self.root.wm_geometry(f"{self.root.winfo_width()}x{h}")

    def _restore_geometry(self):
        self.root.update_idletasks()
        m = re.match(r"(\d+)x(\d+)([+-]-?\d+[+-]-?\d+)?$", self.cfg.get("geometry") or "")
        scale = ctk.ScalingTracker.get_window_scaling(self.root)
        width = max(int(m.group(1)), int(560 * scale)) if m else int(720 * scale)
        pos = (m.group(3) or "") if m else ""
        self.root.wm_geometry(f"{width}x{self.root.winfo_reqheight()}{pos}")

    def _set_running(self, running):
        self.running = running
        if running:
            self.action_btn.configure(text="Cancel", fg_color="transparent", hover_color=HOVER,
                                      border_width=1, border_color=ERROR, text_color=ERROR)
            self.update_btn.configure(state="disabled")
        else:
            self.action_btn.configure(text="Download", fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                      border_width=0, text_color="#FFFFFF")
            self.update_btn.configure(state="normal")

    def _on_action(self):
        if self.running:
            self.cancel()
        else:
            self.start_download()

    # ---------- links & folder

    def _get_urls(self):
        return [ln.strip() for ln in self.url_box.get("1.0", "end").splitlines() if ln.strip()]

    def _add_urls(self, urls):
        existing = self._get_urls()
        new = [u for u in urls if u not in existing]
        if not new:
            return False
        text = "\n".join(existing + new)
        self.url_box.delete("1.0", "end")
        self.url_box.insert("1.0", text)
        self._update_placeholder()
        return True

    def _clipboard(self):
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return ""

    def _on_focus(self, _event):
        if not self.vars["auto_paste"].get():
            return
        clip = self._clipboard()
        if not clip or clip == self._last_clip:
            return
        self._last_clip = clip
        urls = URL_RE.findall(clip)
        if urls and self._add_urls(urls):
            self._set_status("Link pasted from clipboard", "text")
            if self.vars["auto_start"].get() and not self.running:
                self.root.after(200, self.start_download)

    def browse(self):
        d = filedialog.askdirectory(initialdir=self.vars["output_dir"].get() or None, parent=self.root)
        if d:
            self.vars["output_dir"].set(os.path.normpath(d))

    def open_folder(self):
        d = self.vars["output_dir"].get().strip()
        if not os.path.isdir(d):
            self._set_status("That folder does not exist yet", "err")
            return
        if os.name == "nt":
            os.startfile(d)
        else:
            subprocess.Popen(["xdg-open", d])

    # ---------- running yt-dlp

    def start_download(self):
        if self.running:
            return
        urls = self._get_urls()
        if not urls:
            self._set_status("Paste a link first", "err")
            self.url_box.focus_set()
            return
        if not self.ytdlp:
            messagebox.showerror("yt-dlp missing", "yt-dlp was not found in the app's bin folder or on PATH.")
            return
        o = self.options()
        o["output_dir"] = o["output_dir"].strip() or OPTION_DEFAULTS["output_dir"]
        try:
            os.makedirs(o["output_dir"], exist_ok=True)
        except OSError as e:
            messagebox.showerror("Save folder", f"Cannot use that folder:\n{e}")
            return
        try:
            cmd = build_command(o, urls, self.ytdlp, self.ffmpeg_dir)
        except ValueError as e:
            messagebox.showerror("Extra arguments", f"Could not parse extra arguments:\n{e}")
            return
        self._save_now()
        n = len(urls)
        self.ok_clears_urls = True
        self._run(cmd, f"Starting {n} download{'s' if n > 1 else ''}…")

    def update_ytdlp(self):
        if self.running or not self.ytdlp:
            return
        self.ok_clears_urls = False
        self._run([self.ytdlp, "-U"], "Updating yt-dlp…")

    def _run(self, cmd, label):
        self.cancelled = False
        self._set_running(True)
        self.progress.set(0)
        self.percent.configure(text="")
        self._set_status(label, "text")
        self._log("")
        self._log("> " + subprocess.list2cmdline(cmd))
        threading.Thread(target=self._worker, args=(cmd,), daemon=True).start()

    def _worker(self, cmd):
        rc = -1
        try:
            env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
            self.proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=NO_WINDOW, env=env)
            for line in self.proc.stdout:
                self.queue.put(("line", line.rstrip("\r\n")))
            rc = self.proc.wait()
        except Exception as e:  # noqa: BLE001 - report anything to the log
            self.queue.put(("line", f"ERROR: {e}"))
        self.queue.put(("done", rc))

    def cancel(self):
        proc = self.proc
        if not self.running or not proc or proc.poll() is not None:
            return
        self.cancelled = True
        self._set_status("Cancelling…", "muted")
        if os.name == "nt":  # kill yt-dlp and its ffmpeg children
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, creationflags=NO_WINDOW)
        else:
            proc.terminate()

    def _poll_queue(self):
        try:
            for _ in range(500):
                kind, data = self.queue.get_nowait()
                if kind == "line":
                    self._handle_line(data)
                else:
                    self._finish(data)
        except queue.Empty:
            pass
        self._update_placeholder()
        self.root.after(100, self._poll_queue)

    def _handle_line(self, line):
        m = PROGRESS_RE.match(line)
        if m:
            pct = float(m.group(1))
            self.progress.set(pct / 100)
            self.percent.configure(text=f"{pct:.0f}%")
            detail = re.sub(r"^of\s+~?\s*", "", " ".join(m.group(2).split())).replace(" at ", "  ·  ").replace(" ETA ", "  ·  ETA ")
            self._set_status(f"{self._item_prefix}{detail}", "text")
            return  # don't flood the log with progress lines
        m = ITEM_RE.match(line)
        if m:
            self._item_prefix = f"Item {m.group(1)} of {m.group(2)}  ·  "
        elif line.startswith(("[Merger]", "[ExtractAudio]", "[EmbedThumbnail]", "[FFmpeg", "[Metadata]")):
            self._set_status(f"{self._item_prefix}Finishing up…", "text")
        self._log(line)

    def _finish(self, rc):
        self.proc = None
        self._item_prefix = ""
        self._set_running(False)
        if self.cancelled:
            self._set_status("Cancelled. Downloading again resumes partial files.", "muted")
            self._log("--- cancelled ---")
        elif rc == 0:
            self.progress.set(1)
            self.percent.configure(text="100%")
            if self.ok_clears_urls:
                self.url_box.delete("1.0", "end")
                self._set_status(f"Done  ·  saved to {self.vars['output_dir'].get()}", "ok")
            else:
                self._set_status("Done", "ok")
            self._log("--- finished ---")
        else:
            self._set_status(f"Failed (exit code {rc})  ·  see log", "err")
            self._log(f"--- failed, exit code {rc} ---")
            if not self.log_open:
                self._show_log(True)

    # ---------- misc

    def _idle_status(self):
        self._set_status(f"Saves to {self.vars['output_dir'].get()}", "muted")

    def _set_status(self, text, kind="muted"):
        self.status.configure(text=text, text_color=STATUS_COLORS[kind])

    def _log(self, text):
        tb = self.log._textbox
        self.log.configure(state="normal")
        tb.insert("end", text + "\n")
        if int(tb.index("end-1c").split(".")[0]) > 5000:
            tb.delete("1.0", "1000.0")
        tb.see("end")
        self.log.configure(state="disabled")

    def on_close(self):
        if self.running and not messagebox.askyesno("Quit", "A download is running. Stop it and quit?"):
            return
        if self.running:
            self.cancel()
        self._save_now()
        self.root.destroy()


def main():
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
