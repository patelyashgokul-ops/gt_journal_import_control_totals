import hashlib
import re

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, LockError, ValidationError
from odoo.tools.binary import BinaryBytes

from ..services.file_parser import MAX_SIZE
from ..services.validation import CONTROLS, SIDES, amount, validate

GROUP = 'gt_journal_import_control_totals.group_accountant'
INPUTS = {'company_id', 'source', 'filename'} | {'expected_' + k for k in CONTROLS}
DETAILS = ('line_ids', 'summary_ids', 'issue_ids')
OPEN = ('draft', 'validation_failed', 'validated')


class JournalImportBatch(models.Model):
    _name = 'gt.journal.import.batch'
    _description = 'Journal import batch'
    _order = 'id desc'
    _unique_name = models.Constraint('UNIQUE(name)', 'Batch number must be unique.')

    name = fields.Char(string="Batch Number", required=True, readonly=True, copy=False)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    user_id = fields.Many2one('res.users', string='Responsible', required=True, readonly=True, index=True)
    filename = fields.Char()
    source = fields.Binary(attachment=False, copy=False)
    fingerprint = fields.Char(readonly=True)
    uploaded_at = fields.Datetime(readonly=True)
    validated_at = fields.Datetime(readonly=True)
    validated_by = fields.Many2one('res.users', readonly=True)
    state = fields.Selection([('draft', 'Draft'), ('validation_failed', 'Validation Failed'),
                              ('validated', 'Validated'), ('imported', 'Imported')], default='draft', required=True, readonly=True)
    expected_entries = fields.Integer()
    actual_entries = fields.Integer(readonly=True)
    entries_difference = fields.Integer(readonly=True)
    expected_rows = fields.Integer()
    actual_rows = fields.Integer(readonly=True)
    rows_difference = fields.Integer(readonly=True)
    expected_debit = fields.Monetary()
    actual_debit = fields.Monetary(readonly=True)
    debit_difference = fields.Monetary(readonly=True)
    expected_credit = fields.Monetary()
    actual_credit = fields.Monetary(readonly=True)
    credit_difference = fields.Monetary(readonly=True)
    totals_complete = fields.Boolean(readonly=True)
    counts_complete = fields.Boolean(readonly=True)
    issue_count = fields.Integer(readonly=True)
    blocking_count = fields.Integer(string="Issues", readonly=True)
    line_ids = fields.One2many('gt.journal.import.line', 'batch_id', readonly=True)
    entry_ids = fields.One2many('gt.journal.import.line', 'batch_id', readonly=True,
                                domain=[('entry_items', '>', 0)])
    issue_ids = fields.One2many('gt.journal.import.issue', 'batch_id', readonly=True)
    summary_ids = fields.One2many('gt.journal.import.summary', 'batch_id', readonly=True)

    def _authorize(self, operation):
        if not self.env.user.has_group(GROUP) or not self.env.user.has_group('account.group_account_user'):
            raise AccessError(_("Journal import and accounting access are required."))
        self.check_access(operation)
        if self and self.company_id - self.env.companies:
            raise AccessError(_("Activate the batch company first."))

    def _save(self, values):
        return super().write(values)

    def _lock_batch(self, operation='write'):
        self._authorize(operation)
        try:
            self.lock_for_update()
        except LockError:
            raise ValidationError(_("Batch in use. Refresh and retry.")) from None
        self.invalidate_recordset()
        self._authorize(operation)

    def _editable(self, operation='write'):
        self._lock_batch(operation)
        if any(b.state not in OPEN for b in self):
            raise ValidationError(_("This batch is closed."))

    def _clean(self):
        return self.with_context({
            'allowed_company_ids': self.env.companies.ids, 'lang': self.env.lang,
        })

    def _inputs(self, values):
        if values.keys() - INPUTS:
            raise AccessError(_("Only source, company and expected controls may be edited."))
        vals = dict(values)
        company = self.env['res.company'].browse(vals.get('company_id') or (
            self.company_id.id if self else self.env.company.id))
        if company not in self.env.companies:
            raise AccessError(_("Select an active authorized company."))
        if not self:
            vals['company_id'] = company.id
        for side in SIDES:
            key = 'expected_' + side
            if key in vals or (self and 'company_id' in vals):
                try:
                    amount(str(vals[key] if key in vals else self[key]), company.currency_id)
                except ValueError:
                    raise ValidationError(_("Enter a nonnegative total at company currency precision.")) from None
        for key in ('expected_entries', 'expected_rows'):
            if key in vals and (type(vals[key]) is not int or not 0 <= vals[key] <= 2147483647):
                raise ValidationError(_("Enter an integer count."))
        if 'source' in vals:
            value = vals['source']
            if isinstance(value, dict):
                if value.get('filename') and not vals.get('filename'):
                    vals['filename'] = value['filename']
                value = value.get('content')
            if isinstance(value, str) and len(value) > 4 * ((MAX_SIZE + 2) // 3):
                raise ValidationError(_("Maximum upload size is 10 MiB."))
            binary = self._fields['source'].convert_to_cache(value, self)
            if binary and binary.size > MAX_SIZE:
                raise ValidationError(_("Maximum upload size is 10 MiB."))
            vals['source'] = BinaryBytes(binary.content) if binary else False
            vals['uploaded_at'] = fields.Datetime.now() if binary else False
        if 'filename' in vals:
            name = re.split(r'[/\\]', vals['filename'] or '')[-1]
            vals['filename'] = re.sub(r'[^\w. -]', '_', name).strip(' .')[-160:]
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        self._authorize('create')
        clean = self._clean()
        prepared = []
        for values in vals_list:
            vals = clean._inputs(values)
            vals.update(clean._empty_results())
            vals.update(name=clean.env.ref('gt_journal_import_control_totals.sequence_batch').next_by_id(),
                        user_id=self.env.uid, state='draft')
            prepared.append(vals)
        return super(JournalImportBatch, clean).create(prepared).with_env(self.env)

    def _reset(self):
        for field in DETAILS:
            self[field].sudo().unlink()
        return self._empty_results()

    def _empty_results(self):
        return dict.fromkeys(['snapshot', 'failure', 'validated_at', 'validated_by', 'fingerprint', 'totals_complete',
                              'counts_complete', 'issue_count', 'blocking_count',
                              *('actual_' + k for k in CONTROLS), *(k + '_difference' for k in CONTROLS)], False)

    def write(self, vals):
        self._editable()
        for batch in self._clean():
            inputs = batch._inputs(vals)
            if inputs:
                super(JournalImportBatch, batch).write(dict(batch._reset(), state='draft', **inputs))
        return True

    def unlink(self):
        self._editable('unlink')
        return super().unlink()

    def action_validate(self):
        self.ensure_one()
        self._editable()
        batch = self._clean().with_company(self.company_id)
        batch.env['account.move'].check_access('create')
        data = batch.source.content or b''
        values = batch._reset()
        results, lines, summaries, issues = validate(batch, data)
        for field, records in zip(DETAILS, (lines, summaries, issues)):
            if records:
                # Only derived, server-built rows have elevated create rights.
                batch.env[self._fields[field].comodel_name].sudo().create(
                    [dict(row, batch_id=batch.id) for row in records])
        values.update(results, fingerprint=hashlib.sha256(data).hexdigest() if data else False,
                      validated_at=fields.Datetime.now(), validated_by=self.env.uid,
                      issue_count=len(issues), blocking_count=len(issues),
                      state='validation_failed' if issues else 'validated')
        batch._save(values)
        if not issues:
            batch._save({'snapshot': batch._snapshot(results, lines, summaries)})
        return True

    def _download(self, kind):
        self.ensure_one()
        self._authorize('read')
        return {'type': 'ir.actions.act_url', 'target': 'download',
                'url': f'/gt-journal-import/{self.id}/{kind}'}

    def action_csv(self):
        return self._download('csv')

    def action_xlsx(self):
        return self._download('xlsx')

    def action_report(self):
        return self._download('errors')
