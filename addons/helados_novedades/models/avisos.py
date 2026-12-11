from markupsafe import Markup

from odoo import api, models


class HeladosAvisos(models.AbstractModel):
    """Avisos a los responsables: una actividad «Por hacer» a cada usuario de un grupo."""

    _name = "helados.avisos"
    _description = "Avisos de novedades de la agencia"

    @api.model
    def _avisar(self, registros, grupo_xmlid, resumen, lineas):
        usuarios = self.env.ref(grupo_xmlid).sudo().all_user_ids.filtered(
            lambda u: u.active and not u.share and u != self.env.ref("base.user_root")
        )
        nota = Markup("<br/>").join(lineas)
        for registro in registros.sudo():
            for usuario in usuarios:
                registro.activity_schedule(
                    "mail.mail_activity_data_todo", summary=resumen, note=nota, user_id=usuario.id,
                )
