# Wholesale Billing Manager

> **Note:** This is a vibe-coded project. It was built with **Claude** (an AI assistant) by describing what a real wholesale business needed, then testing and refining the result over many rounds, rather than writing the code by hand.

An offline **billing, sales and udhaar (credit / pending payment) manager** for wholesale businesses.
It has a **Windows desktop app** for the office laptop and a **phone app (iPhone and Android)** for entries on the go. The two sync automatically over the shop's Wi-Fi.

- **No internet needed:** everything runs on the shop laptop.
- **No monthly fees and no cloud account.** Your data stays in your shop.
- **Nothing to install on the laptop:** extract the ZIP and double-click the `.exe`.

| Laptop: Dashboard | Laptop: Bills & Udhaar |
|---|---|
| ![Dashboard](docs/screenshots/laptop_dashboard.png) | ![Bills & Udhaar](docs/screenshots/laptop_bills_udhaar.png) |

| Phone: Home | Phone: New Bill | Phone: Bill | Printed Bill |
|---|---|---|---|
| ![](docs/screenshots/phone_home.png) | ![](docs/screenshots/phone_new_bill.png) | ![](docs/screenshots/phone_bill.png) | ![](docs/screenshots/memo_pdf.png) |

---

## Table of contents

- [Why this exists](#why-this-exists)
- [Features, and the problem each one solves](#features-and-the-problem-each-one-solves)
  - [Billing](#1-billing)
  - [Udhaar / pending payments](#2-udhaar--pending-payments)
  - [Payments](#3-payments)
  - [Delivery and challans](#4-delivery-and-challans)
  - [Printed bills (PDF)](#5-printed-bills-pdf)
  - [Customers](#6-customers)
  - [Dashboard and sales charts](#7-dashboard-and-sales-charts)
  - [Excel / CSV export](#8-excel--csv-export)
  - [Edit, delete and Recycle Bin](#9-edit-delete-and-recycle-bin)
  - [Backups and data safety](#10-backups-and-data-safety)
  - [Phone app](#11-phone-app-iphone--android)
  - [Wi-Fi sync](#12-wi-fi-sync-between-phone-and-laptop)
  - [Login and security](#13-login-and-security)
- [How a typical day looks](#how-a-typical-day-looks)
- [Getting started (shop users)](#getting-started-shop-users)
- [Setting up the phone](#setting-up-the-phone)
- [Building from source](#building-from-source)
- [Testing](#testing)
- [Project structure](#project-structure)
- [How it works (technical)](#how-it-works-technical)
- [Limitations](#limitations)
- [Changelog](#changelog)

---

## Why this exists

Many wholesale shops still run on a paper memo pad, a notebook for udhaar and WhatsApp photos of delivery challans. That leads to familiar problems:

- **Who still owes money, and for how long?** You only find out by flipping through pages.
- Bills get written twice, totals get added wrong, and old bills are hard to find.
- Challans and bills sit in different places, so proving a delivery takes time.
- Orders are taken on the move (at the market or a buyer's place) and copied into the book later. Sometimes they never are.
- If the notebook or laptop is lost, the records are gone.

This app replaces the notebook with something just as quick to use, but searchable, totalled automatically, backed up and available on the phone.

---

## Features, and the problem each one solves

### 1. Billing
| Feature | What it solves |
|---|---|
| **One save = one bill**, with as many items as needed (product, quantity × rate = amount, calculated automatically) | Totals are added for you, so no more calculation mistakes |
| Automatic **bill numbers** | Every bill can be identified and found later |
| **Buyer name with suggestions** from earlier bills | Faster entry and consistent spelling of buyer names |
| **Phone number is optional** | You can still make the bill when a buyer won't give a number. The same name is treated as the same buyer |
| **Notes** field per bill | Keeps extra details (broker, transport, special terms) with the bill |
| **Amount received now** when saving | A cash-on-the-spot sale, part payment or full credit is all recorded in one step |
| Calendar date picker that always stays on screen | Back-dated entries are quick and you can't pick the wrong date by mistake |

### 2. Udhaar / pending payments
| Feature | What it solves |
|---|---|
| **Bills & Udhaar ledger** that lists every bill with its status: **Paid / Partial / Pending** | Shows at a glance who has paid and who hasn't |
| **"Pending for X days" column**, yellow after 15 days and red after 30 | Old dues stand out before they are forgotten |
| **Sort by oldest pending first** | A ready-made list of who to call for payment today |
| **Live totals bar**: total sales, collected and pending for whatever is filtered | Answers "how much is outstanding this month?" instantly |
| Filters by **day, month, year or custom date range**, by payment status, by delivery status, plus **search** | Find any bill in seconds instead of flipping pages |

### 3. Payments
| Feature | What it solves |
|---|---|
| **Record follow-up payments** against any bill (date, amount, note) | Buyers often pay in instalments, and each one is tracked |
| Overpayment is blocked; the balance updates instantly | Records stay correct |
| Payment history shown on each bill | Settles "I already paid you" arguments with dates |

### 4. Delivery and challans
| Feature | What it solves |
|---|---|
| **Delivery status** per bill (Not Delivered / Dispatched / Delivered), plus challan number and dispatch date | You know which orders still need to go out |
| **Attach up to 5 challan PDFs or photos per bill** (on the phone, straight from the camera) | Proof of delivery is kept with the bill, not lost in WhatsApp |
| Attachments are stored inside the database | Backups include the challans too |

### 5. Printed bills (PDF)
| Feature | What it solves |
|---|---|
| **Generate Bill → preview → Approve & Save**: the bill is kept with the order under **Saved Bills** | You check it before it's final, and every bill you gave is on record |
| **Generate again after each payment**: the new bill lists every installment (date and amount); older versions stay as history | The buyer gets an up-to-date bill, and you keep a trail of what was billed when |
| Totals: TOTAL / PAID / BALANCE, plus PREV. BAL. / NET DUE when the buyer owes on older bills, and a **PAID / PARTLY PAID / PENDING** stamp | Shows at a glance how much is still due |
| **Memo-pad design** (lavender/pink boxes, "Bill To:", No. / Particulars / Qty / Rate / Amount, E. & O. E.) | Looks familiar to buyers, like the paper pads shops already use |
| Shop name, address, phone, GST and footer set once in **Shop Details** | No retyping; every bill carries your details |
| A5 or A4 paper | Fits whatever printer or pad size you use |

### 6. Customers
| Feature | What it solves |
|---|---|
| **Customer History**: search by name or phone to see every bill, total business, paid and pending | Before giving more credit, see the buyer's full record |
| **Edit buyer details** (fix a name, add a phone number later) | Mistakes and missing numbers can be fixed without touching each bill |

### 7. Dashboard and sales charts
| Feature | What it solves |
|---|---|
| **Dashboard**: customers, total sales, collected and pending (udhaar) for any period, plus recent bills | Shows how the business is doing as soon as you open the app |
| **Sales Charts**: weekly or monthly sales compared with the amount collected | Shows whether money is coming in as fast as goods are going out |

### 8. Excel / CSV export
| Feature | What it solves |
|---|---|
| Export **exactly what is filtered** (for example, this month's pending bills) to Excel or CSV | Ready for your accountant or CA, or for your own analysis |
| Item-wise and bill-wise sheets, including notes | Nothing gets lost in the export |

### 9. Edit, delete and Recycle Bin
| Feature | What it solves |
|---|---|
| **Edit** bill details and items after saving | Fix wrong rates, quantities or names |
| **Delete** an item or a whole bill when an order is cancelled | Cancelled orders don't inflate your sales or udhaar |
| **Recycle Bin** with restore, Delete forever and Empty Recycle Bin | A delete by mistake can be undone, and old entries can be cleared |
| **Delete buyer** (when they have no bills) and **Delete All Data (start fresh)**, with an automatic backup first and "type DELETE" to confirm | Start clean after testing, or remove old buyers, safely |

### 10. Backups and data safety
| Feature | What it solves |
|---|---|
| **Automatic backup** every time the app opens and closes (newest 15 kept) | Protects against crashes, power cuts and mistakes |
| **Manual backup** to any folder or pen drive | Keep a copy off the laptop in case it is lost or damaged |
| **Restore** that checks the backup is valid before replacing anything, and takes a safety copy first | A bad file can't wipe your data |
| Data is kept in Windows' per-user app folder, separate from the program | Updating or replacing the program never touches your records |
| Older versions' data is **upgraded automatically** (with a safety copy) | Updating to a new version is painless |
| Every save is a single transaction with full disk sync | A power cut mid-save never leaves a half-saved bill |

### 11. Phone app (iPhone / Android)
| Feature | What it solves |
|---|---|
| **Works completely offline**: make bills, take payments, attach challan photos without Wi-Fi or internet | Take orders at the market, the godown or a buyer's shop |
| Installs from the browser to the **Home Screen** (no App Store, no Play Store) | Free, quick to install, no developer account needed |
| Same main features as the laptop: new bill, bills list with filters, bill details, payments, delivery updates, edit and delete, customers, charts | No need to "wait till I'm at the laptop" |
| **Generate, preview, approve and print / share bills from the phone, even offline** (same design as the laptop) | Hand over or WhatsApp a proper bill on the spot, with no laptop needed |
| Challan photos and PDFs are **saved on the phone** at each sync | Old challans open anywhere, even on mobile data |
| **Share bill summary** (copy or share sheet, ready for WhatsApp) | Send the buyer their bill or balance in a couple of taps |
| Its own **login**, kept for 12 hours | A lost or borrowed phone doesn't expose your data |

### 12. Wi-Fi sync between phone and laptop
| Feature | What it solves |
|---|---|
| **Sync is built into the laptop app**; there's no separate server to run | Keep the app open (minimised is fine) and the phone syncs |
| Entries made offline are **queued and sent automatically** when the phone is back on the shop Wi-Fi | Nothing gets lost or typed twice |
| Every change is applied **exactly once**, even if the connection drops mid-sync | No duplicate bills or payments |
| The laptop **checks every phone entry** with the same rules as its own screens; anything rejected is shown on the phone with the reason | Bad data can't sneak in through the phone |
| Laptop screens **refresh automatically** when the phone syncs | The office sees field entries within seconds |
| **Phone App page** on the laptop: setup QR code, addresses, on/off switch, activity log, and an **Allow through Windows Firewall** button | Setting up a phone means scanning a code, and the usual firewall problem is fixed in one click |
| Encrypted connection (HTTPS) using a private certificate made for your laptop | Data on the shop Wi-Fi can't be read by others on the network |

### 13. Login and security
| Feature | What it solves |
|---|---|
| Login screen on the laptop and the phone | Staff or visitors can't open the records |
| All database queries are parameterised and all input is validated | Protects against corrupted or malicious data |
| No data leaves the shop network | Your sales and customer data stay private |

---

## How a typical day looks

1. **Morning, at the market:** take orders on the phone, offline. Make bills, note the amount received and snap the challan photo.
2. **Back at the shop:** the phone joins the Wi-Fi and syncs by itself. The bills appear on the laptop.
3. **Office:** generate and print the bill, record payments as buyers pay (generate a new bill showing the installments), and mark orders delivered.
4. **Evening:** open **Bills & Udhaar**, filter Pending and sort by oldest, then call the red ones. Close the app and it backs up automatically.
5. **Month end:** export the month to Excel for the accountant.

---

## Getting started (shop users)

1. Download the latest ZIP from the [Releases](../../releases) page.
2. Extract it anywhere (for example `D:\BillingApp`) and double-click the **`.exe`**.
3. Log in. The default credentials are set in `src/core/config.py`; see [Changing the login](#changing-the-login).
4. Open **Export / Backup → Shop Details** and enter your shop name, address and phone. They are printed on every bill.
5. Start making bills from **New Bill**.

Full user guide: [`docs/README.txt`](docs/README.txt)

## Setting up the phone

1. Make sure the laptop app is open and the phone is on the **same Wi-Fi**.
2. On the laptop, open the **Phone App** page and scan the QR code with the phone.
3. Follow the page: install the security certificate (one time), open the app and choose **Add to Home Screen**.
4. Log in once while on the Wi-Fi. After that the phone works offline too.

Step-by-step guide for iPhone and Android: [`docs/README_Phone_Setup.txt`](docs/README_Phone_Setup.txt)

---

## Building from source

Requirements: Windows 10/11 and **Python 3.12** (from python.org, tick *Add python.exe to PATH*).

**One click:** double-click **`build.bat`**. It will:
1. create a virtual environment and install `requirements.txt`
2. run the unit tests (the build stops if any fail)
3. build a folder version, a single-file version and a ready-to-share ZIP in `dist\`

**Run without building:**
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python src\main.py
```

### Changing the login
The username and password are constants in `src/core/config.py` (`LOGIN_USERNAME`, `LOGIN_PASSWORD`). Change them and rebuild.
**Keep this repository private** if your real password is in that file.

---

## Testing

```bat
python -m unittest discover tests
```
39 unit tests cover the database rules, migrations, backup and restore, export, PDFs and the full phone-sync server (login, apply-once changes, attachments, error cases).

```bat
<app>.exe --selftest C:\empty\folder
```
Runs a built-in **end-to-end self-test** that drives the real screens against a separate test database. Run it twice: the second run checks that data survived a restart. It writes reports and screenshots to that folder and never touches your real data.

---

## Project structure

```
wholesale-billing-manager/
├── src/
│   ├── main.py                 App window, sidebar, start/exit, phone-sync polling
│   ├── selftest.py             End-to-end UI self-test (--selftest)
│   ├── core/                   Data and documents (no UI)
│   │   ├── config.py           Credentials, limits, colours, data folders
│   │   ├── database.py         SQLite schema, migrations, validation, all queries
│   │   ├── backup.py           Backups, validated restore, automatic copies
│   │   ├── excel_export.py     Excel / CSV export
│   │   └── pdf_bills.py        Bill PDF (memo-pad design)
│   ├── ui/                     Desktop screens and shared widgets
│   │   ├── auth.py             Login
│   │   ├── dashboard.py        Dashboard
│   │   ├── sales.py            New Bill
│   │   ├── bills_view.py       Bills & Udhaar ledger
│   │   ├── bill_actions.py     Bill window: edit, payments, attachments, PDFs, delete
│   │   ├── customer_search.py  Customer History
│   │   ├── reports_view.py     Sales Charts
│   │   ├── export_backup_view.py  Export, Backup, Shop Details, Recycle Bin
│   │   ├── phone_view.py       Phone App page + built-in sync server control
│   │   └── widgets.py, icons.py, date_filter.py   Design system and shared widgets
│   └── sync/                   Wi-Fi sync with the phone
│       ├── sync_server.py      HTTPS server for the phone app (+ plain-HTTP setup page)
│       ├── sync_api.py         Login tokens, data snapshot, apply-once change log
│       └── certs.py            Local certificate authority, iPhone profile
├── mobile/                     Phone app (HTML/CSS/JS, IndexedDB, service worker)
├── assets/                     Logo, icon, DejaVu fonts (licence included)
├── tests/                      Unit tests
├── docs/                       User guides + screenshots
├── packaging/version_info.txt  Windows EXE version details
├── tools/make_assets.py        Regenerates the logo and icon
├── build.bat                   One-click Windows build
├── requirements.txt
└── CHANGELOG.md
```

---

## How it works (technical)

**Stack:** Python 3.12 · CustomTkinter (UI) · SQLite (database) · fpdf2 (PDFs) · openpyxl (Excel) · cryptography (certificates) · PyInstaller (EXE). The phone app is plain HTML/CSS/JavaScript with no framework.

**Database:** tables `customers`, `bills`, `sales` (bill items), `payments`, `attachments` (stored as BLOBs so backups are complete), `bill_docs` (approved bill PDFs), `deleted_log` (Recycle Bin) and `settings`, plus `sync_tokens`, `sync_ops` and `sync_map` for the phone. Foreign keys are enforced, every write is one transaction with `synchronous=FULL`, and all SQL is parameterised. The schema is versioned and upgraded automatically, with a safety copy taken first.

**Phone sync:**
1. The laptop serves the phone app and its API at `https://<laptop-ip>:8765`, plus a setup page at `http://<laptop-ip>:8766`.
2. The phone keeps a full copy of the data (IndexedDB) and an **outbox** of changes. Each change has a unique ID.
3. On sync, the phone uploads the outbox. The laptop applies each change **once** (IDs are remembered), using the same validation as the desktop screens, and returns a result for each change.
4. The phone then downloads a fresh snapshot, so both sides match.
5. A service worker caches the app so it opens without any network. Passwords are checked offline using a PBKDF2 hash.

---

## Limitations

- Designed for **one laptop and one phone** on the same Wi-Fi network. It is not a multi-branch or cloud system.
- The laptop app must be **open** (minimised is fine) for the phone to sync.
- The phone app is a Home Screen web app, not an App Store or Play Store app.
- Windows only for the desktop app.

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md).
