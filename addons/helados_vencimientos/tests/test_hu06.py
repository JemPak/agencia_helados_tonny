"""Pruebas de aceptación de la HU06 – Vencimientos y salida por el que vence primero."""

from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install", "hu06")
class TestHU06(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.camion = cls.env.ref("helados_base.location_camion")
        cls.vencidos = cls.env.ref("helados_vencimientos.location_vencidos")
        cls.tonny = cls.env.ref("helados_compras.partner_helados_tonny")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        cls.cliente = cls.env["res.partner"].create({
            "name": "Tienda de prueba", "city": "Jardín", "street": "Calle 1 # 2-3", "phone": "3001112233",
        })
        cls.bodeguero = new_test_user(cls.env, login="bodeguero_hu06", groups="stock.group_stock_user")
        cls.administrador = new_test_user(cls.env, login="admin_hu06", groups="stock.group_stock_manager")
        cls.ahora = fields.Datetime.now()

    # --- utilidades ----------------------------------------------------------

    def _lote(self, nombre, dias_para_vencer, cantidad, ubicacion=None):
        lote = self.env["stock.lot"].create({
            "name": nombre, "product_id": self.konito.id,
            "expiration_date": self.ahora + timedelta(days=dias_para_vencer),
        })
        quant = self.env["stock.quant"].with_context(inventory_mode=True).create({
            "product_id": self.konito.id, "location_id": (ubicacion or self.cava).id,
            "lot_id": lote.id, "inventory_quantity": cantidad,
        })
        quant.action_apply_inventory()
        return lote

    def _recepcion(self, cantidad=10):
        orden = self.env["purchase.order"].create({
            "partner_id": self.tonny.id,
            "order_line": [Command.create({"product_id": self.konito.id, "product_qty": cantidad})],
        })
        orden.button_confirm()
        recepcion = orden.picking_ids.with_user(self.bodeguero)
        recepcion.move_ids.quantity = cantidad
        recepcion.move_ids.picked = True
        return recepcion

    def _pedido(self, cantidad):
        pedido = self.env["sale.order"].create({
            "partner_id": self.cliente.id, "vehiculo_id": self.camion.id,
            "order_line": [Command.create({"product_id": self.konito.id, "product_uom_qty": cantidad})],
        })
        pedido.action_confirm()
        return pedido

    # --- Configuración ---------------------------------------------------------

    def test_catalogo_por_lote_con_vencimiento(self):
        catalogo = self.env["product.template"]._helados_catalogo()
        self.assertEqual(len(catalogo), 16)
        self.assertEqual(set(catalogo.mapped("tracking")), {"lot"})
        self.assertTrue(all(catalogo.mapped("use_expiration_date")))
        self.assertEqual(self.konito.expiration_time, 365)
        self.assertEqual(self.konito.alert_time, 30)

    def test_fefo_y_lotes_solo_en_la_recepcion(self):
        fefo = self.env.ref("product_expiry.removal_fefo")
        self.assertEqual(self.warehouse.view_location_id.removal_strategy_id, fefo)
        self.assertEqual(self.env["stock.quant"]._get_removal_strategy(self.konito, self.cava), "fefo")
        self.assertTrue(self.warehouse.in_type_id.use_create_lots)
        for tipo in (self.warehouse.pick_type_id, self.warehouse.out_type_id, self.warehouse.int_type_id,
                     self.env.ref("helados_pos.pos_config_camion").picking_type_id):
            self.assertFalse(tipo.use_create_lots or tipo.use_existing_lots, tipo.name)
        self.assertEqual(self.vencidos.usage, "internal")
        self.assertFalse(self.vencidos._child_of(self.cava))

    def test_producto_nuevo_queda_por_lote(self):
        template = self.env["helados.registrar.producto"].create({
            "default_code": "TEST-VEN", "name": "Paleta nueva",
            "categ_id": self.env.ref("helados_base.categoria_paletas").id,
            "list_price": 2000, "cantidad_inicial": 0,
        })._crear_producto()
        self.assertEqual(template.tracking, "lot")
        self.assertTrue(template.use_expiration_date)

    # --- Escenario 1: registrar lote y vencimiento al recibir ------------------

    def test_e1_recepcion_exige_lote(self):
        recepcion = self._recepcion()
        with self.assertRaises(UserError):
            recepcion.button_validate()
        self.assertEqual(self.konito.qty_cava, 0)

    def test_e1_recepcion_con_lote_y_vencimiento(self):
        recepcion = self._recepcion(10)
        vence = self.ahora + timedelta(days=200)
        recepcion.move_ids.move_line_ids.write({"lot_name": "TONNY-0001", "expiration_date": vence})
        recepcion.button_validate()

        self.assertEqual(recepcion.state, "done")
        lote = self.env["stock.lot"].search([("name", "=", "TONNY-0001"), ("product_id", "=", self.konito.id)])
        self.assertEqual(lote.expiration_date, vence)
        self.assertEqual(self.konito.with_context(location=self.cava.id, lot_id=lote.id).qty_available, 10)

    def test_e1_vencimiento_por_defecto_segun_vida_util(self):
        recepcion = self._recepcion(4)
        recepcion.move_ids.move_line_ids.lot_name = "TONNY-0002"
        recepcion.button_validate()
        lote = recepcion.move_ids.move_line_ids.lot_id
        self.assertAlmostEqual(lote.expiration_date, self.ahora + timedelta(days=365), delta=timedelta(days=2))

    # --- Escenario 2: no recibir mercancía vencida ------------------------------

    def test_e2_no_recibe_lote_vencido(self):
        recepcion = self._recepcion()
        recepcion.move_ids.move_line_ids.write({
            "lot_name": "TONNY-VENCIDO", "expiration_date": self.ahora - timedelta(days=1),
        })
        with self.assertRaises(UserError) as error:
            recepcion.button_validate()
        self.assertIn("vencida", str(error.exception))
        self.assertEqual(self.konito.qty_cava, 0)

    # --- Escenario 3: sale primero lo que vence antes (FEFO) --------------------

    def test_e3_cargue_toma_el_lote_que_vence_primero(self):
        tarde = self._lote("L-TARDE", 120, 10)
        pronto = self._lote("L-PRONTO", 20, 3)
        cargue = self._pedido(5)._helados_cargues()
        lineas = cargue.move_ids.move_line_ids
        self.assertEqual(sum(lineas.filtered(lambda l: l.lot_id == pronto).mapped("quantity")), 3)
        self.assertEqual(sum(lineas.filtered(lambda l: l.lot_id == tarde).mapped("quantity")), 2)

    # --- Escenario 4: lo vencido no se vende ni se despacha ---------------------

    def test_e4_vencido_no_cuenta_como_disponible(self):
        self._lote("L-VENCIDO", -2, 6)
        self._lote("L-BUENO", 60, 4)
        self.assertEqual(self.konito.with_context(location=self.cava.id).free_qty, 4)
        with self.assertRaises(UserError):
            self._pedido(5)  # HU03: no se confirma por falta de existencias

    def test_e4_cargue_no_reserva_lote_vencido(self):
        vencido = self._lote("L-VENCIDO", -2, 6)
        bueno = self._lote("L-BUENO", 60, 4)
        cargue = self._pedido(4)._helados_cargues()
        self.assertEqual(cargue.move_ids.move_line_ids.lot_id, bueno)
        self.assertNotIn(vencido, cargue.move_ids.move_line_ids.lot_id)

    def test_e4_separa_vencidos_y_avisa_al_administrador(self):
        vencido = self._lote("L-VENCIDO", -2, 6)
        en_camion = self._lote("L-VENCIDO-CAM", -1, 2, ubicacion=self.camion)
        bueno = self._lote("L-BUENO", 60, 4)

        transferencias = self.env["stock.warehouse"]._helados_separar_vencidos()

        self.assertEqual(len(transferencias), 2)
        self.assertEqual(set(transferencias.mapped("state")), {"done"})
        en = lambda lote, ubicacion: self.konito.with_context(location=ubicacion.id, lot_id=lote.id).qty_available
        self.assertEqual(en(vencido, self.vencidos), 6)
        self.assertEqual(en(en_camion, self.vencidos), 2)
        self.assertEqual(en(vencido, self.cava), 0)
        self.assertEqual(en(bueno, self.cava), 4)
        actividades = transferencias.activity_ids.filtered(lambda a: a.user_id == self.administrador)
        self.assertEqual(len(actividades), 2)
        self.assertIn("vencidos", actividades[0].summary)

    def test_e4_separar_libera_reserva_de_lote_vencido(self):
        """Un pedido reservado con un lote que venció después toma otro lote al separar."""
        lote = self._lote("L-VENCE", 30, 5)
        cargue = self._pedido(3)._helados_cargues()
        self.assertEqual(cargue.move_ids.move_line_ids.lot_id, lote)
        lote.expiration_date = self.ahora - timedelta(hours=1)
        nuevo = self._lote("L-NUEVO", 90, 5)

        self.env["stock.warehouse"]._helados_separar_vencidos()

        self.assertEqual(cargue.move_ids.move_line_ids.lot_id, nuevo)
        self.assertEqual(cargue.state, "assigned")

    def test_e4_sin_vencidos_no_crea_transferencias(self):
        self._lote("L-BUENO", 60, 4)
        self.assertFalse(self.env["stock.warehouse"]._helados_separar_vencidos())

    # --- Escenario 5: consultar productos próximos a vencer ---------------------

    def test_e5_consulta_proximos_a_vencer(self):
        self._lote("L-10-DIAS", 10, 3)
        self._lote("L-90-DIAS", 90, 3)
        accion = self.env.ref("helados_vencimientos.action_vencimientos")
        self.assertIn("search_default_vence_30_dias", accion.context)
        limite = fields.Date.today() + timedelta(days=30)
        quants = self.env["stock.quant"].search([
            ("location_id.usage", "=", "internal"), ("quantity", ">", 0),
            ("expiration_date", "!=", False), ("expiration_date", "<=", limite),
            ("product_id", "=", self.konito.id),
        ])
        self.assertEqual(quants.lot_id.mapped("name"), ["L-10-DIAS"])
