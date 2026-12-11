from odoo import Command, api, fields, models


class StockWarehouse(models.Model):
    _inherit = "stock.warehouse"

    @api.model
    def _helados_configurar_vencimientos(self):
        """HU06: configuración al instalar.

        - Ubicación «Vencidos» (cuarentena) fuera de la Cava: lo vencido se separa allí
          y no se puede cargar a un vehículo ni vender.
        - Estrategia de salida FEFO en todo el almacén: primero sale el lote que vence antes.
        - Solo la recepción pide lote: el bodeguero lo digita al recibir. En los cargues,
          entregas, devoluciones y en el Punto de Venta nadie digita lotes: Odoo los
          toma solo, por FEFO, al reservar.
        - El catálogo de Helados Tonny se controla por lote con fecha de vencimiento.
        """
        warehouse = self.env.ref("stock.warehouse0", raise_if_not_found=False)
        if not warehouse:
            return
        if not self.env.ref("helados_vencimientos.location_vencidos", raise_if_not_found=False):
            ubicacion = self.env["stock.location"].create({
                "name": "Vencidos",
                "usage": "internal",
                "location_id": warehouse.view_location_id.id,
                "company_id": warehouse.company_id.id,
            })
            self.env["ir.model.data"].create({
                "module": "helados_vencimientos",
                "name": "location_vencidos",
                "model": "stock.location",
                "res_id": ubicacion.id,
                "noupdate": True,
            })

        warehouse.view_location_id.removal_strategy_id = self.env.ref("product_expiry.removal_fefo")

        sin_lote = (
            warehouse.int_type_id | warehouse.pick_type_id | warehouse.out_type_id
            | self.env["pos.config"].search([]).picking_type_id
        )
        sin_lote.write({"use_create_lots": False, "use_existing_lots": False})
        warehouse.in_type_id.write({"use_create_lots": True, "use_existing_lots": True})

        self.env["product.template"]._helados_catalogo()._helados_activar_vencimiento()

    # --- Separación de vencidos (tarea programada diaria) -------------------------

    @api.model
    def _helados_separar_vencidos(self):
        """Pasa a la ubicación «Vencidos» todo lo vencido que esté en la Cava, el Local
        o los vehículos, y avisa al administrador (actividad en la transferencia).

        Devuelve las transferencias creadas (una por ubicación de origen)."""
        vencidos = self.env.ref("helados_vencimientos.location_vencidos", raise_if_not_found=False)
        warehouse = self.env.ref("stock.warehouse0", raise_if_not_found=False)
        if not vencidos or not warehouse:
            return self.env["stock.picking"]
        env = self.env(su=True)
        quants = env["stock.quant"].search([
            ("location_id.usage", "=", "internal"),
            ("location_id", "child_of", warehouse.view_location_id.id),
            ("location_id", "!=", vencidos.id),
            ("product_id.use_expiration_date", "=", True),
            ("lot_id", "!=", False),
            ("expiration_date", "<=", fields.Datetime.now()),
            ("quantity", ">", 0),
        ])
        transferencias = env["stock.picking"]
        for origen in quants.location_id:
            de_origen = quants.filtered(lambda q: q.location_id == origen)
            # Lo que ya estaba reservado se libera: un lote vencido no se despacha.
            liberados = env["stock.move.line"].search([
                ("location_id", "=", origen.id),
                ("lot_id", "in", de_origen.lot_id.ids),
                ("state", "not in", ("done", "cancel")),
                ("picked", "=", False),
            ]).move_id
            liberados._do_unreserve()
            picking = env["stock.picking"].create({
                "picking_type_id": warehouse.int_type_id.id,
                "location_id": origen.id,
                "location_dest_id": vencidos.id,
                "origin": self.env._("Separación de vencidos"),
                "move_ids": [Command.create({
                    "product_id": product.id,
                    "product_uom_qty": sum(de_origen.filtered(lambda q: q.product_id == product).mapped("quantity")),
                    "product_uom": product.uom_id.id,
                    "location_id": origen.id,
                    "location_dest_id": vencidos.id,
                }) for product in de_origen.product_id],
            })
            picking.action_confirm()
            for move in picking.move_ids:
                move.move_line_ids = [Command.clear()] + [Command.create({
                    "product_id": quant.product_id.id,
                    "lot_id": quant.lot_id.id,
                    "quantity": quant.quantity,
                    "product_uom_id": quant.product_id.uom_id.id,
                    "location_id": origen.id,
                    "location_dest_id": vencidos.id,
                }) for quant in de_origen.filtered(lambda q: q.product_id == move.product_id)]
            picking.move_ids.picked = True
            picking.with_context(skip_backorder=True, cancel_backorder=True, skip_expired=True).button_validate()
            # Los pedidos que tenían reservado un lote vencido toman otro lote, si lo hay.
            liberados._action_assign()
            picking._helados_avisar_administrador(
                self.env._("Productos vencidos separados de %s", origen.display_name),
                [
                    f"{q.product_id.display_name} – lote {q.lot_id.name}: {q.quantity:g} "
                    f"(venció {fields.Date.to_string(q.expiration_date.date()) if q.expiration_date else '-'})"
                    for q in de_origen
                ],
            )
            transferencias |= picking
        return transferencias
