"""Pruebas de aceptación de la HU07 – Conteo físico de la Cava con justificación de diferencias."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval


@tagged("post_install", "-at_install", "hu07")
class TestHU07(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        cls.iris = cls.env["product.product"].search([("default_code", "=", "PAL-IRI")])
        cls.biconos = cls.env["product.product"].search([("default_code", "=", "CON-BIC")])
        cls.perdida = cls.env.ref("helados_conteo.motivo_perdida")
        cls.error = cls.env.ref("helados_conteo.motivo_error_conteo")
        cls.bodeguero = new_test_user(cls.env, login="bodeguero_hu07", groups="stock.group_stock_user")
        cls.administrador = new_test_user(cls.env, login="admin_hu07", groups="stock.group_stock_manager")
        for product, cantidad in ((cls.konito, 20), (cls.iris, 10), (cls.biconos, 5)):
            quant = cls.env["stock.quant"].with_context(inventory_mode=True).create({
                "product_id": product.id, "location_id": cls.cava.id, "inventory_quantity": cantidad,
            })
            quant.action_apply_inventory()

    def _conteo(self, usuario=None):
        return self.env["helados.conteo"].with_user(usuario or self.bodeguero).create({})

    def _linea(self, conteo, product):
        return conteo.linea_ids.filtered(lambda l: l.product_id == product)

    def _en_cava(self, product):
        return product.with_context(location=self.cava.id).qty_available

    # --- Escenario 1: registrar el conteo y calcular la diferencia ----------------

    def test_e1_conteo_carga_todas_las_referencias(self):
        conteo = self._conteo()
        self.assertTrue(conteo.name.startswith("CONT/"))
        self.assertEqual(conteo.location_id, self.cava)
        self.assertEqual(conteo.state, "borrador")
        self.assertGreaterEqual(len(conteo.linea_ids), 16)
        self.assertEqual(self._linea(conteo, self.konito).cantidad_sistema, 20)
        self.assertEqual(self._linea(conteo, self.iris).cantidad_sistema, 10)

    def test_e1_diferencia_entre_contado_y_sistema(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).cantidad_contada = 17
        self._linea(conteo, self.iris).cantidad_contada = 12
        self._linea(conteo, self.biconos).cantidad_contada = 5
        self.assertEqual(self._linea(conteo, self.konito).diferencia, -3)
        self.assertEqual(self._linea(conteo, self.iris).diferencia, 2)
        self.assertEqual(self._linea(conteo, self.biconos).diferencia, 0)
        self.assertEqual(conteo.lineas_con_diferencia, 2)
        self.assertEqual(
            conteo.valor_diferencia,
            -3 * self.konito.standard_price + 2 * self.iris.standard_price,
        )

    def test_e1_referencia_sin_contar_no_tiene_diferencia(self):
        conteo = self._conteo()
        linea = self._linea(conteo, self.konito)
        self.assertFalse(linea.contada)
        self.assertEqual(linea.diferencia, 0)

    def test_e1_cantidad_contada_negativa(self):
        conteo = self._conteo()
        with self.assertRaises(ValidationError):
            self._linea(conteo, self.konito).cantidad_contada = -1

    # --- Escenario 2: no se aplica una diferencia sin justificar ------------------

    def test_e2_no_aplica_diferencia_sin_motivo(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).cantidad_contada = 17
        with self.assertRaises(UserError) as error:
            conteo.with_user(self.administrador).action_aplicar()
        self.assertIn(self.konito.display_name, str(error.exception))
        self.assertEqual(conteo.state, "borrador")
        self.assertEqual(self._en_cava(self.konito), 20)

    def test_e2_sin_referencias_contadas(self):
        with self.assertRaises(UserError):
            self._conteo().with_user(self.administrador).action_aplicar()

    def test_e2_solo_el_administrador_aplica(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).write({"cantidad_contada": 17, "motivo_id": self.perdida.id})
        with self.assertRaises(UserError):
            conteo.action_aplicar()
        self.assertEqual(conteo.state, "borrador")

    # --- Escenario 3: aplicar el conteo ajusta las existencias --------------------

    def test_e3_aplicar_ajusta_existencias(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).write({"cantidad_contada": 17, "motivo_id": self.perdida.id})
        self._linea(conteo, self.iris).write({
            "cantidad_contada": 12, "motivo_id": self.error.id, "nota": "Caja detrás del congelador",
        })
        self._linea(conteo, self.biconos).cantidad_contada = 5

        conteo.with_user(self.administrador).action_aplicar()

        self.assertEqual(conteo.state, "aplicado")
        self.assertEqual(conteo.aplicado_por_id, self.administrador)
        self.assertTrue(conteo.fecha_aplicacion)
        self.assertEqual(self._en_cava(self.konito), 17)
        self.assertEqual(self._en_cava(self.iris), 12)
        self.assertEqual(self._en_cava(self.biconos), 5)
        movimiento = self.env["stock.move"].search([
            ("product_id", "=", self.konito.id), ("is_inventory", "=", True),
        ], order="id desc", limit=1)
        self.assertIn(conteo.name, movimiento.reference)
        self.assertIn(self.perdida.name, movimiento.reference)

    def test_e3_referencias_sin_contar_no_se_tocan(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).write({"cantidad_contada": 18, "motivo_id": self.perdida.id})
        conteo.with_user(self.administrador).action_aplicar()
        self.assertEqual(self._en_cava(self.iris), 10)

    def test_e3_usa_las_existencias_al_momento_de_aplicar(self):
        """Si entra mercancía mientras se cuenta, la diferencia se calcula al aplicar."""
        conteo = self._conteo()
        self._linea(conteo, self.konito).cantidad_contada = 22
        quant = self.env["stock.quant"].with_context(inventory_mode=True).search([
            ("product_id", "=", self.konito.id), ("location_id", "=", self.cava.id),
        ], limit=1)
        quant.inventory_quantity = quant.quantity + 2
        quant.action_apply_inventory()

        conteo.with_user(self.administrador).action_aplicar()  # 22 contado = 22 sistema: sin motivo
        self.assertEqual(self._linea(conteo, self.konito).diferencia, 0)
        self.assertEqual(self._en_cava(self.konito), 22)

    def test_e3_conteo_aplicado_no_se_modifica(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).write({"cantidad_contada": 18, "motivo_id": self.perdida.id})
        conteo.with_user(self.administrador).action_aplicar()
        with self.assertRaises(UserError):
            self._linea(conteo, self.konito).cantidad_contada = 1
        with self.assertRaises(UserError):
            conteo.action_aplicar()

    # --- Escenario 4: historial de diferencias justificadas ------------------------

    def test_e4_historial_de_diferencias(self):
        conteo = self._conteo()
        self._linea(conteo, self.konito).write({"cantidad_contada": 17, "motivo_id": self.perdida.id})
        self._linea(conteo, self.biconos).cantidad_contada = 5
        conteo.with_user(self.administrador).action_aplicar()

        accion = self.env.ref("helados_conteo.action_helados_diferencias_inventario")
        lineas = self.env["helados.conteo.linea"].search(
            safe_eval(accion.domain) + [("conteo_id", "=", conteo.id)]
        )
        self.assertEqual(lineas.product_id, self.konito)
        self.assertEqual(lineas.motivo_id, self.perdida)
        self.assertEqual(lineas.aplicado_por_id, self.administrador)
        self.assertEqual(lineas.valor_diferencia, -3 * self.konito.standard_price)
