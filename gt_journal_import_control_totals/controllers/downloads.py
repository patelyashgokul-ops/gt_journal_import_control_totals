from odoo import http
from odoo.http import request

from ..services.exports import report, template


class Downloads(http.Controller):
    @http.route('/gt-journal-import/<int:batch_id>/<string:kind>', type='http',
                auth='user', methods=['GET'], readonly=True)
    def download(self, batch_id, kind):
        if kind not in ('csv', 'xlsx', 'errors'):
            return request.not_found()
        batch = request.env['gt.journal.import.batch'].search([('id', '=', batch_id)], limit=1)
        if not batch:
            return request.not_found()
        batch._authorize('read')
        data = report(batch.issue_ids) if kind == 'errors' else template(kind, request.env._)
        mime = ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                if kind == 'xlsx' else 'text/csv; charset=utf-8')
        filename = 'validation-errors.csv' if kind == 'errors' else 'journal-template.' + kind
        return request.make_response(data, [('Content-Type', mime), ('Cache-Control', 'private, no-store'),
                                            ('Content-Disposition', f'attachment; filename="{filename}"')])
