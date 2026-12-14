"""
amenaExim - central configuration.

=====================================================================
 CHANGING THE LOGIN CREDENTIALS
 ------------------------------
 Edit the two constants LOGIN_USERNAME and LOGIN_PASSWORD below,
 then rebuild the application with build.bat.
=====================================================================
"""
import os
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# LOGIN CREDENTIALS  (change these, then rebuild with build.bat)
# ---------------------------------------------------------------------------
LOGIN_USERNAME = "admin"
LOGIN_PASSWORD = "Admin@123"

# ---------------------------------------------------------------------------
# Application identity
# ---------------------------------------------------------------------------
APP_NAME = "amenaExim"
APP_SUBTITLE = "Sales Manager"
APP_VERSION = "2.1.0"
WINDOW_TITLE = f"{APP_NAME} | {APP_SUBTITLE}"

# Currency shown in the app and in Excel exports.
CURRENCY_SYMBOL = "₹"          # Indian Rupee sign
INDIAN_DIGIT_GROUPING = True        # 1,25,000.00 instead of 125,000.00

# Dates are shown and typed as DD-MM-YYYY. They are stored as YYYY-MM-DD.
DISPLAY_DATE_FORMAT = "%d-%m-%Y"
DB_DATE_FORMAT = "%Y-%m-%d"

# Phone numbers: digits only after cleaning; allowed length range.
PHONE_MIN_DIGITS = 7
PHONE_MAX_DIGITS = 15

# Automatic safety copies of the database, made on start-up and on exit
# into the "Backups" folder inside the data folder. The newest N are kept.
AUTO_BACKUPS_TO_KEEP = 15

# Udhaar (pending balance) highlighting: rows turn soft yellow after
# PENDING_WARN_DAYS and soft red after PENDING_ALERT_DAYS (counted from bill date).
PENDING_WARN_DAYS = 15
PENDING_ALERT_DAYS = 30

# Challan / bill attachments (stored inside the database so backups include them).
MAX_ATTACHMENTS_PER_BILL = 5
MAX_ATTACHMENT_MB = 25
ATTACHMENT_TYPES = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff")

# Shop details printed on Rough Estimates and Final Bills.
# These are only the starting values: change them any time in the app
# (Export / Backup > Shop Details) - no rebuild needed.
DEFAULT_SHOP_NAME = "Aamena Exim"
DEFAULT_BILL_PAPER = "A5"          # "A4" or "A5" (A5 = memo-pad size)

# ---------------------------------------------------------------------------
# Storage locations
# ---------------------------------------------------------------------------
DB_FILENAME = "amenaExim.db"


def get_data_dir() -> Path:
    """Folder that holds the live database.

    Windows: %LOCALAPPDATA%\\amenaExim\\  (survives restarts and app updates,
    never inside the PyInstaller temporary folder).
    The AMENAEXIM_DATA_DIR environment variable overrides this (used by tests).
    """
    override = os.environ.get("AMENAEXIM_DATA_DIR")
    if override:
        base = Path(override)
    elif os.name == "nt":
        local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        base = Path(local) / APP_NAME
    else:  # development on Linux / macOS
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_db_path() -> Path:
    return get_data_dir() / DB_FILENAME


def get_auto_backup_dir() -> Path:
    """Automatic safety copies (start-up / exit / before restore / before upgrade)."""
    d = get_data_dir() / "Backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_legacy_auto_backup_dir() -> Path:
    """Folder used by v1.x for daily copies (kept, never deleted)."""
    return get_data_dir() / "auto_backups"


def get_bills_dir() -> Path:
    """Generated Rough Estimate / Final Bill PDFs."""
    d = get_data_dir() / "Bills"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_open_files_dir() -> Path:
    """Temporary copies of attachments opened for viewing (cleared on start-up)."""
    d = get_data_dir() / "open_files"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_log_path() -> Path:
    return get_data_dir() / "amenaExim.log"


def resource_path(relative: str) -> Path:
    """Path to a bundled read-only resource (works from source and from the EXE)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relative


# ---------------------------------------------------------------------------
# Design system
# ---------------------------------------------------------------------------
FONT_FAMILY = "Segoe UI"

COLORS = {
    # v2.1 light professional theme
    "navy": "#1E2A47",          # brand dark (logo tile, summary panels)
    "navy_hover": "#F1F4FA",    # sidebar hover (light sidebar)
    "navy_active": "#EAF0FE",   # sidebar active item
    "primary": "#2F5BD3",       # buttons / accents
    "primary_hover": "#2449B0",
    "primary_soft": "#EDF2FD",  # light accent background
    "bg": "#F5F7FB",            # app background
    "card": "#FFFFFF",
    "border": "#E5E9F1",
    "border_strong": "#D2D8E3",
    "text": "#141B2D",
    "text_muted": "#5D6678",
    "text_light": "#9AA3B5",
    "sidebar": "#FFFFFF",
    "sidebar_text": "#4A5468",
    "success": "#13784A",
    "success_soft": "#E7F5EE",
    "danger": "#C0392B",
    "danger_hover": "#A12E22",
    "danger_soft": "#FCEDEB",
    "warning": "#AD6200",
    "warning_soft": "#FFF4E3",
    "row_alt": "#FAFBFD",
    "row_select": "#E1E9FC",
    "input_bg": "#FFFFFF",
    "row_warn": "#FFF7DB",      # pending > PENDING_WARN_DAYS
    "row_alert": "#FDE6E4",     # pending > PENDING_ALERT_DAYS
    "chart_sales": "#2F5BD3",
    "chart_collected": "#1F9D63",
}
