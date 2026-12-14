"""
amenaExim - Phone App page: the Wi-Fi sync server built into the laptop app.

While amenaExim is open on the laptop (it may be minimised), the phone app can
sync over the shop Wi-Fi. This page shows the one-time phone setup (QR code),
the laptop address, a switch to turn phone sync on/off, and recent activity.
"""
import logging

import customtkinter as ctk

from core import config
from ui.icons import icon
from ui.widgets import C, Card, IconTile, PageHeader, font, primary_button, secondary_button

log = logging.getLogger("amenaExim.phone")


class PhoneSync:
    """Owns the sync server for the running app."""

    def __init__(self, app):
        self.app = app
        self.server = None
        self.error = ""
        self._seen = 0

    @property
    def running(self):
        return self.server is not None

    def enabled(self):
        try:
            return self.app.db.get_settings().get("phone_sync", "on") != "off"
        except Exception:      # noqa: BLE001
            return True

    def start(self, https_port=None, setup_port=None):
        if self.server:
            return True
        from sync.sync_server import HTTPS_PORT, SETUP_PORT, SyncServer, port_free
        hp, sp = https_port or HTTPS_PORT, setup_port or SETUP_PORT
        if not (port_free(hp) and port_free(sp)):
            self.error = ("Phone sync could not start: another program is using it. If the old "
                          "“amenaExim Sync” window is open, close it and press Start.")
            log.warning(self.error)
            return False
        try:
            self.server = SyncServer(self.app.db.path, https_port=hp, setup_port=sp).start()
            self._seen = self.server.svc.changes
            self.error = ""
            log.info("Phone sync started")
            return True
        except Exception as exc:          # noqa: BLE001 - shown on the Phone page
            log.exception("Phone sync failed to start")
            self.server = None
            self.error = f"Phone sync could not start: {exc}"
            return False

    def stop(self):
        if self.server:
            try:
                self.server.stop()
            except Exception:             # noqa: BLE001
                log.exception("stopping phone sync")
            self.server = None
            log.info("Phone sync stopped")

    def poll(self):
        """Called every 2 s: refresh the screens when the phone changed something."""
        if self.server and self.server.svc.changes != self._seen:
            self._seen = self.server.svc.changes
            return True
        return False


class PhoneView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self._qr_url = None
        self._shown_events = -1
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        PageHeader(self, "Phone App", "Enter bills on your phone – they sync here over the shop Wi-Fi"
                   ).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 16))

        # status
        st = Card(self)
        st.grid(row=1, column=0, columnspan=2, sticky="ew")
        st.grid_columnconfigure(1, weight=1)
        self.st_tile = IconTile(st, "wifi", size=48, icon_size=24)
        self.st_tile.grid(row=0, column=0, rowspan=2, padx=(20, 14), pady=18)
        self.st_title = ctk.CTkLabel(st, text="", font=font(16, "bold"), text_color=C["text"], anchor="w")
        self.st_title.grid(row=0, column=1, sticky="sw", pady=(18, 0))
        self.st_text = ctk.CTkLabel(st, text="", font=font(12), text_color=C["text_muted"], anchor="w",
                                    justify="left", wraplength=640)
        self.st_text.grid(row=1, column=1, sticky="nw", pady=(0, 18))
        self.toggle_btn = primary_button(st, "Start", command=self.toggle, width=150)
        self.toggle_btn.grid(row=0, column=2, rowspan=2, padx=20)

        # setup
        setup = Card(self)
        setup.grid(row=2, column=0, sticky="nsew", pady=(14, 0), padx=(0, 7))
        setup.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(setup, text="First-time phone setup", font=font(15, "bold"),
                     text_color=C["text"]).grid(row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(16, 8))
        self.qr = ctk.CTkLabel(setup, text="", width=170, height=170, fg_color=C["bg"], corner_radius=10)
        self.qr.grid(row=1, column=0, rowspan=2, padx=(20, 14), pady=(0, 18), sticky="n")
        steps = ("1. Connect the phone to the same Wi-Fi as this laptop.\n"
                 "2. Scan this QR code with the phone camera\n    (or open the address below in Safari / Chrome).\n"
                 "3. Follow the steps on that page: install the certificate,\n    open amenaExim and Add to Home Screen.")
        ctk.CTkLabel(setup, text=steps, font=font(12), text_color=C["text"], justify="left",
                     anchor="w").grid(row=1, column=1, sticky="nw", padx=(0, 16))
        self.setup_url = ctk.CTkLabel(setup, text="", font=font(13, "bold"), text_color=C["primary"],
                                      anchor="w", justify="left")
        self.setup_url.grid(row=2, column=1, sticky="nw", padx=(0, 16), pady=(8, 18))

        # addresses + tips
        info = Card(self)
        info.grid(row=2, column=1, sticky="nsew", pady=(14, 0), padx=(7, 0))
        ctk.CTkLabel(info, text="Laptop address for the phone app", font=font(15, "bold"),
                     text_color=C["text"]).pack(anchor="w", padx=20, pady=(16, 2))
        ctk.CTkLabel(info, text="Only needed in the app's More › Laptop address if the laptop's Wi-Fi "
                                "address changes.", font=font(12), text_color=C["text_muted"],
                     wraplength=380, justify="left").pack(anchor="w", padx=20)
        self.app_urls = ctk.CTkLabel(info, text="", font=font(13, "bold"), text_color=C["primary"],
                                     justify="left", anchor="w")
        self.app_urls.pack(anchor="w", padx=20, pady=(8, 8))
        ctk.CTkLabel(info, text="Keep amenaExim open (you can minimise it) while the phone syncs.\n"
                                "Phone can't open the page? Windows Firewall is usually blocking it: "
                                "click the button below and choose Yes.",
                     font=font(12), text_color=C["text_muted"], wraplength=380,
                     justify="left").pack(anchor="w", padx=20, pady=(0, 8))
        secondary_button(info, "Allow through Windows Firewall", command=self.allow_firewall,
                         icon_name="check", width=260, height=36).pack(anchor="w", padx=20, pady=(0, 16))

        # activity
        act = Card(self)
        act.grid(row=3, column=0, columnspan=2, sticky="nsew", pady=(14, 0))
        head = ctk.CTkFrame(act, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(14, 6))
        ctk.CTkLabel(head, text="Recent phone activity", font=font(15, "bold"),
                     text_color=C["text"]).pack(side="left")
        self.last_lbl = ctk.CTkLabel(head, text="", font=font(12), text_color=C["text_muted"])
        self.last_lbl.pack(side="right")
        self.log_box = ctk.CTkTextbox(act, font=font(12), fg_color=C["bg"], text_color=C["text"],
                                      corner_radius=8, height=170, wrap="word")
        self.log_box.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.log_box.configure(state="disabled")

    # ------------------------------------------------------------------
    def on_show(self):
        self.refresh()

    def toggle(self):
        ps = self.app.phone
        if ps.running:
            ps.stop()
            self.app.db.save_settings({"phone_sync": "off"})
        else:
            self.app.db.save_settings({"phone_sync": "on"})
            ps.start()
        self.refresh()

    def refresh(self):
        ps = self.app.phone
        if ps.running:
            self.st_tile.configure(image=icon("wifi", C["success"], 24), fg_color=C["success_soft"])
            self.st_title.configure(text="Phone sync is ON")
            self.st_text.configure(text="The phone can sync whenever it is on the same Wi-Fi and amenaExim "
                                        "is open on this laptop.")
            self.toggle_btn.configure(text="Turn Off", fg_color=C["card"], text_color=C["text"],
                                      hover_color=C["danger_soft"], border_width=1,
                                      border_color=C["border_strong"])
            setup = ps.server.setup_urls
            apps = ps.server.app_urls
            if setup:
                txt = setup[0]
                others = [u for u in setup[1:] if ".local" not in u][:3]
                if others:
                    txt += "\nIf that doesn't open on the phone, try:\n" + "\n".join(others)
            else:
                txt = "No Wi-Fi network found – connect the laptop to Wi-Fi and press Turn Off / Start."
            self.setup_url.configure(text=txt)
            self.app_urls.configure(text="\n".join(apps[:3]))
            if setup and setup[0] != self._qr_url:
                self._make_qr(setup[0])
        else:
            self.st_tile.configure(image=icon("wifi", C["text_muted"], 24), fg_color=C["bg"])
            self.st_title.configure(text="Phone sync is OFF")
            self.st_text.configure(text=ps.error or "Turn it on to let the phone app send and receive bills.")
            self.toggle_btn.configure(text="Start", fg_color=C["primary"], text_color="white",
                                      hover_color=C["primary_hover"], border_width=0)
            self.setup_url.configure(text="(start phone sync to see the address)")
            self.app_urls.configure(text="–")
        self._refresh_log()

    def allow_firewall(self):
        """Add an inbound Windows Firewall rule for the phone ports (Windows asks for permission)."""
        import sys
        from ui.widgets import show_error, show_info
        if sys.platform != "win32":
            show_info(self, "Windows only", "This button is for Windows laptops.")
            return False
        from sync.sync_server import HTTPS_PORT, SETUP_PORT
        name = f"{config.APP_NAME} phone sync"
        ports = f"{HTTPS_PORT},{SETUP_PORT}"
        args = (f'/c netsh advfirewall firewall delete rule name="{name}" >nul 2>&1 & '
                f'netsh advfirewall firewall add rule name="{name}" dir=in action=allow protocol=TCP '
                f'localport={ports} profile=any')
        try:
            import ctypes
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "cmd.exe", args, None, 0)
        except Exception as exc:                # noqa: BLE001
            log.exception("firewall rule failed")
            show_error(self, "Could not change the firewall", str(exc))
            return False
        if rc <= 32:
            show_error(self, "Firewall not changed",
                       "Windows did not allow the change (Yes was not clicked, or this account is not "
                       "an administrator). You can also allow it manually: Start › \u201cAllow an app through "
                       "Windows Firewall\u201d › tick amenaExim for Private and Public.")
            return False
        show_info(self, "Firewall updated",
                  f"The phone can now reach this laptop on ports {ports}. Try opening the setup page "
                  "on the phone again.")
        return True

    def _make_qr(self, url):
        try:
            import qrcode
            img = qrcode.make(url, box_size=6, border=2).get_image().convert("RGB")
            self._qr_img = ctk.CTkImage(light_image=img, size=(170, 170))
            self.qr.configure(image=self._qr_img)
            self._qr_url = url
        except Exception:                 # noqa: BLE001 - QR is optional
            log.exception("QR failed")

    def _refresh_log(self):
        ps = self.app.phone
        ev = ps.server.svc.events if ps.running else []
        last = ps.server.svc.last_phone_sync if ps.running else None
        self.last_lbl.configure(text=f"Phone last synced: {last:%d-%m-%Y %H:%M}" if last else
                                "Phone has not synced since amenaExim was opened")
        if len(ev) == self._shown_events:
            return
        self._shown_events = len(ev)
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        if not ev:
            self.log_box.insert("end", "Nothing yet.")
        for when, text in reversed(ev[-100:]):
            self.log_box.insert("end", f"{when:%d-%m %H:%M}   {text}\n")
        self.log_box.configure(state="disabled")
