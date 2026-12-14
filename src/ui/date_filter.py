"""
amenaExim - period (date) filter bar: All Time / Day / Month / Year / Date Range.
"""
import calendar
from datetime import date, timedelta

import customtkinter as ctk

from core import config
from core.database import ValidationError, parse_date
from ui.icons import icon
from ui.widgets import C, DatePickerDialog, font, primary_button

MODES = ["All Time", "Day", "Month", "Year", "Date Range"]
MONTHS = list(calendar.month_name)[1:]


class DateInput(ctk.CTkFrame):
    """Compact DD-MM-YYYY entry with a calendar button."""

    def __init__(self, parent, on_change=None, width=118):
        super().__init__(parent, fg_color="transparent")
        self.on_change = on_change
        self.entry = ctk.CTkEntry(self, width=width, height=36, corner_radius=8, border_width=1,
                                  border_color=C["border_strong"], fg_color=C["input_bg"],
                                  text_color=C["text"], font=font(13), placeholder_text="DD-MM-YYYY")
        self.entry.pack(side="left")
        ctk.CTkButton(self, text="", width=36, height=36, corner_radius=8,
                      fg_color=C["primary_soft"], hover_color=C["row_select"],
                      image=icon("calendar", C["primary"], 17), command=self.pick).pack(
            side="left", padx=(6, 0))
        self.entry.bind("<Return>", lambda e: self._changed())
        self.entry.bind("<FocusOut>", lambda e: self._changed(silent_if_same=True))
        self._last = None

    def get_date(self, mark=True):
        try:
            d = parse_date(self.entry.get())
            self.entry.configure(border_color=C["border_strong"])
            return d
        except ValidationError:
            if mark:
                self.entry.configure(border_color=C["danger"])
            return None

    def set_date(self, d):
        self.entry.delete(0, "end")
        self.entry.insert(0, d.strftime(config.DISPLAY_DATE_FORMAT))
        self.entry.configure(border_color=C["border_strong"])
        self._last = d

    def pick(self):
        current = self.get_date(mark=False) or date.today()
        picked = DatePickerDialog(self.entry, current, max_date=date.today()).show()
        if picked:
            self.set_date(picked)
            if self.on_change:
                self.on_change()

    def _changed(self, silent_if_same=False):
        d = self.get_date()
        if d is None:
            return
        if silent_if_same and d == self._last:
            return
        self._last = d
        if self.on_change:
            self.on_change()


def _arrow(parent, name, command):
    return ctk.CTkButton(parent, text="", width=36, height=36, corner_radius=8,
                         fg_color=C["card"], hover_color=C["primary_soft"], border_width=1,
                         border_color=C["border_strong"], image=icon(name, C["text"], 16),
                         command=command)


def _combo(parent, values, width, command):
    return ctk.CTkComboBox(parent, values=values, width=width, height=36, corner_radius=8,
                           border_width=1, border_color=C["border_strong"],
                           button_color="#E9EEF6", button_hover_color=C["row_select"],
                           fg_color=C["input_bg"], text_color=C["text"], font=font(13),
                           dropdown_font=font(13), dropdown_fg_color=C["card"],
                           dropdown_hover_color=C["primary_soft"], dropdown_text_color=C["text"],
                           state="readonly", command=lambda v: command())


class PeriodFilter(ctk.CTkFrame):
    """Calls on_change() whenever the selected period changes. Use .period()."""

    def __init__(self, parent, on_change, years_provider):
        super().__init__(parent, fg_color=C["card"], corner_radius=12, border_width=1,
                         border_color=C["border"])
        self.on_change = on_change
        self.years_provider = years_provider
        today = date.today()
        self.day = today
        self.month = today.month
        self.year = today.year
        self.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(self, text="", image=icon("calendar", C["primary"], 18)).grid(
            row=0, column=0, padx=(18, 8), pady=14)
        ctk.CTkLabel(self, text="Show", font=font(13, "bold"), text_color=C["text"]).grid(
            row=0, column=1, padx=(0, 10))
        self.seg = ctk.CTkSegmentedButton(
            self, values=MODES, command=lambda v: self._mode_changed(), height=36,
            font=font(12), corner_radius=8, fg_color=C["bg"], selected_color=C["primary"],
            selected_hover_color=C["primary_hover"], unselected_color=C["bg"],
            unselected_hover_color=C["border"], text_color=C["text"], border_width=2)
        self.seg.grid(row=0, column=2, padx=(0, 14), pady=12, sticky="w")
        self.seg.set("All Time")

        self.controls = ctk.CTkFrame(self, fg_color="transparent")
        self.controls.grid(row=1, column=0, columnspan=4, sticky="w", padx=18, pady=(0, 14))
        self.label = ctk.CTkLabel(self, text="", font=font(12), text_color=C["text_muted"])
        self.label.grid(row=0, column=3, sticky="e", padx=18)

        # --- Day ---
        self.f_day = ctk.CTkFrame(self.controls, fg_color="transparent")
        _arrow(self.f_day, "chevron_left", lambda: self._step_day(-1)).pack(side="left")
        self.day_input = DateInput(self.f_day, on_change=self._day_typed)
        self.day_input.pack(side="left", padx=6)
        self.day_next = _arrow(self.f_day, "chevron_right", lambda: self._step_day(1))
        self.day_next.pack(side="left")
        self._today_btn(self.f_day, "Today", self._go_today).pack(side="left", padx=(10, 0))

        # --- Month ---
        self.f_month = ctk.CTkFrame(self.controls, fg_color="transparent")
        _arrow(self.f_month, "chevron_left", lambda: self._step_month(-1)).pack(side="left")
        self.month_combo = _combo(self.f_month, MONTHS, 140, self._month_picked)
        self.month_combo.pack(side="left", padx=(6, 6))
        self.month_year_combo = _combo(self.f_month, [], 96, self._month_picked)
        self.month_year_combo.pack(side="left", padx=(0, 6))
        _arrow(self.f_month, "chevron_right", lambda: self._step_month(1)).pack(side="left")
        self._today_btn(self.f_month, "This Month", self._go_this_month).pack(side="left", padx=(10, 0))

        # --- Year ---
        self.f_year = ctk.CTkFrame(self.controls, fg_color="transparent")
        _arrow(self.f_year, "chevron_left", lambda: self._step_year(-1)).pack(side="left")
        self.year_combo = _combo(self.f_year, [], 96, self._year_picked)
        self.year_combo.pack(side="left", padx=6)
        _arrow(self.f_year, "chevron_right", lambda: self._step_year(1)).pack(side="left")
        self._today_btn(self.f_year, "This Year", self._go_this_year).pack(side="left", padx=(10, 0))

        # --- Range ---
        self.f_range = ctk.CTkFrame(self.controls, fg_color="transparent")
        ctk.CTkLabel(self.f_range, text="From", font=font(12), text_color=C["text_muted"]).pack(
            side="left", padx=(0, 6))
        self.from_input = DateInput(self.f_range)
        self.from_input.pack(side="left")
        ctk.CTkLabel(self.f_range, text="To", font=font(12), text_color=C["text_muted"]).pack(
            side="left", padx=(12, 6))
        self.to_input = DateInput(self.f_range)
        self.to_input.pack(side="left")
        primary_button(self.f_range, "Apply", command=self._range_apply, width=90,
                       height=36).pack(side="left", padx=(12, 0))
        self.range_err = ctk.CTkLabel(self.f_range, text="", font=font(12), text_color=C["danger"])
        self.range_err.pack(side="left", padx=(10, 0))
        self.from_input.set_date(today.replace(day=1))
        self.to_input.set_date(today)
        self.range = (today.replace(day=1), today)

        self._sync_widgets()
        self._show_controls()
        self._style_segments()

    # -- helpers --------------------------------------------------------------
    def _today_btn(self, parent, text, cmd):
        return ctk.CTkButton(parent, text=text, height=36, width=96, corner_radius=8,
                             fg_color="transparent", hover_color=C["primary_soft"],
                             text_color=C["primary"], font=font(12, "bold"), command=cmd)

    def mode(self):
        return self.seg.get()

    def refresh_years(self):
        years = [str(y) for y in self.years_provider()]
        if str(self.year) not in years:
            years = sorted(set(years) | {str(self.year)}, reverse=True)
        self.year_combo.configure(values=years)
        self.month_year_combo.configure(values=years)

    def _sync_widgets(self):
        self.refresh_years()
        self.day_input.set_date(self.day)
        self.month_combo.set(MONTHS[self.month - 1])
        self.month_year_combo.set(str(self.year))
        self.year_combo.set(str(self.year))
        self.day_next.configure(state="disabled" if self.day >= date.today() else "normal")

    def _show_controls(self):
        for f in (self.f_day, self.f_month, self.f_year, self.f_range):
            f.pack_forget()
        frame = {"Day": self.f_day, "Month": self.f_month, "Year": self.f_year,
                 "Date Range": self.f_range}.get(self.mode())
        if frame is None:
            self.controls.grid_remove()
        else:
            self.controls.grid()
            frame.pack(side="left")
        start, end, text = self.period()
        self.label.configure(text=f"Showing: {text}")

    def _style_segments(self):
        current = self.seg.get()
        for value, btn in getattr(self.seg, "_buttons_dict", {}).items():
            sel = value == current
            btn.configure(text_color="#FFFFFF" if sel else C["text"],
                          font=font(12, "bold") if sel else font(12))

    def _emit(self):
        self._style_segments()
        self._sync_widgets()
        self._show_controls()
        self.on_change()

    # -- events -----------------------------------------------------------------
    def _mode_changed(self):
        self.range_err.configure(text="")
        self._emit()

    def set_mode(self, mode):
        self.seg.set(mode)
        self._mode_changed()

    def _step_day(self, n):
        self.day = min(date.today(), self.day + timedelta(days=n))
        self._emit()

    def _day_typed(self):
        d = self.day_input.get_date()
        if d:
            self.day = d
            self._emit()

    def _go_today(self):
        self.day = date.today()
        self._emit()

    def _step_month(self, n):
        m = self.month - 1 + n
        self.year += m // 12
        self.month = m % 12 + 1
        self._emit()

    def _month_picked(self):
        self.month = MONTHS.index(self.month_combo.get()) + 1
        self.year = int(self.month_year_combo.get())
        self._emit()

    def _go_this_month(self):
        self.month, self.year = date.today().month, date.today().year
        self._emit()

    def _step_year(self, n):
        self.year += n
        self._emit()

    def _year_picked(self):
        self.year = int(self.year_combo.get())
        self._emit()

    def _go_this_year(self):
        self.year = date.today().year
        self._emit()

    def _range_apply(self):
        a, b = self.from_input.get_date(), self.to_input.get_date()
        if not a or not b:
            self.range_err.configure(text="Enter valid dates (DD-MM-YYYY).")
            return False
        if a > b:
            self.range_err.configure(text="“From” must be on or before “To”.")
            return False
        self.range_err.configure(text="")
        self.range = (a, b)
        self._emit()
        return True

    # programmatic setters (used by the self-test)
    def set_day(self, d):
        self.seg.set("Day")
        self.day = d
        self._emit()

    def set_month(self, year, month):
        self.seg.set("Month")
        self.year, self.month = year, month
        self._emit()

    def set_year(self, year):
        self.seg.set("Year")
        self.year = year
        self._emit()

    def set_range(self, a, b):
        self.seg.set("Date Range")
        self.from_input.set_date(a)
        self.to_input.set_date(b)
        return self._range_apply()

    # -- result -------------------------------------------------------------------
    def period(self):
        """(start, end, label) - start/end are dates or None for All Time."""
        m = self.mode()
        if m == "Day":
            return self.day, self.day, self.day.strftime("%A, %d %B %Y")
        if m == "Month":
            last = calendar.monthrange(self.year, self.month)[1]
            return (date(self.year, self.month, 1), date(self.year, self.month, last),
                    f"{MONTHS[self.month - 1]} {self.year}")
        if m == "Year":
            return date(self.year, 1, 1), date(self.year, 12, 31), f"Year {self.year}"
        if m == "Date Range":
            a, b = self.range
            return a, b, f"{a:%d-%m-%Y} to {b:%d-%m-%Y}"
        return None, None, "All time"
