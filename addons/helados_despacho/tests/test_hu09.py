"""Pruebas de aceptación de la HU09 – Verificar el pedido antes del despacho."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DespachoCase


@tagged("post_install", "-at_install", "hu09")
class TestHU09(DespachoCase):

    def _cargue_listo(self, **valores):
        pedido = self._pedido(**valores)
        pedido.action_confirmar_direccion()
        return pedido, pedido._helados_cargues()

    # --- Escenario 1: lo alistado coincide con el pedido -------------------------

    def test_e1_verificar_alistamiento_completo(self):
        pedido, cargue = self._cargue_listo()
        cargue = self._alistar(cargue)
        self.assertTrue(cargue.es_cargue_pedido)
        cargue.action_verificar_alistamiento()
        self.assertEqual(cargue.verificado_por_id, self.bodeguero)
        self.assertTrue(cargue.fecha_verificacion)

        cargue.button_validate()
        self.assertEqual(cargue.state, "done")
        self.assertEqual(self.konito.with_context(location=self.camion.id).qty_available, 5)

    # --- Escenario 2: lo alistado no coincide ------------------------------------

    def test_e2_diferencia_bloquea_la_verificacion(self):
        pedido, cargue = self._cargue_listo()
        cargue = self._alistar(cargue, {self.konito: 4})
        with self.assertRaises(UserError) as error:
            cargue.action_verificar_alistamiento()
        mensaje = str(error.exception)
        self.assertIn(self.konito.display_name, mensaje)
        self.assertIn("pedido 5", mensaje)
        self.assertIn("alistado 4", mensaje)
        self.assertNotIn(self.iris.display_name, mensaje)
        self.assertFalse(cargue.verificado_por_id)

    def test_e2_producto_de_mas_tambien_es_diferencia(self):
        pedido, cargue = self._cargue_listo()
        cargue = self._alistar(cargue, {self.iris: 3})
        with self.assertRaises(UserError):
            cargue.action_verificar_alistamiento()

    # --- Escenario 3: no se carga sin verificar ----------------------------------

    def test_e3_no_valida_cargue_sin_verificar(self):
        pedido, cargue = self._cargue_listo()
        cargue = self._alistar(cargue)
        with self.assertRaises(UserError) as error:
            cargue.button_validate()
        self.assertIn("verifique el alistamiento", str(error.exception))
        self.assertEqual(cargue.state, "assigned")
        self.assertEqual(self.konito.with_context(location=self.camion.id).qty_available, 0)

    def test_e3_cargue_extra_sin_pedido_no_requiere_verificacion(self):
        """La carga extra para venta en ruta (transferencia interna) no es un pedido."""
        warehouse = self.env.ref("stock.warehouse0")
        picking = self.env["stock.picking"].create({
            "picking_type_id": warehouse.int_type_id.id,
            "location_id": self.cava.id, "location_dest_id": self.camion.id,
            "move_ids": [(0, 0, {
                "product_id": self.konito.id, "product_uom_qty": 2, "product_uom": self.konito.uom_id.id,
                "location_id": self.cava.id, "location_dest_id": self.camion.id,
            })],
        })
        picking.action_confirm()
        picking.move_ids.quantity = 2
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertFalse(picking.es_cargue_pedido)
        self.assertEqual(picking.state, "done")

    # --- Escenario 4: si cambia lo alistado hay que verificar otra vez ------------

    def test_e4_cambio_despues_de_verificar(self):
        pedido, cargue = self._cargue_listo()
        cargue = self._alistar(cargue)
        cargue.action_verificar_alistamiento()
        cargue.move_ids.filtered(lambda m: m.product_id == self.konito).quantity = 3
        with self.assertRaises(UserError) as error:
            cargue.button_validate()
        self.assertIn("cambiaron", str(error.exception))

        cargue = self._alistar(cargue)
        cargue.action_verificar_alistamiento()
        cargue.button_validate()
        self.assertEqual(cargue.state, "done")
