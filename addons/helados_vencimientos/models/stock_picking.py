from markupsafe import Markup

from odoo import models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    def _helados_avisar_administrador(self, resumen, lineas):
        """Deja una actividad «Por hacer» a cada administrador de inventario.
        `lineas`: textos del detalle, uno por renglón."""
        administradores = self.env.ref("stock.group_stock_manager").sudo().all_user_ids.filtered(
            lambda u: u.active and not u.share and u != self.env.ref("base.user_root")
        )
        for picking in self:
            for usuario in administradores:
                picking.sudo().activity_schedule(
                    "mail.mail_activity_data_todo", summary=resumen, note=Markup("<br/>").join(lineas), user_id=usuario.id,
                )
