from odoo import models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _helados_datos_de_contacto_faltantes(self):
        """RN02: el pedido a domicilio necesita dirección y teléfono del cliente."""
        self.ensure_one()
        entrega = self.partner_shipping_id
        faltan = []
        if not (entrega.street or "").strip():
            faltan.append(self.env._("dirección"))
        if not (entrega.city or "").strip():
            faltan.append(self.env._("municipio"))
        if not (entrega.phone or self.partner_id.phone):
            faltan.append(self.env._("teléfono"))
        return faltan

    def action_confirm(self):
        for order in self:
            faltan = order._helados_datos_de_contacto_faltantes()
            if faltan:
                raise UserError(self.env._(
                    "No se puede confirmar %(pedido)s: falta %(datos)s de %(cliente)s.",
                    pedido=order.name, datos=", ".join(faltan),
                    cliente=order.partner_shipping_id.display_name,
                ))
        return super().action_confirm()
