"""Pruebas de aceptación de la HU10 – Reportar productos dañados."""

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install", "hu10")
class TestHU10(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.camion = cls.env.ref("helados_base.location_camion")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        cls.bodeguero = new_test_user(cls.env, login="bodeguero_hu10", groups="stock.group_stock_user")
        cls.repartidor = new_test_user(cls.env, login="repartidor_hu10", groups="base.group_user,point_of_sale.group_pos_user")
        cls.administrador = new_test_user(cls.env, login="admin_hu10", groups="stock.group_stock_manager")
        for ubicacion, cantidad in ((cls.cava, 20), (cls.camion, 6)):
            quant = cls.env["stock.quant"].with_context(inventory_mode=True).create({
                "product_id": cls.konito.id, "location_id": ubicacion.id, "inventory_quantity": cantidad,
            })
            quant.action_apply_inventory()

    def _reportar(self, usuario, **valores):
        datos = {"ubicacion_id": self.cava.id, "product_id": self.konito.id, "cantidad": 2, "motivo": "empaque"}
        datos.update(valores)
        wizard = self.env["helados.reportar.dano"].with_user(usuario).create(datos)
        return wizard.action_reportar()

    def _en(self, ubicacion):
        return self.konito.with_context(location=ubicacion.id).qty_available

    def _bajas(self):
        return self.env["stock.scrap"].search([("product_id", "=", self.konito.id), ("motivo_dano", "!=", False)])

    # --- Escenario 1: dar de baja el producto dañado ------------------------------

    def test_e1_bodeguero_reporta_dano_en_la_cava(self):
        resultado = self._reportar(self.bodeguero, cantidad=3, motivo="cadena_frio")
        self.assertEqual(resultado["params"]["type"], "success")
        self.assertEqual(self._en(self.cava), 17)
        baja = self._bajas()
        self.assertEqual(baja.state, "done")
        self.assertEqual(sum(baja.mapped("scrap_qty")), 3)
        self.assertEqual(set(baja.mapped("motivo_dano")), {"cadena_frio"})
        self.assertEqual(baja.reportado_por_id, self.bodeguero)

    def test_e1_repartidor_reporta_dano_en_su_vehiculo(self):
        """El repartidor no tiene permisos de inventario y aun así puede reportar."""
        self._reportar(self.repartidor, ubicacion_id=self.camion.id, cantidad=1, motivo="golpe")
        self.assertEqual(self._en(self.camion), 5)
        self.assertEqual(self._en(self.cava), 20)
        self.assertEqual(self._bajas().reportado_por_id, self.repartidor)

    def test_e1_ubicacion_por_defecto_del_repartidor(self):
        config = self.env.ref("helados_pos.pos_config_camion").with_user(self.repartidor)
        config.open_ui()
        wizard = self.env["helados.reportar.dano"].with_user(self.repartidor).new({})
        self.assertEqual(wizard.ubicacion_id, self.camion)

    # --- Escenario 2: validaciones -----------------------------------------------

    def test_e2_cantidad_mayor_a_la_disponible(self):
        with self.assertRaises(UserError):
            self._reportar(self.repartidor, ubicacion_id=self.camion.id, cantidad=7)
        self.assertEqual(self._en(self.camion), 6)

    def test_e2_cantidad_cero_o_negativa(self):
        for cantidad in (0, -1):
            with self.assertRaises(UserError):
                self._reportar(self.bodeguero, cantidad=cantidad)
        self.assertFalse(self._bajas())

    def test_e2_motivo_otro_requiere_detalle(self):
        with self.assertRaises(UserError):
            self._reportar(self.bodeguero, motivo="otro")
        self._reportar(self.bodeguero, motivo="otro", nota="Caja aplastada por otra")
        self.assertEqual(self._bajas().nota_dano, "Caja aplastada por otra")

    # --- Escenario 3: aviso al administrador --------------------------------------

    def test_e3_avisa_al_administrador(self):
        self._reportar(self.repartidor, ubicacion_id=self.camion.id, cantidad=1, motivo="cadena_frio")
        actividad = self._bajas().activity_ids.filtered(lambda a: a.user_id == self.administrador)
        self.assertEqual(len(actividad), 1)
        self.assertIn("Camión", actividad.summary)
        self.assertIn("Derretido", actividad.note)

    # --- Escenario 4: informe de productos dañados --------------------------------

    def test_e4_informe_de_danos(self):
        self._reportar(self.bodeguero, cantidad=2, motivo="empaque")
        self._reportar(self.repartidor, ubicacion_id=self.camion.id, cantidad=1, motivo="golpe")
        accion = self.env.ref("helados_novedades.action_productos_danados")
        bajas = self.env["stock.scrap"].search(safe_eval(accion.domain) + [("product_id", "=", self.konito.id)])
        self.assertEqual(sum(bajas.mapped("scrap_qty")), 3)
        self.assertEqual(sum(bajas.mapped("valor_baja")), 3 * self.konito.standard_price)
        self.assertEqual(set(bajas.mapped("motivo_dano")), {"empaque", "golpe"})
