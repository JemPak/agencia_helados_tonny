from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class ReprogramarPedidos(models.TransientModel):
    """HU11 – El gerente pasa los pedidos de un vehículo con contingencia a otro
    vehículo y repartidor. Si la mercancía ya estaba cargada, se traslada de un
    vehículo al otro y la entrega sale del nuevo."""

    _name = "helados.reprogramar.pedidos"
    _description = "Reprogramar pedidos por contingencia"

    contingencia_id = fields.Many2one("helados.contingencia", required=True, readonly=True)
    vehiculo_origen_id = fields.Many2one(related="contingencia_id.ubicacion_id", string="Vehículo afectado")
    vehiculo_id = fields.Many2one(
        "stock.location", string="Nuevo vehículo", required=True,
        domain=lambda self: self.env["sale.order"]._domain_vehiculo(),
    )
    repartidor_id = fields.Many2one(
        "res.users", string="Nuevo repartidor", domain=[("share", "=", False)],
        help="Déjelo vacío para conservar el repartidor de cada pedido.",
    )
    pedido_ids = fields.Many2many(
        "sale.order", string="Pedidos a reprogramar",
        compute="_compute_pedido_ids", store=True, readonly=False,
    )

    @api.depends("contingencia_id")
    def _compute_pedido_ids(self):
        for wizard in self:
            wizard.pedido_ids = wizard.contingencia_id.pedido_ids

    def _validar(self):
        self.ensure_one()
        if not self.env.user.has_group("point_of_sale.group_pos_manager"):
            raise UserError(self.env._("Solo el gerente puede reprogramar pedidos."))
        if self.vehiculo_id == self.vehiculo_origen_id:
            raise UserError(self.env._("Elija un vehículo distinto del afectado."))
        self.env["sale.order"]._helados_check_vehiculo_en_servicio(self.vehiculo_id.id)
        if not self.pedido_ids:
            raise UserError(self.env._("Seleccione al menos un pedido."))
        ajenos = self.pedido_ids - self.contingencia_id.pedido_ids
        if ajenos:
            raise UserError(self.env._(
                "Estos pedidos no están pendientes en %(vehiculo)s: %(pedidos)s",
                vehiculo=self.vehiculo_origen_id.display_name, pedidos=", ".join(ajenos.mapped("name")),
            ))

    def _trasladar_mercancia(self, pedido, entregas):
        """Pasa del vehículo afectado al nuevo lo que falta entregar del pedido."""
        env = self.env(su=True)
        origen, destino = self.vehiculo_origen_id, self.vehiculo_id
        cantidades = {}
        for move in entregas.move_ids.filtered(lambda m: m.state not in ("done", "cancel")):
            cantidades[move.product_id] = cantidades.get(move.product_id, 0.0) + move.product_qty
        entregas = entregas.sudo()
        entregas.do_unreserve()
        warehouse = env.ref("stock.warehouse0")
        traslado = env["stock.picking"].create({
            "picking_type_id": warehouse.int_type_id.id,
            "location_id": origen.id,
            "location_dest_id": destino.id,
            "origin": f"{self.contingencia_id.name} – {pedido.name}",
            "move_ids": [Command.create({
                "product_id": product.id, "product_uom_qty": qty, "product_uom": product.uom_id.id,
                "location_id": origen.id, "location_dest_id": destino.id,
            }) for product, qty in cantidades.items()],
        })
        traslado.action_confirm()
        traslado.action_assign()
        if traslado.state != "assigned":
            raise UserError(self.env._(
                "En %(vehiculo)s no está completa la mercancía del pedido %(pedido)s: revise el vehículo "
                "antes de reprogramarlo.", vehiculo=origen.display_name, pedido=pedido.name,
            ))
        for move in traslado.move_ids:
            move.quantity = move.product_uom_qty
        traslado.move_ids.picked = True
        traslado.with_context(skip_backorder=True, cancel_backorder=True).button_validate()
        # Al entrar a un vehículo (que está dentro de Salida), Odoo aplica su regla
        # Salida -> Cliente y crea otra entrega para lo trasladado: se cancela, la
        # entrega es la del pedido.
        entregas_extra = traslado.move_ids.move_dest_ids.filtered(
            lambda m: m.state not in ("done", "cancel") and m.picking_id not in entregas
        )
        entregas_extra._action_cancel()
        # La entrega del pedido venía encadenada al cargue, que dejó la mercancía en
        # el vehículo afectado: ahora reserva directamente en el nuevo vehículo.
        entregas.move_ids.filtered(lambda m: m.state not in ("done", "cancel")).write({
            "procure_method": "make_to_stock",
            "move_orig_ids": [Command.clear()],
        })
        return traslado

    def action_reprogramar(self):
        self._validar()
        resumen = []
        for pedido in self.pedido_ids:
            valores = {"vehiculo_id": self.vehiculo_id.id}
            if self.repartidor_id:
                valores["repartidor_id"] = self.repartidor_id.id
            cargado = pedido._helados_cargues().filtered(lambda p: p.state == "done")
            entregas = pedido._helados_entregas().filtered(lambda p: p.state not in ("done", "cancel"))
            if cargado and entregas:
                traslado = self._trasladar_mercancia(pedido, entregas)
                pedido.with_context(helados_traslado_vehiculo=True).write(valores)
                entregas.sudo().action_assign()
                detalle = self.env._("mercancía trasladada (%s)", traslado.name)
            else:
                pedido.write(valores)
                detalle = self.env._("aún no estaba cargado")
            pedido.message_post(body=self.env._(
                "Reprogramado por la contingencia %(contingencia)s: ahora va en %(vehiculo)s; %(detalle)s.",
                contingencia=self.contingencia_id.name, vehiculo=self.vehiculo_id.display_name, detalle=detalle,
            ))
            resumen.append(f"{pedido.name}: {detalle}")
        self.contingencia_id.message_post(body=self.env._(
            "Pedidos reprogramados a %(vehiculo)s: %(pedidos)s",
            vehiculo=self.vehiculo_id.display_name, pedidos="; ".join(resumen),
        ))
        return {"type": "ir.actions.act_window_close"}
