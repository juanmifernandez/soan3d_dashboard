-- Esquema de la base de datos SOAN 3D
-- SQLite

-- Filamentos: entidad "catálogo de filamentos".
-- Los precios NO viven aquí porque varían con el tiempo:
-- se registran en filamento_precios con fecha de vigencia.
CREATE TABLE IF NOT EXISTS filamentos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre          TEXT    NOT NULL UNIQUE,
    activo          INTEGER NOT NULL DEFAULT 1,
    fecha_creacion  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Histórico de precios de cada filamento.
-- Cada fila es una versión con un precio de bobina y un peso de bobina
-- vigentes desde `fecha_inicio`. El precio "actual" es la última versión.
-- Cuando en el futuro se registre una venta, se guardará el
-- filamento_precio_id vigente en esa fecha para congelar coste y beneficio.
CREATE TABLE IF NOT EXISTS filamento_precios (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    filamento_id    INTEGER NOT NULL,
    precio_bobina   REAL    NOT NULL,
    peso_bobina     REAL    NOT NULL DEFAULT 1000,
    fecha_inicio    TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (filamento_id) REFERENCES filamentos(id) ON DELETE CASCADE
);

-- Parámetros generales de cálculo (clave -> valor).
CREATE TABLE IF NOT EXISTS parametros (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    clave       TEXT NOT NULL UNIQUE,
    valor       REAL NOT NULL,
    descripcion TEXT,
    unidad      TEXT,
    editable    INTEGER NOT NULL DEFAULT 1
);

-- Productos / piezas del catálogo.
-- cantidad_lote: nº de piezas idénticas que se imprimen en un solo lote.
--                peso_gramos / tiempo_minutos / herrajes_extras son GLOBALES
--                del lote; el coste y el PVP se calculan además por pieza.
--                Si cantidad_lote = 1, todo se comporta como una pieza única.
CREATE TABLE IF NOT EXISTS productos (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre              TEXT    NOT NULL,
    link                TEXT,
    filamento_id        INTEGER,
    peso_gramos         REAL    NOT NULL,
    tiempo_minutos      REAL    NOT NULL,
    herrajes_extras     REAL    NOT NULL DEFAULT 0,
    pvp_manual          REAL,
    cantidad_lote       INTEGER NOT NULL DEFAULT 1,
    imagen              TEXT,
    activo              INTEGER NOT NULL DEFAULT 1,
    fecha_creacion      TEXT    NOT NULL DEFAULT (datetime('now')),
    fecha_modificacion  TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (filamento_id) REFERENCES filamentos(id)
);

CREATE INDEX IF NOT EXISTS idx_precios_fecha ON filamento_precios (filamento_id, fecha_inicio);
CREATE INDEX IF NOT EXISTS idx_productos_filamento ON productos (filamento_id);

-- Ventas: registro de cada venta realizada.
-- coste_unitario y filamento_precio_id se guardan como SNAPSHOT del momento
-- de la venta (no se recalculan después) para mantener el beneficio histórico
-- real aunque cambien precios de filamento o parámetros en el futuro.
CREATE TABLE IF NOT EXISTS ventas (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id             INTEGER NOT NULL,
    cantidad                INTEGER NOT NULL DEFAULT 1,
    precio_venta_unitario   REAL    NOT NULL,
    coste_unitario          REAL    NOT NULL,
    filamento_precio_id     INTEGER,
    fecha_venta             TEXT    NOT NULL DEFAULT (datetime('now')),
    notas                   TEXT,
    FOREIGN KEY (producto_id) REFERENCES productos(id) ON DELETE CASCADE,
    FOREIGN KEY (filamento_precio_id) REFERENCES filamento_precios(id)
);

CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas (fecha_venta DESC);
CREATE INDEX IF NOT EXISTS idx_ventas_producto ON ventas (producto_id);

-- Valores por defecto de parámetros generales (migrados desde el Excel).
INSERT OR IGNORE INTO parametros (clave, valor, descripcion, unidad, editable) VALUES
    ('consumo_kw', 0.13, 'Consumo de la impresora', 'kW', 1),
    ('precio_kwh', 0.16, 'Precio de la electricidad', '€/kWh', 1),
    ('margen_fallos', 0.10, 'Margen por fallos / merma', '%', 1),
    ('desgaste_maquina', 0.18, 'Desgaste / amortización de la máquina', '€/h', 1),
    ('compensacion_tiempo', 0.40, 'Compensación por tiempo de máquina', '€/h', 1),
    ('multiplicador_beneficio', 1.5, 'Multiplicador de beneficio', 'x', 1);