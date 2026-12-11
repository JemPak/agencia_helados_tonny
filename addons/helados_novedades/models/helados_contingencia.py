from odoo import api, fields, models
from odoo.exceptions import UserError

TIPOS = [
    ("falla_vehiculo", "Falla del vehículo"),
    ("accidente", "Accidente"),
    ("falla_congelador", "Falla de un congelador"),
    ("otro", "Otro"),
]
# Con estos tipos el vehículo queda fuera de servicio hasta cerrar la contingencia
TIPOS_FUERA_DE_SERVICIO = ("falla_vehiculo", "accidente")
GRUPO_GERENTE = "point_of_sale.group_pos_manager"


class HeladosContingencia(models.Model):
    """HU11 – Imprevisto de la operación (RN19): se reporta de inmediato al gerente,
    que define la acción correctiva y reprograma lo afectado."""

    _name = "helados.contingencia"
    _description = "Contingencia operativa"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "fecha desc, id desc"

    name = fields.Char(string="Referencia", readonly=True, copy=False, default="/")
    tipo = fields.Selection(TIPOS, required=True, tracking=True)
    ubicacion_id = fields.Many2one(
        "stock.location", string="Vehículo o lugar", required=True, tracking=True,
        domain=[("usage", "=", "internal")],
    )
    fecha = fields.Datetime(default=fields.Datetime.now, required=True)
    reportado_por_id = fields.Many2one(
        "res.users", string="Reportado por", default=lambda self: self.env.user, readonly=True,
    )
    descripcion = fields.Text(string="¿Qué pasó?", required=True)
    state = fields.Selection(
        [("abierta", "Abierta"), ("cerrada", "Cerrada")],
        string="Estado", default="abierta", required=True, readonly=True, tracking=True,
    )
    accion_correctiva = fields.Text(string="Acción correctiva", tracking=True)
    cerrada_por_id = fields.Many2one("res.users", string="Cerrada por", readonly=True)
    fecha_cierre = fields.Datetime(readonly=True)
    es_vehiculo = fields.Boolean(compute="_compute_es_vehiculo", store=True)
    fuera_de_servicio = fields.Boolean(
        compute="_compute_fuera_de_servicio", store=True,
        help="El vehículo no recibe pedidos nuevos mientras la contingencia esté abierta.",
    )
    pedido_ids = fields.Many2many(
        "sale.order", compute="_compute_pedido_ids", string="Pedidos afectados",
        groups="sales_team.group_sale_salesman",
    )
    pedidos_count = fields.Integer(compute="_compute_pedido_ids")

    @api.depends("ubicacion_id")
    def _compute_es_vehiculo(self):
        vehiculos = self.env.ref("helados_base.location_vehiculos", raise_if_not_found=False)
        for contingencia in self:
            contingencia.es_vehiculo = bool(
                vehiculos and contingencia.ubicacion_id and contingencia.ubicacion_id._child_of(vehiculos)
            )

    @api.depends("tipo", "state", "es_vehiculo")
    def _compute_fuera_de_servicio(self):
        for contingencia in self:
            contingencia.fuera_de_servicio = (
                contingencia.es_vehiculo
                and contingencia.state == "abierta"
                and contingencia.tipo in TIPOS_FUERA_DE_SERVICIO
            )

    @api.depends("ubicacion_id", "es_vehiculo")
    def _compute_pedido_ids(self):
        for contingencia in self:
            # sudo: quien reporta (p. ej. el repartidor) puede no ver todos los pedidos
            pedidos = self.env["sale.order"].sudo()
            if contingencia.es_vehiculo:
                pedidos = pedidos._helados_pendientes_en_vehiculo(contingencia.ubicacion_id)
            contingencia.pedido_ids = pedidos
            contingencia.pedidos_count = len(pedidos)

    @api.model
    def _vehiculos_fuera_de_servicio(self):
        return self.sudo().search([("fuera_de_servicio", "=", True)]).ubicacion_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("helados.contingencia") or "/"
        contingencias = super().create(vals_list)
        for contingencia in contingencias:
            contingencia._avisar_gerente()
        return contingencias

    def _avisar_gerente(self):
        self.ensure_one()
        lineas = [
            self.env._("%(tipo)s en %(lugar)s", tipo=dict(TIPOS)[self.tipo], lugar=self.ubicacion_id.display_name),
            self.descripcion,
            self.env._("Reportado por %s", self.reportado_por_id.name),
        ]
        pedidos = self.sudo().pedido_ids
        if pedidos:
            lineas.append(self.env._(
                "Pedidos por entregar en ese vehículo: %s", ", ".join(pedidos.mapped("name")),
            ))
        self.env["helados.avisos"]._avisar(
            self, GRUPO_GERENTE, self.env._("Contingencia %s: definir acción correctiva", self.name), lineas,
        )

    def action_cerrar(self):
        if not self.env.user.has_group(GRUPO_GERENTE):
            raise UserError(self.env._("Solo el gerente puede cerrar una contingencia."))
        for contingencia in self:
            if contingencia.state == "cerrada":
                raise UserError(self.env._("La contingencia %s ya está cerrada.", contingencia.name))
            if not (contingencia.accion_correctiva or "").strip():
                raise UserError(self.env._(
                    "Registre la acción correctiva antes de cerrar la contingencia %s.", contingencia.name,
                ))
        self.write({"state": "cerrada", "cerrada_por_id": self.env.uid, "fecha_cierre": fields.Datetime.now()})
        self.activity_ids.action_feedback(feedback=self.env._("Contingencia cerrada"))
        return True

    def action_reprogramar(self):
        self.ensure_one()
        if not self.pedido_ids:
            raise UserError(self.env._("No hay pedidos pendientes en %s.", self.ubicacion_id.display_name))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Reprogramar pedidos"),
            "res_model": "helados.reprogramar.pedidos",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contingencia_id": self.id},
        }

    def action_ver_pedidos(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Pedidos afectados"),
            "res_model": "sale.order",
            "view_mode": "list,form",
            "domain": [("id", "in", self.pedido_ids.ids)],
        }
