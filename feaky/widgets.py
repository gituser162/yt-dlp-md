"""Widgets that fix how some CustomTkinter ones feel."""

import math
import time

import customtkinter as ctk


class NavButton(ctk.CTkButton):
    """CTkButton blinks its colour for 100 ms after every click; this one doesn't."""

    def _on_release(self, event=None):
        if self._mouse_inside:
            self.invoke()


class SmoothScrollFrame(ctk.CTkScrollableFrame):
    """Scrollable frame whose mouse wheel glides. The original jumps 20 px per notch."""

    NOTCH = 120     # pixels per wheel notch
    GLIDE = 0.055   # seconds; smaller stops sooner

    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self._target = self._expected = 0
        self._last = None  # time of the previous animation step, None when still

    def _check_if_valid_scroll(self, widget):
        # A text box only takes the wheel if it has something to scroll.
        if isinstance(widget, ctk.CTkTextbox) and widget.yview() == (0.0, 1.0):
            widget = widget.master
        return super()._check_if_valid_scroll(widget)

    def _mouse_wheel_all(self, event):
        canvas = self._parent_canvas
        if not self._check_if_valid_scroll(event.widget) or canvas.yview() == (0.0, 1.0):
            return
        here = canvas.canvasy(0)
        if self._last is None:
            self._target = here
        bottom = self.winfo_height() - canvas.winfo_height()
        move = -event.delta / 120 * self._apply_widget_scaling(self.NOTCH)
        self._target = max(0, min(bottom, self._target + move))
        if self._last is None:
            self._last, self._expected = time.perf_counter() - 0.016, here
            self._glide()

    def _glide(self):
        canvas = self._parent_canvas
        here = canvas.canvasy(0)
        left = self._target - here
        if abs(left) < 1 or abs(here - self._expected) > 1:  # arrived, or the scrollbar was dragged
            self._last = None
            return
        now = time.perf_counter()
        step = left * (1 - math.exp(-(now - self._last) / self.GLIDE))
        step = round(step) or (1 if left > 0 else -1)
        self._last = now
        canvas.yview_scroll(step, "units")  # 1 unit = 1 pixel on Windows
        self._expected = canvas.canvasy(0)
        if self._expected == here:  # hit the end
            self._last = None
            return
        self.after(8, self._glide)

    def scroll_to_top(self):
        self._last = None
        self._target = self._expected = 0
        self._parent_canvas.yview_moveto(0)
