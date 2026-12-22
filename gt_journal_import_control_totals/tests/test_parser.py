import csv
from io import BytesIO, StringIO
from zipfile import ZipFile, ZIP_DEFLATED

from openpyxl import load_workbook

from odoo.tests.common import TransactionCase

from ..services.exports import template, csv_bytes
from ..services.file_parser import parse, InvalidFile, HEADERS, MAX_SIZE, MAX_ROWS


def workbook(cell=None, value=None, extra=False):
    book = load_workbook(BytesIO(template('xlsx')))
    if cell:
        book.active[cell] = value
    if extra:
        book.create_sheet('Extra')['A1'] = 'Other data'
    stream = BytesIO()
    book.save(stream)
    return stream.getvalue()


class TestParser(TransactionCase):
    def reject(self, data, code, ext='csv'):
        with self.assertRaises(InvalidFile) as error:
            parse('file.' + ext, data)
        self.assertEqual(error.exception.code, code)

    def test_01_csv(self):
        self.assertEqual(len(parse('f.csv', template('csv')[3:])), 4)

    def test_02_xlsx(self):
        self.assertEqual(parse('f.xlsx', template('xlsx'))[0][1]['accounting_date'], '2026-01-15')

    def test_03_bom(self):
        self.assertEqual(parse('f.csv', template('csv'))[0][1]['label'], 'Rent expense')

    def test_04_reordered(self):
        rows = list(csv.reader(StringIO(template('csv').decode('utf-8-sig'))))
        self.assertEqual(parse('f.csv', csv_bytes([r[::-1] for r in rows])), parse('f.csv', template('csv')))

    def test_05_missing(self):
        self.reject(csv_bytes([HEADERS[1:]]), 'missing_header')
        self.reject(csv_bytes([(*HEADERS, 'typo')]), 'unknown_header')

    def test_06_duplicate(self):
        self.reject(csv_bytes([(*HEADERS, 'debit')]), 'duplicate_header')

    def test_07_format(self):
        for ext in ('xls', 'xlsm', 'exe'):
            self.reject(template('xlsx'), 'format', ext)

    def test_08_corrupt(self):
        self.reject(b'PK\x03\x04bad', 'malformed', 'xlsx')

    def test_09_empty(self):
        self.reject(b'', 'empty')

    def test_10_formula(self):
        self.reject(workbook('G2', '=1+2'), 'formula', 'xlsx')

    def test_11_limits(self):
        self.reject(b'x' * (MAX_SIZE + 1), 'size')
        self.reject(csv_bytes([HEADERS]) + b'x\n' * (MAX_ROWS + 1), 'row_limit')
        self.reject(csv_bytes([HEADERS]) + b'x' * 4097, 'cell_limit')

    def test_12_identifiers(self):
        self.assertEqual(parse('f.xlsx', workbook('E2', '0012'))[0][1]['account_code'], '0012')
        self.reject(workbook('E2', 12), 'identifier', 'xlsx')

    def test_14_extra(self):
        self.reject(workbook(extra=True), 'extra_sheet', 'xlsx')

    def test_15_csv_injection(self):
        rows = csv.reader(StringIO(csv_bytes([[' =1', '@X', 'a,"\nb']]).decode('utf-8-sig')))
        self.assertEqual(next(rows), ["' =1", "'@X", 'a,"\nb'])

    def test_65_package_security(self):
        for name, body, code in (
            ('xl/vbaProject.bin', b'macro', 'unsafe_package'),
            ('../escape.xml', b'<root/>', 'unsafe_package'),
            ('xl/links.rels', b'<Relationship TargetMode="External"/>', 'external'),
            ('xl/large.xml', b'x' * 1000000, 'unsafe_package'),
        ):
            data = BytesIO(template('xlsx'))
            with ZipFile(data, 'a', ZIP_DEFLATED) as archive:
                archive.writestr(name, body)
            self.reject(data.getvalue(), code, 'xlsx')
