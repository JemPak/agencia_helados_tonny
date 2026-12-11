from odoo import models


class RegistrarProducto(models.TransientModel):
    _inherit = "helados.registrar.producto"

    def _crear_producto(self):
        """Los productos nuevos de Helados Tonny también se controlan por lote y vencimiento."""
        template = super()._crear_producto()
        if template in template._helados_catalogo():
            template._helados_activar_vencimiento()
        return template
