"""Pruebas de aceptación de la HU11 – Contingencias operativas."""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install", "hu11")
class TestHU11(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.camion = cls.env.ref("helados_base.location_camion")
        cls.moto_1 = cls.env.ref("helados_base.location_moto_1")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        cls.cliente = cls.env["res.partner"].create({
            "name": "Tienda de prueba", "street": "Calle 1 # 2-3", "city": "Jardín", "phone": "3005550011",
        })
        cls.repartidor = new_test_user(
            cls.env, login="repartidor_hu11",
            groups="base.group_user,point_of_sale.group_pos_user,sales_team.group_sale_salesman",
        )
        cls.repartidor_moto = new_test_user(cls.env, login="repartidor_moto_hu11", groups="base.group_user")
        cls.gerente = new_test_user(
            cls.env, login="gerente_hu11",
            groups="base.group_user,point_of_sale.group_pos_manager,stock.group_stock_manager,"
                   "sales_team.group_sale_manager",
        )
        quant = cls.env["stock.quant"].with_context(inventory_mode=True).create({
            "product_id": cls.konito.id, "location_id": cls.cava.id, "inventory_quantity": 30,
        })
        quant.action_apply_inventory()

    # --- utilidades ----------------------------------------------------------

    def _pedido(self, cantidad=3, vehiculo=None):
        pedido = self.env["sale.order"].create({
            "partner_id": self.cliente.id, "vehiculo_id": (vehiculo or self.camion).id,
            "repartidor_id": self.repartidor.id,
            "order_line": [Command.create({"product_id": self.konito.id, "product_uom_qty": cantidad})],
        })
        pedido.action_confirm()
        return pedido

    def _cargar(self, pedido):
        cargue = pedido._helados_cargues()
        for move in cargue.move_ids:
            move.quantity = move.product_uom_qty
        cargue.move_ids.picked = True
        if getattr(cargue, "es_cargue_pedido", False):  # helados_despacho (HU09/HU12)
            pedido.action_confirmar_direccion()
            cargue.action_verificar_alistamiento()
        cargue.button_validate()
        self.assertEqual(cargue.state, "done")

    def _reportar(self, tipo="falla_vehiculo", ubicacion=None, usuario=None):
        return self.env["helados.contingencia"].with_user(usuario or self.repartidor).create({
            "tipo": tipo, "ubicacion_id": (ubicacion or self.camion).id,
            "descripcion": "Se pinchó una llanta en la vía a Jardín",
        })

    def _reprogramar(self, contingencia, vehiculo, repartidor=None, usuario=None):
        wizard = self.env["helados.reprogramar.pedidos"].with_user(usuario or self.gerente).create({
            "contingencia_id": contingencia.id, "vehiculo_id": vehiculo.id,
            "repartidor_id": repartidor.id if repartidor else False,
        })
        return wizard.action_reprogramar()

    def _en(self, ubicacion):
        return self.konito.with_context(location=ubicacion.id).qty_available

    # --- Escenario 1: reportar la contingencia ------------------------------------

    def test_e1_reportar_y_avisar_al_gerente(self):
        pedido = self._pedido()
        contingencia = self._reportar()
        self.assertTrue(contingencia.name.startswith("CTG/"))
        self.assertEqual(contingencia.state, "abierta")
        self.assertEqual(contingencia.reportado_por_id, self.repartidor)
        self.assertTrue(contingencia.fuera_de_servicio)
        self.assertEqual(contingencia.pedido_ids, pedido)
        actividad = contingencia.activity_ids.filtered(lambda a: a.user_id == self.gerente)
        self.assertEqual(len(actividad), 1)
        self.assertIn(pedido.name, actividad.note)

    def test_e1_falla_de_congelador_no_saca_vehiculos_de_servicio(self):
        contingencia = self._reportar("falla_congelador", self.cava)
        self.assertFalse(contingencia.fuera_de_servicio)
        self.assertFalse(contingencia.pedido_ids)
        self._pedido(vehiculo=self.camion)  # el camión sigue recibiendo pedidos

    # --- Escenario 2: vehículo fuera de servicio ----------------------------------

    def test_e2_no_asigna_pedidos_a_vehiculo_fuera_de_servicio(self):
        self._reportar()
        with self.assertRaises(UserError):
            self._pedido(vehiculo=self.camion)
        pedido = self._pedido(vehiculo=self.moto_1)
        with self.assertRaises(UserError):
            pedido.vehiculo_id = self.camion

    # --- Escenario 3: reprogramar pedidos que aún no se cargan ---------------------

    def test_e3_reprogramar_pedido_sin_cargar(self):
        pedido = self._pedido()
        contingencia = self._reportar()
        self._reprogramar(contingencia, self.moto_1, self.repartidor_moto)

        self.assertEqual(pedido.vehiculo_id, self.moto_1)
        self.assertEqual(pedido.repartidor_id, self.repartidor_moto)
        cargue = pedido._helados_cargues()
        self.assertEqual(cargue.location_dest_id, self.moto_1)
        self.assertIn(contingencia.name, pedido.message_ids[0].body)
        contingencia.invalidate_recordset(["pedido_ids"])
        self.assertFalse(contingencia.pedido_ids)

    def test_e3_no_reprograma_al_mismo_vehiculo(self):
        self._pedido()
        contingencia = self._reportar()
        with self.assertRaises(UserError):
            self._reprogramar(contingencia, self.camion)

    def test_e3_solo_el_gerente_reprograma(self):
        self._pedido()
        contingencia = self._reportar()
        with self.assertRaises(Exception):
            self._reprogramar(contingencia, self.moto_1, usuario=self.repartidor)

    # --- Escenario 4: reprogramar pedidos ya cargados -----------------------------

    def test_e4_reprogramar_pedido_cargado_traslada_la_mercancia(self):
        pedido = self._pedido(4)
        self._cargar(pedido)
        self.assertEqual(self._en(self.camion), 4)
        contingencia = self._reportar("accidente")

        self._reprogramar(contingencia, self.moto_1)

        self.assertEqual(self._en(self.camion), 0)
        self.assertEqual(self._en(self.moto_1), 4)
        self.assertEqual(self._en(self.cava), 26)
        self.assertEqual(pedido.vehiculo_id, self.moto_1)
        entrega = pedido._helados_entregas()
        self.assertEqual(entrega.location_id, self.moto_1)
        self.assertEqual(entrega.state, "assigned")
        self.assertEqual(entrega.move_ids.move_line_ids.location_id, self.moto_1)
        # Queda una sola entrega pendiente desde la moto: la del pedido
        pendientes = self.env["stock.picking"].search([
            ("location_id", "=", self.moto_1.id), ("picking_type_code", "=", "outgoing"),
            ("state", "not in", ("done", "cancel")),
        ])
        self.assertEqual(pendientes, entrega)

    # --- Escenario 5: cerrar con acción correctiva --------------------------------

    def test_e5_cerrar_requiere_accion_correctiva(self):
        contingencia = self._reportar()
        with self.assertRaises(UserError):
            contingencia.with_user(self.gerente).action_cerrar()
        contingencia.accion_correctiva = "Se cambió la llanta; el camión vuelve a ruta mañana."
        contingencia.with_user(self.gerente).action_cerrar()
        self.assertEqual(contingencia.state, "cerrada")
        self.assertEqual(contingencia.cerrada_por_id, self.gerente)
        self.assertFalse(contingencia.fuera_de_servicio)
        self.assertFalse(contingencia.activity_ids)
        self._pedido(vehiculo=self.camion)  # vuelve a recibir pedidos

    def test_e5_solo_el_gerente_cierra(self):
        contingencia = self._reportar()
        contingencia.accion_correctiva = "Revisado"
        with self.assertRaises(UserError):
            contingencia.with_user(self.repartidor).action_cerrar()
        self.assertEqual(contingencia.state, "abierta")
