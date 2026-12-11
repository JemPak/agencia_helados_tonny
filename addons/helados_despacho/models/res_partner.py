from odoo import models

CAMPOS_DE_ENTREGA = {"street", "street2", "city", "phone"}


class ResPartner(models.Model):
    _inherit = "res.partner"

    def write(self, vals):
        """HU12 E3: si cambian los datos de entrega de un cliente, los pedidos que
        aún no se despachan deben confirmarse de nuevo."""
        res = super().write(vals)
        if CAMPOS_DE_ENTREGA & set(vals):
            self.env["sale.order"].sudo()._helados_pedidos_por_despachar(self)._helados_desconfirmar_direccion(
                self.env._("cambiaron los datos de entrega del cliente.")
            )
        return res
