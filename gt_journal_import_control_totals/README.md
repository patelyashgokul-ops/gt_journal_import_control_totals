# Journal Import with Control Totals

Golok Technology · Odoo 20 Community · OPL-1 · USD 19  
Support available at patelyash.gokul@gmail.com

## Workflow

Install with the Community account addon, openpyxl and lxml. Assign standard Accountant rights separately, then Journal Import Accountant to preparers or Journal Import Manager to reviewers. Managers can work on other preparers' batches within their active companies. Review role assignments after upgrading. Revalidate any batch validated before this upgrade.

Open Invoicing → Journal Import → My Import Batches. Select the company, download a template and replace all examples with real company codes and data. Enter the expected number of distinct entries, number of non-empty item rows, debit and credit from an independent summary. All four must be positive. Both money controls must match. Upload and select Validate. No journal entries are created or posted.

Review blocking issues, source lines and totals by journal. Differences are actual minus expected. Incomplete monetary totals are withheld. Download Issues provides quoted UTF-8 CSV with spreadsheet-sensitive fields escaped. Edit the inputs to clear stale results, then validate again. Validation records the original SHA-256, time and user. Deletion is available for the three pre-import states only.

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
