from odoo import api, models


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
