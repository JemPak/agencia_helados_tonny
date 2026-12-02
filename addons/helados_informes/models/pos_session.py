from odoo import api, fields, models


class PosSession(models.Model):
    _inherit = "pos.session"

    # El efectivo esperado y la diferencia de Odoo se recalculan al vuelo; se guardan
    # al cerrar para poder filtrar, ordenar y totalizar en la auditoría de cierres.
    auditoria_esperado = fields.Monetary(
        string="Efectivo esperado", compute="_compute_auditoria", store=True,
    )
    auditoria_contado = fields.Monetary(
        string="Efectivo contado", compute="_compute_auditoria", store=True,
    )
    auditoria_diferencia = fields.Monetary(
        string="Diferencia", compute="_compute_auditoria", store=True,
    )

    @api.depends("state", "cash_register_balance_end_real")
    def _compute_auditoria(self):
        for session in self:
            if session.state == "closed" and session.cash_control:
                session.auditoria_esperado = session.cash_register_balance_end
                session.auditoria_contado = session.cash_register_balance_end_real
                session.auditoria_diferencia = session.cash_register_difference
            else:
                session.auditoria_esperado = 0.0
                session.auditoria_contado = 0.0
                session.auditoria_diferencia = 0.0
