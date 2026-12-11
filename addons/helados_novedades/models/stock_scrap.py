from odoo import api, fields, models

MOTIVOS_DANO = [
    ("empaque", "Empaque roto o estropeado"),
    ("cadena_frio", "Derretido (se rompió la cadena de frío)"),
    ("golpe", "Golpeado en el transporte"),
    ("vencido", "Vencido"),
    ("otro", "Otro"),
]


class StockScrap(models.Model):
    _name = "stock.scrap"
    _inherit = ["stock.scrap", "mail.activity.mixin"]

    # --- HU10: productos dañados (RN13) -----------------------------------------
    motivo_dano = fields.Selection(MOTIVOS_DANO, string="Motivo del daño", tracking=True)
    reportado_por_id = fields.Many2one("res.users", string="Reportado por", readonly=True)
    nota_dano = fields.Char(string="Detalle")
    standard_price = fields.Float(related="product_id.standard_price", string="Costo unitario")
    currency_id = fields.Many2one(related="company_id.currency_id")
    valor_baja = fields.Monetary(
        string="Valor de la baja", compute="_compute_valor_baja", store=True,
        help="Cantidad dada de baja × precio de compra.",
    )

    @api.depends("scrap_qty", "product_id.standard_price", "product_uom_id")
    def _compute_valor_baja(self):
        for scrap in self:
            cantidad = scrap.product_uom_id._compute_quantity(scrap.scrap_qty, scrap.product_id.uom_id) \
                if scrap.product_uom_id else scrap.scrap_qty
            scrap.valor_baja = cantidad * scrap.product_id.standard_price
