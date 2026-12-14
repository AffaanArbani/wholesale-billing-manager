"""
amenaExim - crisp line icons drawn at runtime with Pillow (no icon files needed).

Icons are drawn on a 24-unit grid (Feather-style), super-sampled and
downscaled for smooth anti-aliased edges, then wrapped as CTkImage.
"""
import math
from functools import lru_cache

from PIL import Image, ImageDraw
import customtkinter as ctk

from core import config

_SS = 16                 # 24 units * 16 = 384 px working canvas
_CANVAS = 24 * _SS
_OUT = 96                # stored bitmap size (scaled to display size by CTkImage)
_W = 2.0                 # stroke width in grid units


class _Pen:
    def __init__(self, draw, color, width=_W):
        self.d = draw
        self.c = color
        self.w = int(width * _SS)

    def _p(self, x, y):
        return (x * _SS, y * _SS)

    def _cap(self, x, y):
        r = self.w / 2
        cx, cy = self._p(x, y)
        self.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=self.c)

    def line(self, *pts, closed=False):
        pts = list(pts) + ([pts[0]] if closed else [])
        self.d.line([self._p(*p) for p in pts], fill=self.c, width=self.w, joint="curve")
        for p in pts:
            self._cap(*p)

    def rect(self, x0, y0, x1, y1, r=2):
        self.d.rounded_rectangle((*self._p(x0, y0), *self._p(x1, y1)), radius=r * _SS,
                                 outline=self.c, width=self.w)

    def circle(self, cx, cy, r, fill=False):
        box = (*self._p(cx - r, cy - r), *self._p(cx + r, cy + r))
        if fill:
            self.d.ellipse(box, fill=self.c)
        else:
            self.d.ellipse(box, outline=self.c, width=self.w)

    def arc(self, x0, y0, x1, y1, start, end):
        self.d.arc((*self._p(x0, y0), *self._p(x1, y1)), start, end, fill=self.c, width=self.w)
        # round caps at both ends
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        for a in (start, end):
            t = math.radians(a)
            self._cap(cx + rx * math.cos(t), cy + ry * math.sin(t))


def _draw(name, pen: _Pen):
    p = pen
    if name == "dashboard":
        p.rect(3, 3, 10, 10, 1.5); p.rect(14, 3, 21, 10, 1.5)
        p.rect(3, 14, 10, 21, 1.5); p.rect(14, 14, 21, 21, 1.5)
    elif name == "add":
        p.circle(12, 12, 9.5); p.line((12, 8), (12, 16)); p.line((8, 12), (16, 12))
    elif name == "plus":
        p.line((12, 5), (12, 19)); p.line((5, 12), (19, 12))
    elif name == "search":
        p.circle(10.5, 10.5, 7); p.line((15.8, 15.8), (21, 21))
    elif name == "export":
        p.line((12, 3), (12, 14)); p.line((7.5, 9.5), (12, 14), (16.5, 9.5))
        p.line((3, 15), (3, 20), (21, 20), (21, 15))
    elif name == "upload":
        p.line((12, 14), (12, 3)); p.line((7.5, 7.5), (12, 3), (16.5, 7.5))
        p.line((3, 15), (3, 20), (21, 20), (21, 15))
    elif name == "logout":
        p.line((9, 21), (4, 21), (4, 3), (9, 3))
        p.line((16, 7), (21, 12), (16, 17)); p.line((21, 12), (9, 12))
    elif name == "power":
        p.arc(3.5, 4.5, 20.5, 21.5, -50, 230); p.line((12, 2.5), (12, 11))
    elif name == "users":
        p.circle(9, 7.5, 4); p.arc(1.5, 15, 16.5, 28, 180, 360)
        p.arc(12.5, 3.5, 20.5, 11.5, -75, 75); p.arc(16.5, 15, 23, 28, 270, 360)
    elif name == "user":
        p.circle(12, 7.5, 4.5); p.arc(4, 15, 20, 29, 180, 360)
    elif name == "receipt":
        p.rect(4.5, 2.5, 19.5, 21.5, 2)
        p.line((8.5, 8), (15.5, 8)); p.line((8.5, 12), (15.5, 12)); p.line((8.5, 16), (12.5, 16))
    elif name == "money":
        p.rect(2, 6, 22, 18, 2); p.circle(12, 12, 3)
        p.line((5.5, 9.5), (5.6, 9.5)); p.line((18.4, 14.5), (18.5, 14.5))
    elif name == "calendar":
        p.rect(3, 4.5, 21, 21.5, 2); p.line((16, 2.5), (16, 6.5)); p.line((8, 2.5), (8, 6.5))
        p.line((3, 10), (21, 10))
    elif name == "bag":
        p.line((6, 2.5), (3, 6.5), (3, 19.5), (5, 21.5), (19, 21.5), (21, 19.5), (21, 6.5),
               (18, 2.5), closed=True)
        p.line((3, 6.5), (21, 6.5)); p.arc(8, 6, 16, 14, 0, 180)
    elif name == "sheet":
        p.rect(3, 3, 21, 21, 2); p.line((3, 9), (21, 9)); p.line((3, 15), (21, 15))
        p.line((9, 9), (9, 21))
    elif name == "database":
        p.d.ellipse((*p._p(3.5, 2.5), *p._p(20.5, 8.5)), outline=p.c, width=p.w)
        p.line((3.5, 5.5), (3.5, 18.5)); p.line((20.5, 5.5), (20.5, 18.5))
        p.arc(3.5, 15.5, 20.5, 21.5, 0, 180); p.arc(3.5, 9, 20.5, 15, 0, 180)
    elif name == "restore":
        p.arc(3, 3, 21, 21, 215, 160)
        sx, sy = 12 + 9 * math.cos(math.radians(215)), 12 + 9 * math.sin(math.radians(215))
        p.line((sx - 0.6, sy - 4.8), (sx, sy), (sx + 4.6, sy - 0.4))
    elif name == "lock":
        p.rect(4.5, 11, 19.5, 21.5, 2); p.arc(8, 3, 16, 15, 180, 360)
        p.line((8, 9), (8, 11)); p.line((16, 9), (16, 11))
    elif name == "edit":
        p.line((16.5, 3.5), (20.5, 7.5), (8, 20), (3.5, 20.5), (4, 16), closed=True)
    elif name == "back":
        p.line((11, 19), (4, 12), (11, 5)); p.line((20, 12), (4, 12))
    elif name == "close":
        p.line((18, 6), (6, 18)); p.line((6, 6), (18, 18))
    elif name == "check":
        p.line((4.5, 12.5), (9.5, 17.5), (19.5, 6.5))
    elif name == "check_circle":
        p.circle(12, 12, 9.5); p.line((8, 12.3), (11, 15.3), (16.5, 9.2))
    elif name == "alert":
        p.line((12, 3), (22, 20.5), (2, 20.5), closed=True)
        p.line((12, 9.5), (12, 13.5)); p.line((12, 17), (12.05, 17))
    elif name == "info":
        p.circle(12, 12, 9.5); p.line((12, 11), (12, 16.5)); p.line((12, 7.5), (12.05, 7.5))
    elif name == "error":
        p.circle(12, 12, 9.5); p.line((15, 9), (9, 15)); p.line((9, 9), (15, 15))
    elif name == "folder":
        p.line((3, 6), (3, 19), (21, 19), (21, 8.5), (11.5, 8.5), (9.5, 5.5), (3, 5.5), closed=True)
    elif name == "chevron_left":
        p.line((14.5, 6), (8.5, 12), (14.5, 18))
    elif name == "chevron_right":
        p.line((9.5, 6), (15.5, 12), (9.5, 18))
    elif name == "eye":
        p.arc(1.5, 4, 22.5, 20, 180, 360); p.arc(1.5, 4, 22.5, 20, 0, 180); p.circle(12, 12, 3)
    elif name == "paperclip":
        p.line((17, 7), (17, 16.5)); p.arc(7, 11.5, 17, 21.5, 0, 180); p.line((7, 16.5), (7, 6))
        p.arc(7, 2.5, 14, 9.5, 180, 360); p.line((14, 6), (14, 16)); p.arc(10, 14, 14, 18, 0, 180)
        p.line((10, 16), (10, 8))
    elif name == "truck":
        p.rect(1.5, 5, 14.5, 16, 1); p.line((14.5, 9), (18.5, 9), (22, 12.5), (22, 16), (14.5, 16))
        p.circle(6, 18, 2.2, fill=False); p.circle(18, 18, 2.2, fill=False)
    elif name == "chart":
        p.line((3, 3), (3, 21), (21, 21)); p.line((7.5, 17), (7.5, 12)); p.line((12, 17), (12, 7))
        p.line((16.5, 17), (16.5, 10))
    elif name == "trash":
        p.line((3.5, 6), (20.5, 6)); p.line((9, 6), (9, 3.5), (15, 3.5), (15, 6))
        p.line((5.5, 6), (6.5, 21), (17.5, 21), (18.5, 6)); p.line((10, 10.5), (10, 16.5))
        p.line((14, 10.5), (14, 16.5))
    elif name == "file":
        p.line((14, 2.5), (5, 2.5), (5, 21.5), (19, 21.5), (19, 7.5), (14, 2.5), closed=True)
        p.line((14, 2.5), (14, 7.5), (19, 7.5)); p.line((8.5, 13), (15.5, 13)); p.line((8.5, 17), (15.5, 17))
    elif name == "wallet":
        p.rect(2.5, 5.5, 21.5, 20, 2.5); p.line((21.5, 10), (15.5, 10), (15.5, 15.5), (21.5, 15.5))
        p.line((18, 12.8), (18.1, 12.8))
    elif name == "printer":
        p.line((6, 9), (6, 2.5), (18, 2.5), (18, 9)); p.rect(2.5, 9, 21.5, 17.5, 2)
        p.rect(6, 14, 18, 21.5, 0.5)
    elif name == "list":
        p.line((8.5, 6), (21, 6)); p.line((8.5, 12), (21, 12)); p.line((8.5, 18), (21, 18))
        p.line((3.5, 6), (3.6, 6)); p.line((3.5, 12), (3.6, 12)); p.line((3.5, 18), (3.6, 18))
    elif name == "settings":
        p.circle(12, 12, 3)
        for a in range(0, 360, 45):
            t = math.radians(a)
            p.line((12 + 6.2 * math.cos(t), 12 + 6.2 * math.sin(t)),
                   (12 + 9.2 * math.cos(t), 12 + 9.2 * math.sin(t)))
        p.circle(12, 12, 6.3)
    elif name == "recycle":
        p.arc(3, 3, 21, 21, 200, 340); p.arc(3, 3, 21, 21, 20, 160)
        p.line((4.2, 8.2), (3.6, 12.6), (7.6, 11)); p.line((19.8, 15.8), (20.4, 11.4), (16.4, 13))
    elif name == "phone":
        p.rect(6.5, 2.5, 17.5, 21.5, 3); p.line((10.5, 18.2), (13.5, 18.2))
    elif name == "wifi":
        p.arc(2, 6, 22, 26, 210, 330); p.arc(5.5, 10, 18.5, 23, 210, 330); p.arc(9, 14, 15, 20, 210, 330)
        p.line((12, 20.5), (12.1, 20.5))
    elif name == "clock":
        p.circle(12, 12, 9.5); p.line((12, 7), (12, 12), (15.5, 14))
    else:
        raise KeyError(f"unknown icon '{name}'")


@lru_cache(maxsize=None)
def icon_bitmap(name: str, color: str) -> Image.Image:
    img = Image.new("RGBA", (_CANVAS, _CANVAS), (0, 0, 0, 0))
    _draw(name, _Pen(ImageDraw.Draw(img), color))
    return img.resize((_OUT, _OUT), Image.LANCZOS)


@lru_cache(maxsize=None)
def icon(name: str, color: str = None, size: int = 20) -> ctk.CTkImage:
    color = color or config.COLORS["primary"]
    bmp = icon_bitmap(name, color)
    return ctk.CTkImage(light_image=bmp, dark_image=bmp, size=(size, size))


@lru_cache(maxsize=None)
def logo_image(size: int = 44) -> ctk.CTkImage:
    path = config.resource_path("assets/logo.png")
    img = Image.open(path).convert("RGBA")
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))
