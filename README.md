# Wholesale Billing Manager

> **Note:** This is a vibe-coded project. It was built by describing the requirements to an AI assistant (Claude), then testing and refining the result, rather than writing the code by hand.

Offline sales, udhaar (pending balance) and billing app for a wholesale business.
It has a **Windows desktop app**, plus a **phone app (iPhone / Android)** that works offline and syncs with the laptop over the shop Wi-Fi.

No internet, cloud, database server or Python is needed on the shop laptop. You extract the ZIP and double-click the `.exe`.

| Laptop – Dashboard | Laptop – Bills & Udhaar |
|---|---|
| ![Dashboard](docs/screenshots/laptop_dashboard.png) | ![Bills & Udhaar](docs/screenshots/laptop_bills_udhaar.png) |

| Phone – Home | Phone – New Bill | Phone – Bill | Memo PDF |
|---|---|---|---|
| ![](docs/screenshots/phone_home.png) | ![](docs/screenshots/phone_new_bill.png) | ![](docs/screenshots/phone_bill.png) | ![](docs/screenshots/memo_pdf.png) |

---

## Features

**Laptop (Windows)**
- **New Bill:** one save is one bill. The buyer's phone is optional; without it, the same name means the same buyer. A bill has items (qty × rate), the amount received now, delivery status, challan no., dispatch date and up to 5 challan PDFs or photos.
- **Bills & Udhaar:** date filters (day, month, year, from–to), Paid / Partial / Pending and delivery filters, and search. A live totals bar shows sales, collected and pending. A "Pending for X days" column turns yellow after 15 days and red after 30. You can sort by oldest pending first and export to Excel or CSV.
- **Bill window:** edit details and items, record follow-up payments, attach or open challan files, print a **Rough Estimate (MEMO)** or **Final Bill** PDF in the memo-pad design, or delete the bill. Deleted entries go to the **Recycle Bin** and can be restored.
- **Customer History:** search by name or phone to see every bill and the totals, paid and pending amounts. You can edit a buyer's name or add a phone later.
- **Sales Charts:** weekly or monthly sales compared with the amount collected.
- **Phone App page:** the built-in Wi-Fi sync server, with a setup QR code, the laptop address, an on/off switch and an activity log.
- **Backups:** automatic backups on start and exit (the newest 15 are kept), plus manual backup and validated restore. Old v1.x and v2.0 backups are upgraded automatically.

**Phone (iPhone / Android, Home Screen web app)**
- Works fully offline and keeps its own copy of the data.
- New bill with camera challan photos, payments, edits and deletes, delivery updates, customer search, charts and a WhatsApp summary.
- Changes are queued and synced **exactly once** when the phone is back on the shop Wi-Fi with the app open on the laptop. Any change the laptop refuses is shown to the user with the reason.

---

## For shop users

1. Download the latest ZIP from the [Releases](../../releases) page.
2. Extract it and double-click the **`.exe`** inside. Log in with `admin` / `Admin@123` (see [Changing the login](#changing-the-login)).
3. To set up a phone, see [`docs/README_Phone_Setup.txt`](docs/README_Phone_Setup.txt).

The data is stored in the Windows `%LOCALAPPDATA%` folder (outside the program folder), so updating the program never touches it. User guide: [`docs/README.txt`](docs/README.txt).

---

## Building the EXE

On a Windows PC with **Python 3.12** (python.org, tick *Add python.exe to PATH*), double-click **`build.bat`**. It will:

1. create `.venv` and install `requirements.txt`
2. run the unit tests
3. build the folder version, a single-file version and a ready-to-share ZIP in `dist\`.

To run from source:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src\main.py
```

## Tests

```bat
python -m unittest discover tests          :: 39 unit tests (database, sync server, PDFs, export, backup)
<app>.exe --selftest C:\empty\folder       :: drives the real UI with a separate test database; run twice
```

The self-test writes `selftest_report_A.txt` / `_B.txt` and screenshots. Your real data is never used.

## Changing the login

The credentials are constants in `config.py` (`LOGIN_USERNAME`, `LOGIN_PASSWORD`). Rebuild with `build.bat` after changing them. **Keep this repository private** if you change them here, or remove them before making it public.

---

## Project structure

```
wholesale-billing-manager/
├── src/
│   ├── main.py                 App window, sidebar, start/exit, phone-sync polling
│   ├── selftest.py             End-to-end UI self-test (--selftest)
│   ├── core/                   Data and documents (no UI)
│   │   ├── config.py           Credentials, limits, colours, data folders
│   │   ├── database.py         SQLite schema (v4), migrations, validation, all queries
│   │   ├── backup.py           Backups, validated restore, automatic copies
│   │   ├── excel_export.py     Excel / CSV export
│   │   └── pdf_bills.py        Rough Estimate (MEMO) / Final Bill PDFs
│   ├── ui/                     Desktop screens and shared widgets
│   │   ├── auth.py  dashboard.py  sales.py  bills_view.py  bill_actions.py
│   │   ├── customer_search.py  reports_view.py  export_backup_view.py  phone_view.py
│   │   └── widgets.py  icons.py  date_filter.py
│   └── sync/                   Wi-Fi sync with the phone
│       ├── sync_server.py      HTTPS server (+ plain-HTTP setup page)
│       ├── sync_api.py         Login tokens, snapshot, apply-once change log
│       └── certs.py            Local certificate authority, iOS profile
├── mobile/                     Phone app (HTML/CSS/JS, offline, service worker)
├── assets/                     Logo, icon, DejaVu fonts (licence included)
├── tests/                      Unit tests
├── docs/                       User guides + screenshots
├── packaging/version_info.txt  Windows EXE version details
├── tools/make_assets.py        Regenerates logo and icon
├── build.bat                   One-click Windows build
├── requirements.txt
└── CHANGELOG.md
```

**Database tables:** `customers`, `bills`, `sales` (bill items), `payments`, `attachments` (BLOBs, so backups include them), `deleted_log` (Recycle Bin), `settings`, plus `sync_tokens`, `sync_ops` and `sync_map` for the phone. Foreign keys are enforced, writes are transactional with `synchronous=FULL`, and all SQL is parameterised.

**Phone sync:** the laptop serves the phone app and its API at `https://<laptop>:8765` and a setup page at `http://<laptop>:8766`. The phone queues every change with a unique id. On sync, the laptop applies it once using the same validation as the desktop screens, and the phone then downloads a fresh snapshot.

See [CHANGELOG.md](CHANGELOG.md) for version history.
