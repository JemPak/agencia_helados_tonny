from odoo import Command
from odoo.tests import TransactionCase, new_test_user


class DespachoCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cava = cls.env.ref("stock.stock_location_stock")
        cls.camion = cls.env.ref("helados_base.location_camion")
        cls.konito = cls.env["product.product"].search([("default_code", "=", "CON-KON")])
        cls.iris = cls.env["product.product"].search([("default_code", "=", "PAL-IRI")])
        cls.cliente = cls.env["res.partner"].create({
            "name": "Tienda de prueba", "street": "Calle 1 # 2-3", "city": "Jardín", "phone": "3005550001",
        })
        cls.bodeguero = new_test_user(cls.env, login="bodeguero_despacho", groups="stock.group_stock_user")
        cls.repartidor = new_test_user(cls.env, login="repartidor_despacho", groups="base.group_user")
        for product, cantidad in ((cls.konito, 20), (cls.iris, 10)):
            quant = cls.env["stock.quant"].with_context(inventory_mode=True).create({
                "product_id": product.id, "location_id": cls.cava.id, "inventory_quantity": cantidad,
            })
            quant.action_apply_inventory()

    def _pedido(self, lineas=None, **valores):
        datos = {
            "partner_id": self.cliente.id, "vehiculo_id": self.camion.id, "repartidor_id": self.repartidor.id,
            "order_line": [
                Command.create({"product_id": p.id, "product_uom_qty": q})
                for p, q in (lineas or [(self.konito, 5), (self.iris, 2)])
            ],
        }
        datos.update(valores)
        pedido = self.env["sale.order"].create(datos)
        pedido.action_confirm()
        return pedido

    def _alistar(self, cargue, cantidades=None):
        """El bodeguero alista: por defecto todo lo pedido."""
        cargue = cargue.with_user(self.bodeguero)
        for move in cargue.move_ids:
            move.quantity = (cantidades or {}).get(move.product_id, move.product_uom_qty)
        cargue.move_ids.picked = True
        return cargue
