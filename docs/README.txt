amenaExim | Sales Manager  -  version 2.1.0
===========================================

Bills, udhaar (pending balances), payments, challan files and printable bills
for your wholesale shop. Works fully offline. Nothing needs to be installed.


STARTING
--------
1. Extract amenaExim.zip anywhere (right-click > "Extract All...").
2. Double-click  amenaExim.exe  (keep it next to the "_internal" folder).
3. Log in:   Username: admin     Password: Admin@123

If Windows shows "Windows protected your PC", click "More info" > "Run anyway".

Upgrading from v1.x: replace the old program folder with this one. Your data
stays where it is. Earlier saves become bills marked Paid and Delivered (v1 did
not record payments). A safety copy of the old data is saved first.


DAILY USE
---------
New Bill
  * Phone (optional) + Buyer Name + Bill Date. Without a phone, the same
    buyer name is treated as the same buyer.
  * Add items (Product, Qty, Rate) - press Enter after the rate.
  * Amount Received Now (blank = udhaar, "Full" = fully paid),
    Delivery Status, Challan No., Dispatch Date.
  * "Attach" up to 5 challan PDFs / photos.
  * "Rough Estimate" prints a memo without saving. "Save Bill" or Ctrl+S.

Bills & Udhaar
  * Filter by date (incl. From / To), Paid / Partial / Pending, delivery,
    or search. The coloured boxes show Total Sales, Collected and Pending
    for the bills on screen.
  * "Pending For" = days unpaid. Yellow after 15 days, light red after 30.
  * Sort "Oldest pending first" to see who to call.
  * Double-click a bill to edit it, add payments, open/add challan files,
    print the Rough Estimate or Final Bill, or delete it.
  * Export Excel / Export CSV exports the filtered bills.

Customer History
  * Search a buyer by phone or name: every bill with total, paid, pending.
  * "Edit details" changes the name or adds a phone number later.
  * "Items" tab: delete a single item if an order is cancelled.

Sales Charts
  * Weekly / monthly Sales vs Amount Collected.

Export / Backup
  * Export to Excel, Create Backup, Restore Backup.
  * Shop Details: name, address, phone, GSTIN, footer, A4 / A5 paper.
  * Recycle Bin: everything you delete can be restored from here.


YOUR DATA
---------
  %LOCALAPPDATA%\amenaExim\amenaExim.db   (outside the program folder)
  * Challan files are stored inside the database, so backups include them.
  * An automatic copy is made in the "Backups" folder when the app starts
    and closes. The newest 15 are kept.
  * Printed PDFs are in the "Bills" folder.
  * Make a backup to a USB drive regularly (Export / Backup > Create Backup).


CHANGING THE PASSWORD
---------------------
Edit LOGIN_USERNAME / LOGIN_PASSWORD in config.py (source code) and rebuild
with build.bat. See README.md in the source package.
