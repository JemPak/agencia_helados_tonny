from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # --- HU12: confirmar la dirección de entrega con el cliente (RN10) ----------

    direccion_confirmada = fields.Boolean(
        string="Dirección confirmada", readonly=True, copy=False, tracking=True,
        help="El administrador llamó al cliente y confirmó dirección y teléfono de entrega.",
    )
    direccion_confirmada_por_id = fields.Many2one(
        "res.users", string="Dirección confirmada por", readonly=True, copy=False,
    )
    fecha_confirmacion_direccion = fields.Datetime(
        string="Fecha de confirmación de la dirección", readonly=True, copy=False,
    )

    def action_confirmar_direccion(self):
        for order in self:
            if order.state == "cancel":
                raise UserError(self.env._("El pedido %s está cancelado.", order.name))
            faltan = order._helados_datos_de_contacto_faltantes()
            if faltan:
                raise UserError(self.env._(
                    "No se puede confirmar la dirección de %(pedido)s: falta %(datos)s de %(cliente)s.",
                    pedido=order.name, datos=", ".join(faltan), cliente=order.partner_shipping_id.display_name,
                ))
            entrega = order.partner_shipping_id
            order.write({
                "direccion_confirmada": True,
                "direccion_confirmada_por_id": self.env.uid,
                "fecha_confirmacion_direccion": fields.Datetime.now(),
            })
            order.message_post(body=self.env._(
                "Dirección confirmada con el cliente: %(direccion)s, %(municipio)s – tel. %(telefono)s",
                direccion=entrega.street, municipio=entrega.city,
                telefono=entrega.phone or order.partner_id.phone,
            ))
        return True

    def _helados_desconfirmar_direccion(self, motivo):
        for order in self.filtered("direccion_confirmada"):
            order.write({
                "direccion_confirmada": False,
                "direccion_confirmada_por_id": False,
                "fecha_confirmacion_direccion": False,
            })
            order.message_post(body=self.env._(
                "Hay que confirmar de nuevo la dirección: %s", motivo,
            ))

    def write(self, vals):
        cambia_entrega = "partner_shipping_id" in vals and self.filtered(
            lambda o: o.partner_shipping_id.id != vals["partner_shipping_id"]
        )
        res = super().write(vals)
        if cambia_entrega:
            cambia_entrega._helados_desconfirmar_direccion(self.env._("cambió la dirección de entrega."))
        return res

    @api.model
    def _helados_pedidos_por_despachar(self, partners):
        """Pedidos de esos contactos que aún no salen de la Cava."""
        pedidos = self.search([
            ("partner_shipping_id", "in", partners.ids),
            ("state", "in", ("draft", "sent", "sale")),
            ("direccion_confirmada", "=", True),
        ])
        return pedidos.filtered(lambda o: not o._helados_cargues().filtered(lambda p: p.state == "done"))
