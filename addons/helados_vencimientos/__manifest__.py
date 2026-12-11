{
    "name": "Agencia de Helados – Vencimientos",
    "summary": "HU06: lote y fecha de vencimiento al recibir, salida por el que vence primero (FEFO) "
               "y separación de productos vencidos",
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "author": "Equipo Ingeniería de Software UNAL 2026",
    "license": "LGPL-3",
    "depends": ["helados_compras", "helados_pos", "product_expiry"],
    "data": [
        "data/vencimientos_data.xml",
        "views/vencimientos_views.xml",
    ],
    "application": False,
    "installable": True,
}
