"""Pruebas de aceptación de la HU12 – Confirmar la dirección de entrega antes de despachar."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import DespachoCase


@tagged("post_install", "-at_install", "hu12")
class TestHU12(DespachoCase):

    # --- Escenario 1: confirmar la dirección con el cliente ----------------------

    def test_e1_confirmar_direccion(self):
        pedido = self._pedido()
        self.assertFalse(pedido.direccion_confirmada)
        pedido.action_confirmar_direccion()
        self.assertTrue(pedido.direccion_confirmada)
        self.assertEqual(pedido.direccion_confirmada_por_id, self.env.user)
        self.assertTrue(pedido.fecha_confirmacion_direccion)
        self.assertIn("Calle 1 # 2-3", pedido.message_ids[0].body)

    def test_e1_no_confirma_sin_datos_de_contacto(self):
        """Pedido en borrador cuyo cliente aún no tiene dirección ni teléfono."""
        sin_datos = self.env["res.partner"].create({"name": "Cliente nuevo", "city": "Andes"})
        pedido = self.env["sale.order"].create({"partner_id": sin_datos.id})
        with self.assertRaises(UserError):
            pedido.action_confirmar_direccion()
        self.assertFalse(pedido.direccion_confirmada)

    # --- Escenario 2: no se despacha sin dirección confirmada ---------------------

    def test_e2_no_carga_sin_direccion_confirmada(self):
        pedido = self._pedido()
        cargue = self._alistar(pedido._helados_cargues())
        cargue.action_verificar_alistamiento()
        with self.assertRaises(UserError) as error:
            cargue.button_validate()
        self.assertIn("dirección", str(error.exception))
        self.assertEqual(cargue.state, "assigned")

        pedido.action_confirmar_direccion()
        cargue.button_validate()
        self.assertEqual(cargue.state, "done")

    # --- Escenario 3: si cambia la dirección se confirma de nuevo -----------------

    def test_e3_cambio_de_direccion_de_entrega(self):
        pedido = self._pedido()
        pedido.action_confirmar_direccion()
        otra = self.env["res.partner"].create({
            "name": "Sucursal", "parent_id": self.cliente.id, "type": "delivery",
            "street": "Carrera 9 # 8-7", "city": "Jardín",
        })
        pedido.partner_shipping_id = otra
        self.assertFalse(pedido.direccion_confirmada)

    def test_e3_cliente_cambia_sus_datos(self):
        pedido = self._pedido()
        pedido.action_confirmar_direccion()
        self.cliente.street = "Vereda La Linda, finca El Recreo"
        self.assertFalse(pedido.direccion_confirmada)
        self.assertIn("confirmar de nuevo", pedido.message_ids[0].body)

    def test_e3_cambio_irrelevante_no_desconfirma(self):
        pedido = self._pedido()
        pedido.action_confirmar_direccion()
        self.cliente.email = "tienda@example.com"
        self.assertTrue(pedido.direccion_confirmada)

    def test_e3_pedido_ya_cargado_no_se_desconfirma(self):
        pedido = self._pedido()
        pedido.action_confirmar_direccion()
        cargue = self._alistar(pedido._helados_cargues())
        cargue.action_verificar_alistamiento()
        cargue.button_validate()
        self.cliente.street = "Otra dirección"
        self.assertTrue(pedido.direccion_confirmada)

    # --- Escenario 4: consultar pedidos con la dirección sin confirmar ------------

    def test_e4_filtro_direccion_sin_confirmar(self):
        confirmado = self._pedido([(self.konito, 1)])
        confirmado.action_confirmar_direccion()
        pendiente = self._pedido([(self.konito, 1)])
        encontrados = self.env["sale.order"].search([
            ("direccion_confirmada", "=", False), ("state", "in", ("draft", "sent", "sale")),
            ("id", "in", (confirmado | pendiente).ids),
        ])
        self.assertEqual(encontrados, pendiente)
