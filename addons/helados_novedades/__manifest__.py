{
    "name": "Agencia de Helados – Novedades de la operación",
    "summary": "HU10: reportar productos dañados con su motivo",
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "author": "Equipo Ingeniería de Software UNAL 2026",
    "license": "LGPL-3",
    "depends": ["helados_pos"],
    "data": [
        "security/ir.model.access.csv",
        "wizard/reportar_dano_views.xml",
        "views/stock_scrap_views.xml",
        "views/menus.xml",
    ],
    "application": False,
    "installable": True,
}
