import csv
from io import StringIO

from odoo import Command
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools.binary import BinaryBytes

from ..models.batch import GROUP
from ..services.file_parser import HEADERS


class ImportCase(TransactionCase):
    @classmethod
    def company(cls, name, currency='base.USD'):
        return cls.env['res.company'].create(dict(name=name, currency_id=cls.env.ref(currency).id))

    @classmethod
    def user(cls, name, company, group=GROUP):
        return new_test_user(cls.env, login=name, groups='base.group_user,account.group_account_user,' + group, context={'no_reset_password': True},
                             company_id=company.id, company_ids=[Command.set(company.ids)])

    @classmethod
    def journal(cls, code, company):
        return cls.env['account.journal'].with_company(company).create(
            dict(name='Journal ' + code, code=code, company_id=company.id, type='general'))

    @classmethod
    def account(cls, code, company):
        return cls.env['account.account'].with_company(company).create(
            dict(name='Account ' + code, code=code, company_ids=[Command.set(company.ids)],
                 account_type='expense'))

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.co = cls.company('Control tests')
        cls.other = cls.company('Outside')
        cls.owner = cls.user('import_owner', cls.co)
        cls.outside = cls.user('import_outside', cls.other)
        cls.manager = cls.user('import_manager', cls.co, GROUP.replace('accountant', 'manager'))
        cls.normal = cls.user('non_import', cls.co, 'account.group_account_user')
        cls.j1 = cls.journal('GT01', cls.co)
        cls.j2 = cls.journal('GT02', cls.co)
        cls.acc = cls.account('001200', cls.co)
        cls.offset = cls.account('001201', cls.co)
        cls.partner = cls.env['res.partner'].create(dict(name='Control partner', ref='GT-P', company_id=cls.co.id))
        cls.Batch = cls.env['gt.journal.import.batch'].with_user(cls.owner).with_context(allowed_company_ids=cls.co.ids)

    def entry(self, key='A', journal=None, ref='GT-162'):
        common = dict(entry_id=key, journal_code=(journal or self.j1).code, reference=ref,
                      label='Test item', accounting_date='2026-01-15')
        return [dict(common, account_code=self.acc.code, debit='10.50'),
                dict(common, account_code=self.offset.code, credit='10.50')]

    def csv(self, rows):
        stream = StringIO(newline='')
        writer = csv.DictWriter(stream, HEADERS)
        writer.writeheader()
        writer.writerows(rows)
        return BinaryBytes(stream.getvalue().encode())

    def batch(self, rows=None, **kwargs):
        vals = dict(company_id=self.co.id, filename='journal.csv', source=self.csv(rows or self.entry()),
                    expected_entries=1, expected_rows=2, expected_debit=10.5, expected_credit=10.5)
        return self.Batch.create(dict(vals, **kwargs))

    def check_batch(self, code=None, rows=None, **kwargs):
        batch = self.batch(rows, **kwargs)
        batch.action_validate()
        if code:
            self.assertEqual(batch.state, 'validation_failed')
            self.assertIn(code, batch.issue_ids.mapped('code'))
        else:
            self.assertEqual(batch.state, 'validated', batch.issue_ids.mapped('code'))
            self.assertFalse(batch.blocking_count)
        return batch

    def two(self, rows, code=None):
        return self.check_batch(code, rows, expected_entries=2, expected_rows=4, expected_debit=21, expected_credit=21)
