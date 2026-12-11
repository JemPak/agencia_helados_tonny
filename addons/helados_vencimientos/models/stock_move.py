from odoo import fields, models
from odoo.exceptions import UserError


class StockMove(models.Model):
    _inherit = "stock.move"

    def _helados_destino_de_venta(self):
        """True si la mercancía va hacia un cliente o hacia un punto de venta
        (vehículos y Local): de allí ya no vuelve a revisarse antes de venderse."""
        self.ensure_one()
        destino = self.location_dest_id
        if destino.usage == "customer":
            return True
        for xmlid in ("helados_base.location_vehiculos", "helados_base.location_local"):
            ubicacion = self.env.ref(xmlid, raise_if_not_found=False)
            if ubicacion and destino._child_of(ubicacion):
                return True
        return False

    def _update_reserved_quantity(self, need, location_id, lot_id=None, package_id=None, owner_id=None, strict=True):
        """HU06 E4: al reservar para vender o cargar un vehículo no se toman lotes
        vencidos. Las devoluciones a la Cava y la separación de vencidos sí los mueven."""
        if self.product_id.use_expiration_date and self._helados_destino_de_venta():
            self = self.with_context(with_expiration=fields.Datetime.now())
        return super()._update_reserved_quantity(need, location_id, lot_id, package_id, owner_id, strict)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def button_validate(self):
        # Antes que el aviso estándar de Odoo sobre lotes vencidos: en una recepción
        # no es un aviso, es un bloqueo.
        self.move_ids.move_line_ids._helados_validar_vencimiento_recibido()
        return super().button_validate()


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    def _action_done(self):
        self._helados_validar_vencimiento_recibido()
        return super()._action_done()

    def _helados_validar_vencimiento_recibido(self):
        """HU06 E1/E2: en una recepción cada lote debe traer fecha de vencimiento y no
        puede estar vencido."""
        ahora = fields.Datetime.now()
        sin_fecha, vencidos = [], []
        for ml in self:
            if (
                ml.picking_code != "incoming"
                or not ml.product_id.use_expiration_date
                or ml.product_uom_id.compare(ml.quantity, 0) <= 0
            ):
                continue
            fecha = ml.expiration_date or ml.lot_id.expiration_date
            lote = ml.lot_name or ml.lot_id.name or "-"
            if not fecha:
                sin_fecha.append(f"{ml.product_id.display_name} (lote {lote})")
            elif fecha <= ahora:
                vencidos.append(
                    f"{ml.product_id.display_name} (lote {lote}, venció {fields.Date.to_string(fecha.date())})"
                )
        errores = []
        if sin_fecha:
            errores.append(self.env._("Falta la fecha de vencimiento de: %s", ", ".join(sin_fecha)))
        if vencidos:
            errores.append(self.env._(
                "No se puede recibir mercancía vencida: %s. Devuélvala al proveedor.", ", ".join(vencidos),
            ))
        if errores:
            raise UserError("\n".join(errores))

