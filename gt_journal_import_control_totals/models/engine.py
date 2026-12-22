from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
import logging
from time import perf_counter

from psycopg2.errors import UniqueViolation

from odoo import Command, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .batch import CONTROLS, SIDES, validate
from .registry import REGISTRY, TRACE

_logger = logging.getLogger(__name__)


def digest(value):
    payload = json.dumps(value, sort_keys=True, separators=(',', ':'), default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


def money(value):
    return Decimal(str(value))


class ImportEngine(models.Model):
    _inherit = 'gt.journal.import.batch'

    snapshot = fields.Char(readonly=True)
    imported_by = fields.Many2one('res.users', readonly=True, ondelete='restrict')
    imported_at = fields.Datetime(readonly=True)
    imported_entries = fields.Integer(readonly=True)
    imported_rows = fields.Integer(readonly=True)
    imported_debit = fields.Monetary(readonly=True)
    imported_credit = fields.Monetary(readonly=True)
    duration = fields.Float(string='Import seconds', readonly=True, digits=(12, 3))
    failure = fields.Text(readonly=True)
    reconciled = fields.Boolean(string='Controls reconciled', readonly=True)
    claim_ids = fields.One2many(REGISTRY, 'batch_id', readonly=True)
    visible_entries = fields.Integer(compute='_compute_visible_entries')

    def _compute_visible_entries(self):
        for batch in self:
            batch.visible_entries = batch.env['account.move'].search_count(
                [('id', 'in', batch.claim_ids.move_id.ids)]) if batch.state == 'imported' else 0

    def action_entries(self):
        self.ensure_one()
        self._authorize('read')
        if self.state != 'imported':
            raise UserError(_('No completed import.'))
        moves = self.env['account.move'].search([('id', 'in', self.claim_ids.move_id.ids)])
        return dict(type='ir.actions.act_window', name=_('Current Journal Entries'),
                    res_model='account.move', view_mode='list,form', domain=[('id', 'in', moves.ids)],
                    views=[(self.env.ref('account.view_move_tree').id, 'list'),
                           (self.env.ref('account.view_move_form').id, 'form')],
                    context={'create': False})

    def _snapshot(self, results, lines, summaries):
        def evidence(records):
            exclude = {'id', 'create_uid', 'create_date', 'write_uid', 'write_date', 'batch_id'}
            names = [name for name, field in records._fields.items()
                     if field.store and not field.related and name not in exclude]
            return sorted(digest(row) for row in records.read(names, load=None))

        return digest([
            'entries-v2', self.company_id.id, self.currency_id.id, self.currency_id.rounding,
            self.filename, self.fingerprint, [self['expected_' + k] for k in CONTROLS],
            [self['actual_' + k] for k in CONTROLS], results, sorted(map(digest, lines)),
            sorted(map(digest, summaries)), evidence(self.line_ids), evidence(self.summary_ids),
        ])

    def _preflight(self):
        data = self.source.content or b''
        if not self.snapshot or hashlib.sha256(data).hexdigest() != self.fingerprint:
            raise ValidationError(_('Missing or changed validation evidence. Validate again.'))
        results, lines, summaries, issues = validate(self, data)
        if issues:
            raise ValidationError(issues[0]['message'])
        if self._snapshot(results, lines, summaries) != self.snapshot:
            raise ValidationError(_('Inputs, staging or accounting references changed. Validate again.'))
        groups = defaultdict(list)
        for line in lines:
            groups[line['entry_id']].append(line)
        return groups, summaries

    def _claim(self, groups):
        common = dict(batch_id=self.id, company_id=self.company_id.id)
        refs = [dict(common, kind='reference', journal_id=row['journal_id'],
                     reference=row['reference'], normalized=row['reference'].strip().casefold(),
                     entry_id=row['entry_id']) for row in (items[0] for items in groups.values())]
        refs.sort(key=lambda r: (r['journal_id'], r['normalized']))
        claims = self.env[REGISTRY].sudo().create([
            dict(common, kind='file', fingerprint=self.fingerprint), *refs])
        return {c.entry_id: c for c in claims if c.kind == 'reference'}

    def _drafts(self, groups):
        vals = []
        for key, rows in groups.items():
            first = rows[0]
            vals.append(dict(company_id=self.company_id.id, journal_id=first['journal_id'],
                             date=first['accounting_date'], ref=first['reference'], move_type='entry',
                             line_ids=[Command.create(dict(
                                 account_id=r['account_id'], name=r['label'], partner_id=r.get('partner_id'),
                                 date_maturity=r.get('due_date'), debit=float(r['debit']),
                                 credit=float(r['credit']))) for r in rows]))
        return self.env['account.move'].create(vals)

    def _reconcile_import(self, groups, summaries, moves):
        def check(ok):
            if not ok:
                raise ValidationError(self.env._('Created journal items differ from the validated source. Review accounting settings.'))

        self.env.flush_all()
        moves.line_ids.invalidate_recordset()
        moves.invalidate_recordset()
        moves.check_access('read')
        moves.line_ids.check_access('read')
        check(len(set(moves.ids)) == len(moves) == len(groups))
        journals = defaultdict(Counter)
        for rows, move in zip(groups.values(), moves):
            first = rows[0]
            check(move.state == 'draft' and move.move_type == 'entry' and move.company_id == self.company_id
                  and move.journal_id.id == first['journal_id'] and move.date == first['accounting_date']
                  and move.ref == first['reference'] and move.currency_id == self.currency_id)
            expected = Counter((r['account_id'], r['label'], r.get('partner_id', False),
                                r.get('due_date', False), r['debit'], r['credit']) for r in rows)
            actual = Counter()
            entry = Counter(entries=1, rows=len(move.line_ids), debit=Decimal(0), credit=Decimal(0))
            for item in move.line_ids:
                check(item.currency_id == self.currency_id and item.date == move.date
                      and item.company_id == self.company_id and item.journal_id == move.journal_id)
                actual[item.account_id.id, item.name, item.partner_id.id, item.date_maturity,
                       money(item.debit), money(item.credit)] += 1
                for side in SIDES:
                    entry[side] += money(item[side])
            check(expected == actual and entry['debit'] == entry['credit'])
            journals[move.journal_id.code].update(entry)
        totals = Counter()
        for summary in summaries:
            journal = journals[summary['journal_code']]
            check(all(journal[k] == summary['items' if k == 'rows' else k] for k in CONTROLS))
            totals.update(journal)
        for k in CONTROLS:
            check(totals[k] == money(self['expected_' + k]) == money(self['actual_' + k]))
        return {'imported_' + k: totals[k] for k in CONTROLS}

    def _execute_import(self):
        start = perf_counter()
        groups, summaries = self._preflight()
        claims = self._claim(groups)
        moves = self._drafts(groups)
        totals = self._reconcile_import(groups, summaries, moves)
        for key, move in zip(groups, moves):
            claims[key].write({'move_id': move.id})
        moves.invalidate_recordset(list(TRACE))
        self._save(dict(totals, state='imported', imported_at=fields.Datetime.now(),
                                            imported_by=self.env.uid, reconciled=True,
                                            duration=perf_counter() - start))

    def action_import_entries(self):
        self.ensure_one()
        self._lock_batch()
        batch = self._clean().with_company(self.company_id)
        for model in ('account.move', 'account.move.line'):
            batch.env[model].check_access('create')
            batch.env[model].check_access('read')
        if batch.state == 'imported':
            return batch.action_entries()
        if batch.state != 'validated':
            raise UserError(_('Validate this batch first.'))
        try:
            with batch.env.cr.savepoint():
                batch._execute_import()
        except UniqueViolation as exc:
            if not (exc.diag.constraint_name or '').startswith('gt_journal_import_registry'):
                raise
            message = _('Another import claimed this file or reference.')
        except AccessError:
            raise
        except UserError as exc:
            message = str(exc)
        except Exception as exc:
            _logger.error('Import batch %s failed (%s)', batch.id, type(exc).__name__)
            message = _('Unexpected accounting error. Contact your administrator with the batch number.')
        else:
            return {'type': 'ir.actions.client', 'tag': 'reload'}
        # The savepoint has rolled back. Keep the failure downloadable alongside
        # the unchanged source and staging until the next validation or edit.
        batch.env['gt.journal.import.issue'].sudo().create({
            'batch_id': batch.id, 'code': 'import_failure', 'message': message,
        })
        batch._save(dict(state='validation_failed', failure=message, snapshot=False,
                         blocking_count=1, issue_count=1))
        return {'type': 'ir.actions.client', 'tag': 'reload'}
