from odoo import fields, models


class BatchDetail(models.AbstractModel):
    _name = 'gt.journal.import.detail'
    _description = 'Journal import detail'

    batch_id = fields.Many2one('gt.journal.import.batch', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='batch_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='batch_id.currency_id')


class ImportLine(models.Model):
    _name = 'gt.journal.import.line'
    _inherit = 'gt.journal.import.detail'
    _description = 'Staged journal item'
    _order = 'row_number, id'
    _rec_name = 'entry_id'

    row_number = fields.Integer(required=True)
    raw = fields.Json(required=True)
    entry_id = fields.Char()
    journal_code = fields.Char()
    accounting_date = fields.Date()
    reference = fields.Char()
    account_code = fields.Char()
    label = fields.Char()
    partner_reference = fields.Char()
    due_date = fields.Date()
    journal_id = fields.Many2one('account.journal')
    account_id = fields.Many2one('account.account')
    partner_id = fields.Many2one('res.partner')
    debit = fields.Monetary()
    credit = fields.Monetary()
    amounts_valid = fields.Boolean()
    entry_items = fields.Integer()
    entry_debit = fields.Monetary()
    entry_credit = fields.Monetary()
    entry_complete = fields.Boolean()
    errors = fields.Text()


class ImportIssue(models.Model):
    _name = 'gt.journal.import.issue'
    _inherit = 'gt.journal.import.detail'
    _description = 'Journal validation issue'
    _order = 'row_number, id'
    _rec_name = 'code'

    row_number = fields.Integer()
    entry_id = fields.Char()
    field_name = fields.Char()
    code = fields.Char(required=True)
    message = fields.Text(required=True)
    severity = fields.Selection([('error', 'Blocking'), ('warning', 'Warning')], default='error', required=True)
    expected = fields.Char()
    actual = fields.Char()


class JournalSummary(models.Model):
    _name = 'gt.journal.import.summary'
    _inherit = 'gt.journal.import.detail'
    _description = 'Journal control totals'
    _rec_name = 'journal_code'

    journal_code = fields.Char()
    entries = fields.Integer()
    items = fields.Integer()
    debit = fields.Monetary()
    credit = fields.Monetary()
    difference = fields.Monetary()
    complete = fields.Boolean()
