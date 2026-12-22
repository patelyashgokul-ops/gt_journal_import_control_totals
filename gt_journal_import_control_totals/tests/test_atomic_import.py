from datetime import date
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests.common import new_test_user

from .common import ImportCase, GROUP


class TestAtomic(ImportCase):
    def imported(self, batch):
        batch.action_import_entries()
        self.assertEqual(batch.state, 'imported', batch.failure)
        self.assertTrue(batch.reconciled)
        return batch.claim_ids.move_id

    def failed(self, batch):
        batch.action_import_entries()
        self.assertEqual(batch.state, 'validation_failed')
        self.assertTrue(batch.failure)
        self.assertEqual(batch.issue_ids.code, 'import_failure')
        self.assertEqual(batch.blocking_count, 1)
        self.assertFalse(batch.claim_ids)
        self.assertFalse(batch.imported_at)

    def test_58_72_drafts(self):
        rows = self.entry(ref=' Original ') + self.entry('B', self.j2, 'OTHER')
        rows[0].update(partner_reference='GT-P', due_date='2026-01-30')
        batch = self.two(rows)
        moves = self.imported(batch)
        self.assertEqual(len(moves), 2)
        self.assertEqual(set(moves.journal_id.ids), {self.j1.id, self.j2.id})
        self.assertEqual(set(moves.mapped('ref')), {' Original ', 'OTHER'})
        self.assertEqual((batch.imported_entries, batch.imported_rows, batch.imported_debit,
                          batch.imported_credit), (2, 4, 21, 21))
        for move in moves:
            self.assertEqual(move.state, 'draft')
            self.assertEqual(move.date, date(2026, 1, 15))
            self.assertEqual(len(move.line_ids), 2)
            self.assertFalse(move.origin_payment_id)
            self.assertFalse(move.line_ids.filtered('reconciled'))
            self.assertEqual({(l.account_id.id, l.name, l.debit, l.credit) for l in move.line_ids},
                             {(self.acc.id, 'Test item', 10.5, 0), (self.offset.id, 'Test item', 0, 10.5)})
            summary = batch.summary_ids.filtered(lambda s: s.journal_code == move.journal_id.code)
            self.assertEqual((summary.debit, summary.credit), (10.5, 10.5))
        partner_line = moves.line_ids.filtered('partner_id')
        self.assertEqual(partner_line.partner_id.id, self.partner.id)
        self.assertEqual(partner_line.date_maturity, date(2026, 1, 30))

    def test_73_74_extra(self):
        batch = self.check_batch()
        original = type(batch)._drafts

        def extra(record, groups):
            moves = original(record, groups)
            record.env['account.move.line'].create(dict(move_id=moves.id, account_id=self.acc.id, name='Extra'))
            return moves

        with patch.object(type(batch), '_drafts', extra):
            self.failed(batch)
        self.assertIn('differ', batch.failure)
        self.assertFalse(self.env['account.move'].search([('journal_id', '=', self.j1.id)]))

    def test_75_78_invalid(self):
        batch = self.batch()
        with self.assertRaises(UserError):
            batch.action_import_entries()
        for vals in [dict(source=self.csv(self.entry(ref='Changed'))), dict(expected_rows=3)]:
            batch.action_validate()
            batch.write(vals)
            with self.assertRaises(UserError):
                batch.action_import_entries()
        with self.assertRaises(AccessError):
            batch.write(dict(snapshot='forged'))
        batch.expected_rows = 2
        batch.action_validate()
        batch.line_ids[0].sudo().label = 'tampered'
        self.failed(batch)

    def test_79_journal(self):
        batch = self.check_batch()
        self.j1.active = False
        self.failed(batch)

    def test_technical_rollback(self):
        batch = self.check_batch()
        with self.assertLogs('odoo.addons.gt_journal_import_control_totals.models.engine', level='ERROR'):
            with patch.object(type(batch), '_reconcile_import', side_effect=RuntimeError('private diagnostic')):
                self.failed(batch)
        self.assertNotIn('private diagnostic', batch.failure)
        self.assertFalse(self.env['account.move'].search([('journal_id', '=', self.j1.id)]))

    def test_same_code_new_resolution(self):
        batch = self.check_batch()
        self.acc.code = '001299'
        self.account('001200', self.co)
        self.failed(batch)
        self.assertIn('changed', batch.failure)

    def test_untrusted_context(self):
        batch = self.check_batch()
        move = self.imported(batch.with_context(default_state='posted', default_ref='fake',
                                                 check_move_validity=False, default_move_type='out_invoice'))
        self.assertEqual((move.state, move.move_type, move.ref), ('draft', 'entry', 'GT-162'))
        self.assertEqual(move.create_uid.id, self.owner.id)
        with self.assertRaises(AccessError):
            batch.claim_ids.write(dict(reference='changed'))
        with self.assertRaises(AccessError):
            batch.line_ids.with_user(self.manager).write(dict(label='changed'))

    def test_80_account(self):
        batch = self.check_batch()
        self.acc.active = False
        self.failed(batch)

    def test_81_lock(self):
        batch = self.check_batch()
        self.co.fiscalyear_lock_date = '2026-01-15'
        self.failed(batch)

    def test_82_duplicate(self):
        batch = self.check_batch()
        self.env['account.move'].with_company(self.co).create(dict(journal_id=self.j1.id, ref=' gt-162 '))
        self.failed(batch)

    def test_83_currency(self):
        batch = self.check_batch()
        self.j1.currency_id = self.env.ref('base.EUR')
        self.failed(batch)

    def test_84_87_92_94_duplicates(self):
        batch = self.check_batch()
        move = self.imported(batch)
        self.assertEqual(batch.action_import_entries()['domain'], [('id', 'in', move.ids)])
        self.assertEqual(len(batch.claim_ids), 2)
        self.check_batch('file_used')
        self.check_batch('file_used', filename='renamed.csv')
        self.imported(self.check_batch(rows=self.entry(journal=self.j2)))
        move.ref = 'edited'
        move.button_cancel()
        self.check_batch('claimed', self.entry(ref=' gt-162 '))
        with self.assertRaises(UserError):
            move.unlink()
        self.assertTrue(move.exists())

    def test_88_company(self):
        self.journal('GT01', self.other)
        self.account('001200', self.other)
        self.account('001201', self.other)
        a = self.check_batch()
        self.imported(a)
        self.Batch = self.Batch.with_user(self.outside).with_context(allowed_company_ids=self.other.ids)
        b = self.check_batch(company_id=self.other.id)
        self.assertEqual(a.fingerprint, b.fingerprint)
        self.assertEqual(self.imported(b).company_id.id, self.other.id)

    def test_89_91_correction(self):
        batch = self.check_batch('control_rows', expected_rows=3)
        self.assertFalse(batch.claim_ids)
        batch.expected_rows = 2
        batch.action_validate()
        self.imported(batch)

    def test_95_101_rollback(self):
        rows = sum((self.entry(str(i), ref=str(i)) for i in range(3)), [])
        batch = self.check_batch(rows=rows, expected_entries=3, expected_rows=6,
                                 expected_debit=31.5, expected_credit=31.5)
        original = type(batch)._drafts
        for position in range(3):
            def fail(record, groups):
                for i, (key, lines) in enumerate(groups.items()):
                    original(record, {key: lines})
                    if i == position:
                        raise UserError('Injected failure')
            with patch.object(type(batch), '_drafts', fail):
                self.failed(batch)
            self.assertEqual(batch.failure, 'Injected failure')
            self.assertFalse(self.env['account.move'].search([('journal_id', '=', self.j1.id)]))
            batch.action_validate()
        self.assertEqual(len(self.imported(batch)), 3)
        self.assertEqual(len(self.imported(batch)), 3)

    def test_109_122_permissions(self):
        batch = self.check_batch()
        peer = self.user('peer_import', self.co)
        denied = new_test_user(self.env, login='no_account', groups='base.group_user,' + GROUP,
                               context={'no_reset_password': True},
                               company_id=self.co.id, company_ids=[(6, 0, self.co.ids)])
        self.assertFalse(denied.has_group('account.group_account_user'))
        for user in (peer, self.normal, denied, self.outside):
            other = batch.with_user(user).with_context(allowed_company_ids=user.company_ids.ids)
            with self.assertRaises(AccessError):
                other.action_import_entries()
            with self.assertRaises(AccessError):
                other.read(['source'])
        move = self.imported(batch.with_user(self.manager))
        self.assertEqual(batch.imported_by.id, self.manager.id)
        with self.assertRaises(AccessError):
            batch.with_user(peer).action_entries()
        with self.assertRaises(AccessError):
            batch.claim_ids.with_user(self.outside).with_context(allowed_company_ids=self.other.ids).read(['kind'])
        with self.assertRaises(AccessError):
            batch.claim_ids.create(dict(kind='file', company_id=self.co.id, batch_id=batch.id))
        with self.assertRaises(AccessError):
            batch.claim_ids.with_user(self.manager).unlink()
        for vals in [dict(imported_rows=0), dict(state='draft'), dict(source=False)]:
            with self.assertRaises(UserError):
                batch.write(vals)
        with self.assertRaises(UserError):
            batch.unlink()
        with self.assertRaises(UserError):
            batch.action_validate()
        with self.assertRaises(AccessError):
            move.write(dict(gt_journal_import_batch_id=False))
        with self.assertRaises(AccessError):
            move.create(dict(gt_journal_import_source_entry_id='fake'))
        self.assertFalse(move.with_user(peer).gt_journal_import_batch_id)

    def test_123_131_lifecycle(self):
        batch = self.check_batch()
        move = self.imported(batch)
        self.assertEqual(move.gt_journal_import_batch_id, batch)
        self.assertEqual(move.gt_journal_import_source_entry_id, 'A')
        self.assertTrue(batch.imported_at)
        self.assertEqual(batch.imported_by.id, self.owner.id)
        move.ref = 'reviewed'
        self.assertEqual(batch.line_ids[0].reference, 'GT-162')
        self.assertEqual(batch.imported_debit, 10.5)
        self.assertFalse(move.copy().gt_journal_import_batch_id)
        move.action_post()
        self.assertEqual(move.state, 'posted')
        reverse = move._reverse_moves()
        self.assertFalse(reverse.gt_journal_import_batch_id)
        self.assertFalse(reverse.gt_journal_import_source_entry_id)
        self.assertEqual(batch.visible_entries, 1)
        self.assertEqual(batch.action_entries()['views'][0], (self.env.ref('account.view_move_tree').id, 'list'))
        self.assertEqual(batch.action_entries()['domain'], [('id', 'in', move.ids)])

    def test_141_inline_evidence(self):
        batch = self.check_batch()
        self.imported(batch)
        original = batch.source.content
        domain = [('res_model', '=', batch._name), ('res_id', '=', batch.id), ('res_field', '=', 'source')]
        self.assertFalse(self.env['ir.attachment'].search(domain))
        with self.assertRaises(UserError):
            batch.with_context(import_file=True).write({'source': False})
        shadow = self.env['ir.attachment'].create(dict(name='other.csv', raw=b'other',
                                                       res_model=batch._name, res_id=batch.id))
        for action in (lambda: shadow.with_user(self.outside).with_context(
                allowed_company_ids=self.other.ids).write({'raw': b'new'}),
                lambda: shadow.with_user(self.outside).with_context(allowed_company_ids=self.other.ids).unlink()):
            with self.assertRaises(AccessError):
                action()
        shadow.unlink()
        batch.invalidate_recordset()
        self.assertEqual(batch.source.content, original)

    def test_incomplete_and_offsetting(self):
        self.check_batch('control_entries', expected_entries=2, expected_rows=4,
                         expected_debit=21, expected_credit=21)
        rows = self.entry() + self.entry('B', ref='other')
        rows[1]['credit'], rows[3]['credit'] = '10', '11'
        batch = self.two(rows, 'entry_balance')
        self.assertEqual(batch.issue_ids.mapped('code'), ['entry_balance'] * 2)
        self.assertFalse(batch.claim_ids)

    def test_cancel_preserves_reference(self):
        batch = self.check_batch()
        move = self.imported(batch)
        move.button_cancel()
        self.assertEqual(move.state, 'cancel')
        self.check_batch('file_used')
        self.assertEqual(batch.claim_ids.move_id, move)

    def test_native_import_state(self):
        result = self.Batch.load(['state'], [['imported']])
        self.assertTrue(result['messages'])
        self.assertFalse(result['ids'])

    def test_authorized_companies(self):
        self.owner.company_ids = [(4, self.other.id)]
        model = self.Batch.with_context(allowed_company_ids=[self.co.id, self.other.id])
        batch = model.create(dict(company_id=self.other.id, filename='other.csv',
                                  source=self.csv(self.entry()), expected_debit=10.5,
                                  expected_credit=10.5, expected_rows=2, expected_entries=1))
        batch.action_validate()
        self.assertIn('journal_missing', batch.issue_ids.mapped('code'))
        self.journal('GT01', self.other)
        self.account('001200', self.other)
        self.account('001201', self.other)
        batch.action_validate()
        self.assertEqual(self.imported(batch).company_id.id, self.other.id)
        self.assertEqual(self.imported(self.check_batch()).company_id.id, self.co.id)

    def test_company_currency_drafts(self):
        for currency, value in [('base.JPY', '100'), ('base.KWD', '10.125')]:
            self.env.ref(currency).active = True
            company = self.company('Ledger ' + currency, currency)
            self.journal('GT01', company)
            self.account('001200', company)
            self.account('001201', company)
            user = self.user('import_' + currency.split('.')[1], company)
            model = self.Batch.with_user(user).with_context(allowed_company_ids=company.ids)
            rows = self.entry()
            rows[0]['debit'] = rows[1]['credit'] = value
            batch = model.create(dict(company_id=company.id, filename='currency.csv',
                                      source=self.csv(rows), expected_rows=2, expected_entries=1,
                                      expected_debit=float(value), expected_credit=float(value)))
            batch.action_validate()
            self.assertEqual(batch.state, 'validated', batch.issue_ids.mapped('code'))
            move = self.imported(batch)
            self.assertEqual(move.currency_id.id, company.currency_id.id)
            self.assertEqual(sum(move.line_ids.mapped('debit')), float(value))
            self.assertEqual(sum(move.line_ids.mapped('credit')), float(value))

    def test_151_menu_visibility(self):
        mine = self.env.ref('gt_journal_import_control_totals.menu_mine').id
        review = self.env.ref('gt_journal_import_control_totals.menu_batches').id
        for user, expected in ((self.normal, set()), (self.owner, {mine}),
                               (self.manager, {mine, review})):
            menus = self.env['ir.ui.menu'].with_user(user).with_context(allowed_company_ids=self.co.ids)
            self.assertEqual({mine, review}.intersection(menus._visible_menu_ids()), expected)

    def test_sales_journal_blocked(self):
        sales = self.env['account.journal'].with_company(self.co).create({
            'name': 'Sales test', 'type': 'sale', 'code': 'SALE', 'company_id': self.co.id,
        })
        batch = self.check_batch('journal_type', rows=self.entry(journal=sales))
        with self.assertRaises(UserError):
            batch.action_import_entries()
        self.assertFalse(batch.claim_ids)
