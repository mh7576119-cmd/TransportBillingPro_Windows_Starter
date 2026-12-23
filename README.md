# Transport Billing Pro — Windows Desktop Starter

This is an offline-first Windows desktop application for a transport company.

## What it tracks
- Which party/customer has been billed
- Bill total, GST, tanker/vehicle, route and due date
- Payments received against a specific bill or as an on-account payment
- Per-bill status: **UNPAID / PART PAID / PAID / OVERDUE**
- Party-wise total bills, received amount and balance due
- Party ledger (bill debit and payment credit)
- Due list, CSV exports, Excel workbook and SQLite backup

## Run on Windows
1. Install Python 3.10+.
2. Extract this ZIP to a folder.
3. Double-click `run_windows.bat`, or open Command Prompt in this folder and run:
   `pip install -r requirements.txt`
   `python main.py`

## Build a Windows EXE
Run `build_exe.bat`. The EXE is created in `dist\TransportBillingPro.exe`.
The database is stored in a `data` folder beside the EXE. Keep this folder safe.

## Important GST/accounting notes
- The starter uses Maharashtra as the company's default state for GST split logic: Maharashtra party = CGST+SGST, other state = IGST. Confirm the supplier/company state and place-of-supply rules before using real invoices.
- GST rate is editable on each bill. Tax treatment, HSN/SAC, reverse charge, e-invoice/e-way bill, credit notes, TDS and statutory invoice fields are not yet implemented.
- On-account payments are recorded in the party's ledger but are not automatically allocated to individual invoices. Apply/allocate them manually in your accounting process.
- This is a functional starter build, not a certified accounting or GST compliance product. Test with sample data and have your accountant validate the workflow before live use.

## Data
All data is local in `data\transport_billing.sqlite3`. Back it up regularly using the in-app Backup Database button.
