import csv
from datetime import date
from io import BytesIO, StringIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from .file_parser import HEADERS, IDENTIFIERS

SAMPLES = [
    ('001', 'MISC', '2026-01-15', 'JAN-001', '610000', 'Rent expense', '125.00', '0.00', '', ''),
    ('001', 'MISC', '2026-01-15', 'JAN-001', '210000', 'Rent accrual', '0.00', '125.00', '', ''),
    ('002', 'ADJ', '2026-01-31', 'JAN-002', '620000', 'Insurance', '50.00', '0.00', '', ''),
    ('002', 'ADJ', '2026-01-31', 'JAN-002', '130000', 'Prepayment', '0.00', '50.00', '', ''),
]


def csv_bytes(rows):
    out = StringIO(newline='')
    writer = csv.writer(out, quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow([safe_cell(v) for v in row])
    return out.getvalue().encode('utf-8-sig')


def safe_cell(value):
    text = '' if value is False or value is None else str(value)
    if text.lstrip().startswith(('=', '+', '-', '@', '＝', '＋', '－', '＠')) or text.startswith(('\t', '\r', '\n')):
        return "'" + text
    return text


def report(issues):
    keys = ('row_number', 'entry_id', 'field_name', 'code', 'severity', 'message', 'expected', 'actual')
    return csv_bytes([keys] + [[issue[k] or '' for k in keys] for issue in issues])


def template(kind, translate=str):
    if kind == 'csv':
        return csv_bytes([HEADERS, *SAMPLES])
    book = Workbook()
    sheet = book.active
    sheet.title = 'Entries'
    sheet.freeze_panes = 'A2'
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.fill = PatternFill('solid', fgColor='16445B')
        cell.font = Font(color='FFFFFF', bold=True)
        column = sheet.column_dimensions[cell.column_letter]
        column.width = max(len(cell.value) + 6, 20)
        if cell.value in IDENTIFIERS:
            column.number_format = '@'
    for sample in SAMPLES:
        sheet.append(sample)
        for key, cell in zip(HEADERS, sheet[sheet.max_row]):
            if key in IDENTIFIERS:
                cell.number_format = '@'
            elif key in ('accounting_date', 'due_date'):
                cell.value = date.fromisoformat(cell.value) if cell.value else None
                cell.number_format = 'yyyy-mm-dd'
            elif key in ('debit', 'credit'):
                cell.value = float(cell.value)
                cell.number_format = 'General'
    guide = book.create_sheet('Instructions')
    guide.column_dimensions['A'].width = 110
    _ = translate
    for line in (
        _('Journal import • Company currency only'),
        _('Replace sample accounts and miscellaneous journal codes with valid codes for your company.'),
        _('Keep identifiers as text. Use YYYY-MM-DD and positive amounts on one side only.'),
        _('Use one reference per entry. Supply partner_reference and due_date for receivables and payables.'),
        _('Enter independent control totals on the batch. Samples total 2 entries, 4 rows, 175 per side.'),
    ):
        guide.append([line])
    guide['A1'].font = Font(bold=True, color='16445B')
    out = BytesIO()
    book.save(out)
    return out.getvalue()
