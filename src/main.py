"""
amenaExim | Sales Manager
Offline customer-wise sales history for a wholesale shop.

Run from source:   python main.py
"""
import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler

# --- self-test mode must redirect the data folder before anything touches it ---
_SELFTEST_DIR = None
if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
    _SELFTEST_DIR = os.path.abspath(sys.argv[2])
    os.makedirs(_SELFTEST_DIR, exist_ok=True)
    os.environ["AMENAEXIM_DATA_DIR"] = os.path.join(_SELFTEST_DIR, "data")

import customtkinter as ctk  # noqa: E402

from core import config  # noqa: E402
from ui.widgets import C, font, set_window_icon, show_error  # noqa: E402

log = logging.getLogger("amenaExim")


def setup_logging():
    try:
        handler = RotatingFileHandler(config.get_log_path(), maxBytes=1_000_000, backupCount=3,
                                      encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


NAV_ITEMS = [
    ("dashboard", "Dashboard", "dashboard"),
    ("sales", "New Bill", "add"),
    ("bills", "Bills & Udhaar", "receipt"),
    ("search", "Customer History", "search"),
    ("reports", "Sales Charts", "chart"),
    ("phone", "Phone App", "phone"),
    ("data", "Export / Backup", "export"),
]


class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("light")
        super().__init__(fg_color=C["bg"])
        self.title(config.WINDOW_TITLE)
        set_window_icon(self)
        self.protocol("WM_DELETE_WINDOW", self.on_window_close)
        self.db = None
        self.views = {}
        self.current = None
        self.shell = None
        self.login = None
        self._place_window()
        self._open_database()
        from ui.phone_view import PhoneSync
        self.phone = PhoneSync(self)
        self._poll_started = False
        self.show_login()

    # -- window ------------------------------------------------------------
    def _place_window(self):
        scale = ctk.ScalingTracker.get_window_scaling(self)
        sw, sh = self.winfo_screenwidth() / scale, self.winfo_screenheight() / scale
        w, h = int(min(1320, sw - 60)), int(min(840, sh - 90))
        self.minsize(min(940, int(sw - 40)), min(540, int(sh - 80)))
        x, y = int((sw - w) / 2 * scale), int(max(0, (sh - h) / 2 - 20) * scale)
        self.geometry(f"{w}x{h}+{x}+{y}")
        if sh < 760 and sys.platform.startswith("win"):
            self.after(100, lambda: self.state("zoomed"))

    def _open_database(self):
        from core.database import Database
        from core.backup import auto_backup, clear_open_files
        try:
            self.db = Database()
        except Exception as exc:  # cannot continue without a database
            log.exception("Could not open database")
            self.withdraw()
            show_error(self, "Cannot open database",
                       "amenaExim could not open or create its database.",
                       detail=f"{config.get_db_path()}\n\n{exc}")
            self.destroy()
            sys.exit(1)
        try:
            auto_backup(self.db, "Startup")
        except Exception:
            log.exception("Start-up safety backup failed (continuing)")
        try:
            clear_open_files()
        except Exception:
            log.exception("Could not clear old opened files")

    def report_callback_exception(self, exc, val, tb):
        log.error("Unhandled error:\n%s", "".join(traceback.format_exception(exc, val, tb)))
        try:
            show_error(self, "Something went wrong",
                       "An unexpected error occurred. Your saved data is safe.",
                       detail=f"{exc.__name__}: {val}\nDetails were written to {config.get_log_path()}")
        except Exception:
            pass

    # -- login / logout ------------------------------------------------------
    def show_login(self):
        from ui.auth import LoginView
        if self.shell is not None:
            self.shell.destroy()
            self.shell, self.views, self.current = None, {}, None
        self.login = LoginView(self, on_success=self.on_login)
        self.login.pack(fill="both", expand=True)

    def on_login(self):
        log.info("Login successful")
        self.login.destroy()
        self.login = None
        self._build_shell()
        self.show("dashboard")
        if not _SELFTEST_DIR and not self.phone.running and self.phone.enabled():
            self.after(300, self.phone.start)
        if not self._poll_started:
            self._poll_started = True
            self.after(2000, self._poll_phone)
        if getattr(self.db, "migrated_bills", 0) and not _SELFTEST_DIR:
            self.after(400, self._upgrade_notice)

    def _poll_phone(self):
        """Refresh what is on screen when the phone sent changes."""
        try:
            changed = self.phone.poll()
            if self.shell is not None:
                if changed:
                    self.data_changed()
                if self.current == "phone":
                    self.views["phone"].refresh()
        except Exception:                 # noqa: BLE001 - never stop polling
            log.exception("phone poll")
        self.after(2000, self._poll_phone)

    def _upgrade_notice(self):
        from ui.widgets import show_info
        n = self.db.migrated_bills
        self.db.migrated_bills = 0
        show_info(self, "Welcome to amenaExim 2.0",
                  f"Your earlier sales were grouped into {n} bill{'s' if n != 1 else ''} "
                  "(items saved together became one bill). Because the earlier version did not "
                  "record payments or delivery, these bills are marked Paid and Delivered.",
                  detail="If any of them still has money pending, open it from Bills & Udhaar and "
                         "delete the \u201cOpening entry\u201d payment. A safety copy of your old "
                         "data was saved in the Backups folder.")

    def _unsaved_note(self):
        sales = self.views.get("sales")
        if sales is not None and sales.has_unsaved_items():
            return ("Items on the Add Sales Record screen have NOT been saved yet "
                    "and will be lost.")
        return None

    def logout(self):
        from ui.widgets import ask_confirm
        note = self._unsaved_note()
        if ask_confirm(self, "Log out?", note or "You will return to the login screen.",
                       confirm_text="Log Out", danger=bool(note)):
            self.show_login()

    def exit_app(self):
        try:
            try:
                self.phone.stop()
            except Exception:             # noqa: BLE001
                log.exception("phone stop")
            if self.db:
                if not _SELFTEST_DIR:
                    try:
                        from core.backup import auto_backup
                        auto_backup(self.db, "Exit")
                    except Exception:
                        log.exception("Exit safety backup failed")
                self.db.close()
        finally:
            self.destroy()

    def on_window_close(self):
        if self.shell is not None and self._unsaved_note():
            self.confirm_exit()
        else:
            self.exit_app()

    def confirm_exit(self):
        from ui.widgets import ask_confirm
        note = self._unsaved_note()
        if ask_confirm(self, "Exit amenaExim?", note or "All records are already saved.",
                       confirm_text="Exit", danger=bool(note)):
            self.exit_app()

    # -- main shell ------------------------------------------------------------
    def _build_shell(self):
        from ui.icons import icon, logo_image
        from ui.dashboard import DashboardView
        from ui.sales import SalesView
        from ui.customer_search import CustomerSearchView
        from ui.export_backup_view import ExportBackupView
        from ui.bills_view import BillsView
        from ui.reports_view import ReportsView
        from ui.phone_view import PhoneView

        self.shell = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        self.shell.pack(fill="both", expand=True)
        self.shell.grid_columnconfigure(1, weight=1)
        self.shell.grid_rowconfigure(0, weight=1)

        side = ctk.CTkFrame(self.shell, fg_color=C["sidebar"], corner_radius=0, width=240)
        side.grid(row=0, column=0, sticky="nsew")
        side.grid_propagate(False)
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(3, weight=1)

        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=20, pady=(24, 26))
        ctk.CTkLabel(brand, text="", image=logo_image(40)).pack(side="left")
        txt = ctk.CTkFrame(brand, fg_color="transparent")
        txt.pack(side="left", padx=(12, 0))
        ctk.CTkLabel(txt, text=config.APP_NAME, font=font(18, "bold"), text_color=C["text"],
                     height=22).pack(anchor="w")
        ctk.CTkLabel(txt, text=config.APP_SUBTITLE, font=font(11), text_color=C["text_muted"],
                     height=16).pack(anchor="w")
        # thin divider between sidebar and content
        ctk.CTkFrame(self.shell, width=1, fg_color=C["border"], corner_radius=0).grid(
            row=0, column=0, sticky="nse")

        ctk.CTkLabel(side, text="MENU", font=font(10, "bold"), text_color=C["text_light"],
                     anchor="w").grid(row=1, column=0, sticky="w", padx=26, pady=(0, 6))
        nav = ctk.CTkFrame(side, fg_color="transparent")
        nav.grid(row=2, column=0, sticky="ew", padx=14)
        self.nav_buttons = {}
        for key, label, icon_name in NAV_ITEMS:
            b = ctk.CTkButton(
                nav, text="   " + label, anchor="w", height=44, corner_radius=8,
                fg_color="transparent", hover_color=C["navy_hover"], text_color=C["sidebar_text"],
                font=font(13), image=icon(icon_name, C["sidebar_text"], 19), compound="left",
                command=lambda k=key: self.show(k))
            b.pack(fill="x", pady=2)
            self.nav_buttons[key] = (b, icon_name)

        bottom = ctk.CTkFrame(side, fg_color="transparent")
        bottom.grid(row=4, column=0, sticky="ew", padx=14, pady=(0, 18))
        ctk.CTkFrame(bottom, height=1, fg_color=C["border"]).pack(fill="x", padx=8, pady=(0, 10))
        for label, icon_name, cmd in (("Logout", "logout", self.logout),
                                      ("Exit", "power", self.confirm_exit)):
            ctk.CTkButton(bottom, text="   " + label, anchor="w", height=40, corner_radius=8,
                          fg_color="transparent", hover_color=C["navy_hover"],
                          text_color=C["sidebar_text"], font=font(13),
                          image=icon(icon_name, C["sidebar_text"], 18), compound="left",
                          command=cmd).pack(fill="x", pady=1)
        ctk.CTkLabel(bottom, text=f"Offline • v{config.APP_VERSION}", font=font(10),
                     text_color=C["text_light"]).pack(anchor="w", padx=12, pady=(8, 0))

        from ui.widgets import AutoScrollFrame
        self.scroller = AutoScrollFrame(self.shell)
        self.scroller.grid(row=0, column=1, sticky="nsew")
        content = self.scroller.body
        self.content = content
        self.views = {
            "dashboard": DashboardView(content, self),
            "sales": SalesView(content, self),
            "bills": BillsView(content, self),
            "search": CustomerSearchView(content, self),
            "reports": ReportsView(content, self),
            "phone": PhoneView(content, self),
            "data": ExportBackupView(content, self),
        }

    def show(self, key):
        from ui.icons import icon
        if self.current == key:
            self.views[key].on_show()
            return
        for k, (b, icon_name) in self.nav_buttons.items():
            active = k == key
            b.configure(fg_color=C["navy_active"] if active else "transparent",
                        text_color=C["primary"] if active else C["sidebar_text"],
                        font=font(13, "bold") if active else font(13),
                        image=icon(icon_name, C["primary"] if active else C["sidebar_text"], 19))
        if self.current:
            self.views[self.current].grid_remove()
        view = self.views[key]
        view.grid(row=0, column=0, sticky="nsew", padx=30, pady=(26, 24))
        self.current = key
        view.on_show()
        self.scroller.scroll_top()
        self.scroller.relayout()

    def refresh_stats(self):
        if "dashboard" in self.views:
            self.views["dashboard"].refresh()

    def data_changed(self):
        """Something was saved / edited / deleted: refresh what is on screen."""
        self.refresh_stats()
        if self.current and self.current not in ("dashboard", "sales", "phone"):
            try:
                self.views[self.current].on_show()
            except Exception:
                log.exception("refresh after change failed")

    def after_restore(self):
        self.refresh_stats()
        if "bills" in self.views:
            self.views["bills"].refresh()
        if "search" in self.views:
            self.views["search"].reset_after_restore()
        if "sales" in self.views:
            self.views["sales"].clear_all()


def main():
    setup_logging()
    log.info("Starting %s %s (data folder: %s)", config.APP_NAME, config.APP_VERSION,
             config.get_data_dir())
    app = App()
    if _SELFTEST_DIR:
        import selftest
        selftest.attach(app, _SELFTEST_DIR)
    app.mainloop()


if __name__ == "__main__":
    main()
