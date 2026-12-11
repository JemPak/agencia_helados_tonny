from odoo import api, models

# Parámetros del sistema (Ajustes > Técnico > Parámetros del sistema).
# Son supuestos a validar con la agencia: la vida útil real depende de cada producto.
PARAM_VIDA_UTIL = "helados_vencimientos.vida_util_dias"
PARAM_DIAS_ALERTA = "helados_vencimientos.dias_alerta"


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model
    def _helados_parametro_vencimiento(self, clave, defecto):
        valor = self.env["ir.config_parameter"].sudo().get_param(clave, defecto)
        try:
            return int(valor)
        except (TypeError, ValueError):
            return defecto

    def _helados_activar_vencimiento(self):
        """Controla el producto por lote con fecha de vencimiento.

        La fecha de retiro es la misma de vencimiento (removal_time = 0): desde ese
        día el lote deja de estar disponible para la venta. La alerta se da unos
        días antes para que el administrador lo vea en «Próximos a vencer».
        """
        vida_util = self._helados_parametro_vencimiento(PARAM_VIDA_UTIL, 365)
        alerta = self._helados_parametro_vencimiento(PARAM_DIAS_ALERTA, 30)
        for template in self.filtered("is_storable"):
            valores = {"tracking": "lot", "use_expiration_date": True}
            if not template.expiration_time:
                valores.update(expiration_time=vida_util, alert_time=alerta, use_time=0, removal_time=0)
            template.write(valores)

    @api.model
    def _helados_catalogo(self):
        categoria = self.env.ref("helados_base.categoria_helados", raise_if_not_found=False)
        if not categoria:
            return self.browse()
        return self.search([("categ_id", "child_of", categoria.id), ("is_storable", "=", True)])
