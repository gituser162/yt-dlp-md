"""The Feaky Downloader window: top bar, Home, Details, Downloads and Settings pages."""

import ctypes
import datetime
import os
import queue
import re
import subprocess
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from . import APP_NAME, REPO_URL, __version__
from . import cookies
from . import core as C
from . import login
from . import theme as T
from . import updater
from .theme import icon
from .widgets import NavButton, SmoothScrollFrame

TRIM_RE = re.compile(r"^\d+(:\d{1,2}){0,2}(\.\d+)?$")


def truncate(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def show_in_folder(path, fallback_dir):
    if path and os.path.exists(path):
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
    elif fallback_dir and os.path.isdir(fallback_dir):
        os.startfile(fallback_dir)


# ====================================================================== app

class App:
    def __init__(self, root):
        self.root = root
        self.tools = C.Tools()
        self.cfg = C.load_config()
        self.user_presets = dict(self.cfg.get("user_presets") or {})
        self.history = C.load_history()
        cookies.cleanup()
        updater.cleanup()
        self.release = None      # newer release, if any
        self.update_file = None  # its downloaded installer
        self.updating = False
        self.install_on_exit = False
        self.events = queue.Queue()
        self.manager = C.DownloadManager(self.events.put)
        self.thumbs = T.ThumbLoader(self.events.put)
        self._save_job = None
        self._applying = False
        self._last_clip = None
        self._toast_job = None
        self._images = {}
        self.ytdlp_version = ""

        root.title(APP_NAME)
        ico = os.path.join(C.base_dir(), "assets", "icon.ico")
        if os.path.isfile(ico):
            try:
                root.iconbitmap(ico)
            except tk.TclError:
                pass
        root.configure(fg_color=T.BG)
        root.minsize(780, 640)
        self._restore_geometry()
        root.after(50, self._style_window)

        F = ctk.CTkFont
        self.f_brand = F(T.UI_FONT, 19, "bold")
        self.f_hero = F(T.UI_FONT, 42, "bold")
        self.f_lead = F(T.UI_FONT, 17)
        self.f_nav = F(T.UI_FONT, 15)
        self.f_h2 = F(T.UI_FONT_SEMI, 16)
        self.f_title = F(T.UI_FONT, 17, "bold")
        self.f_body = F(T.UI_FONT, 14)
        self.f_body_b = F(T.UI_FONT, 14, "bold")
        self.f_input = F(T.UI_FONT, 15)
        self.f_small = F(T.UI_FONT, 12)
        self.f_small_b = F(T.UI_FONT, 12, "bold")
        self.f_mono = F(T.MONO_FONT, 11)

        self._build_vars()
        self.manager.concurrency = int(self.vars["concurrency"].get())
        self._build_shell()
        self.pages = {"home": HomePage(self), "detail": DetailPage(self),
                      "downloads": DownloadsPage(self), "settings": SettingsPage(self)}
        self.current = None
        self.show("home")
        self._check_preset()
        self._sync_mode()

        root.bind("<FocusIn>", self._on_focus)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(80, self._poll)
        threading.Thread(target=self._read_ytdlp_version, daemon=True).start()
        if updater.can_install() and self.vars["check_updates"].get():
            self.check_updates(quiet=True)

    # ------------------------------------------------------------ shell

    def _restore_geometry(self):
        m = re.match(r"^(\d+)x(\d+)([+-]-?\d+[+-]-?\d+)?$", self.cfg.get("geometry") or "")
        scale = ctk.ScalingTracker.get_window_scaling(self.root)
        if m and int(m.group(1)) >= 780 * scale and int(m.group(2)) >= 640 * scale:
            self.root.wm_geometry(self.cfg["geometry"])
        else:
            self.root.geometry("1000x760")

    def _style_window(self):
        """Glass, and a title bar in the window's colour (older Windows ignores both)."""
        r, g, b = (int(T.SOLID[i:i + 2], 16) for i in (1, 3, 5))
        color = ctypes.c_int(b << 16 | g << 8 | r)
        try:
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            if T.GLASS:
                T.apply_glass(hwnd)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(color), 4)  # caption colour
        except (AttributeError, OSError):
            pass

    def _build_shell(self):
        bar = ctk.CTkFrame(self.root, fg_color=T.BG, corner_radius=0, height=72)
        bar.pack(fill="x")
        bar.pack_propagate(False)

        ctk.CTkLabel(bar, text="  Feaky", image=self.logo(32), compound="left", font=self.f_brand,
                     text_color=T.TEXT).pack(side="left", padx=22)
        self.nav = {}
        self._nav_state = {}
        center = ctk.CTkFrame(bar, fg_color=T.CARD, corner_radius=16, border_width=1, border_color=T.BORDER)
        center.place(relx=0.5, rely=0.5, anchor="center")
        for i, (key, label, icon_name, width) in enumerate([
                ("home", "Home", "home", 96), ("downloads", "Downloads", "download", 166),
                ("settings", "Settings", "settings", 112)]):
            self._nav_button(center, key, label, icon_name, width).pack(
                side="left", padx=(5 if i == 0 else 0, 5), pady=5)
        right = ctk.CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=16)
        self.update_pill = self.button(right, "Update", self.update_app, kind="soft", icon_name="update",
                                       height=34)

        ctk.CTkLabel(self.root, text=f"© {datetime.date.today().year} {APP_NAME} · v{__version__}",
                     font=self.f_small, text_color=T.FAINT).pack(side="bottom", pady=(2, 10))
        self.content = ctk.CTkFrame(self.root, fg_color=T.BG, corner_radius=0)
        self.content.pack(fill="both", expand=True)

        self.toast_frame = ctk.CTkFrame(self.root, fg_color=T.INPUT, corner_radius=12,
                                        border_width=1, border_color=T.BORDER)
        self.toast_lbl = ctk.CTkLabel(self.toast_frame, text="", compound="left", font=self.f_body,
                                      text_color=T.TEXT)
        self.toast_lbl.pack(padx=16, pady=9)

    def _nav_button(self, parent, key, label, icon_name, width):
        # The size never changes, so the buttons stay put when the page does.
        b = NavButton(parent, text=" " + label, width=width, height=36, corner_radius=11, font=self.f_nav,
                      fg_color="transparent", hover_color=T.HOVER, text_color=T.MUTED,
                      image=icon(icon_name, T.MUTED, 17), compound="left", command=lambda: self.show(key))
        self.nav[key] = (b, label, icon_name)
        return b

    def _update_nav(self):
        for key, (b, label, ic) in self.nav.items():
            active = self.current == key or (key == "home" and self.current == "detail")
            count = len(self.manager.active()) if key == "downloads" else 0
            if self._nav_state.get(key) == (active, count):
                continue  # redrawing for nothing flickers
            self._nav_state[key] = (active, count)
            color = T.ACCENT if active else T.MUTED
            b.configure(text=f" {label}" + (f"  {count}" if count else ""), image=icon(ic, color, 17),
                        text_color=color, fg_color=T.ACCENT_SOFT if active else "transparent",
                        hover_color=T.ACCENT_SOFT if active else T.HOVER)

    def show(self, key):
        old, self.current = self.current, key
        self._update_nav()
        if old == key:
            return
        page = self.pages[key]
        if hasattr(page, "on_show"):
            page.on_show()
        # Put the new page over the old one and draw it before removing the old one: no blank flash.
        page.place(relwidth=1, relheight=1)
        page.lift()
        self.root.update_idletasks()
        if old:
            self.pages[old].place_forget()

    def toast(self, text, kind="info"):
        name, color = {"ok": ("check", T.SUCCESS), "err": ("cancel", T.ERROR),
                       "info": ("info", T.ACCENT)}[kind]
        self.toast_lbl.configure(text="  " + truncate(text, 90), image=icon(name, color, 16))
        self.toast_frame.place(relx=0.5, rely=1.0, y=-44, anchor="s")
        self.toast_frame.lift()
        if self._toast_job:
            self.root.after_cancel(self._toast_job)
        self._toast_job = self.root.after(3500, self.toast_frame.place_forget)

    # ------------------------------------------------------------ images

    def logo(self, size):
        key = ("logo", size)
        if key not in self._images:
            path = os.path.join(C.base_dir(), "assets", "icon.png")
            img = Image.open(path) if os.path.isfile(path) else Image.new("RGBA", (8, 8), T.ACCENT)
            self._images[key] = ctk.CTkImage(img, img, size=(size, size))
        return self._images[key]

    def placeholder(self, w, h, bg=T.CARD):
        key = ("ph", w, h, bg)
        if key not in self._images:
            pil = T.placeholder_thumb(w, h, bg=bg)
            self._images[key] = ctk.CTkImage(pil, pil, size=(w, h))
        return self._images[key]

    def load_thumb(self, url, w, h, callback, badge=None, bg=T.CARD, radius=8):
        def got(img):
            pil = T.rounded_thumb(img, w, h, radius, bg, badge)
            callback(ctk.CTkImage(pil, pil, size=(w, h)))
        self.thumbs.request(url, got)

    # ------------------------------------------------------------ widget factories

    def card(self, parent, title=None, pady=(0, 18)):
        f = ctk.CTkFrame(parent, fg_color=T.CARD, corner_radius=16, border_width=1, border_color=T.BORDER)
        if title:
            ctk.CTkLabel(f, text=title, font=self.f_h2, text_color=T.TEXT,
                         anchor="w").pack(anchor="w", padx=20, pady=(16, 10))
        body = ctk.CTkFrame(f, fg_color="transparent")
        body.pack(fill="x", padx=20, pady=pady if title else (16, 16))
        return f, body

    BUTTON_STYLES = {
        "primary": (T.ACCENT, T.ACCENT_HOVER, T.ON_ACCENT),
        "soft": (T.ACCENT_SOFT, T.ACCENT_SOFT_HOVER, T.ACCENT),
        "secondary": (T.INPUT, T.HOVER, T.TEXT),
        "ghost": ("transparent", T.HOVER, T.MUTED),
        "danger": (T.ERROR_SOFT, T.ERROR_SOFT_HOVER, T.ERROR),
    }

    def button(self, parent, text, command, kind="primary", icon_name=None, height=38, width=0, font=None):
        fg, hover, txt = self.BUTTON_STYLES[kind]
        return ctk.CTkButton(
            parent, text=(" " + text) if icon_name and text else text, command=command,
            height=height, width=width, corner_radius=round(height * 0.3), fg_color=fg, hover_color=hover,
            text_color=txt, text_color_disabled=T.FAINT,
            font=font or (self.f_body_b if kind == "primary" else self.f_body),
            image=icon(icon_name, txt, 16) if icon_name else None, compound="left")

    def icon_button(self, parent, icon_name, command, color=T.TEXT, fg=T.INPUT, hover=T.HOVER, size=32):
        return ctk.CTkButton(parent, text="", image=icon(icon_name, color, 15), width=size, height=size,
                             corner_radius=8, fg_color=fg, hover_color=hover, command=command)

    CHIP_STYLES = {"accent": (T.ACCENT_SOFT, T.ACCENT), "info": (T.INFO_SOFT, T.INFO),
                   "ok": (T.SUCCESS_SOFT, T.SUCCESS), "err": (T.ERROR_SOFT, T.ERROR),
                   "warn": (T.WARN_SOFT, T.WARN), "muted": (T.INPUT, T.MUTED)}

    def chip(self, parent, text, kind="accent"):
        bg, fg = self.CHIP_STYLES[kind]
        return ctk.CTkLabel(parent, text=f"  {text}  ", fg_color=bg, text_color=fg, corner_radius=10,
                            height=24, font=self.f_small_b)

    def set_chip(self, chip, text, kind="accent"):
        bg, fg = self.CHIP_STYLES[kind]
        chip.configure(text=f"  {text}  ", fg_color=bg, text_color=fg)

    def option(self, parent, variable, values, width=140, command=None, height=34):
        return ctk.CTkOptionMenu(
            parent, variable=variable, values=values, width=width, height=height, corner_radius=8,
            fg_color=T.INPUT, button_color=T.INPUT, button_hover_color=T.HOVER, text_color=T.TEXT,
            text_color_disabled=T.FAINT, dropdown_fg_color=T.CARD, dropdown_hover_color=T.HOVER,
            dropdown_text_color=T.TEXT, font=self.f_body, dropdown_font=self.f_body,
            dynamic_resizing=False, command=command)

    def entry(self, parent, variable=None, width=140, placeholder=None, height=34):
        kw = {"textvariable": variable} if variable is not None else {"placeholder_text": placeholder}
        e = ctk.CTkEntry(parent, width=width, height=height, corner_radius=8, border_width=1,
                         fg_color=T.INPUT, border_color=T.INPUT, text_color=T.TEXT,
                         placeholder_text_color=T.FAINT, font=self.f_body, **kw)
        e.bind("<FocusIn>", lambda _e: e.configure(border_color=T.ACCENT), add=True)
        e.bind("<FocusOut>", lambda _e: e.configure(border_color=T.INPUT), add=True)
        return e

    def switch(self, parent, variable, text):
        return ctk.CTkSwitch(parent, text=text, variable=variable, onvalue=True, offvalue=False,
                             font=self.f_body, text_color=T.TEXT, text_color_disabled=T.FAINT,
                             fg_color=T.HOVER, progress_color=T.ACCENT, button_color=T.TEXT,
                             button_hover_color="#FFFFFF", switch_width=38, switch_height=20)

    def seg(self, parent, values, command=None, variable=None):
        return ctk.CTkSegmentedButton(
            parent, values=values, variable=variable, command=command, height=34, corner_radius=8,
            font=self.f_body, fg_color=T.INPUT, selected_color=T.SELECTED, selected_hover_color=T.SELECTED_HOVER,
            unselected_color=T.INPUT, unselected_hover_color=T.HOVER, text_color=T.TEXT,
            text_color_disabled=T.FAINT)

    def label(self, parent, text, kind="muted", font=None, **kw):
        color = {"muted": T.MUTED, "text": T.TEXT, "faint": T.FAINT, "err": T.ERROR}[kind]
        return ctk.CTkLabel(parent, text=text, text_color=color, font=font or self.f_body, anchor="w", **kw)

    def scroll(self, parent):
        return SmoothScrollFrame(parent, fg_color=T.BG, corner_radius=0, scrollbar_button_color=T.HOVER,
                                 scrollbar_button_hover_color=T.FAINT)

    # ------------------------------------------------------------ settings vars & persistence

    def _build_vars(self):
        self.vars = {}
        for key, default in C.OPTION_DEFAULTS.items():
            var = tk.BooleanVar() if isinstance(default, bool) else tk.StringVar()
            var.set(self.cfg[key])
            var.trace_add("write", lambda *_, k=key: self._on_var_change(k))
            self.vars[key] = var
        self.preset_var = tk.StringVar(value=self.cfg.get("preset") or C.CUSTOM)

    def options(self):
        return {k: v.get() for k, v in self.vars.items()}

    def _on_var_change(self, key):
        if key == "mode":
            self._sync_mode()
        elif key == "output_dir":
            self.pages["home"].sync_folder()
        elif key == "link_mode":
            self.pages["home"].sync_link_mode()
        elif key == "concurrency":
            self.manager.concurrency = int(self.vars["concurrency"].get())
            self.manager.pump()
        if key in C.PRESET_FIELDS and not self._applying:
            self._check_preset()
        self._schedule_save()

    def _sync_mode(self):
        if hasattr(self, "pages"):
            self.pages["home"].sync_mode()
            self.pages["settings"].sync_mode()

    def _schedule_save(self):
        if self._save_job:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(500, self._save_now)

    def _save_now(self):
        self._save_job = None
        cfg = self.options()
        cfg.update(preset=self.preset_var.get(), user_presets=self.user_presets,
                   geometry=self.root.wm_geometry())
        try:
            C.save_config(cfg)
        except OSError as e:
            self.toast(f"Could not save settings: {e}", "err")

    # ------------------------------------------------------------ presets

    def preset_names(self):
        return list(C.BUILTIN_PRESETS) + sorted(self.user_presets)

    def _preset_values(self, name):
        return C.BUILTIN_PRESETS.get(name) or self.user_presets.get(name)

    def _check_preset(self):
        values = self._preset_values(self.preset_var.get())
        if not values or any(k in self.vars and self.vars[k].get() != v for k, v in values.items()):
            self.preset_var.set(C.CUSTOM)

    def apply_preset(self):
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

    def _refresh_preset_menus(self):
        for page in ("home", "settings"):
            self.pages[page].preset_menu.configure(values=self.preset_names())

    def save_preset(self):
        dialog = ctk.CTkInputDialog(
            title="Save preset", text="Name for the current settings:", font=self.f_body,
            fg_color=T.SOLID, text_color=T.TEXT, button_fg_color=T.ACCENT, button_hover_color=T.ACCENT_HOVER,
            button_text_color=T.ON_ACCENT, entry_fg_color=T.INPUT, entry_border_color=T.BORDER,
            entry_text_color=T.TEXT)
        name = (dialog.get_input() or "").strip()
        if not name:
            return
        if name in C.BUILTIN_PRESETS or name == C.CUSTOM:
            messagebox.showerror("Save preset", f'"{name}" is a built-in name. Choose another.')
            return
        self.user_presets[name] = {k: self.vars[k].get() for k in C.PRESET_FIELDS}
        self._refresh_preset_menus()
        self.preset_var.set(name)
        self._schedule_save()
        self.toast(f'Preset "{name}" saved', "ok")

    def delete_preset(self):
        name = self.preset_var.get()
        if name not in self.user_presets:
            self.toast("Select one of your own presets to delete it", "info")
            return
        if messagebox.askyesno("Delete preset", f'Delete preset "{name}"?'):
            del self.user_presets[name]
            self._refresh_preset_menus()
            self.preset_var.set(C.CUSTOM)
            self._schedule_save()

    def reset_defaults(self):
        if not messagebox.askyesno("Reset", "Reset all settings to defaults? (Download folder is kept.)"):
            return
        self._applying = True
        try:
            for k, v in C.OPTION_DEFAULTS.items():
                if k != "output_dir":
                    self.vars[k].set(v)
        finally:
            self._applying = False
        self.preset_var.set("Best video (mp4)")
        self._schedule_save()
        self.toast("Settings reset", "ok")

    # ------------------------------------------------------------ actions

    def browse_folder(self, variable=None):
        variable = variable or self.vars["output_dir"]
        d = filedialog.askdirectory(initialdir=variable.get() or None, parent=self.root)
        if d:
            variable.set(os.path.normpath(d))

    def _check_ready(self, out_dir):
        if not self.tools.ytdlp:
            messagebox.showerror("yt-dlp missing", "yt-dlp was not found. Please reinstall Feaky Downloader.")
            return False
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError as e:
            messagebox.showerror("Download folder", f"Cannot use that folder:\n{e}")
            return False
        return True

    def start_job(self, url, o, title=None, thumbnail=None, quality=""):
        o["output_dir"] = o["output_dir"].strip() or C.OPTION_DEFAULTS["output_dir"]
        if not self._check_ready(o["output_dir"]):
            return False
        try:
            cmd = C.build_command(o, [url], self.tools)
        except ValueError as e:
            messagebox.showerror("Extra arguments", f"Could not parse extra yt-dlp arguments:\n{e}")
            return False
        self.manager.add(C.Job(url, cmd, title=title, thumbnail=thumbnail, quality=quality,
                               output_dir=o["output_dir"]))
        self.pages["downloads"].sync()
        self._update_nav()
        return True

    def quick_download(self, urls):
        o = self.options()
        added = sum(1 for url in urls if self.start_job(url, dict(o), quality=C.quick_label(o)))
        if added:
            self._save_now()
            self.toast(f"Added {added} download{'s' if added > 1 else ''}", "ok")
            self.show("downloads")
        return bool(added)

    def parse(self, url, done):
        playlist, browser = self.vars["playlist"].get(), self.vars["cookies"].get()

        def work():
            info, err = C.parse_url(url, self.tools, playlist, browser)
            self.events.put(lambda: done(info, err))
        threading.Thread(target=work, daemon=True).start()

    def _on_job_exit(self, job):
        if job.state == "done":
            self.history.insert(0, {"title": job.title, "url": job.url, "thumbnail": job.thumbnail,
                                    "filepath": job.filepath, "quality": job.quality,
                                    "output_dir": job.output_dir, "finished": job.finished})
            try:
                C.save_history(self.history)
            except OSError:
                pass
            self.manager.remove(job)
            self.pages["downloads"].history_changed()
            self.toast(f"Downloaded: {job.title}", "ok")
        elif job.state == "failed":
            self.toast(f"Failed: {job.error}", "err")
        self.pages["downloads"].sync()

    def check_updates(self, quiet=False):
        """Look for a newer app version. quiet: only speak up if there is one."""
        if self.updating:
            return
        self.updating = True
        self._sync_update("Checking…")

        def work():
            release, error = None, ""
            try:
                release = updater.check()
            except Exception as e:  # noqa: BLE001 - offline, rate limit, odd reply...
                error = f"Could not check for updates: {e}"

            def done():
                self.updating = False
                self.release = release or self.release
                self._sync_update()
                if not quiet and not self.release:
                    self.toast(error or "You have the latest version", "err" if error else "ok")
            self.events.put(done)
        threading.Thread(target=work, daemon=True).start()

    def _sync_update(self, busy=""):
        """Show the update state in the top bar and in Settings > About."""
        text = busy or (f"Update to {self.release['version']}" if self.release else "")
        state = "disabled" if busy else "normal"
        self.pages["settings"].update_btn.configure(text=" " + (text or "Check for updates"), state=state)
        if self.release:
            self.update_pill.configure(text=" " + (busy or "Update"), state=state)
            self.update_pill.pack(side="right", padx=(0, 8))

    def update_app(self):
        """Download the new version, then close and let its installer reopen the app."""
        if not self.release:
            self.check_updates()
            return
        if not updater.can_install():
            webbrowser.open(updater.RELEASE_PAGE)
            return
        if self.updating:
            return
        if self.update_file:
            self._install_update()
            return
        r = self.release
        if not messagebox.askyesno("Update", f"Update to version {r['version']}? ({C.human_size(r['size'])})\n\n"
                                   "The app restarts when it's ready. Your settings, cookies and history are kept."):
            return
        self.updating = True
        self._sync_update("Updating 0%")

        def work():
            path, error = None, ""
            try:
                path = updater.download(r, lambda p: self.events.put(lambda: self._sync_update(f"Updating {p}%")))
            except Exception as e:  # noqa: BLE001
                error = str(e)

            def done():
                self.updating = False
                self.update_file = path
                self._sync_update()
                if error:
                    self.toast(f"Update failed: {error}", "err")
                else:
                    self._install_update()
            self.events.put(done)
        threading.Thread(target=work, daemon=True).start()

    def _install_update(self):
        if self.manager.active():  # unfinished downloads would be lost
            self.toast("Update ready. Finish or cancel your downloads, then press Update again.")
            return
        self.install_on_exit = True
        self.on_close()

    def update_ytdlp(self, button):
        if self.manager.running():
            self.toast("Wait for downloads to finish before updating", "info")
            return
        button.configure(state="disabled", text=" Updating…")

        def work():
            r = C.run_hidden([self.tools.ytdlp, "-U"], timeout=300)
            out = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
            msg = out[-1] if out else "Done"

            def done():
                button.configure(state="normal", text=" Update yt-dlp")
                self.toast(truncate(msg, 80), "ok" if r.returncode == 0 else "err")
                threading.Thread(target=self._read_ytdlp_version, daemon=True).start()
            self.events.put(done)
        threading.Thread(target=work, daemon=True).start()

    def _read_ytdlp_version(self):
        if not self.tools.ytdlp:
            return
        try:
            v = C.run_hidden([self.tools.ytdlp, "--version"], timeout=60).stdout.strip()
        except Exception:  # noqa: BLE001
            return

        def done():
            self.ytdlp_version = v
            self.pages["settings"].sync_about()
        self.events.put(done)

    # ------------------------------------------------------------ event loop

    def _poll(self):
        dirty = set()
        try:
            for _ in range(2000):
                item = self.events.get_nowait()
                if callable(item):
                    item()
                    continue
                kind, job, data = item
                if kind == "line":
                    job.parse(data)
                elif kind == "exit":
                    self.manager.handle_exit(job, data)
                    self._on_job_exit(job)
                dirty.add(job)
        except queue.Empty:
            pass
        if dirty:
            self.pages["downloads"].refresh_jobs(dirty)
            self._update_nav()
        self.root.after(100, self._poll)

    def _clipboard(self):
        try:
            return self.root.clipboard_get()
        except tk.TclError:
            return ""

    def _on_focus(self, _event):
        if not self.vars["auto_paste"].get() or self.current != "home":
            return
        clip = self._clipboard()
        if not clip or clip == self._last_clip:
            return
        self._last_clip = clip
        urls = C.URL_RE.findall(clip)
        if urls:
            # Only fills the link box; downloading always waits for the Download button.
            self.pages["home"].add_urls(urls)

    def on_close(self):
        if self.manager.running() and not messagebox.askyesno(
                "Quit", "Downloads are still running. Stop them and quit?"):
            return
        self.pages["settings"].stop_login()
        self.manager.stop_all()
        self._save_now()
        self.root.destroy()


# ====================================================================== home

class HomePage(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app.content, fg_color=T.BG, corner_radius=0)
        self.app = app
        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.place(relx=0.5, rely=0.45, anchor="center")

        self.wrap = wrap
        self.hero_size = None
        self.hero = ctk.CTkLabel(wrap, text="", image=app.logo(112), height=120)
        self.hero.pack()
        self.name_lbl = ctk.CTkLabel(wrap, text="Feaky", font=app.f_hero, text_color=T.TEXT)
        self.name_lbl.pack(pady=(8, 0))
        for w in (self, wrap):  # the window or the content changed size
            w.bind("<Configure>", lambda _e: self._fit_hero(), add=True)
        ctk.CTkLabel(wrap, text="Paste a link, pick your options, press Download", font=app.f_lead,
                     text_color=T.MUTED).pack(pady=(0, 20))

        self.link_seg = app.seg(wrap, ["Solo", "Multiple"],
                                command=lambda v: app.vars["link_mode"].set(v.lower()))
        self.link_seg.pack(pady=(0, 14))

        row = ctk.CTkFrame(wrap, fg_color=T.CARD, corner_radius=20, border_width=1, border_color=T.BORDER)
        row.pack()
        self.input_box = ctk.CTkFrame(row, fg_color="transparent")
        self.input_box.pack(side="left", anchor="n", padx=(8, 0), pady=6)
        # Solo: one link in a single-line box.
        self.entry = ctk.CTkEntry(self.input_box, width=470, height=48, corner_radius=14, border_width=0,
                                  fg_color=T.CARD, border_color=T.CARD, text_color=T.TEXT,
                                  placeholder_text="Enter video URL…", placeholder_text_color=T.FAINT,
                                  font=app.f_input)
        self.entry.bind("<Return>", lambda _e: self.download())
        # Multiple: a list of links, one per line.
        self.text = ctk.CTkTextbox(self.input_box, width=470, height=170, corner_radius=14, border_width=0,
                                   fg_color=T.CARD, border_color=T.CARD, text_color=T.TEXT,
                                   font=app.f_input, wrap="none")
        self.text.bind("<Control-Return>", lambda _e: (self.download(), "break")[1])
        self.text.bind("<KeyRelease>", lambda _e: self._update_count())
        self.text.bind("<<Paste>>", lambda _e: self.app.root.after(10, self._update_count), add=True)
        for w in (self.entry, self.text):
            w.bind("<FocusIn>", lambda _e: row.configure(border_color=T.SELECTED), add=True)
            w.bind("<FocusOut>", lambda _e: row.configure(border_color=T.BORDER), add=True)

        btns = ctk.CTkFrame(row, fg_color="transparent")
        btns.pack(side="left", anchor="s", padx=(0, 6), pady=6)  # bottom corner of the list box
        self.parse_btn = app.button(btns, "Parse", self.parse, kind="soft", icon_name="search",
                                    height=48, width=108)
        self.download_btn = app.button(btns, "Download", self.download, kind="primary", icon_name="download",
                                       height=48, width=128)
        self.download_btn.pack(side="left", padx=(8, 0))

        chips = ctk.CTkFrame(wrap, fg_color="transparent")
        chips.pack(pady=(16, 0))
        app.button(chips, "Paste from Clipboard", self.paste, kind="secondary", icon_name="paste",
                   height=34).pack(side="left")
        app.button(chips, "Clear", self.clear, kind="ghost", icon_name="cancel",
                   height=34).pack(side="left", padx=(8, 0))
        app.button(chips, "History", lambda: app.show("downloads"), kind="ghost", icon_name="history",
                   height=34).pack(side="left", padx=(8, 0))

        quick = ctk.CTkFrame(wrap, fg_color="transparent")
        quick.pack(pady=(30, 0))
        app.label(quick, "Download uses", font=app.f_small).pack(side="left", padx=(0, 10))
        self.mode_seg = app.seg(quick, ["Video", "Audio"],
                                command=lambda v: app.vars["mode"].set(v.lower()))
        self.mode_seg.pack(side="left")
        self.preset_menu = app.option(quick, app.preset_var, app.preset_names(), width=170,
                                      command=lambda _v: app.apply_preset())
        self.preset_menu.pack(side="left", padx=8)
        self.folder_btn = app.button(quick, "", app.browse_folder, kind="secondary", icon_name="folder",
                                     height=34)
        self.folder_btn.pack(side="left")

        self.msg = ctk.CTkLabel(wrap, text="", font=app.f_small, text_color=T.FAINT)
        self.msg.pack(pady=(22, 0))
        self.sync_link_mode()
        self.sync_folder()

    @property
    def multiple(self):
        return self.app.vars["link_mode"].get() == "multiple"

    def set_message(self, text=None, kind="faint"):
        if text is None and self.multiple:
            n = len(self.urls())
            text = (f"{n} link{'s' if n != 1 else ''} in the list. Click Download to start."
                    if n else "Paste links one per line, or copy them one by one. Nothing starts until "
                              "you click Download.")
        self.msg.configure(
            text=text or "Supports thousands of websites including YouTube, TikTok, X, Vimeo and more.",
            text_color=T.ERROR if kind == "err" else T.FAINT)

    def _fit_hero(self):
        """Make the logo (and in Multiple, the list box) as large as the window height allows."""
        height, scale = self.winfo_height(), self._apply_widget_scaling(1)
        rest = self.wrap.winfo_reqheight()  # everything but the logo and the list box
        if self.hero.winfo_manager():
            rest -= self.hero.winfo_reqheight()
        if self.multiple:
            rest -= self.text.winfo_reqheight()
            choices = [(112, 170), (88, 170), (64, 170), (64, 120), (48, 110)]
        else:
            choices = [(112, 0), (88, 0), (64, 0), (48, 0)]
        for logo, box in choices:
            total = rest + (logo + 8 + box) * scale
            if total <= height - 12:
                break  # otherwise the smallest is used
        if (logo, box) != self.hero_size:
            self.hero_size = (logo, box)
            self.hero.configure(image=self.app.logo(logo), height=logo + 8)
            if box:
                self.text.configure(height=box)
        # Centred a little above the middle, but never cut off at the top.
        self.wrap.place_configure(rely=max(0.45, min(0.5, (total / 2 + 6) / max(height, 1))))

    def _update_count(self):
        self.set_message()

    def sync_link_mode(self):
        """Show the single-line box (Solo) or the list box (Multiple)."""
        multiple = self.multiple
        self.link_seg.set("Multiple" if multiple else "Solo")
        # Carry the links over from whichever box was showing.
        if self.text.winfo_manager():
            current = list(dict.fromkeys(C.URL_RE.findall(self.text.get("1.0", "end"))))
        else:
            current = C.URL_RE.findall(self.entry.get())
        self.entry.pack_forget()
        self.text.pack_forget()
        self.parse_btn.pack_forget()
        if multiple:
            self.text.pack()
            self._set_text(current)
        else:
            self.entry.pack()
            self.parse_btn.pack(side="left", padx=(10, 0), before=self.download_btn)
            self.entry.delete(0, "end")
            if current:
                self.entry.insert(0, current[0])
        self.set_message()
        self.on_show()

    def on_show(self):
        self.app.root.after(50, (self.text if self.multiple else self.entry).focus_set)

    def sync_mode(self):
        self.mode_seg.set("Audio" if self.app.vars["mode"].get() == "audio" else "Video")

    def sync_folder(self):
        path = self.app.vars["output_dir"].get().strip()
        name = os.path.basename(path.rstrip("\\/")) or path or "Choose folder"
        self.folder_btn.configure(text=" " + truncate(name, 20))

    def urls(self):
        """Links in the box: only the first one in Solo, all of them (no duplicates) in Multiple."""
        if self.multiple:
            text = self.text.get("1.0", "end").strip()
            return list(dict.fromkeys(C.URL_RE.findall(text)))
        text = self.entry.get().strip()
        urls = C.URL_RE.findall(text) or ([text] if text else [])
        return urls[:1]

    def _set_text(self, urls):
        self.text.delete("1.0", "end")
        if urls:
            self.text.insert("1.0", "\n".join(urls) + "\n")
        self.text.see("end")

    def set_urls(self, urls):
        """Replace the box contents."""
        if self.multiple:
            self._set_text(urls)
        else:
            self.entry.delete(0, "end")
            self.entry.insert(0, urls[0] if urls else "")
        self.set_message()

    def add_urls(self, urls):
        """Solo: the new link replaces the old one. Multiple: new links are added to the list."""
        if self.multiple:
            have = self.urls()
            self._set_text(have + [u for u in dict.fromkeys(urls) if u not in have])
            self.set_message()
        else:
            self.set_urls(urls[:1])
            if len(urls) > 1:
                self.set_message("Solo takes one link. Switch to Multiple to download a list.")

    def clear(self):
        self.set_urls([])
        self.on_show()

    def paste(self):
        urls = C.URL_RE.findall(self.app._clipboard().strip())
        if urls:
            self.add_urls(urls)
        else:
            self.set_message("The clipboard doesn't contain a link.", "err")

    def download(self):
        urls = self.urls()
        if not urls:
            self.set_message("Paste a link first." if not self.multiple else "Add some links first.", "err")
            self.on_show()
            return
        if self.app.quick_download(urls):
            self.set_urls([])

    def parse(self):
        urls = self.urls()
        if not urls:
            self.set_message("Paste a link first.", "err")
            return
        url = urls[0]
        self.parse_btn.configure(state="disabled", text=" Parsing…")
        self.set_message("Reading video information…")

        def done(info, err):
            self.parse_btn.configure(state="normal", text=" Parse")
            if err:
                self.set_message(truncate(err, 110), "err")
                return
            self.set_message()
            self.app.pages["detail"].load(info, url)
            self.app.show("detail")
        self.app.parse(url, done)


# ====================================================================== details

class DetailPage(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app.content, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.scroll = app.scroll(self)
        self.scroll.grid(row=0, column=0, sticky="nsew", padx=(18, 6), pady=(12, 0))

        bar_card, bar = app.card(self)
        bar_card.grid(row=1, column=0, sticky="ew", padx=(24, 24), pady=(8, 2))
        self.size_lbl = ctk.CTkLabel(bar, text="", image=icon("file", T.MUTED, 16), compound="left",
                                     font=app.f_body, text_color=T.MUTED)
        self.size_lbl.pack(side="left")
        app.button(bar, "Download Now", self.download, kind="primary", icon_name="download",
                   height=40).pack(side="right")
        app.button(bar, "Back", lambda: app.show("home"), kind="ghost", icon_name="back",
                   height=40).pack(side="right", padx=(0, 8))
        self.info = None

    # ------------------------------------------------------------ build

    def load(self, info, url):
        app = self.app
        self.info, self.url = info, url
        self.playlist = info.get("_type") == "playlist"
        for child in self.scroll.winfo_children():
            child.destroy()
        o = app.options()

        self.v_method = tk.StringVar(value="Audio Only" if o["mode"] == "audio" else "Default")
        self.v_video = tk.StringVar(value="Best available")
        self.v_audio = tk.StringVar(value="Best available")
        self.v_convert = tk.StringVar(value=o["audio_format"])
        self.v_container = tk.StringVar(value=o["container"])
        self.v_quality = tk.StringVar(value=o["quality"])
        self.v_subs = tk.StringVar(value="None")
        tpl_name = next((n for n, t in C.TEMPLATES.items() if t == o["template"]), "Custom (from settings)")
        self.v_template = tk.StringVar(value=tpl_name)
        self.v_rate = tk.StringVar(value=o["rate_limit"])
        self.v_dir = tk.StringVar(value=o["output_dir"])
        self.v_flags = {k: tk.BooleanVar(value=o[k]) for k in ("thumbnail", "metadata", "chapters", "sponsorblock")}

        self._media_card()
        self._method_card()
        if not self.playlist:
            self._subs_card(o)
        self._extra_card()
        self._dir_card()
        for v in (self.v_method, self.v_video, self.v_audio):
            v.trace_add("write", lambda *_: self._update())
        self._update()
        self.scroll.scroll_to_top()

    def _media_card(self):
        app, info = self.app, self.info
        f, body = app.card(self.scroll)
        f.pack(fill="x", padx=6, pady=(0, 14))
        body.grid_columnconfigure(1, weight=1)
        thumb = ctk.CTkLabel(body, text="", image=app.placeholder(240, 135))
        thumb.grid(row=0, column=0, rowspan=3, sticky="nw", padx=(0, 20))
        url = info.get("thumbnail")
        if not url and info.get("thumbnails"):
            url = info["thumbnails"][-1].get("url")
        if not url and self.playlist and info.get("entries"):
            first = info["entries"][0] or {}
            url = first.get("thumbnail") or ((first.get("thumbnails") or [{}])[-1].get("url"))
        badge = (f"{len(info.get('entries') or [])} videos" if self.playlist
                 else C.human_duration(info.get("duration")))
        app.load_thumb(url, 240, 135, lambda img: thumb.configure(image=img), badge=badge or None)

        ctk.CTkLabel(body, text=info.get("title") or self.url, font=app.f_title, text_color=T.TEXT,
                     anchor="w", justify="left", wraplength=560).grid(row=0, column=1, sticky="nw")
        meta = ctk.CTkFrame(body, fg_color="transparent")
        meta.grid(row=1, column=1, sticky="nw", pady=(10, 0))
        items = []
        if info.get("uploader") or info.get("channel"):
            items.append(("person", info.get("uploader") or info.get("channel")))
        if info.get("view_count") is not None:
            items.append(("eye", f"{C.human_count(info['view_count'])} views"))
        if info.get("extractor_key"):
            items.append(("link", info["extractor_key"]))
        for ic, text in items:
            ctk.CTkLabel(meta, text=" " + truncate(text, 40), image=icon(ic, T.MUTED, 15), compound="left",
                         font=app.f_body, text_color=T.MUTED).pack(side="left", padx=(0, 16))

    def _row(self, parent, r, label, widget_factory):
        lbl = self.app.label(parent, label, font=self.app.f_body)
        lbl.grid(row=r, column=0, sticky="w", pady=6, padx=(0, 16))
        w = widget_factory(parent)
        w.grid(row=r, column=1, sticky="ew", pady=6)
        return lbl, w

    def _method_card(self):
        app = self.app
        f, body = app.card(self.scroll, "Download Method")
        f.pack(fill="x", padx=6, pady=(0, 14))
        body.grid_columnconfigure(1, weight=1)
        values = ["Default", "Audio Only"] if self.playlist else ["Default", "Video Only", "Audio Only"]
        seg = app.seg(body, values, variable=self.v_method)
        seg.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.rows = {}
        if self.playlist:
            self.rows["quality"] = self._row(body, 1, "Quality", lambda p: app.option(p, self.v_quality, C.QUALITIES))
        else:
            self.vmap = {lbl: (fid, size, has_a) for lbl, fid, size, has_a in C.video_formats(self.info)}
            self.amap = {lbl: (fid, size) for lbl, fid, size in C.audio_formats(self.info)}
            self.rows["video"] = self._row(body, 1, "Video", lambda p: app.option(
                p, self.v_video, ["Best available"] + list(self.vmap)))
            self.rows["audio"] = self._row(body, 2, "Audio", lambda p: app.option(
                p, self.v_audio, ["Best available"] + list(self.amap)))
        self.rows["container"] = self._row(body, 3, "Container", lambda p: app.option(
            p, self.v_container, C.CONTAINERS, width=140))
        self.rows["convert"] = self._row(body, 4, "Convert to", lambda p: app.option(
            p, self.v_convert, ["Original"] + C.AUDIO_FORMATS, width=140))
        for key in ("container", "convert"):
            self.rows[key][1].grid_configure(sticky="w")

    def _subs_card(self, o):
        app = self.app
        f, body = app.card(self.scroll, "Subtitles")
        f.pack(fill="x", padx=6, pady=(0, 14))
        choices = C.subtitle_choices(self.info)
        if not choices:
            app.label(body, "No subtitles available for this video.", "faint").pack(anchor="w")
            self.smap = {}
            return
        self.smap = dict(choices)
        self.smap["All languages"] = "all"
        if o["subs"]:
            wanted = o["sub_langs"].split(",")[0].strip()
            self.v_subs.set(next((lbl for lbl, code in choices if code == wanted), "None"))
        app.option(body, self.v_subs, ["None"] + list(self.smap), width=320).pack(anchor="w")
        app.label(body, "Subtitles are embedded into the video file.", "faint",
                  font=app.f_small).pack(anchor="w", pady=(6, 0))

    def _extra_card(self):
        app = self.app
        f, body = app.card(self.scroll, "Extra Options")
        f.pack(fill="x", padx=6, pady=(0, 14))
        body.grid_columnconfigure(1, weight=1)
        names = list(C.TEMPLATES) + (["Custom (from settings)"] if self.v_template.get() not in C.TEMPLATES else [])
        self._row(body, 0, "Filename", lambda p: app.option(p, self.v_template, names))
        if not self.playlist:
            trim = ctk.CTkFrame(body, fg_color="transparent")
            self.trim_start = app.entry(trim, width=110, placeholder="Start  0:30")
            self.trim_start.pack(side="left")
            app.label(trim, "  —  ").pack(side="left")
            self.trim_end = app.entry(trim, width=110, placeholder="End  1:45")
            self.trim_end.pack(side="left")
            app.label(trim, "   leave empty for the whole video", "faint", font=app.f_small).pack(side="left")
            app.label(body, "Time trim").grid(row=1, column=0, sticky="w", pady=6, padx=(0, 16))
            trim.grid(row=1, column=1, sticky="w", pady=6)
        lim = app.entry(body, self.v_rate, width=110)
        app.label(body, "Speed limit").grid(row=2, column=0, sticky="w", pady=6, padx=(0, 16))
        lim_row = ctk.CTkFrame(body, fg_color="transparent")
        lim_row.grid(row=2, column=1, sticky="w", pady=6)
        lim.pack(in_=lim_row, side="left")
        lim.lift(lim_row)
        app.label(lim_row, "   e.g. 2M = 2 MB/s, empty = no limit", "faint", font=app.f_small).pack(side="left")

        ctk.CTkFrame(body, fg_color=T.BORDER, height=1).grid(row=3, column=0, columnspan=2, sticky="ew", pady=12)
        sw = ctk.CTkFrame(body, fg_color="transparent")
        sw.grid(row=4, column=0, columnspan=2, sticky="w")
        for i, (key, text) in enumerate([("thumbnail", "Embed thumbnail"), ("metadata", "Embed metadata"),
                                         ("chapters", "Embed chapters"), ("sponsorblock", "Skip sponsors")]):
            app.switch(sw, self.v_flags[key], text).grid(row=0, column=i, sticky="w", padx=(0, 24))

    def _dir_card(self):
        app = self.app
        f, body = app.card(self.scroll, "Download Directory")
        f.pack(fill="x", padx=6, pady=(0, 6))
        body.grid_columnconfigure(0, weight=1)
        app.entry(body, self.v_dir).grid(row=0, column=0, sticky="ew")
        app.button(body, "Select", lambda: app.browse_folder(self.v_dir), kind="secondary",
                   icon_name="folder", height=34).grid(row=0, column=1, padx=(10, 0))

    # ------------------------------------------------------------ state

    def _show_row(self, key, show):
        if key in self.rows:
            for w in self.rows[key]:
                w.grid() if show else w.grid_remove()

    def _update(self):
        m = self.v_method.get()
        self._show_row("quality", m != "Audio Only")
        self._show_row("video", m != "Audio Only")
        self._show_row("audio", m != "Video Only")
        self._show_row("container", m == "Default")
        self._show_row("convert", m == "Audio Only")
        size = self._estimate()
        self.size_lbl.configure(text=f"  Estimated size: {C.human_size(size)}" if size
                                else "  Estimated size: unknown")

    def _estimate(self):
        if self.playlist:
            return 0
        m = self.v_method.get()
        v = self.vmap.get(self.v_video.get())
        a = self.amap.get(self.v_audio.get())
        best_v = next(iter(self.vmap.values()), None)
        best_a = next(iter(self.amap.values()), None)
        if m == "Video Only":
            return (v or best_v or (None, 0))[1]
        if m == "Audio Only":
            return (a or best_a or (None, 0))[1]
        if not v and not a:
            return C.default_size(self.info)
        vs = (v or best_v or (None, 0, False))
        size = vs[1]
        if not (v and v[2]):
            size += (a or best_a or (None, 0))[1]
        return size

    def _format(self):
        m = self.v_method.get()
        v = self.vmap.get(self.v_video.get())
        a = self.amap.get(self.v_audio.get())
        if m == "Video Only":
            return v[0] if v else None
        if m == "Audio Only":
            return a[0] if a else None
        if v and v[2]:
            return v[0]
        if v and a:
            return f"{v[0]}+{a[0]}"
        if v:
            return f"{v[0]}+ba/{v[0]}"
        if a:
            return f"bv*+{a[0]}/b"
        return None

    def download(self):
        app = self.app
        o = app.options()
        o.update(output_dir=self.v_dir.get(), rate_limit=self.v_rate.get(),
                 **{k: v.get() for k, v in self.v_flags.items()})
        o["template"] = C.TEMPLATES.get(self.v_template.get(), o["template"])
        m = self.v_method.get()
        conv = self.v_convert.get()
        if m == "Audio Only":
            o["mode"] = "audio_raw" if conv == "Original" else "audio"
            if conv != "Original":
                o["audio_format"] = conv
        else:
            o["mode"] = "video_only" if m == "Video Only" else "video"
            o["container"] = self.v_container.get()
        if self.playlist:
            o["playlist"] = True
            o["quality"] = self.v_quality.get()
            quality = C.quick_label(o) if o["mode"] != "audio_raw" else "Audio"
        else:
            o["playlist"] = False
            o["quality"] = "Best"
            o["format"] = self._format()
            sub = self.v_subs.get()
            o["subs"] = sub != "None"
            if o["subs"]:
                o["sub_langs"] = self.smap.get(sub, "all")
            start, end = self.trim_start.get().strip(), self.trim_end.get().strip()
            for t in (start, end):
                if t and not TRIM_RE.match(t):
                    app.toast(f'"{t}" is not a valid time (use 1:30 or 90)', "err")
                    return
            if start or end:
                o["sections"] = f"*{start or '0'}-{end or 'inf'}"
            if m == "Audio Only":
                quality = conv.upper() if conv != "Original" else "Audio"
            else:
                sel = self.v_video.get()
                quality = sel.split(" · ")[0] if sel in self.vmap else "Best"
        thumb = self.info.get("thumbnail")
        if app.start_job(self.url, o, title=self.info.get("title"), thumbnail=thumb, quality=quality):
            app.toast("Added to downloads", "ok")
            app.show("downloads")


# ====================================================================== downloads

class JobCard(ctk.CTkFrame):
    TW, TH = 128, 72

    def __init__(self, master, app, job):
        super().__init__(master, fg_color=T.CARD, corner_radius=16, border_width=1, border_color=T.BORDER)
        self.app, self.job = app, job
        self._thumb_url = None
        self._buttons_state = None
        self.grid_columnconfigure(1, weight=1)

        self.thumb = ctk.CTkLabel(self, text="", image=app.placeholder(self.TW, self.TH))
        self.thumb.grid(row=0, column=0, rowspan=3, padx=(18, 16), pady=16, sticky="w")
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=1, sticky="ew", padx=(0, 18), pady=(16, 0))
        self.q_chip = app.chip(top, "", "info")
        self.q_chip.pack(side="left", padx=(0, 10))
        self.title = ctk.CTkLabel(top, text="", font=app.f_body_b, text_color=T.TEXT, anchor="w")
        self.title.pack(side="left", fill="x", expand=True)

        self.bar = ctk.CTkProgressBar(self, height=6, corner_radius=3, fg_color=T.INPUT, progress_color=T.ACCENT)
        self.bar.grid(row=1, column=1, sticky="ew", padx=(0, 18), pady=8)
        self.bar.set(0)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.grid(row=2, column=1, sticky="ew", padx=(0, 18), pady=(0, 14))
        self.speed_chip = app.chip(bottom, "", "info")
        self.stats = ctk.CTkLabel(bottom, text="", font=app.f_body, text_color=T.MUTED, anchor="w")
        self.stats.pack(side="left", fill="x", expand=True)
        self.btns = ctk.CTkFrame(bottom, fg_color="transparent")
        self.btns.pack(side="right")
        self.log_box = None
        self.refresh()

    def _set_buttons(self, state):
        if state == self._buttons_state:
            return
        self._buttons_state = state
        for w in self.btns.winfo_children():
            w.destroy()
        app, job, m = self.app, self.job, self.app.manager
        spec = []
        if state == "running":
            spec = [("pause", T.TEXT, T.INPUT, lambda: m.pause(job)),
                    ("cancel", T.ERROR, T.ERROR_SOFT, lambda: m.cancel(job))]
        elif state == "paused":
            spec = [("play", T.ACCENT, T.ACCENT_SOFT, lambda: m.resume(job)),
                    ("cancel", T.ERROR, T.ERROR_SOFT, lambda: m.cancel(job))]
        elif state == "queued":
            spec = [("cancel", T.ERROR, T.ERROR_SOFT, lambda: m.cancel(job))]
        elif state in ("failed", "cancelled"):
            spec = [("retry", T.ACCENT, T.ACCENT_SOFT, lambda: m.resume(job)),
                    ("delete", T.MUTED, T.INPUT, self._remove)]
        for name, color, fg, cmd in spec:
            app.icon_button(self.btns, name, lambda c=cmd: self._act(c), color=color, fg=fg).pack(side="left", padx=3)
        ctk.CTkFrame(self.btns, fg_color=T.BORDER, width=1, height=20).pack(side="left", padx=8)
        app.icon_button(self.btns, "list", self.toggle_log).pack(side="left", padx=3)
        app.icon_button(self.btns, "folder", lambda: show_in_folder(job.filepath, job.output_dir)).pack(side="left", padx=3)

    def _act(self, command):
        command()
        self.refresh()
        self.app._update_nav()

    def _remove(self):
        self.app.manager.remove(self.job)
        self.app.pages["downloads"].sync()
        self.app._update_nav()

    def toggle_log(self):
        if self.log_box:
            self.log_box.destroy()
            self.log_box = None
            return
        self.log_box = ctk.CTkTextbox(self, height=160, corner_radius=8, fg_color=T.BG, text_color=T.MUTED,
                                      font=self.app.f_mono, wrap="word", border_width=0)
        self.log_box.grid(row=3, column=0, columnspan=2, sticky="ew", padx=18, pady=(0, 16))
        self._fill_log()

    def _fill_log(self):
        tb = self.log_box._textbox
        self.log_box.configure(state="normal")
        tb.delete("1.0", "end")
        tb.insert("end", "\n".join(self.job.log[-400:]) or "No output yet.")
        tb.see("end")
        self.log_box.configure(state="disabled")

    def refresh(self):
        j, app = self.job, self.app
        self.title.configure(text=truncate(j.title, 80))
        if j.quality:
            app.set_chip(self.q_chip, j.quality, "info")
            self.q_chip.pack(side="left", padx=(0, 10), before=self.title)
        else:
            self.q_chip.pack_forget()
        if j.thumbnail and j.thumbnail != self._thumb_url:
            self._thumb_url = j.thumbnail
            app.load_thumb(j.thumbnail, self.TW, self.TH, lambda img: self.thumb.configure(image=img))

        color = {"running": T.ACCENT, "paused": T.FAINT, "failed": T.ERROR, "cancelled": T.FAINT,
                 "queued": T.FAINT, "done": T.SUCCESS}[j.state]
        self.bar.configure(progress_color=color)
        self.bar.set(max(0.0, min(1.0, j.percent / 100)))

        if j.state == "running" and j.speed:
            app.set_chip(self.speed_chip, j.speed, "info")
            self.speed_chip.pack(side="left", padx=(0, 10), before=self.stats)
        else:
            self.speed_chip.pack_forget()

        text_color = T.MUTED
        if j.state == "queued":
            text = "Waiting in queue…"
        elif j.state == "running":
            if j.stage:
                text = f"{j.stage}…"
            else:
                parts = []
                if j.item:
                    parts.append(f"Item {j.item}")
                if j.multi_part and j.part:
                    parts.append(j.part)
                if j.downloaded and j.total:
                    parts.append(f"{j.downloaded} / {j.total}")
                parts.append(f"{j.percent:.1f}%")
                if j.eta:
                    parts.append(f"ETA {j.eta}")
                text = "   ".join(parts)
        elif j.state == "paused":
            text = f"Paused · {j.percent:.1f}%"
        elif j.state == "failed":
            text, text_color = truncate(j.error, 90), T.ERROR
        elif j.state == "cancelled":
            text = "Cancelled"
        else:
            text = "Done"
        self.stats.configure(text=text, text_color=text_color)
        self._set_buttons(j.state)
        if self.log_box:
            self._fill_log()


class HistoryCard(ctk.CTkFrame):
    TW, TH = 112, 63

    def __init__(self, master, app, entry, on_remove):
        super().__init__(master, fg_color=T.CARD, corner_radius=16, border_width=1, border_color=T.BORDER)
        self.grid_columnconfigure(1, weight=1)
        path = entry.get("filepath")
        exists = bool(path) and os.path.exists(path)
        thumb = ctk.CTkLabel(self, text="", image=app.placeholder(self.TW, self.TH))
        thumb.grid(row=0, column=0, rowspan=2, padx=(18, 16), pady=14)
        if entry.get("thumbnail"):
            app.load_thumb(entry["thumbnail"], self.TW, self.TH, lambda img: thumb.configure(image=img))
        ctk.CTkLabel(self, text=truncate(entry.get("title") or entry.get("url", ""), 80), font=app.f_body_b,
                     text_color=T.TEXT, anchor="w").grid(row=0, column=1, sticky="sw", pady=(14, 2))
        meta = ctk.CTkFrame(self, fg_color="transparent")
        meta.grid(row=1, column=1, sticky="nw", pady=(2, 14))
        if entry.get("quality"):
            app.chip(meta, entry["quality"], "ok").pack(side="left", padx=(0, 10))
        bits = []
        if exists and os.path.isfile(path):
            bits.append(C.human_size(os.path.getsize(path)))
        if entry.get("finished"):
            bits.append(datetime.datetime.fromtimestamp(entry["finished"]).strftime("%H:%M"))
        if path and not exists:
            bits.append("File was moved or deleted")
        ctk.CTkLabel(meta, text="   ".join(bits), font=app.f_body,
                     text_color=T.WARN if path and not exists else T.MUTED).pack(side="left")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=0, column=2, rowspan=2, padx=(10, 18))
        if exists and os.path.isfile(path):
            app.icon_button(btns, "play", lambda: os.startfile(path), color=T.ACCENT,
                            fg=T.ACCENT_SOFT).pack(side="left", padx=3)
        app.icon_button(btns, "folder", lambda: show_in_folder(path, entry.get("output_dir"))).pack(side="left", padx=3)
        app.icon_button(btns, "delete", lambda: on_remove(entry), color=T.MUTED).pack(side="left", padx=3)


class DownloadsPage(ctk.CTkFrame):
    def __init__(self, app):
        super().__init__(app.content, fg_color=T.BG, corner_radius=0)
        self.app = app
        self.cards = {}
        self._history_dirty = True
        sc = app.scroll(self)
        sc.pack(fill="both", expand=True, padx=(18, 6), pady=(8, 0))

        head = ctk.CTkFrame(sc, fg_color="transparent")
        head.pack(fill="x", padx=6, pady=(10, 10))
        ctk.CTkLabel(head, text=" Downloading", image=icon("download", T.TEXT, 18), compound="left",
                     font=app.f_h2, text_color=T.TEXT).pack(side="left")
        self.count_chip = app.chip(head, "0", "info")
        self.count_chip.pack(side="left", padx=10)
        app.button(head, "Open folder", lambda: show_in_folder(None, app.vars["output_dir"].get()),
                   kind="ghost", icon_name="folder", height=32).pack(side="right")
        self.active_box = ctk.CTkFrame(sc, fg_color="transparent", height=1)
        self.active_box.pack(fill="x", padx=6)
        self.active_empty = app.label(sc, "No active downloads. Paste a link on the Home page to start.", "faint")

        head2 = ctk.CTkFrame(sc, fg_color="transparent")
        head2.pack(fill="x", padx=6, pady=(28, 6))
        self.head2 = head2
        ctk.CTkLabel(head2, text=" Completed", image=icon("check", T.TEXT, 18), compound="left",
                     font=app.f_h2, text_color=T.TEXT).pack(side="left")
        app.button(head2, "Clear list", self.clear_history, kind="ghost", icon_name="delete",
                   height=32).pack(side="right")
        self.done_box = ctk.CTkFrame(sc, fg_color="transparent", height=1)
        self.done_box.pack(fill="x", padx=6, pady=(0, 10))

    def on_show(self):
        self.sync()

    def history_changed(self):
        self._history_dirty = True

    def refresh_jobs(self, jobs):
        for job in jobs:
            card = self.cards.get(job.id)
            if card:
                card.refresh()

    def sync(self):
        jobs = list(self.app.manager.jobs)
        ids = {j.id for j in jobs}
        for jid in [k for k in self.cards if k not in ids]:
            self.cards.pop(jid).destroy()
        for j in jobs:
            if j.id not in self.cards:
                self.cards[j.id] = JobCard(self.active_box, self.app, j)
        for j in jobs:
            self.cards[j.id].pack_forget()
        for j in jobs:
            self.cards[j.id].pack(fill="x", pady=(0, 10))
        self.app.set_chip(self.count_chip, str(len(self.app.manager.active())), "info")
        if jobs:  # Tk frames keep their old size when emptied, so hide the box instead
            self.active_empty.pack_forget()
            self.active_box.pack(fill="x", padx=6, before=self.head2)
        else:
            self.active_box.pack_forget()
            self.active_empty.pack(anchor="w", padx=8, pady=(0, 4), before=self.head2)
        if self._history_dirty:
            self._history_dirty = False
            self._build_history()

    def _build_history(self):
        for w in self.done_box.winfo_children():
            w.destroy()
        hist = self.app.history[:60]
        if not hist:
            ctk.CTkLabel(self.done_box, text="", image=icon("inbox", T.FAINT, 40)).pack(pady=(30, 6))
            self.app.label(self.done_box, "No completed downloads", "faint").pack()
            return
        today = datetime.date.today()
        last_day = None
        for entry in hist:
            day = datetime.date.fromtimestamp(entry.get("finished") or 0)
            if day != last_day:
                last_day = day
                name = ("Today" if day == today else "Yesterday" if (today - day).days == 1
                        else day.strftime("%d %B %Y"))
                self.app.label(self.done_box, name, "faint", font=self.app.f_small).pack(anchor="w", pady=(8, 6), padx=2)
            HistoryCard(self.done_box, self.app, entry, self.remove_entry).pack(fill="x", pady=(0, 10))

    def remove_entry(self, entry):
        if entry in self.app.history:
            self.app.history.remove(entry)
            C.save_history(self.app.history)
        self._history_dirty = True
        self.sync()

    def clear_history(self):
        if self.app.history and messagebox.askyesno("Clear list", "Remove all entries from the completed list?\n(Files are not deleted.)"):
            self.app.history.clear()
            C.save_history(self.app.history)
            self._history_dirty = True
            self.sync()


# ====================================================================== settings

class SettingsPage(ctk.CTkFrame):
    OTHER_SITE = "Other site…"

    def __init__(self, app):
        super().__init__(app.content, fg_color=T.BG, corner_radius=0)
        self.app = app
        v = app.vars
        sc = app.scroll(self)
        sc.pack(fill="both", expand=True, padx=(18, 6), pady=(12, 0))
        self.video_widgets, self.audio_widgets = [], []

        def card(title):
            f, body = app.card(sc, title)
            f.pack(fill="x", padx=6, pady=(0, 14))
            body.grid_columnconfigure(1, weight=1)
            return body

        def row(body, r, label, widget, note=None, sticky="w"):
            app.label(body, label).grid(row=r, column=0, sticky="w", pady=6, padx=(0, 18))
            if note:
                holder = ctk.CTkFrame(body, fg_color="transparent")
                widget.pack(in_=holder, side="left")
                widget.lift(holder)
                app.label(holder, "   " + note, "faint", font=app.f_small).pack(side="left")
                holder.grid(row=r, column=1, sticky="w", pady=6)
            else:
                widget.grid(row=r, column=1, sticky=sticky, pady=6)
            return widget

        # Download folder
        b = card("Download Folder")
        b.grid_columnconfigure(0, weight=1)
        b.grid_columnconfigure(1, weight=0)
        app.entry(b, v["output_dir"]).grid(row=0, column=0, sticky="ew")
        app.button(b, "Select", app.browse_folder, kind="secondary", icon_name="folder",
                   height=34).grid(row=0, column=1, padx=(10, 0))
        hold = ctk.CTkFrame(b, fg_color="transparent")
        hold.grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 0))
        app.label(hold, "Simultaneous downloads").pack(side="left", padx=(0, 14))
        app.option(hold, v["concurrency"], C.CONCURRENCY, width=80).pack(side="left")

        # Quick download defaults
        b = card("Download Defaults")
        app.label(b, "Used by the Download button and preselected after Parse.", "faint",
                  font=app.f_small).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.mode_seg = row(b, 1, "Type", app.seg(b, ["Video", "Audio"],
                                                  command=lambda val: v["mode"].set(val.lower())))
        self.video_widgets += [row(b, 2, "Video quality", app.option(b, v["quality"], C.QUALITIES)),
                               row(b, 3, "Container", app.option(b, v["container"], C.CONTAINERS))]
        self.audio_widgets += [row(b, 4, "Audio format", app.option(b, v["audio_format"], C.AUDIO_FORMATS)),
                               row(b, 5, "Audio quality", app.option(b, v["audio_quality"], C.AUDIO_QUALITIES, width=80),
                                   note="0 = best, 9 = smallest")]
        pf = ctk.CTkFrame(b, fg_color="transparent")
        app.label(b, "Preset").grid(row=6, column=0, sticky="w", pady=6, padx=(0, 18))
        pf.grid(row=6, column=1, sticky="w", pady=6)
        self.preset_menu = app.option(pf, app.preset_var, app.preset_names(), width=180,
                                      command=lambda _v: app.apply_preset())
        self.preset_menu.pack(side="left")
        app.button(pf, "Save as preset", app.save_preset, kind="ghost", height=32).pack(side="left", padx=(8, 0))
        app.button(pf, "Delete", app.delete_preset, kind="ghost", height=32).pack(side="left")

        # Extras
        b = card("Extras")
        grid = ctk.CTkFrame(b, fg_color="transparent")
        grid.grid(row=0, column=0, columnspan=2, sticky="w")
        for i, (key, text) in enumerate([
                ("thumbnail", "Embed thumbnail"), ("metadata", "Embed metadata"), ("chapters", "Embed chapters"),
                ("sponsorblock", "Skip sponsors"), ("playlist", "Download whole playlists"),
                ("archive", "Skip already downloaded"), ("restrict", "Safe filenames")]):
            app.switch(grid, v[key], text).grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 26), pady=6)
        subs_row = ctk.CTkFrame(b, fg_color="transparent")
        subs_row.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        subs = app.switch(subs_row, v["subs"], "Embed subtitles")
        subs.pack(side="left")
        langs = app.entry(subs_row, v["sub_langs"], width=110)
        langs.pack(side="left", padx=(12, 0))
        app.label(subs_row, "   e.g. en, en,de or all", "faint", font=app.f_small).pack(side="left")
        self.video_widgets += [subs, langs]

        # Cookies
        b = card("Cookies")
        app.label(b, "For videos only your account can see, such as private Instagram videos from people you follow.\n"
                     "Pick a site and log in: a separate browser window opens, and Feaky saves the cookies for you.\n"
                     "Cookies work like a password. They are stored encrypted on this PC, and each site only gets "
                     "its own.",
                  "faint", font=app.f_small, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
        self.login = self.login_thread = None
        btns = ctk.CTkFrame(b, fg_color="transparent")
        btns.grid(row=1, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.login_site = tk.StringVar(value=next(iter(login.SITES)))
        self.login_menu = app.option(btns, self.login_site, [*login.SITES, self.OTHER_SITE], width=150)
        self.login_menu.pack(side="left")
        self.login_btn = app.button(btns, "Log in", self.toggle_login, icon_name="person", height=34)
        self.login_btn.pack(side="left", padx=(8, 0))
        self.cookie_remove = app.button(btns, "Remove saved", self.remove_cookies, kind="ghost",
                                        icon_name="delete", height=34)
        self.cookie_remove.pack(side="left", padx=(8, 0))
        self.cookie_status = app.label(b, "", font=app.f_small)
        self.cookie_status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 6))
        app.label(b, "Or paste a cookies.txt file or JSON export:", "faint", font=app.f_small).grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.cookie_box = ctk.CTkTextbox(b, height=60, corner_radius=8, border_width=1, fg_color=T.INPUT,
                                         border_color=T.INPUT, text_color=T.TEXT, font=app.f_mono, wrap="char")
        self.cookie_box.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        btns = ctk.CTkFrame(b, fg_color="transparent")
        btns.grid(row=5, column=0, columnspan=2, sticky="w", pady=(10, 6))
        app.button(btns, "Paste", self.paste_cookies, kind="secondary", icon_name="paste",
                   height=34).pack(side="left")
        app.button(btns, "Save cookies", self.save_cookies, kind="soft", icon_name="check",
                   height=34).pack(side="left", padx=(8, 0))
        row(b, 6, "Or read from browser", app.option(b, v["cookies"], C.BROWSERS, width=140),
            note="works best with Firefox; Chrome and Edge usually block it")
        self.sync_cookies()

        # Advanced
        b = card("Advanced")
        row(b, 0, "Filename template", app.entry(b, v["template"], width=420))
        row(b, 1, "Speed limit", app.entry(b, v["rate_limit"], width=110), note="e.g. 2M, empty = no limit")
        row(b, 2, "Extra yt-dlp arguments", app.entry(b, v["extra_args"], width=420))

        # Behaviour
        b = card("Behaviour")
        app.switch(b, v["auto_paste"], "Auto-paste copied links into the link box when the window is focused "
                   "(downloads still wait for the Download button)").grid(row=0, column=0, sticky="w", pady=6)
        app.switch(b, v["check_updates"], "Look for a new version when the app starts").grid(
            row=1, column=0, sticky="w", pady=6)
        if T.glass_supported():
            app.switch(b, v["glass"], "Glass effect (changes when you restart the app)").grid(
                row=2, column=0, sticky="w", pady=6)

        # About
        b = card("About")
        self.about = app.label(b, "", font=app.f_body)
        self.about.grid(row=0, column=0, columnspan=2, sticky="w")
        btns = ctk.CTkFrame(b, fg_color="transparent")
        btns.grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 0))
        self.update_btn = app.button(btns, "Check for updates", app.update_app, kind="soft",
                                     icon_name="update", height=34)
        self.update_btn.pack(side="left")
        upd = app.button(btns, "Update yt-dlp", lambda: app.update_ytdlp(upd), kind="ghost",
                         icon_name="download", height=34)
        upd.pack(side="left", padx=(8, 0))
        app.button(btns, "Settings folder", lambda: os.startfile(C.CONFIG_DIR) if os.path.isdir(C.CONFIG_DIR) else None,
                   kind="ghost", icon_name="folder", height=34).pack(side="left", padx=(8, 0))
        app.button(btns, "Project page", lambda: webbrowser.open(REPO_URL), kind="ghost",
                   icon_name="open", height=34).pack(side="left")
        app.button(btns, "Reset settings", app.reset_defaults, kind="ghost", icon_name="retry",
                   height=34).pack(side="left")
        self.sync_about()

    def sync_mode(self):
        audio = self.app.vars["mode"].get() == "audio"
        self.mode_seg.set("Audio" if audio else "Video")
        for w in self.video_widgets:
            w.configure(state="disabled" if audio else "normal")
        for w in self.audio_widgets:
            w.configure(state="normal" if audio else "disabled")

    def toggle_login(self):
        """Open the login window, or cancel it if it is already open."""
        if self.login:
            self.login.cancel()
            self.login_btn.configure(state="disabled")
            return
        name = self.login_site.get()
        try:
            if name == self.OTHER_SITE:
                address = ctk.CTkInputDialog(
                    title="Log in", text="Address of the site's login page:", font=self.app.f_body,
                    fg_color=T.SOLID, text_color=T.TEXT, button_fg_color=T.ACCENT,
                    button_hover_color=T.ACCENT_HOVER, button_text_color=T.ON_ACCENT, entry_fg_color=T.INPUT,
                    entry_border_color=T.BORDER, entry_text_color=T.TEXT).get_input()
                if not address:
                    return
                target = login.site_from_address(address)
                hint = "Log in, then close the browser window to save."
            else:
                target = login.SITES[name]
                hint = "Log in in the browser window. It closes by itself when you're done."
        except ValueError as e:
            self.cookie_status.configure(text=str(e), text_color=T.ERROR)
            return
        self.login = current = login.Login(*target)
        self.login_menu.configure(state="disabled")
        self.login_btn.configure(text=" Cancel")
        self.cookie_status.configure(text=hint, text_color=T.ACCENT)

        def work():
            found, error = [], ""
            try:
                found = current.run()
            except Exception as e:  # noqa: BLE001 - show anything to the user
                error = str(e) or "Could not log in."
            self.app.events.put(lambda: self._login_done(current, found, error))
        self.login_thread = threading.Thread(target=work, daemon=True)
        self.login_thread.start()

    def _login_done(self, current, found, error):
        self.login = None
        self.login_menu.configure(state="normal")
        self.login_btn.configure(state="normal", text=" Log in")
        if found:
            try:
                cookies.save_new(found)
            except OSError as e:
                error = str(e)
        self.sync_cookies()
        if error:
            self.cookie_status.configure(text=error, text_color=T.ERROR)
        elif found:
            self.app.toast(f"Cookies saved for {current.site}", "ok")
        elif not current.cancelled:
            self.cookie_status.configure(text="The window was closed before you were logged in. Nothing was saved.",
                                         text_color=T.ERROR)

    def stop_login(self):
        if self.login:
            self.login.cancel()
            self.login_thread.join(10)

    def paste_cookies(self):
        self.cookie_box.delete("1.0", "end")
        self.cookie_box.insert("1.0", self.app._clipboard())

    def save_cookies(self):
        try:
            sites = cookies.add(self.cookie_box.get("1.0", "end"))
        except (ValueError, OSError) as e:
            self.cookie_status.configure(text=str(e), text_color=T.ERROR)
            return
        self.cookie_box.delete("1.0", "end")
        self.sync_cookies()
        self.app.toast("Cookies saved for " + truncate(", ".join(sites), 60), "ok")

    def remove_cookies(self):
        try:
            cookies.clear()
        except OSError as e:
            self.cookie_status.configure(text=str(e), text_color=T.ERROR)
            return
        self.cookie_box.delete("1.0", "end")
        self.sync_cookies()

    def sync_cookies(self):
        sites = cookies.sites()
        self.cookie_status.configure(
            text="Saved for: " + truncate(", ".join(sites), 90) if sites else "No cookies saved.",
            text_color=T.SUCCESS if sites else T.MUTED)
        self.cookie_remove.configure(state="normal" if sites else "disabled")

    def sync_about(self):
        t = self.app.tools
        lines = [f"{APP_NAME} {__version__}",
                 f"yt-dlp {self.app.ytdlp_version or ('found' if t.ytdlp else 'NOT FOUND')}  ·  "
                 f"ffmpeg {'included' if t.ffmpeg_dir else 'NOT FOUND'}  ·  "
                 f"Deno {'included' if t.deno else 'not found (some YouTube formats may be missing)'}"]
        self.about.configure(text="\n".join(lines), justify="left")


# ====================================================================== entry point

def main():
    if os.name == "nt":
        try:  # own taskbar group + icon instead of python's
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Feaky.Downloader")
        except Exception:  # noqa: BLE001
            pass
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    app = App(root)
    root.mainloop()
    if app.install_on_exit:
        updater.launch(app.update_file)
