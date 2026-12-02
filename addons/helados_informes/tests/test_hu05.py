"""Pruebas de aceptación de la HU05 – Informes de gerencia."""

import uuid

from odoo import Command, fields
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "hu05")
class TestHU05(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.camion = cls.env.ref("helados_base.location_camion")
        cls.config = cls.env.ref("helados_pos.pos_config_camion")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        for ubicacion, cantidad in ((cls.cava, 20), (cls.camion, 10)):
            quant = cls.env["stock.quant"].with_context(inventory_mode=True).create({
                "product_id": cls.konito.id, "location_id": ubicacion.id, "inventory_quantity": cantidad,
            })
            quant.action_apply_inventory()

    def _sesion_con_venta(self, cantidad):
        self.config.open_ui()
        session = self.config.current_session_id
        session.set_opening_control(50000, "")
        total = cantidad * self.konito.lst_price
        uid = str(uuid.uuid4())
        self.env["pos.order"].sync_from_ui([{
            "uuid": uid, "name": f"Order {uid}", "session_id": session.id, "user_id": self.env.uid,
            "date_order": fields.Datetime.to_string(fields.Datetime.now()),
            "partner_id": False, "fiscal_position_id": False, "pricelist_id": self.config.pricelist_id.id,
            "lines": [Command.create({
                "product_id": self.konito.id, "qty": cantidad, "price_unit": self.konito.lst_price,
                "discount": 0, "price_subtotal": total, "price_subtotal_incl": total,
                "tax_ids": [], "pack_lot_ids": [],
            })],
            "payment_ids": [Command.create({
                "amount": total, "name": fields.Datetime.now(),
                "payment_method_id": self.config.payment_method_ids.id,
            })],
            "amount_paid": total, "amount_total": total, "amount_tax": 0, "amount_return": 0,
            "to_invoice": False, "last_order_preparation_change": "{}",
        }])
        return session, total

    def _cerrar(self, session, contado):
        self.env["helados.devolucion.sobrantes"]._crear_para_sesion(session).action_confirmar()
        session.post_closing_cash_details(contado)
        session.update_closing_control_state_session("")
        return session.close_session_from_ui()

    # --- Escenario 1: ventas por día y punto de venta --------------------------

    def test_e1_ventas_por_dia_y_punto_de_venta(self):
        session, total = self._sesion_con_venta(3)
        accion = self.env.ref("helados_informes.action_ventas_por_dia")
        self.assertEqual(accion.res_model, "report.pos.order")
        self.env.flush_all()
        grupos = self.env["report.pos.order"].read_group(
            [("session_id", "=", session.id)], ["price_total:sum", "product_qty:sum"],
            ["date:day", "config_id", "user_id"], lazy=False,
        )
        self.assertEqual(len(grupos), 1)
        self.assertEqual(grupos[0]["config_id"][0], self.config.id)
        self.assertEqual(grupos[0]["price_total"], total)
        self.assertEqual(grupos[0]["product_qty"], 3)

    # --- Escenario 2: existencias por ubicación --------------------------------

    def test_e2_existencias_por_ubicacion(self):
        self._sesion_con_venta(4)
        accion = self.env.ref("helados_informes.action_existencias_por_ubicacion")
        quants = self.env["stock.quant"].search(
            eval(accion.domain) + [("product_id", "=", self.konito.id)]
        )
        por_ubicacion = {q.location_id: q.quantity for q in quants}
        self.assertEqual(por_ubicacion[self.cava], 20)
        self.assertEqual(por_ubicacion[self.camion], 6)

    # --- Escenario 3: auditar cierres de caja ----------------------------------

    def test_e3_auditoria_de_cierre(self):
        session, total = self._sesion_con_venta(2)
        resultado = self._cerrar(session, 50000 + total - 3000)
        self.assertTrue(resultado["successful"], resultado)

        self.assertEqual(session.auditoria_esperado, 50000 + total)
        self.assertEqual(session.auditoria_contado, 50000 + total - 3000)
        self.assertEqual(session.auditoria_diferencia, -3000)
        accion = self.env.ref("helados_informes.action_auditoria_cierres")
        con_diferencia = self.env["pos.session"].search(
            eval(accion.domain) + [("auditoria_diferencia", "!=", 0)]
        )
        self.assertIn(session, con_diferencia)

    def test_e3_sesion_abierta_no_aparece_en_auditoria(self):
        session, _total = self._sesion_con_venta(1)
        self.assertEqual(session.auditoria_diferencia, 0)
        accion = self.env.ref("helados_informes.action_auditoria_cierres")
        self.assertNotIn(session, self.env["pos.session"].search(eval(accion.domain)))
