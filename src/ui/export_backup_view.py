"""
amenaExim - Export / Backup view.
"""
import logging
import sqlite3
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk

from core import config
from core.backup import create_backup, default_backup_filename, restore_backup, safety_backup
from core.database import ValidationError, format_amount, validate_backup_file
from core.excel_export import default_export_filename, export_sales
from ui.widgets import (C, Card, DataTable, Field, IconTile, Modal, PageHeader, SectionTitle, ask_confirm,
                     auto_wrap, combo, danger_button, font, footer_bar, link_button, open_path,
                     primary_button, secondary_button, show_error, show_info, show_success)

log = logging.getLogger("amenaExim.data")


class OptionRow(Card):
    def __init__(self, parent, icon_name, title, text, button, color=None, soft=None):
        super().__init__(parent)
        self.grid_columnconfigure(1, weight=1)
        IconTile(self, icon_name, color=color, bg=soft, size=56, icon_size=28).grid(
            row=0, column=0, rowspan=2, padx=(24, 18), pady=22)
        ctk.CTkLabel(self, text=title, font=font(16, "bold"), text_color=C["text"],
                     anchor="w").grid(row=0, column=1, sticky="sw", pady=(22, 0))
        desc = ctk.CTkLabel(self, text=text, font=font(13), text_color=C["text_muted"], anchor="w",
                            justify="left", wraplength=560)
        desc.grid(row=1, column=1, sticky="nw", pady=(2, 22))
        auto_wrap(desc, self, reserved=24 + 56 + 18 + 190 + 48 + 10)
        button(self).grid(row=0, column=2, rowspan=2, padx=24)


class ExportBackupView(ctk.CTkFrame):
    def __init__(self, parent, app):
        super().__init__(parent, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)

        PageHeader(self, "Export & Backup",
                   "Export your records to Excel and keep safe copies of your data",
                   right_widget_factory=lambda p: secondary_button(
                       p, "Back to Dashboard", command=lambda: app.show("dashboard"),
                       icon_name="back", width=180)).grid(row=0, column=0, sticky="ew", pady=(0, 22))

        OptionRow(self, "sheet", "Export to Excel",
                  "Save every bill and item (buyer, payments, delivery) as an Excel "
                  "(.xlsx) file with filters and formatting. Your data is not changed.",
                  lambda p: primary_button(p, "Export to Excel", command=self.export_excel,
                                           icon_name="export", width=190),
                  color=C["success"], soft=C["success_soft"]).grid(row=1, column=0, sticky="ew")
        OptionRow(self, "database", "Back Up Database",
                  "Save a complete copy of your data to a folder, USB drive or external disk. "
                  "Do this regularly.",
                  lambda p: primary_button(p, "Create Backup", command=self.backup_db,
                                           icon_name="export", width=190)).grid(
            row=2, column=0, sticky="ew", pady=14)
        OptionRow(self, "restore", "Restore From Backup",
                  "Replace the current data with a previous backup file. A safety copy of "
                  "your current data is saved automatically first.",
                  lambda p: danger_button(p, "Restore Backup", command=self.restore_db,
                                          icon_name="upload", width=190),
                  color=C["danger"], soft=C["danger_soft"]).grid(row=3, column=0, sticky="ew")

        info = ctk.CTkFrame(self, fg_color=C["primary_soft"], corner_radius=12)
        info.grid(row=4, column=0, sticky="ew", pady=(22, 0))
        info.grid_columnconfigure(1, weight=1)
        IconTile(info, "info", bg=C["card"], size=40, icon_size=20).grid(
            row=0, column=0, rowspan=2, padx=(20, 14), pady=16)
        ctk.CTkLabel(info, text="Where your data is stored", font=font(13, "bold"),
                     text_color=C["text"], anchor="w").grid(row=0, column=1, sticky="sw", pady=(16, 0))
        self.loc_lbl = ctk.CTkLabel(info, text="", font=font(12), text_color=C["text_muted"],
                                    anchor="w", justify="left", wraplength=640)
        self.loc_lbl.grid(row=1, column=1, sticky="nw", pady=(2, 16))
        auto_wrap(self.loc_lbl, info, reserved=20 + 40 + 14 + 140 + 40 + 10)
        secondary_button(info, "Open Folder", icon_name="folder", width=140, height=36,
                         command=lambda: open_path(config.get_data_dir())).grid(
            row=0, column=2, rowspan=2, padx=20)

        lower = ctk.CTkFrame(self, fg_color="transparent")
        lower.grid(row=5, column=0, sticky="nsew", pady=(16, 0))
        lower.grid_columnconfigure(0, weight=2, uniform="lw")
        lower.grid_columnconfigure(1, weight=3, uniform="lw")
        self._build_settings(lower)
        self._build_recycle(lower)

        OptionRow(self, "trash", "Delete All Data (start fresh)",
                  "Remove every bill, item, payment, challan file, buyer and Recycle Bin entry. "
                  "Shop details are kept. A backup is saved automatically first, so it can be undone "
                  "with Restore. The phone app is cleared too at its next sync.",
                  lambda p: danger_button(p, "Delete All Data", command=self.delete_all_data,
                                          icon_name="trash", width=190),
                  color=C["danger"], soft=C["danger_soft"]).grid(row=6, column=0, sticky="ew", pady=(16, 0))

    # -- shop details --------------------------------------------------------
    def _build_settings(self, parent):
        card = Card(parent)
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        card.grid_columnconfigure((0, 1), weight=1)
        SectionTitle(card, "Shop Details", "settings", "Printed on the Final Bill PDF").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=20, pady=(18, 10))
        self.s_name = Field(card, "Shop Name", "Aamena Exim", width=120)
        self.s_name.grid(row=1, column=0, columnspan=2, sticky="ew", padx=20)
        self.s_addr = Field(card, "Address", "Street, city, PIN", required=False, width=120)
        self.s_addr.grid(row=2, column=0, columnspan=2, sticky="ew", padx=20)
        self.s_phone = Field(card, "Phone", "optional", required=False, width=100)
        self.s_phone.grid(row=3, column=0, sticky="ew", padx=(20, 6))
        self.s_gst = Field(card, "GSTIN", "optional", required=False, width=100)
        self.s_gst.grid(row=3, column=1, sticky="ew", padx=(6, 20))
        self.s_footer = Field(card, "Footer line (terms)", "e.g. Goods once sold will not be taken back.",
                              required=False, width=120)
        self.s_footer.grid(row=4, column=0, columnspan=2, sticky="ew", padx=20)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.grid(row=5, column=0, columnspan=2, sticky="ew", padx=20, pady=(2, 18))
        ctk.CTkLabel(row, text="Bill paper", font=font(12, "bold"), text_color=C["text"]).pack(side="left")
        self.s_paper = combo(row, ["A4", "A5"], width=80)
        self.s_paper.pack(side="left", padx=(8, 0))
        primary_button(row, "Save Details", command=self.save_settings, icon_name="check",
                       width=150, height=38).pack(side="right")
        self.s_saved = ctk.CTkLabel(row, text="", font=font(12), text_color=C["success"])
        self.s_saved.pack(side="right", padx=10)

    def load_settings(self):
        st = self.app.db.get_settings()
        self.s_name.set(st["shop_name"])
        self.s_addr.set(st["shop_address"])
        self.s_phone.set(st["shop_phone"])
        self.s_gst.set(st["shop_gstin"])
        self.s_footer.set(st["bill_footer"])
        self.s_paper.set(st["bill_paper"] or "A4")
        for f in (self.s_name, self.s_addr, self.s_phone, self.s_gst, self.s_footer):
            f.clear_error()

    def save_settings(self, values=None):
        values = values or {"shop_name": self.s_name.get(), "shop_address": self.s_addr.get(),
                            "shop_phone": self.s_phone.get(), "shop_gstin": self.s_gst.get(),
                            "bill_footer": self.s_footer.get(), "bill_paper": self.s_paper.get()}
        try:
            self.app.db.save_settings(values)
        except ValidationError as exc:
            (self.s_name if "name" in str(exc).lower() else self.s_addr).error(str(exc))
            return False
        except sqlite3.Error as exc:
            show_error(self, "Not saved", "Shop details could not be saved.", detail=str(exc))
            return False
        self.load_settings()
        self.s_saved.configure(text="Saved \u2713")
        self.after(3000, lambda: self.s_saved.configure(text=""))
        return True

    # -- recycle bin --------------------------------------------------------------
    def _build_recycle(self, parent):
        card = Card(parent)
        card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 10))
        SectionTitle(head, "Recycle Bin", "recycle",
                     "Deleted bills, items, payments and files").pack(side="left")
        primary_button(head, "Restore", command=self.restore_deleted, icon_name="restore",
                       width=120, height=36).pack(side="right")
        foot = ctk.CTkFrame(card, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 12))
        link_button(foot, "Delete forever", self.purge_deleted, "trash", width=130,
                    color=C["danger"], hover=C["danger_soft"]).pack(side="left")
        link_button(foot, "Empty Recycle Bin", self.empty_bin, "trash", width=160,
                    color=C["danger"], hover=C["danger_soft"]).pack(side="right")
        self.bin = DataTable(card, [
            ("when", "Deleted On", 150, "w", False),
            ("kind", "Type", 84, "w", False),
            ("what", "What", 260, "w", True),
        ], height=7, empty_text="Nothing has been deleted.")
        self.bin.grid(row=1, column=0, sticky="nsew", padx=1, pady=(0, 14))
        self.bin.on_double(self.restore_deleted)

    def load_bin(self):
        rows = self.app.db.list_deleted()
        self.bin_rows = rows
        from datetime import datetime as _dt

        def when(t):
            try:
                return _dt.strptime(t, "%Y-%m-%d %H:%M:%S").strftime("%d-%m-%Y %H:%M")
            except (TypeError, ValueError):
                return t or ""
        kinds = {"bill": "Bill", "item": "Item", "payment": "Payment", "attachment": "File"}
        self.bin.set_rows([(when(r["deleted_at"]), kinds.get(r["kind"], r["kind"]), r["summary"])
                           for r in rows], ids=[r["group_id"] for r in rows])

    def restore_deleted(self, group_id=None, confirmed=None):
        gid = group_id or self.bin.selected_id()
        if not gid:
            show_info(self, "Select an entry", "Click an entry in the Recycle Bin first.")
            return None
        row = next((r for r in self.bin_rows if r["group_id"] == int(gid)), None)
        if confirmed is None:
            confirmed = ask_confirm(self, "Restore?", f"Restore this deleted entry?\n\n{row['summary']}",
                                    confirm_text="Restore")
        if not confirmed:
            return None
        try:
            msg = self.app.db.restore_deleted(int(gid))
        except ValidationError as exc:
            show_error(self, "Could not restore", str(exc))
            return None
        except sqlite3.Error as exc:
            log.exception("restore deleted failed")
            show_error(self, "Could not restore", "The entry could not be restored.", detail=str(exc))
            return None
        self.app.data_changed()
        self.load_bin()
        show_success(self, "Restored", msg)
        return msg

    def purge_deleted(self, group_id=None, confirmed=None):
        gid = group_id or self.bin.selected_id()
        if not gid:
            show_info(self, "Select an entry", "Click an entry in the Recycle Bin first.")
            return False
        row = next((r for r in self.bin_rows if r["group_id"] == int(gid)), None)
        if confirmed is None:
            confirmed = ask_confirm(self, "Delete forever?",
                                    f"{row['summary'] if row else ''}\n\nIt can no longer be restored.",
                                    confirm_text="Delete forever", danger=True)
        if not confirmed:
            return False
        self.app.db.purge_deleted(int(gid))
        self.load_bin()
        return True

    def empty_bin(self, confirmed=None):
        if not self.bin_rows:
            show_info(self, "Recycle Bin is empty", "There is nothing to delete.")
            return 0
        if confirmed is None:
            confirmed = ask_confirm(self, "Empty the Recycle Bin?",
                                    f"Delete all {len(self.bin_rows):,} entries in the Recycle Bin for good?"
                                    "\n\nThey can no longer be restored.",
                                    confirm_text="Empty Recycle Bin", danger=True)
        if not confirmed:
            return 0
        n = self.app.db.empty_recycle_bin()
        self.load_bin()
        show_success(self, "Recycle Bin emptied", f"{n:,} entr{'y' if n == 1 else 'ies'} deleted for good.")
        return n

    def delete_all_data(self, typed=None):
        s = self.app.db.stats()
        if typed is None:
            typed = TypeToConfirm(self, s).show()
        if (typed or "").strip().upper() != "DELETE":
            return None
        try:
            safety = safety_backup(self.app.db, "PreDeleteAll")
        except (OSError, sqlite3.Error, ValidationError) as exc:
            log.exception("safety backup before delete-all failed")
            show_error(self, "Nothing was deleted",
                       "The automatic backup could not be saved, so your data was not deleted.",
                       detail=str(exc))
            return None
        try:
            self.app.db.delete_all_data()
        except sqlite3.Error as exc:
            log.exception("delete all failed")
            show_error(self, "Could not delete", "Your data could not be deleted.", detail=str(exc))
            return None
        log.info("All data deleted; backup at %s", safety)
        self.app.after_restore()
        self.on_show()
        show_success(self, "All data deleted",
                     "You are starting fresh. The phone app will be cleared at its next sync.",
                     detail=f"Backup of the deleted data (use Restore to bring it back):\n{safety}")
        return safety

    def on_show(self):
        s = self.app.db.stats()
        self.loc_lbl.configure(
            text=f"{self.app.db.path}\nCurrently {s['customers']:,} customers, {s['bills']:,} bills and "
                 f"{s['sales']:,} item entries. An automatic copy is saved in the \u201cBackups\u201d "
                 f"folder each time the app starts and closes (newest {config.AUTO_BACKUPS_TO_KEEP} kept).")
        self.load_settings()
        self.load_bin()

    # ------------------------------------------------------------------
    def export_excel(self, path=None):
        db = self.app.db
        if db.stats()["sales"] == 0:
            show_info(self, "Nothing to export", "There are no sales records to export yet.")
            return None
        if path is None:
            path = filedialog.asksaveasfilename(
                parent=self, title="Save Excel export", defaultextension=".xlsx",
                initialfile=default_export_filename(),
                filetypes=[("Excel workbook", "*.xlsx")])
            if not path:
                return None
        try:
            count = export_sales(db, path)
        except PermissionError:
            show_error(self, "File is in use",
                       "The file could not be saved. If it is open in Excel, close it and try again.")
            return None
        except (OSError, sqlite3.Error) as exc:
            log.exception("export failed")
            show_error(self, "Export failed", "The Excel file could not be created.", detail=str(exc))
            return None
        final = Path(path) if str(path).lower().endswith(".xlsx") else Path(path).with_suffix(".xlsx")
        choice = show_success(self, "Export complete",
                              f"{count:,} item records (and all bills) were exported to Excel.",
                              detail=str(final),
                              buttons=[("Close", False, "secondary"), ("Open File", True, "primary")])
        if choice:
            open_path(final)
        return final

    def backup_db(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(
                parent=self, title="Save database backup", defaultextension=".db",
                initialfile=default_backup_filename(),
                filetypes=[("amenaExim backup", "*.db")])
            if not path:
                return None
        try:
            dest = create_backup(self.app.db, path)
        except ValidationError as exc:
            show_error(self, "Backup failed", str(exc))
            return None
        except (OSError, sqlite3.Error) as exc:
            log.exception("backup failed")
            show_error(self, "Backup failed", "The backup could not be created.", detail=str(exc))
            return None
        s = self.app.db.stats()
        show_success(self, "Backup created",
                     f"Your data ({s['customers']:,} customers, {s['sales']:,} entries) was backed up.",
                     detail=str(dest))
        return dest

    def restore_db(self, path=None, confirmed=None):
        if path is None:
            path = filedialog.askopenfilename(
                parent=self, title="Choose a backup to restore",
                filetypes=[("amenaExim backup", "*.db"), ("All files", "*.*")])
            if not path:
                return None
        try:
            info = validate_backup_file(path)
        except ValidationError as exc:
            show_error(self, "Invalid backup file", str(exc),
                       detail="Your current data has not been changed.")
            return None
        cur = self.app.db.stats()
        if confirmed is None:
            confirmed = ask_confirm(
                self, "Replace current data?",
                f"The backup contains {info['customers']:,} customers and {info['sales']:,} item entries "
                f"({format_amount(info['total'])}).\n\nYour current data ({cur['customers']:,} "
                f"customers, {cur['sales']:,} entries) will be replaced.",
                confirm_text="Restore Backup", danger=True,
                detail="A safety copy of the current data will be saved automatically before restoring.\n"
                       "Sync the phone first: entries on the phone that have not synced yet will be cleared.")
        if not confirmed:
            return None
        try:
            result = restore_backup(self.app.db, path)
        except ValidationError as exc:
            show_error(self, "Restore failed", str(exc), detail="Your current data has not been changed.")
            return None
        except (OSError, sqlite3.Error) as exc:
            log.exception("restore failed")
            show_error(self, "Restore failed",
                       "The backup could not be restored. Your previous data is kept in the "
                       "safety copy folder.", detail=str(exc))
            return None
        self.app.after_restore()
        show_success(self, "Restore complete",
                     f"Data restored: {result['customers']:,} customers and {result['sales']:,} entries.",
                     detail=f"Safety copy of the previous data:\n{result['safety_copy']}")
        self.on_show()
        return result


class TypeToConfirm(Modal):
    """Asks the user to type DELETE before everything is removed."""

    def __init__(self, parent, stats):
        super().__init__(parent, "Delete all data", width=480)
        body = ctk.CTkFrame(self, fg_color=C["card"], corner_radius=0)
        body.pack(fill="both", expand=True)
        ctk.CTkLabel(body, text="Delete ALL data?", font=font(18, "bold"),
                     text_color=C["danger"]).pack(anchor="w", padx=24, pady=(20, 6))
        ctk.CTkLabel(body, text=f"This removes {stats['bills']:,} bills, {stats['sales']:,} items and all "
                                f"buyers, payments, challan files and the Recycle Bin.\n\nA backup is saved "
                                f"first, so you can undo it with Restore Backup.",
                     font=font(13), text_color=C["text_muted"], justify="left", anchor="w",
                     wraplength=420).pack(anchor="w", padx=24)
        self.f = Field(body, "Type DELETE to confirm", "DELETE", width=300)
        self.f.pack(fill="x", padx=24, pady=(14, 18))
        bar = footer_bar(self)
        bar.pack(fill="x", side="bottom")
        inner = ctk.CTkFrame(bar, fg_color="transparent")
        inner.pack(side="right", padx=20, pady=14)
        secondary_button(inner, "Cancel", command=self.close, width=100, height=38).pack(side="left")
        danger_button(inner, "Delete All Data", command=self._ok, icon_name="trash", width=170,
                      height=38).pack(side="left", padx=(10, 0))
        self.bind("<Return>", lambda e: self._ok())
        self.after(150, lambda: self.f.focus())

    def _ok(self):
        if self.f.get().strip().upper() != "DELETE":
            self.f.error("Type the word DELETE (in capitals) to confirm.")
            return
        self.close("DELETE")
