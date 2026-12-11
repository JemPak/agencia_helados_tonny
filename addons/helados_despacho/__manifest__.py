{
    "name": "Agencia de Helados – Control del despacho",
    "summary": "HU09: verificar el alistamiento contra el pedido antes del cargue. "
               "HU12: confirmar la dirección con el cliente antes de despachar",
    "version": "19.0.1.0.0",
    "category": "Inventory/Delivery",
    "author": "Equipo Ingeniería de Software UNAL 2026",
    "license": "LGPL-3",
    "depends": ["helados_clientes"],
    "data": [
        "views/sale_order_views.xml",
        "views/stock_picking_views.xml",
    ],
    "application": False,
    "installable": True,
}
