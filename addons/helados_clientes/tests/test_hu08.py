"""Pruebas de aceptación de la HU08 – Un cliente por teléfono."""

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install", "hu08")
class TestHU08(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env["res.partner"]
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        quant = cls.env["stock.quant"].with_context(inventory_mode=True).create({
            "product_id": cls.konito.id, "location_id": cls.cava.id, "inventory_quantity": 20,
        })
        quant.action_apply_inventory()
        cls.tienda = cls.Partner.create({
            "name": "Tienda La Esquina", "phone": "300 111 2233",
            "street": "Calle 10 # 5-20", "city": "Andes",
        })

    # --- Escenario 1: no se registra dos veces el mismo teléfono -----------------

    def test_e1_telefono_duplicado(self):
        for telefono in ("3001112233", "+57 300 111 2233", "300-111-2233"):
            with self.assertRaises(ValidationError) as error:
                self.Partner.create({"name": "Otra tienda", "phone": telefono})
            self.assertIn("Tienda La Esquina", str(error.exception))

    def test_e1_duplicado_al_editar(self):
        otra = self.Partner.create({"name": "Granero", "phone": "3004445566"})
        with self.assertRaises(ValidationError):
            otra.phone = "3001112233"

    def test_e1_actualizar_el_mismo_cliente(self):
        self.tienda.write({"phone": "(300) 111-2233", "street": "Carrera 50 # 49-10"})
        self.assertEqual(self.tienda.telefono_normalizado, "3001112233")

    def test_e1_contactos_de_la_misma_tienda(self):
        """La persona que atiende en la tienda puede tener el teléfono de la tienda."""
        self.tienda.is_company = True
        contacto = self.Partner.create({"name": "Doña Rosa", "parent_id": self.tienda.id, "phone": "3001112233"})
        self.assertEqual(contacto.commercial_partner_id, self.tienda)

    def test_e1_cuenta_clientes_archivados(self):
        self.tienda.active = False
        with self.assertRaises(ValidationError):
            self.Partner.create({"name": "Otra tienda", "phone": "3001112233"})

    def test_e1_aviso_al_digitar(self):
        form = Form(self.Partner)
        form.name = "Tienda nueva"
        with self.assertLogs("odoo.tests.form.onchange", level="WARNING") as log:
            form.phone = "300 111 2233"
        self.assertIn("Tienda La Esquina", log.output[0])

    # --- Escenario 2: buscar al cliente por teléfono ------------------------------

    def test_e2_buscar_por_telefono(self):
        for texto in ("3001112233", "300 111 2233", "+57 300-111-2233", "1112233"):
            encontrados = self.Partner.search([("display_name", "ilike", texto)])
            self.assertIn(self.tienda, encontrados, texto)

    def test_e2_buscar_desde_el_pedido(self):
        resultado = self.Partner.name_search("300 111 2233")
        self.assertIn(self.tienda.id, [r[0] for r in resultado])

    def test_e2_buscar_por_nombre_sigue_funcionando(self):
        self.assertIn(self.tienda, self.Partner.search([("display_name", "ilike", "Esquina")]))

    # --- Escenario 3: datos de contacto obligatorios en el pedido ----------------

    def _pedido(self, cliente):
        return self.env["sale.order"].create({
            "partner_id": cliente.id,
            "order_line": [Command.create({"product_id": self.konito.id, "product_uom_qty": 1})],
        })

    def test_e3_pedido_sin_telefono_ni_direccion(self):
        sin_datos = self.Partner.create({"name": "Cliente sin datos", "city": "Jardín"})
        pedido = self._pedido(sin_datos)
        with self.assertRaises(UserError) as error:
            pedido.action_confirm()
        self.assertIn("dirección", str(error.exception))
        self.assertIn("teléfono", str(error.exception))
        self.assertEqual(pedido.state, "draft")

    def test_e3_pedido_con_datos_completos(self):
        pedido = self._pedido(self.tienda)
        pedido.action_confirm()
        self.assertEqual(pedido.state, "sale")

    # --- Escenario 4: teléfono inválido -------------------------------------------

    def test_e4_telefono_invalido(self):
        for telefono in ("12345", "300ABC1122", "30011122334455"):
            with self.assertRaises(ValidationError):
                self.Partner.create({"name": "Cliente", "phone": telefono})

    def test_e4_fijo_de_siete_digitos(self):
        fijo = self.Partner.create({"name": "Cafetería", "phone": "845 1234"})
        self.assertEqual(fijo.telefono_normalizado, "8451234")
