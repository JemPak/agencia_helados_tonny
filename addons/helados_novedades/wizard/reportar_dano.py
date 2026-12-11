from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.stock_scrap import MOTIVOS_DANO


class ReportarDano(models.TransientModel):
    """HU10 – El repartidor o el bodeguero reporta producto dañado: se da de baja
    de la ubicación donde está y se avisa al administrador (RN13)."""

    _name = "helados.reportar.dano"
    _description = "Reportar producto dañado"

    ubicacion_id = fields.Many2one(
        "stock.location", string="¿Dónde está?", required=True,
        domain=[("usage", "=", "internal")],
        default=lambda self: self._default_ubicacion(),
    )
    product_id = fields.Many2one(
        "product.product", string="Producto", required=True, domain=[("is_storable", "=", True)],
    )
    cantidad = fields.Float(string="Cantidad dañada", digits="Product Unit", required=True, default=1.0)
    disponible = fields.Float(string="Hay en la ubicación", compute="_compute_disponible", digits="Product Unit")
    motivo = fields.Selection(MOTIVOS_DANO, string="Motivo", required=True)
    nota = fields.Char(string="Detalle")

    @api.model
    def _default_ubicacion(self):
        """La del vehículo del repartidor si tiene una caja abierta; si no, la Cava."""
        session = self.env["pos.session"].search([
            ("user_id", "=", self.env.uid), ("state", "in", ("opening_control", "opened", "closing_control")),
        ], limit=1)
        if session.config_id.ubicacion_id:
            return session.config_id.ubicacion_id
        return self.env.ref("stock.stock_location_stock", raise_if_not_found=False)

    @api.depends("ubicacion_id", "product_id")
    def _compute_disponible(self):
        for wizard in self:
            wizard.disponible = wizard.product_id.sudo().with_context(
                location=wizard.ubicacion_id.id
            ).qty_available if wizard.product_id and wizard.ubicacion_id else 0.0

    def _validar(self):
        self.ensure_one()
        uom = self.product_id.uom_id
        if uom.compare(self.cantidad, 0) <= 0:
            raise UserError(self.env._("La cantidad dañada debe ser mayor que cero."))
        if uom.compare(self.cantidad, self.disponible) > 0:
            raise UserError(self.env._(
                "En %(ubicacion)s solo hay %(disponible)s de %(producto)s: no se pueden dar de baja %(cantidad)s.",
                ubicacion=self.ubicacion_id.display_name, disponible=self.disponible,
                producto=self.product_id.display_name, cantidad=self.cantidad,
            ))
        if self.motivo == "otro" and not (self.nota or "").strip():
            raise UserError(self.env._("Describa el daño en «Detalle» cuando el motivo es «Otro»."))

    def _crear_bajas(self):
        """Una baja por lote, empezando por lo que sale primero (lo que vence antes)."""
        self.ensure_one()
        env = self.env(su=True)
        Quant = env["stock.quant"]
        orden = "removal_date, in_date, id" if "removal_date" in Quant._fields else "in_date, id"
        quants = Quant.search([
            ("product_id", "=", self.product_id.id), ("location_id", "=", self.ubicacion_id.id),
            ("quantity", ">", 0),
        ], order=orden)
        por_lote = {}
        pendiente = self.cantidad
        for quant in quants:
            if self.product_id.uom_id.compare(pendiente, 0) <= 0:
                break
            tomar = min(quant.quantity, pendiente)
            por_lote[quant.lot_id] = por_lote.get(quant.lot_id, 0.0) + tomar
            pendiente -= tomar
        bajas = env["stock.scrap"]
        for lote, cantidad in por_lote.items():
            bajas |= env["stock.scrap"].create({
                "product_id": self.product_id.id,
                "product_uom_id": self.product_id.uom_id.id,
                "lot_id": lote.id,
                "scrap_qty": cantidad,
                "location_id": self.ubicacion_id.id,
                "origin": self.env._("Producto dañado"),
                "motivo_dano": self.motivo,
                "nota_dano": self.nota,
                "reportado_por_id": self.env.uid,
            })
        bajas.do_scrap()
        return bajas

    def action_reportar(self):
        self._validar()
        bajas = self._crear_bajas()
        motivo = dict(MOTIVOS_DANO)[self.motivo]
        self.env["helados.avisos"]._avisar(
            bajas[:1], "stock.group_stock_manager",
            self.env._("Producto dañado en %s", self.ubicacion_id.display_name),
            [
                self.env._("%(cantidad)s × %(producto)s", cantidad=self.cantidad, producto=self.product_id.display_name),
                self.env._("Motivo: %s", motivo) + (f" – {self.nota}" if self.nota else ""),
                self.env._("Reportado por %s", self.env.user.name),
            ],
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("Producto dado de baja"),
                "message": self.env._(
                    "%(cantidad)s × %(producto)s salieron de %(ubicacion)s. Se avisó al administrador.",
                    cantidad=self.cantidad, producto=self.product_id.display_name,
                    ubicacion=self.ubicacion_id.display_name,
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
