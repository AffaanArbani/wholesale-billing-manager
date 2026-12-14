amenaExim on your phone (iPhone or Android)  -  setup guide  (v2.1)
==================================================================

HOW IT WORKS
------------
* The phone app keeps its own copy of all bills and works WITHOUT Wi-Fi.
  Enter bills, payments and challan photos anywhere.
* Syncing is built into the laptop app. When the phone is on the same Wi-Fi
  as the laptop and amenaExim is open on the laptop (it may be minimised),
  everything syncs automatically while the phone app is open
  (every minute, or tap "Sync now").
* Bills made on the phone get their bill number from the laptop when they sync.
  Laptop entries come to the phone too. The laptop screens refresh by themselves.
* The phone uses the same login as the laptop (admin / Admin@123). The very first
  phone login needs the Wi-Fi; after that it also works offline.
* Phone number is optional. Without a phone, the same buyer name = the same buyer.


ON THE LAPTOP
-------------
1. Open amenaExim and log in. Click "Phone App" in the menu.
   It should say "Phone sync is ON" and show a QR code.
2. The first time, Windows may ask about the firewall: tick "Private networks"
   and click "Allow access".
3. Your Wi-Fi must be a Private network in Windows:
   Settings > Network & Internet > Wi-Fi > (your network) > Private network.
(If you still have the old separate "amenaExim Sync" program, you no longer need
it - close it and delete its folder.)


ON THE iPHONE (one time, use Safari)
------------------------------------
1. Same Wi-Fi as the laptop. Scan the QR code on the laptop's Phone App page with
   the iPhone Camera and tap the link (or type the http://... address into Safari).
2. Tap "Download profile" > Allow > Close.
3. Settings > "Profile Downloaded" > Install > (passcode) > Install > Done.
4. Settings > General > About > Certificate Trust Settings >
   turn ON "amenaExim Local CA" > Continue.
5. Back in Safari tap "Open amenaExim", log in.
6. Share button > "Add to Home Screen" > Add.
7. Always open amenaExim from the Home Screen icon (log in once more there).

If you set up the phone with the earlier version, nothing to redo: open the app
from the Home Screen icon and it updates itself.


ON AN ANDROID PHONE (one time, use Chrome)
------------------------------------------
1. Same Wi-Fi. Scan the QR code (Camera or Google Lens) and open the link in Chrome.
2. Tap "amenaExim_CA.crt" to download it.
3. Settings > search "certificate" > Install a certificate > CA certificate >
   Install anyway > pick the downloaded file.
4. Close Chrome completely and reopen it. Open the setup page again,
   tap "Open amenaExim", log in.
5. Chrome menu (three dots, top right) > "Add to Home screen" / "Install app".


DAILY USE ON THE PHONE
----------------------
* New Bill (big + button): phone (optional), buyer name (existing buyers fill in
  automatically and show their pending balance), items with product suggestions
  and last rate, amount received ("Full payment" / "Nothing (udhaar)"),
  delivery status, challan no., dispatch date, up to 5 challan photos / PDFs. Save.
* Bills: search, Pending / Partial / Paid, Today / Week / Month / From-To,
  totals bar, "Oldest pending first"; yellow after 15 days, red after 30 days unpaid.
* Tap a bill: add payment, edit, delivery / challan, challan photos, delete an item
  or the whole bill (asks first; the laptop keeps it in the Recycle Bin),
  share on WhatsApp, "Generate Bill" (preview > Approve & Save > print / share; works
  offline too). Saved bills and challan photos open without Wi-Fi.
* Customers: search by name or phone; tap a buyer > Edit to change the name or
  add a phone number later.
* More: sync status, changes waiting, refused changes (with the reason), charts,
  laptop address, log out.


IF SOMETHING DOES NOT WORK
--------------------------
* "Laptop not found": phone not on the same Wi-Fi, laptop asleep, or amenaExim is
  closed / Phone sync is OFF on the laptop. Entries stay safe on the phone.
* "Connection not private": the certificate trust step is not done.
* The laptop's Wi-Fi address changed: the app tries to find it; otherwise enter the
  address shown on the laptop's Phone App page under More > Laptop address.
* Changes waiting to sync exist ONLY on the phone until they sync - sync daily.
