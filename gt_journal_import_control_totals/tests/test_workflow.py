import hashlib
from io import BytesIO

from openpyxl import load_workbook

from odoo import Command
from odoo.tools.binary import BinaryBytes
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import HttpCase, new_test_user

from .common import ImportCase
from ..models.batch import GROUP
from ..services.file_parser import parse
from ..services.exports import report, template


class TestWorkflow(ImportCase):
    def changed(self, code, **changes):
        rows = self.entry()
        rows[0].update(changes)
        return self.check_batch(code, rows)

    def test_13_date(self):
        self.changed('date', accounting_date='01/02/2026')

    def test_16_valid(self):
        self.assertEqual(len(self.check_batch().line_ids), 2)

    def test_17_multi(self):
        batch = self.two(self.entry() + self.entry('B', self.j2, 'another'))
        self.assertEqual(len(batch.line_ids.journal_id), 2)

    def test_18_interleaved(self):
        a, b = self.entry(), self.entry('B', self.j2)
        batch = self.two([a[0], b[0], a[1], b[1]])
        self.assertEqual(batch.entry_ids.mapped('entry_items'), [2, 2])
        self.assertEqual(batch.entry_ids.mapped('entry_debit'), [10.5, 10.5])
        self.assertEqual(batch.line_ids.filtered(lambda l: l.entry_id == 'A').mapped('row_number'), [2, 4])

    def test_19_journal_missing(self):
        self.changed('journal_missing', journal_code='XXXX')

    def test_20_account_missing(self):
        self.changed('account_missing', account_code='9999999')

    def test_21_partner_missing(self):
        self.changed('partner_missing', partner_reference='NO-PARTNER')

    def test_23_amount(self):
        self.changed('amount', credit='-1')

    def test_24_one_side(self):
        self.changed('one_side', credit='9')

    def test_25_one_side(self):
        self.changed('one_side', debit='0')

    def test_26_amount(self):
        self.changed('amount', debit='NaN')

    def test_27_amount(self):
        self.changed('amount', debit='0.001')

    def test_28_entry_balance(self):
        self.changed('entry_balance', debit='9')

    def test_30_metadata(self):
        self.changed('metadata', reference='different')

    def test_22_foreign(self):
        self.account('999123', self.other)
        self.journal('OTH', self.other)
        b = self.changed('account_missing', journal_code='OTH', account_code='999123')
        self.assertIn('journal_missing', b.issue_ids.mapped('code'))

    def test_29_balance(self):
        rows = self.entry() + self.entry('B', self.j2)
        rows[0]['debit'], rows[2]['debit'] = '11', '10'
        b = self.two(rows, 'entry_balance')
        self.assertEqual(b.issue_ids.mapped('code').count('entry_balance'), 2)
        self.assertEqual(b.debit_difference, 0)

    def test_31_lock(self):
        self.co.fiscalyear_lock_date = '2026-01-15'
        self.check_batch('locked')

    def test_32_currency(self):
        self.acc.currency_id = self.env.ref('base.EUR')
        self.check_batch('account_currency')

    def test_33_match(self):
        b = self.check_batch()
        self.assertEqual((b.actual_entries, b.actual_rows, b.actual_debit, b.actual_credit), (1, 2, 10.5, 10.5))

    def test_34_entries(self):
        self.check_batch('control_entries', expected_entries=12)

    def test_35_rows(self):
        self.check_batch('control_rows', expected_rows=12)

    def test_36_debit(self):
        self.check_batch('control_debit', expected_debit=12)

    def test_37_credit(self):
        self.check_batch('control_credit', expected_credit=12)

    def test_38_incomplete(self):
        b = self.two(self.entry(), 'control_entries')
        self.assertEqual(b.blocking_count, 4)

    def test_39_summary(self):
        b = self.two(self.entry() + self.entry('B', self.j2))
        self.assertEqual(len(b.summary_ids), 2)
        for s in b.summary_ids:
            self.assertEqual((s.entries, s.items, s.debit, s.credit, s.difference), (1, 2, 10.5, 10.5, 0))

    def test_40_invalid(self):
        b = self.changed('amount', debit='text')
        self.assertFalse(b.totals_complete)
        self.assertEqual(b.line_ids[0].raw['debit'], 'text')

    def test_41_duplicate(self):
        self.two(self.entry() + self.entry('B', ref=' gt-162 '), 'duplicate')

    def test_42_same(self):
        self.assertEqual(self.check_batch().actual_entries, 1)

    def test_43_other(self):
        self.assertEqual(self.two(self.entry() + self.entry('B', self.j2)).actual_entries, 2)

    def test_44_existing(self):
        # Fixture only. No move is created by the validation workflow.
        move = self.env['account.move'].with_company(self.co).create(
            dict(journal_id=self.j1.id, ref=' gt-162 ', date='2026-01-15'))
        self.check_batch('existing')
        self.assertEqual(move.state, 'draft')

    def test_45_hash(self):
        b = self.check_batch()
        self.assertEqual(b.fingerprint, hashlib.sha256(self.csv(self.entry()).content).hexdigest())
        original = b.fingerprint
        b.action_validate()
        self.assertEqual(b.fingerprint, original)

    def test_46_own(self):
        b = self.check_batch()
        self.assertEqual(b.validated_by, self.owner)
        self.assertTrue(b.action_csv()['url'].endswith('/csv'))
        self.assertTrue(b.action_xlsx()['url'].endswith('/xlsx'))
        self.assertEqual(b.with_user(self.manager).read(['state'])[0]['state'], 'validated')

    def test_47_unauthorized(self):
        b = self.batch().with_user(self.normal)
        for method in (b.action_validate, b.action_csv, b.action_xlsx, b.action_report):
            with self.assertRaises(AccessError):
                method()

    def foreign(self, records):
        return records.with_user(self.outside).with_context(allowed_company_ids=self.other.ids)

    def test_48_batch(self):
        b = self.foreign(self.batch())
        with self.assertRaises(AccessError):
            b.read(['name'])
        with self.assertRaises(AccessError):
            b.action_validate()
        with self.assertRaises(AccessError):
            self.batch(company_id=self.other.id)

    def test_49_detail(self):
        b = self.changed('amount', debit='abc')
        for records in (b.line_ids, b.issue_ids, b.summary_ids):
            with self.assertRaises(AccessError):
                self.foreign(records).read(['company_id'])
            with self.assertRaises(AccessError):
                records.unlink()
            with self.assertRaises(AccessError):
                records.create({'batch_id': b.id})
            with self.assertRaises(AccessError):
                records.write({'batch_id': b.id})

    def test_50_attachment(self):
        b = self.batch()
        domain = [('res_model', '=', b._name), ('res_id', '=', b.id)]
        self.assertFalse(self.env['ir.attachment'].search(domain))
        with self.assertRaises(AccessError):
            self.foreign(b).read(['source'])
        attachment = self.env['ir.attachment'].create(dict(name='sample.csv', res_model=b._name,
                                                          res_id=b.id, raw=b'private'))
        with self.assertRaises(AccessError):
            self.foreign(attachment).read(['raw'])
        with self.assertRaises(AccessError):
            self.foreign(b).action_report()

    def test_51_state(self):
        b = self.batch()
        with self.assertRaises(AccessError):
            b.with_context(internal=True).write({'state': 'validated'})
        with self.assertRaises(AccessError):
            self.batch(state='validated')
        self.assertEqual(self.Batch.with_context(default_state='validated').create({}).state, 'draft')

    def test_52_totals(self):
        b = self.batch()
        for vals in ({'actual_credit': 1}, {'fingerprint': 'fake'}, {'validated_by': self.owner.id},
                     {'line_ids': [Command.clear()]}, {'issue_count': 0}):
            with self.assertRaises(AccessError):
                b.write(vals)

    def test_53_source(self):
        b = self.check_batch()
        b.source = self.csv(self.entry('B'))
        self.assertEqual(b.state, 'draft')
        self.assertFalse(b.line_ids or b.fingerprint)

    def test_54_controls(self):
        b = self.check_batch()
        b.expected_debit = 12
        self.assertEqual(b.state, 'draft')
        self.assertFalse(b.validated_at)

    def test_55_corrected(self):
        b = self.changed('amount', debit='=SUM()')
        self.assertIn(b"'=SUM()", report(b.issue_ids))
        b.source = self.csv(self.entry())
        b.action_validate()
        self.assertEqual(b.state, 'validated')
        self.assertFalse(b.issue_ids)

    def test_56_replace(self):
        other = self.check_batch()
        b = self.check_batch('control_rows', expected_rows=3)
        old = b.issue_ids
        b.action_validate()
        self.assertFalse(old.exists())
        self.assertEqual(len(b.issue_ids), 1)
        self.assertEqual(len(other.line_ids), 2)

    def test_57_no_moves(self):
        moves = self.env['account.move'].sudo()
        before = moves.search_count([])
        self.check_batch()
        self.changed('amount', debit='oops')
        self.assertEqual(moves.search_count([]), before)

    def test_58_partner(self):
        self.acc.write(dict(account_type='asset_receivable', reconcile=True))
        self.check_batch('maturity_required')
        rows = self.entry()
        rows[0].update(partner_reference=self.partner.ref, due_date='2026-02-01')
        self.assertEqual(self.check_batch(rows=rows).line_ids.partner_id, self.partner)

    def test_59_precision(self):
        with self.assertRaises(ValidationError):
            self.batch(expected_credit=10.501)

    def test_61_workbook(self):
        book = load_workbook(BytesIO(template('xlsx')))
        sheet = book.active
        for number, account in enumerate([self.acc, self.offset] * 2, 2):
            sheet[f'E{number}'] = account.code
            sheet[f'B{number}'] = (self.j1 if number < 4 else self.j2).code
        stream = BytesIO()
        book.save(stream)
        b = self.check_batch(source=BinaryBytes(stream.getvalue()), filename='../private/batch.xlsx',
                             expected_entries=2, expected_rows=4, expected_debit=175, expected_credit=175)
        self.assertEqual(b.filename, 'batch.xlsx')
        self.assertEqual(b.actual_credit, 175)

    def test_62_manager_isolation(self):
        manager = self.user('gt_outside_manager', self.other, GROUP.replace('accountant', 'manager'))
        b = self.check_batch().with_user(manager).with_context(allowed_company_ids=self.other.ids)
        with self.assertRaises(AccessError):
            b.action_report()

    def test_63_archived_account(self):
        self.acc.active = False
        self.check_batch('account_missing')

    def test_64_duplicate_partner(self):
        self.partner.copy({'ref': self.partner.ref})
        self.changed('partner_ambiguous', partner_reference=self.partner.ref)


class TestDownloads(HttpCase):
    def test_60_downloads(self):
        options = dict(groups='base.group_user,account.group_account_user,' + GROUP, context={'no_reset_password': True})
        owner = new_test_user(self.env, login='gt162_download', **options)
        peer = new_test_user(self.env, login='gt162_peer', **options)
        batch = self.env['gt.journal.import.batch'].with_user(owner).create({})
        batch.action_validate()
        self.authenticate(owner.login, owner.login)
        for ext in ('csv', 'xlsx'):
            response = self.url_open(batch._download(ext)['url'])
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(parse('file.' + ext, response.content)), 4)
        response = self.url_open(batch.action_report()['url'])
        self.assertIn(b'positive_control', response.content)
        self.authenticate(peer.login, peer.login)
        for kind in ('csv', 'xlsx', 'errors'):
            response = self.url_open(batch._download(kind)['url'])
            self.assertIn(response.status_code, (403, 404))
