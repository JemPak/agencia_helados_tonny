{
    "name": "Agencia de Helados – Conteo físico",
    "summary": "HU07: conteo físico de la Cava por referencia, con motivo obligatorio para cada "
               "diferencia e historial de ajustes",
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "author": "Equipo Ingeniería de Software UNAL 2026",
    "license": "LGPL-3",
    "depends": ["helados_base", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "data/conteo_data.xml",
        "views/helados_conteo_views.xml",
    ],
    "application": False,
    "installable": True,
}
