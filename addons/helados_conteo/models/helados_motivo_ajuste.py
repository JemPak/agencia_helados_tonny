from odoo import fields, models


class HeladosMotivoAjuste(models.Model):
    """Razón por la que el conteo físico no coincide con el sistema (RN16)."""

    _name = "helados.motivo.ajuste"
    _description = "Motivo de diferencia de inventario"
    _order = "sequence, id"

    name = fields.Char(string="Motivo", required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
