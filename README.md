# SOAN 3D · Dashboard de Costes y Precios (Impresión 3D)

Aplicación web con **Flask + SQLite** que replica y supera la calculadora de
Google Sheets de SOAN 3D. Sin límites de filas, con histórico de precios de
filamentos y pensada para añadir funciones (ventas, usuarios, informes…).

## Características

- **Dashboard** con KPIs (coste medio, PVP medio, margen, beneficio/hora) y
  gráficos (productos por filamento, desglose del coste).
- **Catálogo** con todos los cálculos automáticos (material, electricidad,
  fallos/merma, desgaste, beneficio y margen) replicando las fórmulas del Excel:
  - Coste material = peso × coste/gramo del filamento
  - Coste electricidad = horas × (consumo kW × €/kWh)
  - Fallos/merma = (material + electricidad) × margen
  - Coste total = herrajes + material + electricidad + fallos + desgaste
  - PVP sugerido = coste × multiplicador + horas × compensación
  - PVP final = PVP manual si se indica, si no el sugerido
- **Modelo lote ↔ pieza**: un producto puede ser un lote de N piezas idénticas
  (ej. "19 LETRAS" se imprime en una sola hornada). El peso, el tiempo y los
  herrajes son **globales del lote**, y el sistema calcula el coste y el precio
  **por pieza** (lo que se vende) además del total del lote. Si N=1 se comporta
  como una pieza única (igual que antes).
- **Ficha por producto**: cada producto tiene una página de detalle con el
  desglose de costes global y por pieza, KPIs (coste, PVP, margen, €/h) e
  histórico de precios de su filamento.
- **Configuración**: parámetros generales editables y catálogo de filamentos
  con **histórico de precios** (los precios varían con el tiempo y se conservan
  todas las versiones, listo para registrar ventas al precio del momento).
- **Ventas 🛒 / TPV** (módulo nuevo):
  - **TPV — Punto de venta** (`/ventas/registrar`): fichas de producto táctiles
    para mercadillo, con contador de unidades, precio editable (prefijado al
    PVP) y fecha. Todo *mobile-first*; la fecha va arriba a la derecha y la
    búsqueda ocupa todo el ancho.
  - **Historial** (`/ventas/historial`): lista con filtros por fecha y producto,
    KPIs del periodo (ingresos, costes, beneficio, margen), edición y borrado
    con modal, y **exportación CSV** compatible con Excel.
  - **Informes** (`/ventas/informe`): gráficos con Chart.js (ingresos/beneficio
    por día, top productos, distribución), **margen real vs teórico** (impacto
    de descuentos), comparativa con el periodo anterior de la misma duración,
    desglose por producto y exportación CSV.
  - **Coste congelado por venta**: cada venta guarda el `coste_unitario` y el
    `filamento_precio_id` vigentes en ese momento (snapshot). Si cambian los
    precios de filamento o los parámetros después, el beneficio histórico de
    cada venta no se altera.
- Formulario de producto con **cálculo en tiempo real**.
- Filtros y búsqueda en el catálogo + **exportación CSV** compatible con Excel.
- API JSON básica (`/api/productos`, `/api/filamentos`, `/api/calcular`).
- Estética minimal "aesthetic" con los colores corporativos del logo
  (turquesa, rosa, amarillo, lavanda, azul marino).

## Instalación

```bash
cd soan3d_dashboard
pip install -r requirements.txt
```

## Migrar datos desde el Excel

```bash
python migrate_excel.py
# o indicando ruta: python migrate_excel.py "C:\ruta\calculadora.xlsx"
```

> El script recrea la base de datos desde cero.

## Arrancar

```bash
python run.py              # desarrollo → escucha en la LAN (0.0.0.0:5000)
python run.py --local      # solo 127.0.0.1 (con debug activo)
python run.py --prod       # producción (Waitress) en 0.0.0.0:5000
```

Al arrancar se imprimen las direcciones de acceso:

- Este equipo:   `http://127.0.0.1:5000`
- En la LAN:     `http://<IP-del-equipo>:5000` (p. ej. `http://192.168.31.117:5000`)

Desde el **móvil/tablet en el mercadillo** entra en `http://<IP-del-equipo>:5000`
(coge la IP que aparece al arrancar o con `ipconfig`). El servidor escucha en
todas las interfaces, por lo que cualquier dispositivo de la misma red local
puede acceder. Para abrir la app en internet (Nginx Proxy Manager +
Cloudflare) usa `python run.py --prod`.

## Instalación como app (PWA)

La app es instalable como aplicación en Android/Chrome (y iOS/otros con
manifest). Requisitos ya configurados:

- **Manifest**: `static/manifest.json` (nombre, iconos, `display: standalone`,
  `start_url: /ventas/registrar`, accesos directos a TPV/Historial/Informes).
- **Iconos**: `static/img/icons/` (`icon-192`, `icon-512`, versiones `maskable`,
  `apple-touch-icon` 180 y favicons). Se regeneran con `python icons_gen.py`.
- **Service worker**: `static/sw.js` servido en `/sw.js` (alcance raíz).
  Estrategia *network-first con fallback a caché* (útil sin conexión en el
  mercadillo); nunca intercepta POST, así que las ventas van siempre a red.
- **Metas** en `templates/base.html`: `theme-color`, `apple-touch-icon`,
  `mobile-web-app-capable`, registro del SW.

> **Importante:** la instalación exige **HTTPS** (o localhost). En la red local
> (`http://192.168.31.x`) el SW no se registra (contexto no seguro) y el
> botón de instalar no aparece; se activa al servir por **HTTPS**, p. ej.
> `https://ventas.soan3d.com` vía Nginx Proxy Manager + Cloudflare (SSL en
> el host proxy). En Chrome Android: menú ⋮ → *Instalar aplicación* (o el
> banner automático).

## Base de datos

`data/soan3d.db` (SQLite). Esquema en `schema.sql`.

Modelo clave: los **precios de filamento** viven en `filamento_precios` con la
fecha de vigencia. El coste "actual" usa la última versión; cada **venta**
guarda el `coste_unitario` y el `filamento_precio_id` vigentes en su fecha
(snapshot), de modo que el beneficio histórico es inmutable ante cambios
futuros de precios o parámetros.

## Estructura

```
app.py                  # rutas Flask
config.py               # configuración
database.py             # acceso a datos + motor de cálculo
schema.sql              # esquema SQLite
migrate_excel.py        # importación desde el Excel original
run.py                  # arranque
templates/              # vistas HTML
static/css/style.css    # estilos con paleta corporativa
static/manifest.json    # manifest PWA
static/sw.js            # service worker (caché offline)
static/img/logo.jpg     # logo SOAN 3D
static/img/icons/       # iconos PWA (icon-192/512, maskable, apple-touch)
icons_gen.py            # genera los iconos PWA desde el logo
data/soan3d.db          # base de datos (generada automáticamente)
```