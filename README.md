# Agencia de Helados – Sistema de información en Odoo

Proyecto del curso **Ingeniería de Software** (Universidad Nacional de Colombia – Sede Medellín, 2026).

Implementación de un ERP en **Odoo** para una agencia distribuidora oficial de **Helados Tonny S.A.S.**
en el Suroeste antioqueño. La agencia vende en un local, almacena en una cava refrigerada y distribuye
en ruta con un camión ("punto móvil") y dos motos.

## Problemas que resuelve

| # | Problema actual | Cómo lo resuelve Odoo |
|---|-----------------|-----------------------|
| 1 | Descuadre en el cierre de cuentas del punto móvil: diferencias entre lo vendido, el efectivo recibido y los productos devueltos. | Cada vehículo es una **ubicación de inventario** con su propio **Punto de Venta**. Al cerrar la sesión, Odoo compara el efectivo esperado con el contado y los sobrantes esperados con los devueltos. |
| 2 | Ineficiencia en la gestión de inventario: hay que ir a la bodega y contar a mano para pedir producto nuevo. | Inventario en línea por ubicación y **reglas de stock mínimo/máximo** que generan las solicitudes de compra a Helados Tonny. |

## Alcance (historias de usuario)

| ID | Historia | Rol | Aplicaciones de Odoo |
|----|----------|-----|----------------------|
| HU01 | Configurar ubicaciones y catálogo de productos | Administrador | Inventario |
| HU02 | Reabastecimiento automático y recepción en la Cava | Administrador / Bodeguero | Inventario, Compras |
| HU03 | Pedidos a domicilio y cargue del vehículo | Administrador / Bodeguero | Ventas, Inventario |
| HU04 | Ventas en ruta y cierre de sesión con conciliación | Repartidor | Punto de Venta, Inventario |
| HU05 | Indicadores de ventas, existencias y cierres | Gerente | Ventas, Punto de Venta, Inventario |
| HU06 | Vencimientos y salida por el que vence primero (FEFO) | Bodeguero / Administrador | Inventario, Compras |
| HU07 | Conteo físico de la Cava con justificación de diferencias | Administrador | Inventario |
| HU08 | Un cliente por teléfono | Vendedor | Ventas, Contactos |
| HU09 | Verificar el pedido antes del despacho | Bodeguero | Inventario, Ventas |
| HU10 | Reportar productos dañados | Repartidor / Bodeguero | Inventario, Punto de Venta |
| HU11 | Contingencias operativas y reprogramación de pedidos | Repartidor / Gerente | Ventas, Inventario |
| HU12 | Confirmar la dirección antes de despachar | Administrador | Ventas |

El backlog detallado, con los criterios de aceptación, está en el documento del curso.

### Modelo de ubicaciones

```
Almacén (WH)
├── Cava (bodega refrigerada, stock principal)
├── Local (venta al detal)
└── Salida
    └── Vehículos
        ├── Camión (punto móvil)
        ├── Moto 1
        └── Moto 2
```

Los vehículos están dentro de *Salida* para que Odoo aplique su regla estándar Salida → Cliente
al despachar desde cualquiera de ellos (ver HU03).

## Arquitectura

```
┌──────────────┐  8069   ┌──────────────┐  5432   ┌──────────────┐
│  Navegador   │ ──────▶ │  odoo:19.0   │ ──────▶ │ postgres:17  │
└──────────────┘         └──────────────┘         └──────────────┘
                           │ /mnt/extra-addons ← ./addons
                           │ /etc/odoo          ← ./config
                           └ volumen odoo-data   (filestore)
                                                    volumen db-data
```

- **odoo**: imagen oficial de Odoo Community.
- **db**: PostgreSQL. Solo es accesible desde la red interna de Docker.
- Los datos viven en volúmenes de Docker, así que sobreviven a `docker compose down`.

## Requisitos

- Docker y Docker Compose v2.
- Puerto 8069 libre (se cambia con `ODOO_PORT` en `.env`).

## Puesta en marcha

```bash
git clone https://github.com/JemPak/agencia_helados_tonny.git
cd agencia_helados_tonny

cp .env.example .env                       # cambiar POSTGRES_PASSWORD
cp config/odoo.conf.example config/odoo.conf  # cambiar admin_passwd

docker compose up -d
```

Abrir <http://localhost:8069> y crear la base de datos con el nombre **`agencia`** (es el que usan los scripts de respaldo):

- País: **Colombia** · Idioma: **Español (CO)**
- Contraseña maestra: la de `admin_passwd` en `config/odoo.conf`

Luego, en **Aplicaciones**, quitar el filtro "Aplicaciones" y buscar e instalar:

1. **Agencia de Helados – Compras** (`helados_compras`): instala también `helados_base`, Inventario, Compras y
   Contabilidad (con el plan de cuentas colombiano `l10n_co`).
2. **Agencia de Helados – Pedidos y rutas** (`helados_ventas`): instala Ventas.
3. **Agencia de Helados – Punto de Venta en ruta** (`helados_pos`): instala Punto de Venta.
4. **Agencia de Helados – Informes de gerencia** (`helados_informes`).
5. **Agencia de Helados – Vencimientos** (`helados_vencimientos`): instala Fechas de vencimiento.
6. **Agencia de Helados – Conteo físico** (`helados_conteo`).
7. **Agencia de Helados – Clientes** (`helados_clientes`).
8. **Agencia de Helados – Control del despacho** (`helados_despacho`).
9. **Agencia de Helados – Novedades de la operación** (`helados_novedades`).

Al instalarse se carga el **catálogo inicial de la agencia** (16 productos con precio de compra y de venta).
Las imágenes se descargan de heladostonny.com en ese momento; si no hay internet, el módulo se instala
igual y las imágenes se pueden subir a mano.

## Persistencia y respaldos

Los datos **no se pierden al apagar** los contenedores ni al reiniciar el equipo: la base de datos y el
filestore (imágenes y adjuntos) viven en los volúmenes de Docker `agencia_helados_db-data` y
`agencia_helados_odoo-data`, que no dependen de los contenedores.

| Comando | ¿Conserva los datos? |
|---------|----------------------|
| `docker compose stop` / `start` | Sí |
| `docker compose down` / `up -d` | Sí |
| Reiniciar el equipo o Docker | Sí |
| `docker compose down -v` | **No: borra los volúmenes** |
| `docker volume prune` / `docker system prune --volumes` | **No** |

Para tener una copia fuera de Docker (o pasar la base a otro integrante):

```bash
scripts/backup.sh                       # crea backups/agencia-AAAAMMDD-HHMMSS/ (db.dump + filestore.tar.gz)
scripts/restore.sh backups/agencia-...  # reemplaza la base 'agencia' con ese respaldo (pide confirmación)
```

La carpeta `backups/` no se sube al repositorio.

## Base de demostración (datos simulados)

Para mostrar el sistema con historia (reportes, cierres, compras) sin ensuciar la base real:

```bash
scripts/simular.sh                          # copia 'agencia' en 'agencia_demo' y simula 28 días
scripts/simular.sh agencia agencia_demo 14  # origen, destino y número de días
```

Todo lo que genera es **ficticio** (`scripts/simulacion/simular_operacion.py`). Por cada día hábil (lunes a
sábado), con el reloj de Odoo puesto en esa fecha:

| Hora | Qué pasa |
|------|----------|
| 07:00 | El gerente confirma las solicitudes de compra automáticas a Tonny; el bodeguero recibe las de hace 2 días. |
| 07:30 | 1 a 3 pedidos a domicilio por vehículo, cargue de pedidos, carga extra para venta en ruta y reposición del Local. |
| 08:00 | Apertura de cajas con base de $50.000. |
| 09:00–17:00 | Cobro de los pedidos a domicilio y ventas sueltas (≈35 % facturadas a tiendas). |
| 12:00 | A veces un repartidor reporta producto dañado en su vehículo. |
| 18:00 | Devolución de sobrantes (≈15 % con faltantes) y cierre de caja (≈25 % con diferencia; si supera el tope, cierra el gerente). |
| 18:30 | Los sábados, conteo físico de la Cava (algunas diferencias, cada una con su motivo). |

Las recepciones llevan lote de Tonny, cada pedido tiene la dirección confirmada y cada cargue se verifica
contra el pedido. A mitad del periodo la Moto 2 tiene una falla: se reporta la contingencia, el gerente pasa
sus pedidos al camión y la cierra al día siguiente.

El primer día se hace el conteo inicial de la Cava (cada producto en su máximo). La simulación es
reproducible (semilla fija; se cambia con la variable `SEMILLA`).

Usuarios de demostración (clave **`demo2026`**, solo en `agencia_demo`):

| Usuario | Rol |
|---------|-----|
| `gerente.demo` | Gerente: compras, ventas, inventario y Punto de Venta |
| `bodeguero.demo` | Bodeguero: recepciones y cargues |
| `vendedora.demo` | Vendedora del Local |
| `repartidor.camion`, `repartidor.moto1`, `repartidor.moto2` | Repartidores |

Para entrar a la demo, elegir la base `agencia_demo` en <http://localhost:8069/web/database/selector>.

## Módulos propios

### `helados_base` – HU01 Ubicaciones y catálogo de productos

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| Ubicaciones de la agencia | Al instalar, la ubicación de stock del almacén pasa a llamarse **Cava** y se crean **Local** y **Vehículos → Camión, Moto 1, Moto 2**. Se activa "Ubicaciones de almacenamiento". |
| E1 – Registrar producto con stock inicial | *Inventario → Productos → Registrar producto*: código, nombre, categoría, precio de compra, precio de venta y cantidad. Crea el producto, aplica el ajuste de inventario en la Cava y muestra "Producto guardado correctamente". |
| E2 – Validar duplicados, negativos y obligatorios | Código único (sin distinguir mayúsculas/espacios, incluye archivados) también desde el formulario estándar de producto; precio y cantidad contada no negativos; campos obligatorios resaltados en rojo. |
| E3 – Consultar catálogo con saldos | *Inventario → Productos → Catálogo en Cava*: código, nombre, categoría, precios y cantidad **solo en la Cava** (no suma Local ni vehículos). |

Categorías creadas: *Helados Tonny* → Conos, Vasos, Paletas, Galletas, Turrones, Helado por litro.

Catálogo inicial (precios en COP, entregados por la agencia):

| Código | Producto | Categoría | Compra | Venta |
|--------|----------|-----------|-------:|------:|
| LIT-18 | Caja helado 18 L | Helado por litro | 93.979 | 123.585 |
| LIT-10 | Caja helado 10 L | Helado por litro | 55.158 | 72.555 |
| LIT-05 | Caja helado 5 L | Helado por litro | 26.349 | 36.500 |
| CON-BIC | Biconos | Conos | 55.862 | 73.312 |
| CON-KON | Konito | Conos | 45.705 | 59.960 |
| CON-KMA | Konito Maní | Conos | 32.871 | 42.058 |
| VAS-JUN | Vasito Junior | Vasos | 21.056 | 26.250 |
| VAS-DER | Derroche | Vasos | 16.804 | 21.367 |
| VAS-GCI | Gran Circus | Vasos | 2.619 | 3.457 |
| GAL-GAL | Galletas | Galletas | 36.195 | 45.980 |
| PAL-VAL | Vallenitas | Paletas | 50.784 | 64.776 |
| PAL-IRI | Paleta Iris | Paletas | 22.714 | 29.712 |
| PAL-CHO | Chocomanía | Paletas | 42.012 | 53.350 |
| TUR-TUR | Turrones | Turrones | 37.395 | 47.976 |
| TUR-TCI | Turroncitos | Turrones | 36.934 | 47.976 |
| TUR-CRE | Cremosos | Turrones | 18.283 | 23.988 |

Las cantidades iniciales quedan en 0 hasta el primer conteo de la Cava.

### `helados_compras` – HU02 Reabastecimiento y recepciones

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| Configuración | Proveedor **Helados Tonny S.A.S.** registrado en los 16 productos con su precio de compra, y una **regla de stock mínimo/máximo en la Cava** por producto. La ruta Comprar está activa en el almacén. |
| Soporte – Solicitud automática por stock mínimo | Cada vez que sale producto de la Cava (venta, entrega o cargue a un vehículo), Odoo revisa de inmediato la regla de ese producto. Si el previsto queda bajo el mínimo, crea o completa la **solicitud de presupuesto** a Tonny por la cantidad que falta para el máximo. Lo ya pedido cuenta, así que no duplica pedidos. El planificador diario de Odoo sigue corriendo como respaldo. |
| Soporte – Confirmar orden de compra | *Compras → Solicitudes de presupuesto → Confirmar pedido*: pasa a orden de compra y deja la **recepción pendiente** en la Cava. |
| E1 – Recepción completa | *Inventario → Recepciones → Validar*: suma a la Cava y guarda fecha, proveedor y el nuevo campo **Validado por** (usuario que recibió). |
| E2 – Recepción parcial | Si llega menos de lo pedido, solo se suma lo recibido y se crea una recepción pendiente por la diferencia. |
| E3/E4 – Cantidades negativas o vacías | Una cantidad recibida negativa se rechaza con un mensaje (Odoo lo impedía en el detalle de la operación pero no en la línea que se edita en la recepción; se agregó la validación). Odoo no deja validar una recepción sin cantidades. Las pruebas cubren ambos casos. |

**Mínimos y máximos desde la demanda mensual.** Cada producto tiene el campo *Demanda mensual*
(entregado por la agencia). Con la demanda diaria `d = demanda / 30`:

- **Mínimo** = `d × (días de entrega + días de seguridad)` → alcanza mientras llega el pedido.
- **Máximo** = mínimo + `d × días del ciclo de pedido` → lo que se pide cubre hasta el siguiente pedido.

Los días son parámetros del sistema (*Ajustes → Técnico → Parámetros del sistema*). **Los valores por defecto
son supuestos a validar con la agencia**: `helados_compras.dias_entrega = 3`, `dias_seguridad = 2`,
`dias_ciclo = 7`, `dias_mes = 30`. Después de cambiar un parámetro o una demanda, seleccionar los productos y
usar *Acciones → Recalcular mínimos y máximos*.

| Código | Producto | Demanda/mes | Mínimo | Máximo |
|--------|----------|------------:|-------:|-------:|
| LIT-18 | Caja helado 18 L | 120 | 20 | 48 |
| LIT-10 | Caja helado 10 L | 129 | 22 | 52 |
| LIT-05 | Caja helado 5 L | 66 | 11 | 27 |
| CON-BIC | Biconos | 120 | 20 | 48 |
| CON-KON | Konito | 165 | 28 | 66 |
| CON-KMA | Konito Maní | 105 | 18 | 42 |
| VAS-JUN | Vasito Junior | 102 | 17 | 41 |
| VAS-DER | Derroche | 144 | 24 | 58 |
| VAS-GCI | Gran Circus | 180 | 30 | 72 |
| GAL-GAL | Galletas | 105 | 18 | 42 |
| PAL-VAL | Vallenitas | 72 | 12 | 29 |
| PAL-IRI | Paleta Iris | 165 | 28 | 66 |
| PAL-CHO | Chocomanía | 72 | 12 | 29 |
| TUR-TUR | Turrones | 84 | 14 | 34 |
| TUR-TCI | Turroncitos | 84 | 14 | 34 |
| TUR-CRE | Cremosos | 75 | 13 | 30 |

> Mientras la Cava esté en 0, el planificador diario creará una solicitud de compra con todo el catálogo.
> Conviene hacer el primer conteo (ajuste de inventario) antes de empezar a usar Compras.

### `helados_ventas` – HU03 Pedidos a domicilio y traslado a ruta

El pedido a domicilio se despacha en **dos pasos** (entregas en 2 pasos del almacén), así cada unidad
sale de la Cava una sola vez y queda trazada hasta el cliente:

```
Pedido de venta ──confirmar──▶ Cargue de vehículo ──validar──▶ Entrega a domicilio ──validar──▶ Cliente
                               Cava → Camión/Moto              Camión/Moto → Cliente
                               (bodeguero)                     (repartidor, HU04)
```

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| E1 – Crear pedido y reservar en la Cava | Al confirmar el pedido, Odoo **reserva** las unidades en la Cava (siguen ahí, pero ya no están libres) y crea el **cargue**. El pedido tiene los campos **Repartidor**, **Vehículo** y **Municipio de entrega** (ciudad de la dirección de entrega). Repartidor y vehículo se pueden asignar o cambiar hasta que se haga el cargue. |
| E2 – Falta de stock en la Cava | Al digitar una cantidad mayor a la libre en la Cava aparece una **advertencia**. Además, el pedido **no se puede confirmar** si algún producto supera lo libre (cuenta lo ya reservado por otros pedidos y suma líneas repetidas), según la regla de negocio de no vender sin existencias. |
| E3 – Cargue al vehículo | *Inventario → Operaciones → Cargue de vehículos* muestra los cargues listos agrupados por vehículo. Al validarlo, la mercancía sale de la Cava y entra al vehículo, y Odoo crea la **entrega** desde ese vehículo con el mismo repartidor. No se puede validar un cargue sin vehículo ni cambiar el vehículo de un pedido ya cargado. |

Además se activó *Transferencias internas* para cargar mercancía extra a un vehículo (venta en ruta sin
pedido) y, en la HU04, devolver los sobrantes a la Cava.

### `helados_pos` – HU04 Ventas y cierre de sesión en el Punto de Venta

Hay un **Punto de Venta por vehículo** (Camión, Moto 1, Moto 2) y uno para el **Local**. Cada uno vende desde
su propia ubicación, tiene su propia caja de **Efectivo** y un **tope de diferencia al cierre de $5.000**.

```
Abrir caja (base) ─▶ Vender / cobrar pedidos ─▶ Devolver sobrantes ─▶ Contar efectivo y cerrar
                     sale del vehículo            vehículo → Cava       esperado vs. contado
                                                  faltantes registrados
```

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| E1 – Abrir sesión con base de efectivo | El repartidor abre la sesión de su vehículo e ingresa la base; queda como saldo inicial de la caja. |
| E2 – Venta, pago y factura | Cada venta descuenta **en el momento** del inventario del vehículo y registra el pago. Si tiene cliente y se marca *Factura*, genera la factura publicada. |
| E3 – Entrega y cobro de pedido asignado | Los **pedidos a domicilio** (HU03) se cobran desde el PdV con *Pedidos de venta*: Odoo cancela la entrega pendiente y descuenta una sola vez desde el vehículo. El repartidor ve en esa lista **los pedidos que le asignaron** (además de los propios). |
| E4 – Devolver sobrantes y cerrar (agregado) | En la sesión, **Devolver sobrantes** muestra lo que debería quedar en el vehículo (cargado − vendido); el repartidor anota lo que devuelve. Lo devuelto vuelve a la Cava; **lo que falta queda registrado como faltante** (cantidad y valor) a nombre del responsable y el vehículo queda en cero. **No se puede cerrar la caja sin este paso.** Al cerrar, Odoo compara efectivo esperado vs. contado; si la diferencia supera el tope, **solo un gerente** puede cerrar (Odoo lo controlaba solo en pantalla; aquí también en el servidor). |

Los faltantes se consultan en *Punto de Venta → Informes → Faltantes de ruta* (gerente).

Pedidos a domicilio no entregados: al devolver sobrantes se libera su reserva en el vehículo y la entrega
queda pendiente; para volver a salir se carga de nuevo con una transferencia interna Cava → vehículo.

**No implementado (decisión):** Odoo permite vender en el PdV aunque el sistema no tenga existencias en el
vehículo. Bloquearlo exige modificar la pantalla del PdV (JavaScript). Se dejó así porque la devolución de
sobrantes ya detecta cualquier diferencia entre lo cargado y lo vendido.

### `helados_informes` – HU05 Informes de gerencia

Menú *Punto de Venta → Informes → Informes de gerencia* (solo gerente):

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| E1 – Ventas por día y punto de venta | Tabla dinámica con días en filas y puntos de venta (Local, Camión, Moto 1, Moto 2) en columnas; total vendido y unidades. Se filtra o agrupa por repartidor (usuario) y tiene vista de gráfico. |
| E2 – Existencias por ubicación | Tabla dinámica producto × ubicación (Cava, Local y vehículos) y lista con totales. |
| E3 – Auditar cierres de caja | Lista de sesiones cerradas con base, efectivo esperado, contado, diferencia y faltante de producto. Por defecto muestra las que tienen diferencia; se agrupa por punto de venta o responsable. El esperado, el contado y la diferencia se guardan al cerrar para poder filtrar y totalizar. |

Los pedidos a domicilio se consultan por ruta en *Ventas → Pedidos → Pedidos por ruta* (agrupados por
vehículo, con filtros por cliente, repartidor, vehículo y municipio).

### `helados_vencimientos` – HU06 Vencimientos y salida por el que vence primero

El catálogo de Helados Tonny se controla **por lote con fecha de vencimiento**. Solo el bodeguero digita
el lote, al recibir; en cargues, entregas, devoluciones y en el Punto de Venta nadie digita lotes: Odoo
toma solo el que **vence primero** (estrategia FEFO en todo el almacén).

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| E1 – Lote y vencimiento al recibir | La recepción no se valida sin lote. La fecha de vencimiento se propone con la vida útil del producto y el bodeguero la puede corregir. Los productos nuevos del asistente de la HU01 también quedan por lote. |
| E2 – No recibir mercancía vencida | Un lote con fecha de vencimiento pasada bloquea la recepción (Odoo solo pedía confirmarlo). |
| E3 – Sale primero lo que vence antes | Al reservar un pedido o un cargue se toman primero los lotes que vencen antes. |
| E4 – Lo vencido no se vende | Un lote vencido no cuenta como disponible (el pedido no se confirma) y no se reserva hacia un cliente, un vehículo o el Local. Una tarea diaria pasa lo vencido de la Cava, el Local y los vehículos a la ubicación **Vencidos**, libera los pedidos que lo tenían reservado y deja una actividad a cada administrador. También hay un botón *Separar vencidos ahora*. |
| E5 – Próximos a vencer | *Inventario → Productos → Próximos a vencer*: lotes por ubicación con su vencimiento (filtros vencidos, 7 y 30 días). |

Parámetros (supuestos a validar con la agencia): `helados_vencimientos.vida_util_dias = 365` y
`helados_vencimientos.dias_alerta = 30`.

### `helados_conteo` – HU07 Conteo físico de la Cava

*Inventario → Operaciones → Ajustes → Conteo físico*. Al crear un conteo se cargan todas las referencias del
catálogo con lo que dice el sistema.

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| E1 – Registrar el conteo | Se anota lo contado por referencia; el sistema calcula la diferencia y su valor al precio de compra. Las referencias sin contar no se tocan. No se aceptan cantidades negativas. |
| E2 – Justificar las diferencias | No se aplica el conteo si alguna diferencia no tiene motivo (error de conteo, entrada o salida sin registrar, dañado, vencido, pérdida, referencia equivocada, otro). Solo el administrador lo aplica. |
| E3 – Ajustar existencias | Al aplicar se vuelve a leer el sistema (pudo moverse mercancía mientras se contaba) y se ajusta la Cava; los faltantes salen primero de lo que vence antes. El conteo queda con quién lo aplicó y cuándo, y ya no se modifica. |
| E4 – Historial | *Inventario → Informes → Diferencias de inventario*: cada diferencia con motivo, nota, responsable y valor (lista y tabla dinámica). |

### `helados_clientes` – HU08 Un cliente por teléfono

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| E1 – Sin teléfonos duplicados | El teléfono no se repite entre clientes, sin importar espacios, guiones ni el +57, y contando los archivados. Al digitarlo aparece un aviso con el cliente que ya lo tiene. Los contactos de una misma tienda sí pueden compartirlo. |
| E2 – Buscar por teléfono | En el campo Cliente del pedido y en Contactos se encuentra al cliente escribiendo su teléfono en cualquier formato. |
| E3 – Datos completos para el domicilio | Un pedido no se confirma si al cliente le falta dirección, municipio o teléfono. |
| E4 – Teléfono válido | Fijo de 7 dígitos o celular de 10, sin letras. |

### `helados_despacho` – HU09 Verificar el pedido y HU12 Confirmar la dirección

```
Pedido ─confirmar─▶ Confirmar dirección (HU12) ─▶ Alistar ─▶ Verificar alistamiento (HU09) ─▶ Validar cargue
```

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| HU09 E1 – Verificar el alistamiento | Botón *Verificar alistamiento* en el cargue del pedido: si lo alistado coincide, queda quién verificó y cuándo. |
| HU09 E2 – Diferencias | Si algún producto tiene de menos o de más, se muestra el detalle (pedido vs. alistado) y no se marca como verificado. |
| HU09 E3 – No cargar sin verificar | El cargue de un pedido no se valida sin verificación. La carga extra para venta en ruta (sin pedido) no la requiere. |
| HU09 E4 – Cambios después de verificar | Si cambian las cantidades después de verificar, hay que verificar otra vez. |
| HU12 E1 – Confirmar la dirección | Botón *Confirmar dirección* en el pedido: exige dirección, municipio y teléfono y deja en el historial con qué datos se confirmó, quién y cuándo. |
| HU12 E2 – No despachar sin confirmar | El cargue no se valida sin la dirección confirmada. |
| HU12 E3 – Cambios de dirección | Si cambia la dirección de entrega del pedido o el cliente cambia dirección, municipio o teléfono antes del cargue, hay que confirmar de nuevo. |
| HU12 E4 – Consultar | Filtro *Dirección sin confirmar* en *Pedidos por ruta*. |

### `helados_novedades` – HU10 Productos dañados y HU11 Contingencias

El repartidor reporta desde *Punto de Venta → Novedades de ruta*; el bodeguero desde Inventario.

| Criterio de aceptación | Implementación |
|------------------------|----------------|
| HU10 E1 – Dar de baja | *Reportar producto dañado*: ubicación (por defecto el vehículo de la caja abierta del repartidor), producto, cantidad, motivo (empaque, cadena de frío, golpe, vencido, otro). Se da de baja de lo que vence primero, un registro por lote. El repartidor no necesita permisos de inventario. |
| HU10 E2 – Validaciones | Cantidad mayor que cero y no mayor a lo que hay en la ubicación; el motivo «Otro» exige detalle. |
| HU10 E3 – Avisar al administrador | Cada administrador de inventario recibe una actividad con el detalle. |
| HU10 E4 – Informe | *Inventario → Informes → Productos dañados*: por motivo, ubicación y responsable, con el valor de la baja. |
| HU11 E1 – Reportar la contingencia | Tipo (falla del vehículo, accidente, falla de un congelador, otro), lugar y descripción. El gerente recibe una actividad con los pedidos pendientes de ese vehículo. |
| HU11 E2 – Vehículo fuera de servicio | Con falla del vehículo o accidente, el vehículo no recibe pedidos hasta cerrar la contingencia. |
| HU11 E3 – Reprogramar pedidos sin cargar | El gerente los pasa a otro vehículo (y, si quiere, a otro repartidor); el cargue va al nuevo vehículo. |
| HU11 E4 – Reprogramar pedidos ya cargados | La mercancía se traslada de un vehículo al otro y la entrega sale del nuevo. |
| HU11 E5 – Cerrar | Solo el gerente, con la acción correctiva registrada. |

## Pruebas

Las pruebas de aceptación de todos los módulos corren en una base temporal que se borra al terminar:

```bash
scripts/test.sh                  # todos los módulos de addons/
scripts/test.sh helados_compras  # solo uno
```

El script detiene el Odoo principal mientras corren (sus tareas programadas chocarían con la base de
pruebas) y lo vuelve a iniciar al final. Sale con código 0 si no hay fallos.

### Comandos útiles

```bash
docker compose logs -f odoo      # ver logs
docker compose restart odoo      # reiniciar Odoo (p. ej. tras cambiar addons)
docker compose down              # detener (conserva los datos)
docker compose down -v           # ¡detener y BORRAR los datos! (ver Persistencia)
```

## Estructura del repositorio

```
.
├── addons/
│   ├── helados_base/       # HU01: ubicaciones y catálogo (models, wizard, views, data, tests)
│   ├── helados_compras/    # HU02: proveedor, reabastecimiento y recepciones
│   ├── helados_ventas/     # HU03: pedidos a domicilio, repartidor/vehículo y cargue
│   ├── helados_pos/        # HU04: PdV por vehículo, sobrantes, faltantes y cierre de caja
│   ├── helados_informes/   # HU05: informes de ventas, existencias y cierres de caja
│   ├── helados_vencimientos/  # HU06: lotes, vencimientos, FEFO y separación de vencidos
│   ├── helados_conteo/     # HU07: conteo físico con justificación de diferencias
│   ├── helados_clientes/   # HU08: un cliente por teléfono
│   ├── helados_despacho/   # HU09 y HU12: verificación del cargue y dirección confirmada
│   └── helados_novedades/  # HU10 y HU11: productos dañados y contingencias
├── config/
│   └── odoo.conf.example   # plantilla de configuración de Odoo
├── scripts/
│   ├── backup.sh           # respaldo de base + filestore
│   ├── restore.sh          # restauración de un respaldo
│   ├── test.sh             # pruebas de aceptación
│   ├── simular.sh          # base de demostración con operación simulada
│   └── simulacion/         # script de la simulación (datos ficticios)
├── docker-compose.yml
├── .env.example            # plantilla de variables de entorno
└── README.md
```

## Hoja de ruta

- [x] Dockerizar Odoo y PostgreSQL
- [x] Crear la base de datos con localización colombiana
- [x] Persistencia de datos y scripts de respaldo
- [x] HU01 – Ubicaciones y catálogo de productos (`helados_base`)
- [x] HU02 – Reglas de reabastecimiento y recepciones (`helados_compras`)
- [x] HU03 – Pedidos a domicilio y cargue de vehículos (`helados_ventas`)
- [x] HU04 – Punto de Venta por vehículo y cierre de sesión (`helados_pos`)
- [x] HU05 – Informes de gerencia (`helados_informes`)
- [x] HU06 – Vencimientos y FEFO (`helados_vencimientos`)
- [x] HU07 – Conteo físico de la Cava (`helados_conteo`)
- [x] HU08 – Un cliente por teléfono (`helados_clientes`)
- [x] HU09 – Verificar el pedido antes del despacho (`helados_despacho`)
- [x] HU10 – Productos dañados (`helados_novedades`)
- [x] HU11 – Contingencias operativas (`helados_novedades`)
- [x] HU12 – Confirmar la dirección antes de despachar (`helados_despacho`)
- [ ] Guion de pruebas de aceptación
