from odoo import api, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    @api.model
    def _helados_pendientes_en_vehiculo(self, vehiculo):
        """Pedidos asignados al vehículo que todavía no se entregan."""
        pedidos = self.search([("vehiculo_id", "=", vehiculo.id), ("state", "=", "sale")])
        return pedidos.filtered(
            lambda o: o._helados_entregas().filtered(lambda p: p.state not in ("done", "cancel"))
            or o._helados_cargues().filtered(lambda p: p.state not in ("done", "cancel"))
        )

    def _helados_check_vehiculo_en_servicio(self, vehiculo_id):
        if not vehiculo_id:
            return
        fuera = self.env["helados.contingencia"]._vehiculos_fuera_de_servicio()
        if vehiculo_id in fuera.ids:
            raise UserError(self.env._(
                "%s está fuera de servicio por una contingencia abierta: asigne otro vehículo.",
                self.env["stock.location"].browse(vehiculo_id).display_name,
            ))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._helados_check_vehiculo_en_servicio(vals.get("vehiculo_id"))
        return super().create(vals_list)

    def write(self, vals):
        if "vehiculo_id" in vals:
            self._helados_check_vehiculo_en_servicio(vals["vehiculo_id"])
        return super().write(vals)
