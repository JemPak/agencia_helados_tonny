from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HeladosConteo(models.Model):
    """HU07 – Conteo físico de la Cava por referencia (RN16).

    El administrador (o el bodeguero) anota lo que cuenta en la Cava; el sistema
    calcula la diferencia con sus existencias. Para aplicar el conteo, cada
    diferencia debe tener un motivo. Al aplicarlo se ajustan las existencias y el
    conteo queda como historial.
    """

    _name = "helados.conteo"
    _description = "Conteo físico de inventario"
    _inherit = ["mail.thread"]
    _order = "fecha desc, id desc"

    name = fields.Char(string="Referencia", readonly=True, copy=False, default="/")
    fecha = fields.Date(default=fields.Date.context_today, required=True, tracking=True)
    location_id = fields.Many2one(
        "stock.location", string="Ubicación", required=True, tracking=True,
        default=lambda self: self.env.ref("stock.stock_location_stock", raise_if_not_found=False),
        domain=[("usage", "=", "internal")],
    )
    responsable_id = fields.Many2one(
        "res.users", string="Contado por", default=lambda self: self.env.user, required=True,
    )
    state = fields.Selection(
        [("borrador", "En conteo"), ("aplicado", "Aplicado"), ("cancelado", "Cancelado")],
        string="Estado", default="borrador", required=True, readonly=True, copy=False, tracking=True,
    )
    linea_ids = fields.One2many("helados.conteo.linea", "conteo_id", string="Referencias", copy=True)
    aplicado_por_id = fields.Many2one("res.users", string="Aplicado por", readonly=True, copy=False)
    fecha_aplicacion = fields.Datetime(string="Fecha de aplicación", readonly=True, copy=False)
    nota = fields.Text()
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company, required=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    lineas_con_diferencia = fields.Integer(compute="_compute_resumen", store=True)
    valor_diferencia = fields.Monetary(
        string="Valor de la diferencia", compute="_compute_resumen", store=True,
        help="Suma de (contado − sistema) × precio de compra de las referencias contadas.",
    )

    @api.depends("linea_ids.diferencia", "linea_ids.valor_diferencia", "linea_ids.contada")
    def _compute_resumen(self):
        for conteo in self:
            contadas = conteo.linea_ids.filtered("contada")
            conteo.lineas_con_diferencia = len(contadas.filtered("diferencia"))
            conteo.valor_diferencia = sum(contadas.mapped("valor_diferencia"))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("helados.conteo") or "/"
        conteos = super().create(vals_list)
        conteos.filtered(lambda c: not c.linea_ids).action_cargar_referencias()
        return conteos

    # --- Carga de referencias ---------------------------------------------------

    def _referencias_a_contar(self):
        """Todo el catálogo de Helados Tonny, más lo que haya en la ubicación."""
        self.ensure_one()
        Product = self.env["product.product"]
        categoria = self.env.ref("helados_base.categoria_helados", raise_if_not_found=False)
        productos = Product.search([("categ_id", "child_of", categoria.id), ("is_storable", "=", True)]) \
            if categoria else Product
        productos |= self.env["stock.quant"].search([
            ("location_id", "child_of", self.location_id.id), ("quantity", "!=", 0),
        ]).product_id
        return productos.sorted(lambda p: (p.default_code or "", p.id))

    def action_cargar_referencias(self):
        for conteo in self:
            conteo._check_borrador()
            ya = conteo.linea_ids.product_id
            conteo.linea_ids = [
                fields.Command.create({"product_id": product.id})
                for product in conteo._referencias_a_contar() - ya
            ]
            conteo.action_actualizar_sistema()

    def action_actualizar_sistema(self):
        """Toma de nuevo las existencias del sistema (pudieron moverse mientras se contaba)."""
        for conteo in self:
            conteo._check_borrador()
            for linea in conteo.linea_ids:
                linea.cantidad_sistema = linea.product_id.with_context(
                    location=conteo.location_id.id
                ).qty_available

    def _check_borrador(self):
        if self.state != "borrador":
            raise UserError(self.env._("El conteo %s ya no se puede modificar.", self.name))

    # --- Aplicar ------------------------------------------------------------------

    def _validar_para_aplicar(self):
        self.ensure_one()
        self._check_borrador()
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise UserError(self.env._("Solo el administrador de inventario puede aplicar un conteo."))
        contadas = self.linea_ids.filtered("contada")
        if not contadas:
            raise UserError(self.env._("Registre la cantidad contada de al menos una referencia."))
        sin_motivo = contadas.filtered(lambda l: l.diferencia and not l.motivo_id)
        if sin_motivo:
            raise UserError(self.env._(
                "Justifique la diferencia de estas referencias antes de aplicar el conteo:\n%s",
                "\n".join(
                    f"• {l.product_id.display_name}: sistema {l.cantidad_sistema:g}, contado {l.cantidad_contada:g}"
                    for l in sin_motivo
                ),
            ))

    def action_aplicar(self):
        for conteo in self:
            conteo.action_actualizar_sistema()
            conteo._validar_para_aplicar()
            for linea in conteo.linea_ids.filtered(lambda l: l.contada and l.diferencia):
                linea._ajustar_existencias()
            conteo.write({
                "state": "aplicado",
                "aplicado_por_id": self.env.uid,
                "fecha_aplicacion": fields.Datetime.now(),
            })
        return True

    def action_cancelar(self):
        for conteo in self:
            conteo._check_borrador()
        self.state = "cancelado"


class HeladosConteoLinea(models.Model):
    _name = "helados.conteo.linea"
    _description = "Referencia de un conteo físico"
    _order = "conteo_id, id"

    conteo_id = fields.Many2one("helados.conteo", required=True, ondelete="cascade", index=True)
    state = fields.Selection(related="conteo_id.state", store=True, string="Estado")
    fecha = fields.Date(related="conteo_id.fecha", store=True)
    location_id = fields.Many2one(related="conteo_id.location_id", store=True, string="Ubicación")
    aplicado_por_id = fields.Many2one(related="conteo_id.aplicado_por_id", store=True)
    product_id = fields.Many2one("product.product", string="Producto", required=True, index=True)
    default_code = fields.Char(related="product_id.default_code", string="Código")
    uom_id = fields.Many2one(related="product_id.uom_id", string="Unidad")
    cantidad_sistema = fields.Float(string="Sistema", digits="Product Unit", readonly=True)
    cantidad_contada = fields.Float(string="Contado", digits="Product Unit")
    contada = fields.Boolean(
        string="Contada", copy=False,
        help="Se marca al registrar la cantidad contada. Las referencias sin contar no se ajustan.",
    )
    diferencia = fields.Float(compute="_compute_diferencia", store=True, digits="Product Unit")
    motivo_id = fields.Many2one("helados.motivo.ajuste", string="Motivo")
    nota = fields.Char()
    currency_id = fields.Many2one(related="conteo_id.currency_id")
    valor_diferencia = fields.Monetary(compute="_compute_diferencia", store=True, string="Valor")

    _producto_unico = models.Constraint(
        "UNIQUE(conteo_id, product_id)", "Cada referencia aparece una sola vez en el conteo.",
    )

    @api.depends("cantidad_sistema", "cantidad_contada", "contada", "product_id.standard_price")
    def _compute_diferencia(self):
        for linea in self:
            if linea.contada:
                linea.diferencia = linea.product_id.uom_id.round(linea.cantidad_contada - linea.cantidad_sistema)
            else:
                linea.diferencia = 0.0
            linea.valor_diferencia = linea.diferencia * linea.product_id.standard_price

    @api.constrains("cantidad_contada")
    def _check_contada_no_negativa(self):
        for linea in self:
            if linea.cantidad_contada < 0:
                raise ValidationError(self.env._(
                    "La cantidad contada de %s no puede ser negativa.", linea.product_id.display_name,
                ))

    @api.onchange("cantidad_contada")
    def _onchange_marcar_contada(self):
        self.contada = True

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if "cantidad_contada" in vals and "contada" not in vals:
                vals["contada"] = True
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - {"cantidad_sistema"} and self.filtered(lambda l: l.state != "borrador"):
            raise UserError(self.env._("No se puede modificar un conteo aplicado o cancelado."))
        if "cantidad_contada" in vals and "contada" not in vals:
            vals = dict(vals, contada=True)
        return super().write(vals)

    def _ajustar_existencias(self):
        """Lleva las existencias de la ubicación a lo contado con ajustes de inventario.

        - Sobrante: se suma a las existencias sin lote.
        - Faltante: se descuenta primero de lo que sale primero (lo que vence antes,
          si el producto maneja vencimiento; si no, lo más antiguo).
        """
        self.ensure_one()
        conteo = self.conteo_id
        motivo = self.motivo_id.name or ""
        nombre = self.env._("Conteo %(conteo)s: %(motivo)s", conteo=conteo.name, motivo=motivo)
        Quant = self.env["stock.quant"].sudo().with_context(inventory_mode=True, inventory_name=nombre)
        product = self.product_id
        diferencia = self.diferencia
        if diferencia > 0:
            quant = Quant.search([
                ("product_id", "=", product.id), ("location_id", "=", conteo.location_id.id),
                ("lot_id", "=", False), ("package_id", "=", False), ("owner_id", "=", False),
            ], limit=1)
            if not quant:
                quant = Quant.create({"product_id": product.id, "location_id": conteo.location_id.id})
            quant.inventory_quantity = quant.quantity + diferencia
            quant.action_apply_inventory()
            return
        orden = "removal_date, in_date, id" if "removal_date" in Quant._fields else "in_date, id"
        pendiente = -diferencia
        for quant in Quant.search([
            ("product_id", "=", product.id), ("location_id", "child_of", conteo.location_id.id),
            ("quantity", ">", 0),
        ], order=orden):
            if product.uom_id.compare(pendiente, 0) <= 0:
                break
            tomar = min(quant.quantity, pendiente)
            quant.inventory_quantity = quant.quantity - tomar
            quant.action_apply_inventory()
            pendiente -= tomar
