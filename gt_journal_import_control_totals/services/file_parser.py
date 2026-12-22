import csv
import re
from datetime import datetime, time
from decimal import Decimal
from io import BytesIO, StringIO
from zipfile import ZipFile

from lxml import etree
from openpyxl import load_workbook

from odoo.tools.translate import LazyTranslate
_ = LazyTranslate(__name__, default_lang='en_US')

HEADERS = ('entry_id', 'journal_code', 'accounting_date', 'reference',
           'account_code', 'label', 'debit', 'credit', 'partner_reference', 'due_date')
IDENTIFIERS = {'entry_id', 'journal_code', 'reference', 'account_code', 'partner_reference'}
MAX_SIZE = 10 * 1024**2
MAX_ROWS = 10000


class InvalidFile(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def require(condition, code, message):
    if not condition:
        raise InvalidFile(code, message)


def _check_package(data):
    unsafe = _("Use a plain XLSX without macros, external links or embedded objects.")
    require(data.startswith(b'PK\x03\x04'), 'workbook', _("Invalid workbook signature."))
    require(data.count(b'PK\x01\x02') <= 128, 'zip_limit', _("Too many ZIP members."))
    with ZipFile(BytesIO(data)) as archive:
        parts = archive.infolist()
        names = {p.filename.casefold() for p in parts}
        require(len(names) == len(parts) <= 128 and sum(p.file_size for p in parts) <= 5 * MAX_SIZE,
                'zip_limit', _("Workbook exceeds package limits or has duplicate members."))
        for p in parts:
            name = p.filename.lower()
            require(not p.flag_bits & 1 and p.compress_type in (0, 8)
                    and p.file_size <= 200 * max(p.compress_size, 1)
                    and not re.search(r'(^/|\\|\.\.|:|externalLinks|activex|embeddings|vba|macrosheet)', name, re.I)
                    and name.endswith(('.xml', '.rels', '/')), 'unsafe_package', unsafe)
            if p.is_dir():
                continue
            with archive.open(p) as stream:
                raw = stream.read(p.file_size + 1)
            require(len(raw) == p.file_size and b'\0' not in raw and b'<!DOCTYPE' not in raw,
                    'unsafe_xml', unsafe)
            # Bound sparse dimensions and XML complexity before openpyxl allocates objects.
            count = last_row = 0
            coordinates = set()
            for event, node in etree.iterparse(BytesIO(raw), events=('end',), resolve_entities=False,
                                           no_network=True, load_dtd=False):
                count += 1
                tag = etree.QName(node).localname
                require(count <= (500000 if 'worksheets/' in name else 250000),
                        'xml_limit', _("Workbook XML is too complex."))
                if tag == 'Relationship':
                    require(node.get('TargetMode', '').lower() != 'external'
                            and not re.search(r'(^//|:|\\)', node.get('Target', '')), 'external', unsafe)
                if tag in ('Override', 'Default'):
                    require(not re.search('macro|vba|externalLink|oleObject', node.get('ContentType', ''), re.I),
                            'active_content', unsafe)
                if tag in ('f', 'formula', 'externalReference', 'oleObject', 'definedName'):
                    raise InvalidFile('formula', _("Remove formulas, defined names and links."))
                if tag == 'v' and node.text and node.getparent().get('t', 'n') == 'n':
                    # openpyxl converts numeric cells to binary floats before validation.
                    # Reject values that would lose digits during that conversion.
                    text = node.text
                    require(len(text) <= 64 and Decimal(text).is_finite()
                            and Decimal(text) == Decimal(str(float(text))),
                            'precision', _("Use exact Excel numbers or enter decimal amounts as text."))
                if tag == 'row':
                    number = int(node.get('r', '0'))
                    require(last_row < number <= MAX_ROWS + 1,
                            'row_limit', _("Use at most 10,000 data rows."))
                    last_row = number
                if tag == 'c':
                    address = node.get('r', '')
                    require(re.fullmatch('[A-P][1-9][0-9]{0,4}', address),
                            'column_limit', _("Use only columns A through P."))
                    require(address not in coordinates and address[1:] == node.getparent().get('r'),
                            'coordinate', _("Remove duplicate or misplaced cells."))
                    coordinates.add(address)
                if tag in ('v', 't'):
                    require(len(node.text or '') <= 4096, 'cell_limit', _("A cell exceeds 4,096 characters."))
                node.clear()


def _excel(data):
    _check_package(data)
    book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
    try:
        require('Entries' in book.sheetnames, 'sheet', _("Name the data worksheet Entries."))
        for sheet in book.worksheets:
            sheet.reset_dimensions()
            for number, cells in enumerate(sheet.iter_rows(), 1):
                values = []
                for cell in cells:
                    require(cell.data_type not in ('f', 'e'), 'formula', _("Remove Excel formulas and errors."))
                    value = cell.value
                    if isinstance(value, datetime) and value.time() == time.min:
                        value = value.date()
                    values.append(value)
                if sheet.title == 'Entries':
                    yield number, values
                elif sheet.title != 'Instructions':
                    require(all(v is None or v == '' for v in values), 'extra_sheet',
                            _("Move all data to Entries and remove extra data sheets."))
    finally:
        book.close()


def _csv(data):
    reader = csv.reader(StringIO(data.decode('utf-8-sig'), newline=''), strict=True)
    while True:
        number = reader.line_num + 1
        row = next(reader, None)
        if row is None:
            break
        yield number, row


def parse(filename, data):
    require(data, 'empty', _("Upload a non-empty file."))
    require(len(data) <= MAX_SIZE, 'size', _("Maximum upload size is 10 MiB."))
    suffix = filename.lower().split('.')[-1]
    require('.' in filename and suffix in ('csv', 'xlsx'), 'format', _("Choose a CSV or XLSX file."))
    rows = []
    characters = 0
    headers = None
    try:
        for number, values in (_csv(data) if suffix == 'csv' else _excel(data)):
            require(len(values) <= 16, 'column_limit', _("Use at most 16 columns."))
            cells = ['' if v is None else str(v) for v in values]
            characters += sum(map(len, cells))
            require(characters <= 2 * MAX_SIZE, 'text_limit', _("Excessive expanded cell text."))
            require(all(len(v) <= 4096 and '\0' not in v for v in cells),
                    'cell_limit', _("Remove NUL characters or cells longer than 4,096 characters."))
            if not any(cells):
                continue
            if headers is None:
                headers = [v.strip() for v in cells]
                used = list(filter(None, headers))
                require(len(set(used)) == len(used), 'duplicate_header', _("Remove duplicate headers."))
                unknown = set(used) - set(HEADERS)
                missing = set(HEADERS[:8]) - set(used)
                require(not unknown, 'unknown_header', _("Unknown columns: %s", ', '.join(sorted(unknown))[:200]))
                require(not missing, 'missing_header', _("Missing columns: %s", ', '.join(sorted(missing))))
                continue
            require(len(rows) < MAX_ROWS, 'row_limit', _("Use at most 10,000 data rows."))
            row = dict.fromkeys(HEADERS, '')
            for i, value in enumerate(cells):
                if value == '':
                    continue
                require(i < len(headers) and headers[i], 'unnamed', _("Data without header at row %s.", number))
                key = headers[i]
                require(key not in IDENTIFIERS or isinstance(values[i], str),
                        'identifier', _("Format identifiers as text at row %s.", number))
                row[key] = value
            rows.append((number, row))
    except InvalidFile:
        raise
    except Exception as exc:
        raise InvalidFile('malformed', _("Cannot read file. Check UTF-8 CSV or unencrypted XLSX structure.")) from exc
    require(rows, 'empty', _("No source data rows found."))
    return rows

