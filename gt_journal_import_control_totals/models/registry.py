from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError, ValidationError

from .batch import GROUP

REGISTRY = 'gt.journal.import.registry'
TRACE = {'gt_journal_import_batch_id', 'gt_journal_import_source_entry_id'}


class Registry(models.Model):
    _name = REGISTRY
    _description = 'Journal import claim'
    _check_company_auto = True
    _rec_name = 'batch_id'

    company_id = fields.Many2one('res.company', required=True, ondelete='restrict')
    batch_id = fields.Many2one('gt.journal.import.batch', required=True, index=True,
                               check_company=True, ondelete='restrict')
    kind = fields.Selection([('file', 'File'), ('reference', 'Reference')], required=True)
    fingerprint = fields.Char()
    journal_id = fields.Many2one('account.journal', check_company=True, ondelete='restrict')
    normalized = fields.Char()
    reference = fields.Char()
    entry_id = fields.Char()
    move_id = fields.Many2one('account.move', check_company=True, ondelete='restrict')

    _shape = models.Constraint("""CHECK (
        (kind = 'file' AND fingerprint IS NOT NULL AND fingerprint ~ '^[0-9a-f]{64}$'
         AND journal_id IS NULL AND normalized IS NULL AND move_id IS NULL
         AND reference IS NULL AND entry_id IS NULL)
        OR (kind = 'reference' AND fingerprint IS NULL AND journal_id IS NOT NULL
            AND coalesce(normalized,'') <> '' AND coalesce(reference,'') <> ''
            AND coalesce(entry_id,'') <> ''))""")
    _file = models.Constraint('UNIQUE(company_id, fingerprint)')
    # Bound index keys even for 4096-character Unicode references.
    _identity = models.UniqueIndex('(company_id, journal_id, md5(normalized)) WHERE kind = \'reference\'')
    _move = models.Constraint('UNIQUE(move_id)')
    _entry = models.Constraint('UNIQUE(batch_id, entry_id)')

    @api.constrains('company_id', 'batch_id', 'journal_id', 'move_id')
    def _check_links(self):
        for claim in self:
            if (claim.batch_id.company_id != claim.company_id
                    or claim.journal_id and claim.journal_id.company_id != claim.company_id
                    or claim.move_id and (claim.move_id.company_id != claim.company_id
                                          or claim.move_id.journal_id != claim.journal_id)):
                raise ValidationError(_('Inconsistent import claim.'))


class AccountMove(models.Model):
    _inherit = 'account.move'

    # The unique registry FK owns the link. Never store an unrestricted
    # reverse pointer that could reveal another preparer's batch through RPC.
    gt_journal_import_batch_id = fields.Many2one(
        'gt.journal.import.batch', compute='_compute_import', copy=False, groups=GROUP, string='Import Batch')
    gt_journal_import_source_entry_id = fields.Char(
        compute='_compute_import', copy=False, groups=GROUP, string='Source Entry ID')

    @api.depends_context('uid', 'company')
    def _compute_import(self):
        claims = self.env[REGISTRY].search([('move_id', 'in', self.ids)])
        by_move = {c.move_id.id: c for c in claims}
        for move in self:
            claim = by_move.get(move.id)
            move.gt_journal_import_batch_id = claim.batch_id if claim else False
            move.gt_journal_import_source_entry_id = claim.entry_id if claim else False

    @api.model_create_multi
    def create(self, vals_list):
        if any(TRACE.intersection(vals) for vals in vals_list):
            raise AccessError(_('Import links are assigned by the importer.'))
        return super().create(vals_list)

    def write(self, vals):
        if TRACE.intersection(vals):
            raise AccessError(_('Import links are permanent.'))
        return super().write(vals)

    @api.constrains('company_id', 'journal_id')
    def _check_import_company(self):
        # Check hidden claims too, including edits by non-import accountants.
        for claim in self.env[REGISTRY].sudo().search([('move_id', 'in', self.ids)]):
            if claim.move_id.company_id != claim.company_id:
                raise ValidationError(_('An imported entry cannot change company.'))

    @api.ondelete(at_uninstall=False)
    def _protect_import(self):
        if self.env[REGISTRY].sudo().search_count([('move_id', 'in', self.ids)], limit=1):
            raise UserError(_('Keep imported entries for audit. Cancel or reverse the entry instead.'))
