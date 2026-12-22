# Journal Import with Control Totals

Golok Technology · Odoo 20 Community · OPL-1 · USD 19  
Support available at patelyash.gokul@gmail.com

## Workflow

Install with the Community account addon, openpyxl and lxml. Assign standard Accountant rights separately, then Journal Import Accountant to preparers or Journal Import Manager to reviewers. Managers can work on other preparers' batches within their active companies. Review role assignments after upgrading. Revalidate any batch validated before this upgrade.

Open Invoicing → Journal Import → My Import Batches. Select the company, download a template and replace all examples with real company codes and data. Enter the expected number of distinct entries, number of non-empty item rows, debit and credit from an independent summary. All four must be positive. Both money controls must match. Upload and select Validate. No journal entries are created or posted.

Review blocking issues, source lines and totals by journal. Differences are actual minus expected. Incomplete monetary totals are withheld. Download Error Report provides quoted UTF-8 CSV with spreadsheet-sensitive fields escaped. Edit the inputs to clear stale results, then validate again. Validation records the original SHA-256, time and user. Deletion is available for the three pre-import states only.

## File contract

Use comma-separated UTF-8 CSV (BOM optional) or a plain XLSX with an **Entries** sheet. Instructions is reserved for guidance. Other nonempty sheets are rejected. Use the first nonempty row for headers, in any order, once each.

```csv
entry_id,journal_code,accounting_date,reference,account_code,label,debit,credit,partner_reference,due_date
```

The last two columns are optional except for receivable and payable items where both values are required. Enter identifiers, references and codes as text, preserving leading zeros. CSV cannot carry a cell format, so import those columns as text in spreadsheet software. Enter dates as YYYY-MM-DD or native Excel dates without times. Use plain unsigned decimals without separators or exponent notation. Exactly one side must be positive. The other may be blank or zero. Use multiples of company currency rounding. Amounts and batch totals are capped at 10 trillion rounding increments. Input supports up to 16 integer digits and 12 fractional digits, subject to exact conversion and currency precision.

Group rows by trimmed, case-sensitive entry ID, including nonadjacent rows. Each group needs at least two items with one journal, date and reference, and equal debit and credit. Use active miscellaneous journals, active company accounts and exact visible partner references. No off-balance accounts, foreign amounts, taxes or analytic distributions. Fiscal and hard locks apply with the current user's exceptions.

The duplicate key is company, journal and reference after trimming and Unicode case folding. Preflight checks other source entries and visible existing references across all states, including cancelled. It pages through references in the selected journals. Large journal histories can increase validation time.

## Safety limits

10 MiB upload, 50 MiB expanded workbook, 128 ZIP members, 200:1 per-member compression, 16 columns, 10,000 data rows, 4,096 characters per cell. Excel row numbers must be at most 10,001. XML parts have element limits of 500,000 for worksheets and 250,000 otherwise. Use simple workbooks without formulas, defined names, macros, embedded files, links, password protection or other active content. Files are never executed. Treat original uploads as untrusted when opening outside Odoo.

Uploads are stored inline with the batch. Batch permissions apply to the source and each derived record. Validation takes a row lock and replaces derived data.

## Creating drafts

Review validated controls and Journal Summary. Choose Create Draft Entries and confirm. The server repeats validation under the batch lock and compares the source and staging snapshot. Standard Odoo creates balanced drafts in the importing user's company context. Each saved line and all aggregate controls must match before success. On a failed check, review the message, correct the cause and validate again. If another request holds the batch lock, refresh before retrying.

Journal Entries opens the current ledger records. The batch retains the original totals and journal summary after edits, posting, cancellation or reversal. Keep the originals for audit. Imported moves cannot be deleted. Use standard cancellation or reversal when permitted. Copies and reversals have no original import identity.

Successful imports permanently reserve the SHA-256 file fingerprint per company and the trimmed, case-folded reference per company and journal. Database uniqueness covers competing imports through this addon. The preflight check of existing accounting entries is limited to visible records and the transaction snapshot. Standard Odoo and external writers can still create a concurrent duplicate. Changes to accounting configuration in a separate concurrent transaction may also require review at posting.

## Installation and daily review

Place the gt_journal_import_control_totals directory on the server addons path. In the same Python environment as Odoo, install openpyxl and lxml using versions compatible with the Odoo requirements. Restart Odoo, update the Apps list, remove the Apps filter and install Journal Import with Control Totals. This extends Invoicing. It has no separate home screen. Back up the database and filestore before upgrades or removal.

An accountant sees their own batches. A manager can also open Import Batches to review other users’ work. Activate the authorized company before opening its files. Use one batch per company. Select Journal Entries after import to review accounts, dates, partners and amounts, then post using the usual accounting controls. Matching totals cannot prove the classifications are right. The reviewing accountant remains responsible for posting.

### Worked example

A trusted payroll and expenses summary calls for three entries and six lines. Enter 70,000 on each side as the controls. Use your company's own miscellaneous journal and account codes.

| Journal | Reference | Debit | Credit |
|---|---|---:|---:|
| SAL | SAL-JAN | 50,000 | 50,000 |
| EXP | EXP-JAN | 12,000 | 12,000 |
| ADJ | ADJ-JAN | 8,000 | 8,000 |

Each table row represents two file rows sharing an entry ID, date, journal and reference. Enter 8000 without a thousands separator. If the adjustment credit is 7500, credit totals 69,500 and its difference is −500. If both adjustment lines are missing, the file still balances at 62,000 but fails all four controls. Never derive expected totals from the upload itself.

### Troubleshooting

| Symptom | What to check |
|---|---|
| Installation or dependency error | Check Community 20, module path, account availability and the service interpreter. Install missing openpyxl or lxml there and restart. |
| Menu or file unavailable | Confirm both roles, active company and batch ownership with your administrator. Managers need standard accounting access too. |
| Invalid workbook or sheet | Download a new template. Paste values into Entries, remove other data sheets and save as an unencrypted XLSX. Keep Instructions for help only. |
| Header error | Restore the exact column names above. Remove duplicate and unnamed columns. |
| Unknown journal, account or partner | Check active company, miscellaneous journal code, account code and unique partner reference. Preserve leading zeros. |
| Date locked | Ask accounting to review the date and applicable period. Use only an authorized date. |
| Unbalanced entry | Check the entry ID and each side separately, including blank cells and currency increments. |
| Count or total differs | Compare distinct IDs, nonempty rows and both amounts with the independent report. Look for dropped or repeated lines. |
| Duplicate | Find the earlier batch or journal entry. Verify the real business reference before correcting any source error. Renaming a file will not release it. |
| Import failed or busy | Refresh the batch first. If imported, review its entries. Otherwise use Download Error Report, resolve the blocking issue and validate again. |

For corrections, replace the source on the same unsuccessful batch. Saving changes clears the old diagnostics, so download the report first. Staging is rebuilt on validation. For unresolved issues contact patelyash.gokul@gmail.com with the batch number and sanitized message. Do not email confidential journals.

Use smaller independent batches when HTTP or proxy time limits are short. The parser limit is not a response-time guarantee. Expanded cell text is limited to 20,971,520 characters. Use plain decimal text for numbers Excel cannot store exactly.

**Removal** permanently loses custom batches, inline files, staged details, trace fields and duplicate claims. Standard entries remain. Reinstallation starts with empty history. Visible ledger references can still block a repeat, but previous file fingerprints and historical reference reservations are lost. Retain backups. This history is not certified or protected from database administrators.

