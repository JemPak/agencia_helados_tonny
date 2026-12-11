from odoo import api, fields, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    _inherit = "stock.picking"

    es_cargue_pedido = fields.Boolean(
        compute="_compute_es_cargue_pedido",
        help="Cargue a un vehículo de un pedido a domicilio (primer paso del despacho).",
    )
    # --- HU09: verificación del alistamiento contra el pedido (RN12) ----------
    verificado_por_id = fields.Many2one("res.users", string="Alistamiento verificado por", readonly=True, copy=False)
    fecha_verificacion = fields.Datetime(string="Fecha de verificación", readonly=True, copy=False)
    cantidades_verificadas = fields.Json(readonly=True, copy=False)

    @api.depends("sale_id", "picking_type_id")
    def _compute_es_cargue_pedido(self):
        for picking in self:
            picking.es_cargue_pedido = bool(
                picking.sale_id
                and picking.picking_type_id
                and picking.picking_type_id == picking.picking_type_id.warehouse_id.pick_type_id
            )

    def _helados_cantidades_actuales(self):
        return {str(move.id): move.quantity for move in self.move_ids.filtered(lambda m: m.state != "cancel")}

    def _helados_diferencias_alistamiento(self):
        """[(producto, pedido, alistado)] de los productos donde lo alistado no es lo pedido."""
        self.ensure_one()
        por_producto = {}
        for move in self.move_ids.filtered(lambda m: m.state != "cancel"):
            pedido, alistado = por_producto.get(move.product_id, (0.0, 0.0))
            por_producto[move.product_id] = (pedido + move.product_uom_qty, alistado + move.quantity)
        return [
            (product, pedido, alistado)
            for product, (pedido, alistado) in por_producto.items()
            if product.uom_id.compare(pedido, alistado) != 0
        ]

    def action_verificar_alistamiento(self):
        """El bodeguero confirma que lo alistado coincide con el pedido."""
        for picking in self:
            if not picking.es_cargue_pedido or picking.state in ("done", "cancel"):
                raise UserError(self.env._(
                    "%s no es un cargue pendiente de un pedido a domicilio.", picking.name,
                ))
            diferencias = picking._helados_diferencias_alistamiento()
            if diferencias:
                raise UserError(self.env._(
                    "Lo alistado en %(cargue)s no coincide con el pedido %(pedido)s:\n%(detalle)s",
                    cargue=picking.name, pedido=picking.sale_id.name,
                    detalle="\n".join(
                        self.env._("• %(producto)s: pedido %(pedido)s, alistado %(alistado)s",
                                   producto=p.display_name, pedido=pedido, alistado=alistado)
                        for p, pedido, alistado in diferencias
                    ),
                ))
            picking.write({
                "verificado_por_id": self.env.uid,
                "fecha_verificacion": fields.Datetime.now(),
                "cantidades_verificadas": picking._helados_cantidades_actuales(),
            })
            picking.message_post(body=self.env._("Alistamiento verificado contra el pedido %s.", picking.sale_id.name))
        return True

    def _helados_errores_despacho(self):
        self.ensure_one()
        errores = []
        if not self.sale_id.direccion_confirmada:
            errores.append(self.env._(
                "confirme con el cliente la dirección de entrega del pedido %s", self.sale_id.name,
            ))
        if not self.verificado_por_id:
            errores.append(self.env._("verifique el alistamiento contra el pedido"))
        elif self.cantidades_verificadas != self._helados_cantidades_actuales():
            errores.append(self.env._(
                "las cantidades cambiaron después de la verificación: verifique el alistamiento de nuevo"
            ))
        return errores

    def button_validate(self):
        for picking in self.filtered(lambda p: p.es_cargue_pedido and p.state not in ("done", "cancel")):
            errores = picking._helados_errores_despacho()
            if errores:
                raise UserError(self.env._(
                    "No se puede cargar %(cargue)s al vehículo: %(errores)s.",
                    cargue=picking.name, errores="; ".join(errores),
                ))
        return super().button_validate()
