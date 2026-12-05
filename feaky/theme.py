"""Colours, fonts, icons and image helpers for the UI."""

import hashlib
import io
import os
import threading
import urllib.request

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

from .core import THUMB_DIR

# ---------------------------------------------------------------- palette
BG = "#101014"
BAR = "#18181C"
CARD = "#18181C"
BORDER = "#2C2C32"
INPUT = "#26262A"
HOVER = "#303036"
TEXT = "#E8E8EC"
MUTED = "#9A9AA3"
FAINT = "#63636C"

ACCENT = "#9E86FF"
ACCENT_HOVER = "#B09BFF"
ON_ACCENT = "#16112B"
ACCENT_SOFT = "#27233A"
ACCENT_SOFT_HOVER = "#312B4A"

INFO, INFO_SOFT = "#70C0E8", "#1C2A35"
ERROR, ERROR_SOFT = "#E88080", "#3A2226"
SUCCESS, SUCCESS_SOFT = "#63E2B7", "#1C3329"
WARN, WARN_SOFT = "#F2C97D", "#3A3122"

UI_FONT = "Segoe UI"
UI_FONT_SEMI = "Segoe UI Semibold"
MONO_FONT = "Cascadia Mono"

# ---------------------------------------------------------------- icons
# Glyphs from Windows' icon font (Segoe Fluent Icons on Win11, MDL2 Assets on Win10).
ICON_FONT_FILES = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", f)
                   for f in ("SegoeIcons.ttf", "segmdl2.ttf")]
ICONS = {
    "home": "\uE80F", "download": "\uE896", "settings": "\uE713", "paste": "\uE77F",
    "history": "\uE81C", "folder": "\uE8B7", "search": "\uE721", "play": "\uE768",
    "pause": "\uE769", "cancel": "\uE711", "list": "\uE8FD", "check": "\uE73E",
    "retry": "\uE72C", "delete": "\uE74D", "back": "\uE72B", "link": "\uE71B",
    "clock": "\uE823", "video": "\uE714", "music": "\uE8D6", "person": "\uE77B",
    "eye": "\uE7B3", "file": "\uE7C3", "info": "\uE946", "flash": "\uE945",
    "open": "\uE8A7", "inbox": "\uE7B8", "update": "\uE895",
}
_icon_fonts = {}
_icon_cache = {}


def _icon_font(px):
    if px not in _icon_fonts:
        font = None
        for path in ICON_FONT_FILES:
            if os.path.isfile(path):
                try:
                    font = ImageFont.truetype(path, px)
                    break
                except OSError:
                    pass
        _icon_fonts[px] = font
    return _icon_fonts[px]


def icon(name, color=TEXT, size=16):
    """CTkImage of an icon glyph (rendered at 2x for HiDPI), or None if unavailable."""
    key = (name, color, size)
    if key not in _icon_cache:
        font = _icon_font(size * 2)
        if font is None:
            _icon_cache[key] = None
        else:
            img = Image.new("RGBA", (size * 2, size * 2), (0, 0, 0, 0))
            ImageDraw.Draw(img).text((size, size), ICONS[name], font=font, fill=color, anchor="mm")
            _icon_cache[key] = ctk.CTkImage(img, img, size=(size, size))
    return _icon_cache[key]


# ---------------------------------------------------------------- images
_text_fonts = {}


def _text_font(px, bold=True):
    key = (px, bold)
    if key not in _text_fonts:
        name = "segoeuib.ttf" if bold else "segoeui.ttf"
        try:
            _text_fonts[key] = ImageFont.truetype(
                os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", name), px)
        except OSError:
            _text_fonts[key] = ImageFont.load_default()
    return _text_fonts[key]


def _rounded_mask(w, h, radius):
    big = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(big).rounded_rectangle([0, 0, w * 4 - 1, h * 4 - 1], radius * 4, fill=255)
    return big.resize((w, h), Image.LANCZOS)


def rounded_thumb(img, w, h, radius=8, bg=CARD, badge=None, scale=2):
    """Cover-crop img to w x h, round its corners onto bg, optional bottom-right badge.
    Returns a PIL image at `scale` x resolution (wrap with ctk.CTkImage(size=(w, h)))."""
    W, H = w * scale, h * scale
    src = img.convert("RGB")
    ratio = max(W / src.width, H / src.height)
    src = src.resize((max(W, round(src.width * ratio)), max(H, round(src.height * ratio))), Image.LANCZOS)
    left, top = (src.width - W) // 2, (src.height - H) // 2
    src = src.crop((left, top, left + W, top + H))
    out = Image.new("RGB", (W, H), bg)
    out.paste(src, (0, 0), _rounded_mask(W, H, radius * scale))
    if badge:
        d = ImageDraw.Draw(out, "RGBA")
        font = _text_font(11 * scale)
        tw = d.textlength(badge, font=font)
        pad, bh = 5 * scale, 18 * scale
        x1, y1 = W - 6 * scale, H - 6 * scale
        d.rounded_rectangle([x1 - tw - 2 * pad, y1 - bh, x1, y1], 4 * scale, fill=(0, 0, 0, 190))
        d.text((x1 - pad - tw, y1 - bh / 2), badge, font=font, fill=(255, 255, 255), anchor="lm")
    return out


def placeholder_thumb(w, h, radius=8, bg=CARD, scale=2):
    W, H = w * scale, h * scale
    out = Image.new("RGB", (W, H), bg)
    fill = Image.new("RGB", (W, H), INPUT)
    out.paste(fill, (0, 0), _rounded_mask(W, H, radius * scale))
    font = _icon_font(min(W, H) // 3)
    if font:
        ImageDraw.Draw(out).text((W / 2, H / 2), ICONS["video"], font=font, fill=FAINT, anchor="mm")
    return out


class ThumbLoader:
    """Downloads thumbnails in background threads, caches them on disk and in memory.
    `post` must schedule a callable on the UI thread."""

    def __init__(self, post):
        self.post = post
        self.mem = {}
        self.lock = threading.Lock()

    def request(self, url, callback):
        if not url:
            return
        if url in self.mem:
            callback(self.mem[url])
            return
        threading.Thread(target=self._fetch, args=(url, callback), daemon=True).start()

    def _fetch(self, url, callback):
        try:
            os.makedirs(THUMB_DIR, exist_ok=True)
            path = os.path.join(THUMB_DIR, hashlib.sha1(url.encode()).hexdigest() + ".img")
            if os.path.isfile(path):
                with open(path, "rb") as f:
                    data = f.read()
            else:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = resp.read()
                with open(path, "wb") as f:
                    f.write(data)
            img = Image.open(io.BytesIO(data))
            img.load()
            img = img.convert("RGB")
            img.thumbnail((640, 640))
        except Exception:  # noqa: BLE001 - a missing thumbnail is not an error worth surfacing
            return

        def done():
            self.mem[url] = img
            callback(img)
        self.post(done)
