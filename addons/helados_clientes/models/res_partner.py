import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

INDICATIVO_COLOMBIA = "57"
MIN_DIGITOS = 7   # teléfono fijo
MAX_DIGITOS = 10  # celular


def normalizar_telefono(telefono):
    """Deja solo los dígitos del número nacional: '+57 300 111-2233' -> '3001112233'."""
    digitos = re.sub(r"\D", "", telefono or "")
    if len(digitos) > MAX_DIGITOS and digitos.startswith(INDICATIVO_COLOMBIA):
        digitos = digitos[len(INDICATIVO_COLOMBIA):]
    return digitos


class ResPartner(models.Model):
    _inherit = "res.partner"

    telefono_normalizado = fields.Char(
        compute="_compute_telefono_normalizado", store=True, index=True,
        help="Dígitos del teléfono sin espacios, guiones ni indicativo del país.",
    )

    @api.depends("phone")
    def _compute_telefono_normalizado(self):
        for partner in self:
            partner.telefono_normalizado = normalizar_telefono(partner.phone) or False

    # --- HU08 E1/E4: teléfono válido y sin duplicados ----------------------------

    def _helados_duplicado_por_telefono(self):
        """Otro contacto (de otra empresa) con el mismo teléfono, si lo hay."""
        self.ensure_one()
        if not self.telefono_normalizado:
            return self.browse()
        domain = [("telefono_normalizado", "=", self.telefono_normalizado)]
        if self._origin.id:
            domain.append(("id", "!=", self._origin.id))
        empresa = self.commercial_partner_id._origin or self.parent_id._origin.commercial_partner_id
        if empresa:
            domain.append(("commercial_partner_id", "!=", empresa.id))
        return self.with_context(active_test=False).search(domain, limit=1)

    @api.constrains("phone")
    def _check_telefono_helados(self):
        for partner in self.filtered("phone"):
            digitos = partner.telefono_normalizado or ""
            if re.search(r"[A-Za-z]", partner.phone) or not MIN_DIGITOS <= len(digitos) <= MAX_DIGITOS:
                raise ValidationError(self.env._(
                    "El teléfono «%(telefono)s» de %(cliente)s no es válido: use un fijo de 7 dígitos "
                    "o un celular de 10 (sin letras).",
                    telefono=partner.phone, cliente=partner.display_name,
                ))
            duplicado = partner._helados_duplicado_por_telefono()
            if duplicado:
                raise ValidationError(self.env._(
                    "Ya existe un cliente con el teléfono %(telefono)s: %(cliente)s. "
                    "Actualice ese cliente en lugar de crear uno nuevo.",
                    telefono=partner.phone, cliente=duplicado.display_name,
                ))

    @api.onchange("phone")
    def _onchange_telefono_duplicado(self):
        if not self.phone:
            return
        self.telefono_normalizado = normalizar_telefono(self.phone)
        duplicado = self._helados_duplicado_por_telefono()
        if duplicado:
            return {"warning": {
                "title": self.env._("Teléfono ya registrado"),
                "message": self.env._(
                    "El teléfono %(telefono)s ya es de %(cliente)s. Busque ese cliente y actualícelo "
                    "en lugar de crear uno nuevo.",
                    telefono=self.phone, cliente=duplicado.display_name,
                ),
            }}

    # --- HU08 E2: buscar al cliente por su teléfono ------------------------------

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if operator in ("ilike", "=ilike", "like", "=like", "=") and isinstance(value, str):
            # Solo si lo escrito parece un teléfono: dígitos con espacios, guiones, + o paréntesis
            digitos = normalizar_telefono(value)
            if len(digitos) >= 4 and re.fullmatch(r"[\d\s\-+().]+", value.strip()):
                domain = Domain("telefono_normalizado", "ilike", digitos) | Domain(domain)
        return domain
