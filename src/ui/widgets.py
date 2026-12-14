"""
amenaExim - shared UI components and design-system helpers.
"""
import calendar
import tkinter as tk
from datetime import date
from tkinter import ttk

import customtkinter as ctk

from core import config
from ui.icons import icon

C = config.COLORS

# When set (by the self-test), dialogs call this instead of opening a window:
#   DIALOG_HOOK(kind, title, message, buttons) -> return value
DIALOG_HOOK = None


# ---------------------------------------------------------------------------
# Fonts / buttons / basic building blocks
# ---------------------------------------------------------------------------
_font_cache = {}


def _semibold_family():
    """Segoe UI Semibold looks more refined than synthetic bold (Windows)."""
    global _SEMI
    if _SEMI is None:
        try:
            import tkinter.font as tkfont
            fams = set(tkfont.families())
            _SEMI = "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ""
        except Exception:      # no Tk root yet
            return ""
    return _SEMI


_SEMI = None


def font(size=13, weight="normal"):
    key = (size, weight)
    if key not in _font_cache:
        semi = _semibold_family() if weight == "bold" else ""
        if semi:
            _font_cache[key] = ctk.CTkFont(family=semi, size=size, weight="normal")
        else:
            _font_cache[key] = ctk.CTkFont(family=config.FONT_FAMILY, size=size, weight=weight)
    return _font_cache[key]


def set_window_icon(win):
    """Apply the amenaExim icon (CTkToplevel resets it after ~200 ms on Windows)."""
    ico = config.resource_path("assets/amenaExim.ico")

    def apply():
        try:
            if ico.exists() and str(win.tk.call("tk", "windowingsystem")) == "win32":
                win.iconbitmap(str(ico))
            else:
                from PIL import Image, ImageTk
                img = ImageTk.PhotoImage(Image.open(config.resource_path("assets/logo.png")).resize((64, 64)))
                win._amena_icon = img
                win.iconphoto(False, img)
        except tk.TclError:
            pass
    apply()
    win.after(260, apply)


def primary_button(parent, text, command=None, icon_name=None, width=140, height=40, **kw):
    return ctk.CTkButton(
        parent, text=text, command=command, width=width, height=height, corner_radius=8,
        fg_color=C["primary"], hover_color=C["primary_hover"], text_color="white",
        font=font(13, "bold"), image=icon(icon_name, "#FFFFFF", 18) if icon_name else None,
        compound="left", **kw)


def secondary_button(parent, text, command=None, icon_name=None, width=120, height=40, **kw):
    return ctk.CTkButton(
        parent, text=text, command=command, width=width, height=height, corner_radius=8,
        fg_color=C["card"], hover_color=C["primary_soft"], text_color=C["text"],
        border_width=1, border_color=C["border_strong"], font=font(13),
        image=icon(icon_name, C["text"], 18) if icon_name else None, compound="left", **kw)


def danger_button(parent, text, command=None, icon_name=None, width=140, height=40, **kw):
    return ctk.CTkButton(
        parent, text=text, command=command, width=width, height=height, corner_radius=8,
        fg_color=C["danger"], hover_color=C["danger_hover"], text_color="white",
        font=font(13, "bold"), image=icon(icon_name, "#FFFFFF", 18) if icon_name else None,
        compound="left", **kw)


def auto_wrap(label, container, reserved, minimum=140):
    """Keep `label` wrapped to the width of `container` minus `reserved` (unscaled px)."""
    def on_configure(event):
        scale = ctk.ScalingTracker.get_widget_scaling(container)
        avail = max(minimum, int(event.width / scale) - reserved)
        if abs(avail - label.cget("wraplength")) > 4:
            label.configure(wraplength=avail)
    container.bind("<Configure>", on_configure, add="+")


class Card(ctk.CTkFrame):
    def __init__(self, parent, **kw):
        kw.setdefault("fg_color", C["card"])
        kw.setdefault("corner_radius", 12)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", C["border"])
        super().__init__(parent, **kw)


class IconTile(ctk.CTkLabel):
    """Icon on a soft rounded square."""

    def __init__(self, parent, icon_name, color=None, bg=None, size=44, icon_size=22):
        super().__init__(parent, text="", width=size, height=size, corner_radius=10,
                         fg_color=bg or C["primary_soft"],
                         image=icon(icon_name, color or C["primary"], icon_size))


class PageHeader(ctk.CTkFrame):
    def __init__(self, parent, title, subtitle, right_widget_factory=None):
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=title, font=font(23, "bold"), text_color=C["text"],
                     anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(self, text=subtitle, font=font(13), text_color=C["text_muted"],
                     anchor="w").grid(row=1, column=0, sticky="w", pady=(2, 0))
        if right_widget_factory:
            right_widget_factory(self).grid(row=0, column=1, rowspan=2, sticky="e")


class SectionTitle(ctk.CTkFrame):
    def __init__(self, parent, text, icon_name=None, subtitle=None):
        super().__init__(parent, fg_color="transparent")
        col = 0
        if icon_name:
            IconTile(self, icon_name, size=34, icon_size=18).grid(row=0, column=0, rowspan=2,
                                                                  padx=(0, 12))
            col = 1
        ctk.CTkLabel(self, text=text, font=font(15, "bold"), text_color=C["text"],
                     anchor="w").grid(row=0, column=col, sticky="w")
        if subtitle:
            ctk.CTkLabel(self, text=subtitle, font=font(12), text_color=C["text_muted"],
                         anchor="w").grid(row=1, column=col, sticky="w")


class Field(ctk.CTkFrame):
    """Label + entry + inline error message."""

    def __init__(self, parent, label, placeholder="", required=True, width=260, show=None,
                 hint=None):
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        text = label + ("  *" if required else "")
        ctk.CTkLabel(self, text=text, font=font(12, "bold"), text_color=C["text"],
                     anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.entry = ctk.CTkEntry(
            self, placeholder_text=placeholder, width=width, height=40, corner_radius=8,
            border_width=1, border_color=C["border_strong"], fg_color=C["input_bg"],
            text_color=C["text"], placeholder_text_color=C["text_light"], font=font(13),
            show=show)
        self.entry.grid(row=1, column=0, sticky="ew")
        self.msg = ctk.CTkLabel(self, text=hint or "", font=font(11),
                                text_color=C["text_muted"], anchor="w", height=18)
        self.msg.grid(row=2, column=0, sticky="w", pady=(2, 0))
        self._hint = hint or ""
        self.entry.bind("<Key>", lambda e: self.clear_error(), add="+")

    def get(self):
        return self.entry.get()

    def set(self, value):
        self.entry.delete(0, "end")
        if value:
            self.entry.insert(0, value)

    def clear(self):
        self.entry.delete(0, "end")
        self.clear_error()
        # restore placeholder text when the entry does not have focus
        try:
            if self.focus_get() is not self.entry._entry:
                self.entry._activate_placeholder()
        except (KeyError, AttributeError, tk.TclError):
            pass

    def error(self, message):
        self.entry.configure(border_color=C["danger"], border_width=2)
        self.msg.configure(text=message, text_color=C["danger"])

    def clear_error(self):
        self.entry.configure(border_color=C["border_strong"], border_width=1)
        self.msg.configure(text=self._hint, text_color=C["text_muted"])

    def focus(self):
        self.entry.focus_set()


# ---------------------------------------------------------------------------
# Modal dialogs
# ---------------------------------------------------------------------------
_KIND_STYLE = {
    "info": ("info", C["primary"], C["primary_soft"]),
    "success": ("check_circle", C["success"], C["success_soft"]),
    "warning": ("alert", C["warning"], C["warning_soft"]),
    "error": ("error", C["danger"], C["danger_soft"]),
    "confirm": ("info", C["primary"], C["primary_soft"]),
    "danger": ("alert", C["danger"], C["danger_soft"]),
}


class Dialog(ctk.CTkToplevel):
    """Modal message dialog. `buttons` is a list of (text, value, style)."""

    def __init__(self, parent, title, message, kind="info", buttons=None, detail=None):
        super().__init__(parent)
        self.withdraw()
        self.result = None
        self.title(title)
        self.configure(fg_color=C["card"])
        self.resizable(False, False)
        set_window_icon(self)
        buttons = buttons or [("OK", True, "primary")]
        icon_name, color, soft = _KIND_STYLE.get(kind, _KIND_STYLE["info"])

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=(26, 10))
        IconTile(body, icon_name, color=color, bg=soft, size=48, icon_size=26).grid(
            row=0, column=0, rowspan=3, sticky="n", padx=(0, 18))
        ctk.CTkLabel(body, text=title, font=font(16, "bold"), text_color=C["text"],
                     anchor="w", justify="left").grid(row=0, column=1, sticky="w")
        ctk.CTkLabel(body, text=message, font=font(13), text_color=C["text"], anchor="w",
                     justify="left", wraplength=420).grid(row=1, column=1, sticky="w", pady=(6, 0))
        if detail:
            ctk.CTkLabel(body, text=detail, font=font(12), text_color=C["text_muted"],
                         anchor="w", justify="left", wraplength=420).grid(
                row=2, column=1, sticky="w", pady=(8, 0))

        bar = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0, height=64)
        bar.pack(fill="x", side="bottom")
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(side="right", padx=20, pady=14)
        first = None
        for text, value, style in reversed(buttons):
            maker = {"primary": primary_button, "danger": danger_button}.get(style, secondary_button)
            b = maker(inner, text, command=lambda v=value: self._close(v),
                      width=max(96, 12 + 8 * len(text)), height=36)
            b.pack(side="right", padx=(8, 0))
            if style in ("primary", "danger"):
                first = b
        self.bind("<Escape>", lambda e: self._close(None))
        if buttons[-1][2] == "primary":   # Enter = default action (never for destructive ones)
            self.bind("<Return>", lambda e: self._close(buttons[-1][1]))
        self.protocol("WM_DELETE_WINDOW", lambda: self._close(None))

        self.update_idletasks()
        top = parent.winfo_toplevel()
        w, h = max(self.winfo_reqwidth(), 460), self.winfo_reqheight()
        x = top.winfo_rootx() + (top.winfo_width() - w) // 2
        y = top.winfo_rooty() + max(40, (top.winfo_height() - h) // 3)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.transient(top)
        self.deiconify()
        self.lift()
        self.after(50, self._grab)
        if first is not None:
            self.after(80, first.focus_set)

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def _close(self, value):
        self.result = value
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def show(self):
        self.wait_window()
        return self.result


def _dialog(parent, kind, title, message, buttons, detail=None):
    if DIALOG_HOOK is not None:
        return DIALOG_HOOK(kind, title, message, buttons)
    return Dialog(parent, title, message, kind=kind, buttons=buttons, detail=detail).show()


def show_info(parent, title, message, detail=None):
    return _dialog(parent, "info", title, message, [("OK", True, "primary")], detail)


def show_success(parent, title, message, detail=None, buttons=None):
    return _dialog(parent, "success", title, message, buttons or [("OK", True, "primary")], detail)


def show_warning(parent, title, message, detail=None):
    return _dialog(parent, "warning", title, message, [("OK", True, "primary")], detail)


def show_error(parent, title, message, detail=None):
    return _dialog(parent, "error", title, message, [("OK", True, "primary")], detail)


def ask_confirm(parent, title, message, confirm_text="Yes", cancel_text="Cancel",
                danger=False, detail=None):
    kind = "danger" if danger else "confirm"
    buttons = [(cancel_text, False, "secondary"),
               (confirm_text, True, "danger" if danger else "primary")]
    return bool(_dialog(parent, kind, title, message, buttons, detail))


def ask_choice(parent, title, message, buttons, kind="confirm", detail=None):
    return _dialog(parent, kind, title, message, buttons, detail)


# ---------------------------------------------------------------------------
# Inline toast / banner
# ---------------------------------------------------------------------------
class Banner(ctk.CTkFrame):
    """A slim coloured message strip that hides itself after a few seconds."""

    def __init__(self, parent):
        super().__init__(parent, fg_color=C["success_soft"], corner_radius=10, height=44,
                         border_width=1, border_color=C["success_soft"])
        self._icon = ctk.CTkLabel(self, text="", width=24)
        self._icon.pack(side="left", padx=(14, 6), pady=10)
        self._text = ctk.CTkLabel(self, text="", font=font(13), anchor="w",
                                  text_color=C["success"])
        self._text.pack(side="left", fill="x", expand=True, pady=10)
        self._job = None
        self.last_message = ""

    def show(self, message, kind="success", seconds=6):
        icon_name, color, soft = _KIND_STYLE[kind]
        self.configure(fg_color=soft, border_color=soft)
        self._icon.configure(image=icon(icon_name, color, 20))
        self._text.configure(text=message, text_color=color)
        self.last_message = message
        self.grid()
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(seconds * 1000, self.hide)

    def hide(self):
        self._job = None
        self.grid_remove()


# ---------------------------------------------------------------------------
# Date picker
# ---------------------------------------------------------------------------
class DatePickerDialog(ctk.CTkToplevel):
    def __init__(self, parent, initial: date, max_date: date = None):
        super().__init__(parent)
        self.withdraw()
        self.title("Select date")
        self.configure(fg_color=C["card"])
        self.resizable(False, False)
        set_window_icon(self)
        self.result = None
        self.max_date = max_date
        self.sel = initial
        self.year, self.month = initial.year, initial.month

        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(16, 8))
        nav = dict(width=34, height=34, corner_radius=8, text="", fg_color="transparent",
                   hover_color=C["primary_soft"])
        ctk.CTkButton(head, image=icon("chevron_left", C["text"], 18),
                      command=lambda: self._shift(-1), **nav).pack(side="left")
        self.title_lbl = ctk.CTkLabel(head, text="", font=font(14, "bold"), text_color=C["text"])
        self.title_lbl.pack(side="left", expand=True)
        self.next_btn = ctk.CTkButton(head, image=icon("chevron_right", C["text"], 18),
                                      command=lambda: self._shift(1), **nav)
        self.next_btn.pack(side="right")

        grid = ctk.CTkFrame(self, fg_color="transparent")
        grid.pack(padx=16)
        for i, wd in enumerate(["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]):
            ctk.CTkLabel(grid, text=wd, width=38, font=font(11, "bold"),
                         text_color=C["text_muted"]).grid(row=0, column=i, pady=(0, 4))
        self.cells = []
        for r in range(6):
            for c in range(7):
                b = ctk.CTkButton(grid, text="", width=38, height=34, corner_radius=8,
                                  font=font(12), fg_color="transparent", text_color=C["text"],
                                  hover_color=C["primary_soft"])
                b.grid(row=r + 1, column=c, padx=1, pady=1)
                self.cells.append(b)

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(10, 16))
        secondary_button(foot, "Today", command=lambda: self._pick(date.today()), width=90,
                         height=34).pack(side="left")
        secondary_button(foot, "Cancel", command=self._cancel, width=90, height=34).pack(side="right")
        self.bind("<Escape>", lambda e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)
        self._render()

        self.update_idletasks()
        try:
            # open below the field, or above it when there is no room (taskbar / screen edge)
            w, h = self.winfo_reqwidth(), self.winfo_reqheight() + 40     # + title bar
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            px, py, ph = parent.winfo_rootx(), parent.winfo_rooty(), parent.winfo_height()
            x = min(max(4, px), sw - w - 8)
            below = py + ph + 6
            above = py - h - 6
            usable = sh - 56                                             # keep clear of the taskbar
            if below + h <= usable:
                y = below
            elif above >= 4:
                y = above
            else:
                y = max(4, (usable - h) // 2)
            self.geometry(f"+{int(x)}+{int(y)}")
        except tk.TclError:
            pass
        self.transient(parent.winfo_toplevel())
        self.deiconify()
        self.after(50, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def _shift(self, delta):
        m = self.month + delta
        self.year += (m - 1) // 12
        self.month = (m - 1) % 12 + 1
        self._render()

    def _render(self):
        self.title_lbl.configure(text=f"{calendar.month_name[self.month]} {self.year}")
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(self.year, self.month)
        days = [d for w in weeks for d in w]
        days += [None] * (42 - len(days))
        today = date.today()
        for btn, d in zip(self.cells, days):
            if d is None or d.month != self.month:
                btn.configure(text="", state="disabled", fg_color="transparent", border_width=0)
                continue
            disabled = self.max_date is not None and d > self.max_date
            selected = d == self.sel
            btn.configure(
                text=str(d.day), state="disabled" if disabled else "normal",
                fg_color=C["primary"] if selected else "transparent",
                text_color="white" if selected else (C["text_light"] if disabled else C["text"]),
                text_color_disabled=C["border_strong"],
                border_width=1 if (d == today and not selected) else 0,
                border_color=C["primary"],
                command=lambda d=d: self._pick(d))
        nxt_first = date(self.year + (self.month == 12), self.month % 12 + 1, 1)
        self.next_btn.configure(state="disabled" if self.max_date and nxt_first > self.max_date
                                else "normal")

    def _pick(self, d):
        self.result = d
        self._close()

    def _cancel(self):
        self.result = None
        self._close()

    def _close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def show(self):
        self.wait_window()
        return self.result


class DateField(Field):
    """Field with DD-MM-YYYY entry and a calendar button."""

    def __init__(self, parent, label, width=200, default_today=True, **kw):
        super().__init__(parent, label, placeholder="DD-MM-YYYY", width=width, **kw)
        self.default_today = default_today
        self.entry.grid_configure(columnspan=1)
        self.grid_columnconfigure(1, weight=0)
        self.cal_btn = ctk.CTkButton(
            self, text="", width=40, height=40, corner_radius=8, fg_color=C["primary_soft"],
            hover_color=C["row_select"], image=icon("calendar", C["primary"], 18),
            command=self.open_picker)
        self.cal_btn.grid(row=1, column=1, padx=(8, 0))
        self.msg.grid_configure(columnspan=2)
        self.set_today()

    def set_today(self):
        if self.default_today:
            self.set(date.today().strftime(config.DISPLAY_DATE_FORMAT))
        else:
            self.clear()
        self.clear_error()

    def open_picker(self):
        from core.database import parse_date, ValidationError
        try:
            current = parse_date(self.get())
        except ValidationError:
            current = date.today()
        picked = DatePickerDialog(self.entry, current, max_date=date.today()).show()
        if picked:
            self.set(picked.strftime(config.DISPLAY_DATE_FORMAT))
            self.clear_error()


# ---------------------------------------------------------------------------
# Auto-scrolling page container (fills the window; scrolls only on small screens)
# ---------------------------------------------------------------------------
class AutoScrollFrame(ctk.CTkFrame):
    def __init__(self, parent, bg=None):
        bg = bg or C["bg"]
        super().__init__(parent, fg_color=bg, corner_radius=0)
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.vsb = ctk.CTkScrollbar(self, orientation="vertical", command=self.canvas.yview,
                                    button_color=C["border_strong"],
                                    button_hover_color=C["text_light"])
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.body = ctk.CTkFrame(self.canvas, fg_color=bg, corner_radius=0)
        self.body.grid_rowconfigure(0, weight=1)
        self.body.grid_columnconfigure(0, weight=1)
        self._win = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self._scrolling = False
        self.canvas.bind("<Configure>", lambda e: self.relayout())
        self.canvas.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self.canvas.bind_all("<Button-4>", lambda e: self._wheel_units(e, -1), add="+")
        self.canvas.bind_all("<Button-5>", lambda e: self._wheel_units(e, 1), add="+")
        self._poll()

    def relayout(self):
        try:
            cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
            if cw <= 1 or ch <= 1:
                return
            need = self.body.winfo_reqheight()
            h = max(ch, need)
            self.canvas.itemconfigure(self._win, width=cw, height=h)
            self.canvas.configure(scrollregion=(0, 0, cw, h))
            scrolling = need > ch + 1
            if scrolling != self._scrolling:
                self._scrolling = scrolling
                if scrolling:
                    self.vsb.grid(row=0, column=1, sticky="ns")
                else:
                    self.vsb.grid_remove()
                    self.canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def _poll(self):
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        self.relayout()
        self.after(400, self._poll)

    def destroy(self):
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            try:
                self.canvas.unbind_all(seq)
            except tk.TclError:
                pass
        super().destroy()

    def scroll_top(self):
        self.canvas.yview_moveto(0)

    def _inside(self, event):
        w = event.widget
        if not isinstance(w, tk.Misc):
            return False
        if isinstance(w, ttk.Treeview):      # tables scroll themselves
            return False
        try:
            return str(w).startswith(str(self))
        except tk.TclError:
            return False

    def _on_wheel(self, event):
        if self._scrolling and self._inside(event):
            self.canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")

    def _wheel_units(self, event, step):
        if self._scrolling and self._inside(event):
            self.canvas.yview_scroll(step, "units")


# ---------------------------------------------------------------------------
# Data table (styled ttk.Treeview + CTk scrollbars)
# ---------------------------------------------------------------------------
_style_done = False


def _ensure_table_style(widget):
    global _style_done
    if _style_done:
        return
    scale = ctk.ScalingTracker.get_widget_scaling(widget)
    style = ttk.Style(widget)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("Amena.Treeview", background=C["card"], fieldbackground=C["card"],
                    foreground=C["text"], rowheight=int(36 * scale), borderwidth=0,
                    relief="flat", font=(config.FONT_FAMILY, 10))
    style.map("Amena.Treeview", background=[("selected", C["row_select"])],
              foreground=[("selected", C["text"])])
    style.configure("Amena.Treeview.Heading", background="#F2F4F8", foreground=C["text_muted"],
                    font=(config.FONT_FAMILY, 10, "bold"), relief="flat", borderwidth=0,
                    padding=(0, int(9 * scale)))
    style.map("Amena.Treeview.Heading", background=[("active", "#E8ECF3")])
    style.layout("Amena.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    _style_done = True


def _pad(value, anchor):
    text = "" if value is None else str(value)
    if anchor == "w":
        return "   " + text
    if anchor == "e":
        return text + "   "
    return text


class DataTable(ctk.CTkFrame):
    """columns: list of (key, heading, width, anchor, stretch)."""

    def __init__(self, parent, columns, height=10, empty_text="No records."):
        super().__init__(parent, fg_color=C["card"], corner_radius=0)
        _ensure_table_style(self)
        self.columns = columns
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        keys = [c[0] for c in columns]
        self.tree = ttk.Treeview(self, columns=keys, show="headings", height=height,
                                 style="Amena.Treeview", selectmode="browse")
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        for key, heading, width, anchor, stretch in columns:
            self.tree.heading(key, text=_pad(heading, anchor), anchor=anchor)
            self.tree.column(key, width=int(width * scale), minwidth=int(36 * scale),
                             anchor=anchor, stretch=False)
        self._fit_w = None
        self.tree.bind("<Configure>", self._fit_columns, add="+")
        self.tree.tag_configure("odd", background=C["card"])
        self.tree.tag_configure("even", background=C["row_alt"])
        self.tree.tag_configure("warn", background=C["row_warn"])
        self.tree.tag_configure("alert", background=C["row_alert"])
        self.tree.tag_configure("muted", foreground=C["text_light"])
        self.vsb = ctk.CTkScrollbar(self, orientation="vertical", command=self.tree.yview,
                                    button_color=C["border_strong"],
                                    button_hover_color=C["text_light"])
        self.tree.configure(yscrollcommand=self._yset)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.vsb.grid(row=0, column=1, sticky="ns")
        self.empty = ctk.CTkLabel(self, text=empty_text, font=font(13),
                                  text_color=C["text_muted"], fg_color=C["card"])
        self._rows = []

    def _yset(self, lo, hi):
        self.vsb.set(lo, hi)

    def _fit_columns(self, event=None):
        """Share the table width between the columns so nothing is cut off on the right."""
        avail = self.tree.winfo_width()
        if avail <= 50 or avail == self._fit_w:
            return
        self._fit_w = avail
        scale = ctk.ScalingTracker.get_widget_scaling(self)
        base = [(c[0], c[2] * scale, c[4]) for c in self.columns]
        fixed = sum(w for _, w, st in base if not st)
        stretch = sum(w for _, w, st in base if st)
        widths = {}
        room = avail - fixed
        if stretch and room >= len([1 for b in base if b[2]]) * 70 * scale:
            for k, w, st in base:
                widths[k] = w if not st else max(70 * scale, room * w / stretch)
        else:
            # not enough room: stretch columns at a minimum, fixed ones shrink a little
            min_st = 70 * scale
            n_st = len([1 for b in base if b[2]])
            room_fixed = avail - n_st * min_st
            f = min(1.0, max(0.72, room_fixed / fixed)) if fixed else 1.0
            for k, w, st in base:
                widths[k] = min_st if st else w * f
        used = sum(widths.values())
        last = base[-1][0]
        if used < avail:            # give rounding leftovers to the last column
            widths[last] += avail - used - 1
        for k, w in widths.items():
            self.tree.column(k, width=int(w))

    def set_rows(self, rows, ids=None, tags=None, keep_selection=False):
        sel = self.tree.selection() if keep_selection else ()
        self.tree.delete(*self.tree.get_children())
        self._rows = list(rows)
        for i, values in enumerate(self._rows):
            iid = str(ids[i]) if ids else None
            tag = tags[i] if tags and tags[i] else ("even" if i % 2 else "odd")
            self.tree.insert("", "end", iid=iid,
                             values=[_pad(v, c[3]) for v, c in zip(values, self.columns)],
                             tags=(tag,))
        if sel:
            keep = [x for x in sel if self.tree.exists(x)]
            if keep:
                self.tree.selection_set(keep)
                self.tree.see(keep[0])
        if self._rows:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.55, anchor="center")
        self.tree.yview_moveto(0)

    def set_empty_text(self, text):
        self.empty.configure(text=text)

    def row_count(self):
        return len(self.tree.get_children())

    def selected_id(self):
        sel = self.tree.selection()
        return sel[0] if sel else None

    def select_id(self, iid):
        iid = str(iid)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self.tree.see(iid)
            return True
        return False

    def on_double(self, fn):
        self.tree.bind("<Double-1>", lambda e: fn() if self.tree.identify_region(e.x, e.y) != "heading"
                       else None)
        self.tree.bind("<Return>", lambda e: fn())


# ---------------------------------------------------------------------------
# Extra building blocks (v2)
# ---------------------------------------------------------------------------
def open_path(path):
    """Open a file or folder with its default Windows program."""
    import logging
    import os
    import subprocess
    import sys
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        return True
    except OSError as exc:
        logging.getLogger("amenaExim").warning("Could not open %s: %s", path, exc)
        return False


def link_button(parent, text, command, icon_name=None, color=None, hover=None, width=90, **kw):
    color = color or C["primary"]
    return ctk.CTkButton(parent, text=text, width=width, height=32, corner_radius=6,
                         fg_color="transparent", hover_color=hover or C["primary_soft"],
                         text_color=color, font=font(12),
                         image=icon(icon_name, color, 15) if icon_name else None,
                         compound="left", command=command, **kw)


def combo(parent, values, width=140, command=None, editable=False, height=36):
    return ctk.CTkComboBox(parent, values=list(values), width=width, height=height,
                           corner_radius=8, border_width=1, border_color=C["border_strong"],
                           button_color="#E9EEF6", button_hover_color=C["row_select"],
                           fg_color=C["input_bg"], text_color=C["text"], font=font(13),
                           dropdown_font=font(13), dropdown_fg_color=C["card"],
                           dropdown_hover_color=C["primary_soft"], dropdown_text_color=C["text"],
                           state="normal" if editable else "readonly",
                           command=(lambda v: command()) if command else None)


def segmented(parent, values, command=None, height=36, width=None):
    seg = ctk.CTkSegmentedButton(
        parent, values=list(values), height=height, font=font(12), corner_radius=8,
        fg_color=C["bg"], selected_color=C["primary"], selected_hover_color=C["primary_hover"],
        unselected_color=C["bg"], unselected_hover_color=C["border"], text_color=C["text"],
        border_width=2, command=lambda v: (_style_seg(seg), command() if command else None))
    if width:
        seg.configure(width=width)
    seg.set(values[0])
    _style_seg(seg)
    seg.restyle = lambda: _style_seg(seg)
    return seg


def _style_seg(seg):
    current = seg.get()
    for value, btn in getattr(seg, "_buttons_dict", {}).items():
        sel = value == current
        btn.configure(text_color="#FFFFFF" if sel else C["text"],
                      font=font(12, "bold") if sel else font(12))


class ComboField(ctk.CTkFrame):
    """Label + editable combobox (type a new value or pick an earlier one) + message."""

    def __init__(self, parent, label, placeholder="", values=(), required=False, width=200,
                 hint=None):
        super().__init__(parent, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=label + ("  *" if required else ""), font=font(12, "bold"),
                     text_color=C["text"], anchor="w").grid(row=0, column=0, sticky="w", pady=(0, 4))
        self.box = combo(self, values, width=width, editable=True, height=40)
        self.box.grid(row=1, column=0, sticky="ew")
        self.entry = self.box._entry
        self._placeholder = placeholder
        self.msg = ctk.CTkLabel(self, text=hint or "", font=font(11), text_color=C["text_muted"],
                                anchor="w", height=18)
        self.msg.grid(row=2, column=0, sticky="w", pady=(2, 0))
        self._hint = hint or ""
        self.box.set("")
        self.entry.bind("<Key>", lambda e: self.clear_error(), add="+")

    def get(self):
        return self.box.get()

    def set(self, value):
        self.box.set(value or "")

    def clear(self):
        self.box.set("")
        self.clear_error()

    def set_values(self, values):
        self.box.configure(values=list(values) or [""])

    def error(self, message):
        self.box.configure(border_color=C["danger"], border_width=2)
        self.msg.configure(text=message, text_color=C["danger"])

    def clear_error(self):
        self.box.configure(border_color=C["border_strong"], border_width=1)
        self.msg.configure(text=self._hint, text_color=C["text_muted"])

    def focus(self):
        self.entry.focus_set()


class Pill(ctk.CTkLabel):
    STYLES = {
        "Paid": (C["success"], C["success_soft"]),
        "Partial": (C["warning"], C["warning_soft"]),
        "Pending": (C["danger"], C["danger_soft"]),
        "Delivered": (C["success"], C["success_soft"]),
        "Dispatched": (C["primary"], C["primary_soft"]),
        "Not Delivered": (C["text_muted"], C["bg"]),
    }

    def __init__(self, parent, text=""):
        super().__init__(parent, text="", font=font(12, "bold"), corner_radius=12, height=26)
        self.set(text)

    def set(self, text):
        fg, bg = self.STYLES.get(text, (C["text_muted"], C["bg"]))
        self.configure(text=f"  {text}  " if text else "", text_color=fg, fg_color=bg)


class Modal(ctk.CTkToplevel):
    """Base for larger modal windows (bill details, payments, attachments)."""

    def __init__(self, parent, title, width=560, height=None, resizable=False):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(fg_color=C["bg"])
        self.resizable(resizable, resizable)
        set_window_icon(self)
        self.result = None
        self._mw, self._mh = width, height
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())

    def present(self, modal=True):
        self.update_idletasks()
        top = self.master.winfo_toplevel()
        scale = ctk.ScalingTracker.get_window_scaling(self)
        w = self._mw
        h = self._mh or int(self.winfo_reqheight() / scale)
        sh = int(self.winfo_screenheight() / scale) - 64
        h = min(h, sh)
        x = top.winfo_rootx() + max(0, (top.winfo_width() - int(w * scale)) // 2)
        y = max(0, min(top.winfo_rooty() + max(10, (top.winfo_height() - int(h * scale)) // 3),
                       self.winfo_screenheight() - int((h + 40) * scale)))
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        self.transient(top)
        self.deiconify()
        self.lift()
        if modal:
            self.after(60, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def close(self, result=None):
        if result is not None:
            self.result = result
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()

    def show(self):
        self.present()
        self.wait_window()
        return self.result


def footer_bar(parent):
    bar = ctk.CTkFrame(parent, fg_color=C["card"], corner_radius=0, height=64, border_width=0)
    ctk.CTkFrame(bar, height=1, fg_color=C["border"]).pack(fill="x", side="top")
    return bar


def human_size(n):
    n = float(n or 0)
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
