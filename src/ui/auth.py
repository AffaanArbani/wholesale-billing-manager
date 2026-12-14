"""
amenaExim - login screen.

Credentials are the constants LOGIN_USERNAME / LOGIN_PASSWORD in config.py.
"""
import hmac

import customtkinter as ctk

from core import config
from ui.icons import icon, logo_image
from ui.widgets import C, font, primary_button


def check_credentials(username: str, password: str) -> bool:
    user_ok = hmac.compare_digest((username or "").strip().lower().encode(),
                                  config.LOGIN_USERNAME.strip().lower().encode())
    pass_ok = hmac.compare_digest((password or "").encode(), config.LOGIN_PASSWORD.encode())
    return user_ok and pass_ok


class LoginView(ctk.CTkFrame):
    def __init__(self, parent, on_success):
        super().__init__(parent, fg_color=C["bg"], corner_radius=0)
        self.on_success = on_success
        self.grid_columnconfigure(0, weight=5, uniform="login")
        self.grid_columnconfigure(1, weight=6, uniform="login")
        self.grid_rowconfigure(0, weight=1)
        self._build_brand_panel()
        self._build_form_panel()

    # -- left: brand ----------------------------------------------------------
    def _build_brand_panel(self):
        panel = ctk.CTkFrame(self, fg_color=C["primary_soft"], corner_radius=0)
        panel.grid(row=0, column=0, sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(0, weight=1)
        panel.grid_rowconfigure(2, weight=1)

        inner = ctk.CTkFrame(panel, fg_color="transparent")
        inner.grid(row=1, column=0, padx=56, sticky="w")
        ctk.CTkLabel(inner, text="", image=logo_image(72)).pack(anchor="w")
        ctk.CTkLabel(inner, text=config.APP_NAME, font=font(36, "bold"),
                     text_color=C["text"]).pack(anchor="w", pady=(22, 0))
        ctk.CTkLabel(inner, text=config.APP_SUBTITLE.upper(), font=font(12, "bold"),
                     text_color=C["primary"]).pack(anchor="w", pady=(2, 0))
        ctk.CTkLabel(inner, text="Bills, payments and udhaar for your\nwholesale business.",
                     font=font(15), text_color=C["text_muted"], justify="left").pack(
            anchor="w", pady=(26, 26))
        for line in ("Record bills, payments and pending udhaar",
                     "Customer history, sales charts and PDF bills",
                     "Excel export and automatic backups"):
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(anchor="w", pady=5)
            ctk.CTkLabel(row, text="", image=icon("check_circle", C["primary"], 18)).pack(side="left")
            ctk.CTkLabel(row, text=line, font=font(13), text_color=C["text"]).pack(
                side="left", padx=(10, 0))

        ctk.CTkLabel(panel, text=f"Works fully offline   •   Version {config.APP_VERSION}",
                     font=font(11), text_color=C["text_light"]).grid(row=3, column=0, padx=56,
                                                               pady=24, sticky="w")

    # -- right: form ----------------------------------------------------------
    def _build_form_panel(self):
        right = ctk.CTkFrame(self, fg_color=C["bg"], corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        card = ctk.CTkFrame(right, fg_color=C["card"], corner_radius=16, border_width=1,
                            border_color=C["border"])
        card.grid(row=0, column=0)
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(padx=44, pady=42)

        ctk.CTkLabel(body, text="Welcome back", font=font(26, "bold"),
                     text_color=C["text"]).pack(anchor="w")
        ctk.CTkLabel(body, text="Sign in to continue to amenaExim", font=font(13),
                     text_color=C["text_muted"]).pack(anchor="w", pady=(4, 26))

        ctk.CTkLabel(body, text="Username", font=font(12, "bold"),
                     text_color=C["text"]).pack(anchor="w", pady=(0, 6))
        self.user = ctk.CTkEntry(body, width=340, height=44, corner_radius=8,
                                 placeholder_text="Enter username", font=font(13),
                                 border_color=C["border_strong"], fg_color=C["input_bg"],
                                 text_color=C["text"], placeholder_text_color=C["text_light"])
        self.user.pack(anchor="w")

        ctk.CTkLabel(body, text="Password", font=font(12, "bold"),
                     text_color=C["text"]).pack(anchor="w", pady=(18, 6))
        pw_row = ctk.CTkFrame(body, fg_color="transparent")
        pw_row.pack(anchor="w")
        self.pw = ctk.CTkEntry(pw_row, width=340, height=44, corner_radius=8, show="•",
                               placeholder_text="Enter password", font=font(13),
                               border_color=C["border_strong"], fg_color=C["input_bg"],
                               text_color=C["text"], placeholder_text_color=C["text_light"])
        self.pw.pack(side="left")
        self.eye = ctk.CTkButton(pw_row, text="", width=34, height=34, corner_radius=6,
                                 fg_color=C["input_bg"], hover_color=C["primary_soft"],
                                 image=icon("eye", C["text_muted"], 18),
                                 command=self._toggle_pw, bg_color=C["input_bg"])
        self.eye.place(in_=self.pw, relx=1.0, x=-6, rely=0.5, anchor="e")
        self._pw_visible = False

        self.err = ctk.CTkLabel(body, text="", font=font(12), text_color=C["danger"],
                                anchor="w", height=22, image=None, compound="left")
        self.err.pack(anchor="w", fill="x", pady=(12, 0))

        self.btn = primary_button(body, "Sign In", command=self.attempt_login, width=340,
                                  height=46)
        self.btn.pack(anchor="w", pady=(10, 0))

        ctk.CTkLabel(body, text="Single-user offline login", font=font(11),
                     text_color=C["text_light"]).pack(pady=(18, 0))

        for w in (self.user, self.pw):
            w.bind("<Return>", lambda e: self.attempt_login())
            w.bind("<Key>", lambda e: self._clear_error(), add="+")
        self.after(150, self.user.focus_set)

    def _toggle_pw(self):
        self._pw_visible = not self._pw_visible
        self.pw.configure(show="" if self._pw_visible else "•")
        self.eye.configure(image=icon("eye", C["primary"] if self._pw_visible else C["text_muted"], 18))

    def _clear_error(self):
        if self.err.cget("text"):
            self.err.configure(text="", image=None)
            for w in (self.user, self.pw):
                w.configure(border_color=C["border_strong"], border_width=2)

    def show_error(self, msg):
        self.err.configure(text="  " + msg, image=icon("error", C["danger"], 16))
        for w in (self.user, self.pw):
            w.configure(border_color=C["danger"])

    def attempt_login(self, username=None, password=None):
        u = self.user.get() if username is None else username
        p = self.pw.get() if password is None else password
        if not u.strip() or not p:
            self.show_error("Please enter both username and password.")
            return False
        if check_credentials(u, p):
            self.on_success()
            return True
        self.show_error("Incorrect username or password. Please try again.")
        self.pw.delete(0, "end")
        self.pw.focus_set()
        return False
