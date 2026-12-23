# Arcadian QB Connector

Adds lists and transactions to **QuickBooks Desktop** (built for Enterprise Solutions 15.0 / 2015)
through the official QuickBooks SDK. You don't need to type entries into QuickBooks by hand.

## What it can add
| Lists | Transactions |
|---|---|
| Items: Inventory Part, Non-inventory Part, Service, Other Charge (incl. sub-items) | Enter Bill (expense and item lines, class, customer:job) |
| Vendors (address, NTN, terms, opening balance) | Pay Bills (shows the vendor's unpaid bills; full or part payment); Agent Inbox can also move a bill payment to another bank, and delete an unpaid bill posted twice (vendor, Ref No and amount must match; refused if any payment or credit is applied) |
| Customers / Jobs | Create Invoice (bank discount claims: bank as Customer:Job, Class, Bank Discount Receivable item; invoice number saved exactly as typed, or QuickBooks numbers it) |
| | Write Cheque (or "To be printed") |
| Accounts (all types, sub-accounts, opening balance) | Journal Entry (checks debits = credits) |
| | Make Deposit |
| | Transfer Funds |
| | Receive Payment (Agent Inbox): against open invoices; can first correct the invoice to the amount the bank paid |

Plus **Excel bulk import** for all of the above (template included), and a **posting log**.

Every entry is checked before it's sent: names must exist in QuickBooks, dates are DD/MM/YYYY,
journal entries must balance, and lengths are kept within QuickBooks' limits. Anything QuickBooks
rejects shows QuickBooks' own message, and nothing is saved for that entry.

## Install
1. GitHub → **Releases** → latest → download `QBConnector-Setup-x.y.z.exe` and run it.
   ("Windows protected your PC" → More info → Run anyway.)
2. The QuickBooks SDK (32-bit) must be installed on the same PC.

## First use
1. Open QuickBooks, log in as **Admin**, and open the company file.
2. Start Arcadian QB Connector → **Connect & Load Lists**.
3. The first time, QuickBooks asks about the certificate: choose **"Yes, always; allow access even if
   QuickBooks is not running"**, log in as Admin → Continue → Done.
4. **Files…** → add your company files (Arcadian Cafe, AVERTICAL) to switch between them.
   "Currently open file" uses whatever is open in QuickBooks.

**Practice mode:** Start menu → *Arcadian QB Connector (Demo)* runs every screen against a pretend
company. Nothing real is touched.

## Excel import
Excel Import → *Create blank template* (after connecting, it includes a **QuickBooks Lists** sheet with
all your exact names) → fill it → *Choose Excel file* → check the rows → **Post Ready rows**.
For transactions with several lines, give the rows the same **Group** number.
A `... - RESULT.xlsx` copy is saved with a Status for every row. Fix any errors in it and import it
again; rows already marked **Added** are skipped, so nothing is posted twice.

## Agent Inbox (ask Claude to do it)
Tell Claude in chat what to enter, e.g. *"invoice MCB Bank 45,250 October discount share, Store 1"*.
Claude writes the entries as a request file into `Documents\QB Connector Agent\Inbox`.
The app shows it in the **Agent Inbox** tab with every entry checked. Click **Post** or **Reject**.
Nothing reaches QuickBooks without your click. Results go to `Results\` so Claude can confirm what was posted.
On every Connect, the app also saves `lists - <company>.json` there, so Claude uses your exact names.
The Claude desktop app needs that folder connected. See `HOW_TO.txt` in the folder for the file format.

Since 1.10: a new item, the bill that uses it and its payment can be sent in one request; a bill already in
QuickBooks (same vendor, branch and Ref No, with the same date or amount) is refused and not paid; every new
bill is read back after posting; and when QuickBooks is busy the request is tried again by itself.

### Both companies without switching by hand
QuickBooks lets other programs use one company file at a time. To let the app change files itself:
1. In each company, logged in as Admin in single-user mode: Edit > Preferences > Integrated Applications >
   Company Preferences > *Arcadian QB Connector* > Properties > tick **Allow this application to login
   automatically**.
2. Connect once to each company, so the app learns which file belongs to it.
3. Agent Inbox > tick **Switch company automatically**, then close the QuickBooks window on this PC.
While QuickBooks is open on a company, only that company works; other requests wait and are tried every 2 minutes.

## Data
`%APPDATA%\ArcadianQBConnector\`: `settings.json`, `posting_log.csv`, and `errors\` (the exact
request and answer for every rejected entry).

## For developers
32-bit Python 3.11 (`pip install -r requirements.txt`), then `python main.py` (or `--demo`).
Tests: `python tests/test_qbxml.py` (set `QBXML_XSD_DIR` to the SDK's xsd folder to validate every
request against Intuit's qbXML 13.0 schema), `python tests/test_import.py`, `python main.py --selftest`.
GitHub Actions builds the installer on every push to `main`.
