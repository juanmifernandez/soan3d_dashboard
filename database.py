"""Capa de acceso a datos y motor de cálculo de la aplicación SOAN 3D."""
import os
import sqlite3
from contextlib import contextmanager

from config import Config, SCHEMA_PATH


# ---------------------------------------------------------------------------
# Conexión / inicialización
# ---------------------------------------------------------------------------
def _connect():
    conn = sqlite3.connect(Config.DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Crea la base de datos y las tablas si no existen."""
    os.makedirs(os.path.dirname(Config.DATABASE), exist_ok=True)
    with _connect() as conn:
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        _migrate_schema(conn)


def _migrate_schema(conn):
    """Migraciones menores para bases de datos ya existentes."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(productos)").fetchall()}
    if "cantidad_lote" not in cols:
        conn.execute(
            "ALTER TABLE productos ADD COLUMN cantidad_lote INTEGER NOT NULL DEFAULT 1"
        )
    if "imagen" not in cols:
        conn.execute("ALTER TABLE productos ADD COLUMN imagen TEXT")
    conn.commit()


@contextmanager
def db_cursor(commit=False):
    conn = _connect()
    try:
        cur = conn.cursor()
        yield cur
        if commit:
            conn.commit()
    finally:
        conn.close()


def query_all(sql, params=()):
    with db_cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def query_one(sql, params=()):
    with db_cursor() as cur:
        cur.execute(sql, params)
        r = cur.fetchone()
        return dict(r) if r else None


# ---------------------------------------------------------------------------
# Parámetros generales
# ---------------------------------------------------------------------------
def get_parametros():
    rows = query_all("SELECT * FROM parametros ORDER BY id")
    # Coste eléctrico por hora se deriva de consumo * precio_kwh
    d = {r["clave"]: r["valor"] for r in rows}
    d["coste_electrico_hora"] = d.get("consumo_kw", 0) * d.get("precio_kwh", 0)
    return rows, d


def get_params_dict():
    _, d = get_parametros()
    return d


def update_parametros(cambios):
    """cambios: dict {clave: valor}"""
    with db_cursor(commit=True) as cur:
        for clave, valor in cambios.items():
            cur.execute(
                "UPDATE parametros SET valor=? WHERE clave=? AND editable=1",
                (float(valor), clave),
            )


# ---------------------------------------------------------------------------
# Filamentos (con histórico de precios)
# ---------------------------------------------------------------------------
def get_filamentos():
    """Devuelve cada filamento con su precio/coste ACTUAL."""
    return query_all(
        """
        SELECT f.id, f.nombre, f.activo, f.fecha_creacion,
               fp.id AS precio_id, fp.precio_bobina, fp.peso_bobina, fp.fecha_inicio,
               ROUND(fp.precio_bobina / NULLIF(fp.peso_bobina, 0), 6) AS coste_por_gramo
        FROM filamentos f
        LEFT JOIN filamento_precios fp ON fp.id = (
            SELECT fp2.id FROM filamento_precios fp2
            WHERE fp2.filamento_id = f.id
            ORDER BY fp2.fecha_inicio DESC, fp2.id DESC
            LIMIT 1
        )
        ORDER BY f.nombre COLLATE NOCASE
        """
    )


def get_filamento(filamento_id):
    return query_one("SELECT * FROM filamentos WHERE id=?", (filamento_id,))


def get_historial_precios(filamento_id):
    return query_all(
        """SELECT * FROM filamento_precios
           WHERE filamento_id=? ORDER BY fecha_inicio DESC, id DESC""",
        (filamento_id,),
    )


def add_filamento(nombre, precio_bobina, peso_bobina):
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO filamentos (nombre) VALUES (?)", (nombre.strip(),))
        fid = cur.lastrowid
        cur.execute(
            """INSERT INTO filamento_precios (filamento_id, precio_bobina, peso_bobina, fecha_inicio)
               VALUES (?, ?, ?, datetime('now'))""",
            (fid, float(precio_bobina), float(peso_bobina)),
        )
        return fid


def add_precio_filamento(filamento_id, precio_bobina, peso_bobina):
    """Registra una nueva versión de precio (histórico)."""
    with db_cursor(commit=True) as cur:
        cur.execute(
            """INSERT INTO filamento_precios (filamento_id, precio_bobina, peso_bobina, fecha_inicio)
               VALUES (?, ?, ?, datetime('now'))""",
            (filamento_id, float(precio_bobina), float(peso_bobina)),
        )


def rename_filamento(filamento_id, nombre):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE filamentos SET nombre=? WHERE id=?", (nombre.strip(), filamento_id))


def toggle_filamento(filamento_id):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE filamentos SET activo = 1 - activo WHERE id=?", (filamento_id,))


def delete_filamento(filamento_id):
    with db_cursor(commit=True) as cur:
        # Los productos quedan sin filamento; se evita borrado en cascada indeseado
        cur.execute("UPDATE productos SET filamento_id=NULL WHERE filamento_id=?", (filamento_id,))
        cur.execute("DELETE FROM filamentos WHERE id=?", (filamento_id,))
# ---------------------------------------------------------------------------
# Motor de cálculo (replica las fórmulas de la hoja de cálculo)
# ---------------------------------------------------------------------------
def calcular_producto(p, params=None):
    """
    p: dict con filas de producto (peso_gramos, tiempo_minutos, herrajes_extras,
       pvp_manual, cantidad_lote, coste_por_gramo).
    Devuelve dict con todos los costes y KPIs.
    - peso/tiempo/herrajes son GLOBALES del lote de N piezas.
    - Los valores "por pieza" son coste_total, pvp_final, beneficio, margen.
    - Los valores *_lote son del lote completo.
    """
    params = params or get_params_dict()

    n = max(1, int(p.get("cantidad_lote") or 1))
    horas_lote = (p.get("tiempo_minutos") or 0) / 60.0
    peso_lote = p.get("peso_gramos") or 0
    coste_por_gramo = p.get("coste_por_gramo") or 0
    herrajes_lote = p.get("herrajes_extras") or 0

    # --- Costes GLOBALES del lote (igual que antes, sin dividir) ---
    coste_material_lote = peso_lote * coste_por_gramo
    coste_electricidad_lote = horas_lote * params["coste_electrico_hora"]
    coste_fallos_lote = (coste_material_lote + coste_electricidad_lote) * params["margen_fallos"]
    coste_desgaste_lote = horas_lote * params["desgaste_maquina"]
    coste_total_lote = (herrajes_lote + coste_material_lote + coste_electricidad_lote
                        + coste_fallos_lote + coste_desgaste_lote)

    # --- Valores POR PIEZA ---
    horas = horas_lote / n if n else 0
    coste_material = coste_material_lote / n
    coste_electricidad = coste_electricidad_lote / n
    coste_fallos = coste_fallos_lote / n
    coste_desgaste = coste_desgaste_lote / n
    coste_por_pieza = coste_total_lote / n

    # El PVP sugerido se calcula SOBRE la pieza (a cada pieza se le aplican
    # el multiplicador y la compensación de tiempo de esa pieza).
    precio_sugerido_pieza = (coste_por_pieza * params["multiplicador_beneficio"]
                             + horas * params["compensacion_tiempo"])
    precio_sugerido_lote = precio_sugerido_pieza * n

    pvp_manual = p.get("pvp_manual")
    # Aceptar el valor como número o string limpio (viene del API por query string)
    if isinstance(pvp_manual, str):
        pvp_manual = pvp_manual.strip()
        pvp_manual = float(pvp_manual) if pvp_manual != "" else None
    # IMPORTANTE: pvp_manual siempre es POR PIEZA (lo que se vende).
    pvp_final = pvp_manual if pvp_manual is not None and pvp_manual != "" else precio_sugerido_pieza
    pvp_final_lote = pvp_final * n

    beneficio = pvp_final - coste_por_pieza
    beneficio_lote = pvp_final_lote - coste_total_lote
    margen = (beneficio / pvp_final) if pvp_final else 0
    margen_lote = (beneficio_lote / pvp_final_lote) if pvp_final_lote else 0
    beneficio_hora = (beneficio_lote / horas_lote) if horas_lote else 0

    return {
        # Campos "por pieza" (mantienen el nombre histórico para compatibilidad)
        "cantidad_lote": n,
        "horas": horas,
        "coste_material": coste_material,
        "coste_electricidad": coste_electricidad,
        "coste_fallos": coste_fallos,
        "coste_desgaste": coste_desgaste,
        "coste_total": coste_por_pieza,
        "precio_sugerido": precio_sugerido_pieza,
        "pvp_final": pvp_final,
        "beneficio": beneficio,
        "margen": margen,
        "beneficio_hora": beneficio_hora,
        # Campos del lote completo
        "horas_lote": horas_lote,
        "coste_material_lote": coste_material_lote,
        "coste_electricidad_lote": coste_electricidad_lote,
        "coste_fallos_lote": coste_fallos_lote,
        "coste_desgaste_lote": coste_desgaste_lote,
        "coste_total_lote": coste_total_lote,
        "precio_sugerido_lote": precio_sugerido_lote,
        "pvp_final_lote": pvp_final_lote,
        "beneficio_lote": beneficio_lote,
        "margen_lote": margen_lote,
    }
# ---------------------------------------------------------------------------
# Motor de cálculo EXTENDIDO (calculadora avanzada - estilo ANF3D)
# ---------------------------------------------------------------------------
def _tiene_datos_extendidos(p):
    """¿El producto usa el modo avanzado? Solo cuando hay valores REALES de
    la calculadora (purga, más de 1 placa, tiempos personales, tarifa o
    riesgo). Los productos normales tienen numero_placas=1 y el resto en 0,
    y deben seguir usando el motor simple."""
    try:
        if float(p.get("purga_gramos") or 0) > 0:
            return True
        if int(p.get("numero_placas") or 1) > 1:
            return True
        if p.get("piezas_por_placa") not in (None, ""):
            return True
        if float(p.get("tiempo_preparacion_min") or 0) > 0:
            return True
        if float(p.get("tiempo_acabado_min") or 0) > 0:
            return True
        if float(p.get("tiempo_gestion_min") or 0) > 0:
            return True
        if p.get("tarifa_personal") not in (None, ""):
            return True
        if p.get("riesgo_fallo") not in (None, ""):
            return True
    except (TypeError, ValueError):
        return False
    return False


def calcular_producto_extendido(p, params=None):
    """
    Motor avanzado de cálculo (replica la calculadora ANF3D).
    p: dict de producto que PUEDE incluir los campos extendidos.
    params: dict de parámetros (con los nuevos: tarifa_personal,
            riesgo_fallo_defecto, margen_sobre_venta, iva,
            consumo_boquilla/placa/mantenimiento, coste_electrico_hora,
            desgaste_maquina, margen_fallos).
    """
    params = params or get_params_dict()
    coste_por_gramo = p.get("coste_por_gramo") or 0
    if coste_por_gramo == 0:
        costo_bobina = p.get("precio_bobina") or 0
        peso_bobina = p.get("peso_bobina") or 0
        coste_por_gramo = (costo_bobina / peso_bobina) if peso_bobina else 0

    # --- Piezas y horas ---
    piezas_por_placa = int(p.get("piezas_por_placa") or 0) or int(p.get("cantidad_lote") or 1)
    numero_placas = int(p.get("numero_placas") or 1)
    piezas_totales = piezas_por_placa * numero_placas
    if piezas_totales <= 0:
        piezas_totales = 1

    tiempo_placa_min = float(p.get("tiempo_minutos") or 0)
    horas_placa = tiempo_placa_min / 60.0
    horas_totales = horas_placa * numero_placas

    peso_pieza = float(p.get("peso_gramos") or 0)
    purga_placa = float(p.get("purga_gramos") or 0)
    merma = float(p.get("margen_fallos") or 0)
    herrajes_extras = float(p.get("herrajes_extras") or 0)

    # --- Material (peso total con merma y purga) ---
    peso_total = peso_pieza * piezas_totales * (1 + merma) + purga_placa * numero_placas
    coste_material = peso_total * coste_por_gramo

    # --- Electricidad / desgaste / consumibles ---
    coste_electricidad = horas_totales * params.get("coste_electrico_hora", 0)
    coste_desgaste_maquina = horas_totales * params.get("desgaste_maquina", 0)
    consumibles_h = (params.get("consumo_boquilla", 0) + params.get("consumo_placa", 0)
                     + params.get("consumo_mantenimiento", 0))
    coste_consumibles = horas_totales * consumibles_h

    # --- Tu tiempo (tarifa personal) ---
    tarifa = (p.get("tarifa_personal")
              or params.get("tarifa_personal", 0))
    tiempo_prep = float(p.get("tiempo_preparacion_min") or 0) * numero_placas
    tiempo_acabado = float(p.get("tiempo_acabado_min") or 0) * piezas_totales
    tiempo_gestion = float(p.get("tiempo_gestion_min") or 0)
    minutos_totales = tiempo_prep + tiempo_acabado + tiempo_gestion
    coste_tu_tiempo = (minutos_totales / 60.0) * tarifa

    # --- Extras por pieza / coste base / riesgo ---
    coste_extras = herrajes_extras * piezas_totales
    coste_base = (coste_material + coste_electricidad + coste_desgaste_maquina
                  + coste_consumibles + coste_tu_tiempo + coste_extras)
    riesgo = (p.get("riesgo_fallo")
              or params.get("riesgo_fallo_defecto", 0))
    coste_riesgo = (coste_material + coste_electricidad
                    + coste_desgaste_maquina + coste_consumibles) * riesgo
    coste_total = coste_base + coste_riesgo

    # --- Precio (margen SOBRE la venta) ---
    margen = (p.get("margen_sobre_venta")
              or params.get("margen_sobre_venta", 0.30))
    iva = params.get("iva", 0)
    if margen >= 1:
        margen = 0.999
    precio_sin_iva = coste_total / (1 - margen) if (1 - margen) > 0 else coste_total
    precio_con_iva = precio_sin_iva * (1 + iva)

    # --- Por pieza ---
    coste_por_pieza = coste_total / piezas_totales
    precio_por_pieza = precio_sin_iva / piezas_totales
    precio_por_pieza_con_iva = precio_con_iva / piezas_totales

    # --- Beneficios ---
    beneficio_total = precio_sin_iva - coste_total
    beneficio_por_pieza = precio_por_pieza - coste_por_pieza
    beneficio_hora = beneficio_total / horas_totales if horas_totales else 0
    margen_real = (beneficio_total / precio_sin_iva) if precio_sin_iva else 0
    # PVP manual (por pieza) si existe; si no, el sugerido
    pvp_manual = p.get("pvp_manual")
    if isinstance(pvp_manual, str):
        pvp_manual = pvp_manual.strip() or None
    pvp_final = float(pvp_manual) if pvp_manual not in (None, "") else precio_por_pieza

    return {
        "modo_extendido": True,
        "piezas_totales": piezas_totales,
        "piezas_por_placa": piezas_por_placa,
        "numero_placas": numero_placas,
        "horas_placa": horas_placa,
        "horas_totales": horas_totales,
        "peso_total": peso_total,
        "coste_material": coste_material,
        "coste_electricidad": coste_electricidad,
        "coste_desgaste_maquina": coste_desgaste_maquina,
        "coste_consumibles": coste_consumibles,
        "coste_tu_tiempo": coste_tu_tiempo,
        "coste_extras": coste_extras,
        "coste_riesgo": coste_riesgo,
        "coste_total": coste_total,
        "coste_por_pieza": coste_por_pieza,
        "precio_sin_iva": precio_sin_iva,
        "precio_con_iva": precio_con_iva,
        "precio_por_pieza": precio_por_pieza,
        "precio_por_pieza_con_iva": precio_por_pieza_con_iva,
        "beneficio_total": beneficio_total,
        "beneficio_por_pieza": beneficio_por_pieza,
        "beneficio_hora": beneficio_hora,
        "margen_real": margen_real,
        "tarifa": tarifa,
        "margen_usado": margen,
        "iva": iva,
        # ---- Claves de compatibilidad con el motor simple ----
        "precio_sugerido": precio_por_pieza,
        "pvp_final": pvp_final,
        "beneficio": beneficio_por_pieza,
        "margen": margen_real,
        "coste_fallos": coste_riesgo,
        "coste_desgaste": coste_desgaste_maquina,
        "cantidad_lote": piezas_totales,
        "coste_total_lote": coste_total,
        "precio_sugerido_lote": precio_sin_iva,
        "pvp_final_lote": pvp_final * piezas_totales,
        "beneficio_lote": beneficio_total,
        "margen_lote": margen_real,
    }


def get_calculo_producto(p):
    """Devuelve el cálculo apropiado según si el producto es avanzado o no.
    Devuelve (calculo_dict, es_extendido)."""
    if _tiene_datos_extendidos(p):
        return calcular_producto_extendido(p), True
    return calcular_producto(p), False
# ---------------------------------------------------------------------------
# Productos
# ---------------------------------------------------------------------------
SELECT_SQL = """
    SELECT p.*, f.nombre AS filamento_nombre, f.activo AS filamento_activo,
           fp.id AS precio_id, fp.precio_bobina, fp.peso_bobina,
           ROUND(fp.precio_bobina / NULLIF(fp.peso_bobina, 0), 6) AS coste_por_gramo
    FROM productos p
    LEFT JOIN filamentos f ON p.filamento_id = f.id
    LEFT JOIN filamento_precios fp ON fp.id = (
        SELECT fp2.id FROM filamento_precios fp2
        WHERE fp2.filamento_id = p.filamento_id
        ORDER BY fp2.fecha_inicio DESC, fp2.id DESC
        LIMIT 1
    )
"""


def _enrich(rows):
    params = get_params_dict()
    out = []
    for r in rows:
        calc, es_ext = get_calculo_producto(r)
        r = dict(r)
        r.update(calc)
        r["modo_extendido"] = es_ext
        out.append(r)
    return out


def get_productos(activo=None):
    sql = SELECT_SQL
    params = []
    if activo is not None:
        sql += " WHERE p.activo = ?"
        params.append(1 if activo else 0)
    sql += " ORDER BY p.nombre COLLATE NOCASE"
    return _enrich(query_all(sql, params))


def get_producto(pid):
    row = query_one(SELECT_SQL + " WHERE p.id=?", (pid,))
    if not row:
        return None
    calc, es_ext = get_calculo_producto(row)
    r = dict(row)
    r.update(calc)
    r["modo_extendido"] = es_ext
    return r


def add_producto(datos):
    with db_cursor(commit=True) as cur:
        cur.execute(
            """INSERT INTO productos
               (nombre, link, filamento_id, peso_gramos, tiempo_minutos,
                herrajes_extras, pvp_manual, cantidad_lote, imagen, activo)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datos["nombre"].strip(),
                datos.get("link") or None,
                _int_or_none(datos.get("filamento_id")),
                float(datos["peso_gramos"] or 0),
                float(datos["tiempo_minutos"] or 0),
                float(datos.get("herrajes_extras") or 0),
                _float_or_none(datos.get("pvp_manual")),
                max(1, int(datos.get("cantidad_lote") or 1)),
                datos.get("imagen") or None,
                1,
            ),
        )
        return cur.lastrowid


def add_producto_extendido(datos):
    """Crea un producto con los campos de la calculadora avanzada."""
    with db_cursor(commit=True) as cur:
        cur.execute(
            """INSERT INTO productos
               (nombre, link, filamento_id, peso_gramos, tiempo_minutos,
                herrajes_extras, pvp_manual, cantidad_lote, imagen, activo,
                purga_gramos, numero_placas, piezas_por_placa,
                tiempo_preparacion_min, tiempo_acabado_min, tiempo_gestion_min,
                tarifa_personal, riesgo_fallo)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                       ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                (datos.get("nombre") or "").strip(),
                datos.get("link") or None,
                _int_or_none(datos.get("filamento_id")),
                float(datos.get("peso_gramos") or 0),
                float(datos.get("tiempo_minutos") or 0),
                float(datos.get("herrajes_extras") or 0),
                _float_or_none(datos.get("pvp_manual")),
                max(1, int(datos.get("cantidad_lote") or 1)),
                datos.get("imagen") or None,
                1,
                float(datos.get("purga_gramos") or 0),
                max(1, int(datos.get("numero_placas") or 1)),
                _int_or_none(datos.get("piezas_por_placa")),
                float(datos.get("tiempo_preparacion_min") or 0),
                float(datos.get("tiempo_acabado_min") or 0),
                float(datos.get("tiempo_gestion_min") or 0),
                _float_or_none(datos.get("tarifa_personal")),
                _float_or_none(datos.get("riesgo_fallo")),
            ),
        )
        return cur.lastrowid


def update_producto(pid, datos):
    with db_cursor(commit=True) as cur:
        # Semántica de "imagen":
        #   - None: sin cambios (conservar la actual)
        #   - "":   borrar la imagen
        #   - otra: nueva imagen (URL o ruta local)
        imagen = datos.get("imagen")
        if imagen is None:
            cur.execute("SELECT imagen FROM productos WHERE id=?", (pid,))
            row = cur.fetchone()
            if row:
                imagen = row["imagen"]
        elif imagen == "":
            imagen = None
        cur.execute(
            """UPDATE productos SET
               nombre=?, link=?, filamento_id=?, peso_gramos=?, tiempo_minutos=?,
               herrajes_extras=?, pvp_manual=?, cantidad_lote=?, imagen=?,
               fecha_modificacion=datetime('now')
               WHERE id=?""",
            (
                datos["nombre"].strip(),
                datos.get("link") or None,
                _int_or_none(datos.get("filamento_id")),
                float(datos["peso_gramos"] or 0),
                float(datos["tiempo_minutos"] or 0),
                float(datos.get("herrajes_extras") or 0),
                _float_or_none(datos.get("pvp_manual")),
                max(1, int(datos.get("cantidad_lote") or 1)),
                imagen,
                pid,
            ),
        )


def toggle_producto(pid):
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE productos SET activo = 1 - activo WHERE id=?", (pid,))


def delete_producto(pid):
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM productos WHERE id=?", (pid,))


def duplicate_producto(pid):
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT * FROM productos WHERE id=?", (pid,))
        r = cur.fetchone()
        if not r:
            return None
        cur.execute(
            """INSERT INTO productos
               (nombre, link, filamento_id, peso_gramos, tiempo_minutos,
                herrajes_extras, pvp_manual, cantidad_lote, activo)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)""",
            (r["nombre"] + " (copia)", r["link"], r["filamento_id"], r["peso_gramos"],
             r["tiempo_minutos"], r["herrajes_extras"], r["pvp_manual"], r["cantidad_lote"]),
        )
        return cur.lastrowid


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _float_or_none(v):
    if v is None or v == "":
        return None
    return float(v)


def _int_or_none(v):
    if v is None or v == "":
        return None
    return int(float(v))


# ---------------------------------------------------------------------------
# Ventas
# ---------------------------------------------------------------------------
def _normalizar_fecha(fecha):
    """Normaliza fecha a formato 'YYYY-MM-DD HH:MM:SS'.
    Acepta 'YYYY-MM-DD', 'YYYY-MM-DD HH:MM' o 'YYYY-MM-DDTHH:MM[:SS]'.
    None -> el valor por defecto de la BD (ahora).
    """
    if not fecha:
        return None
    fecha = str(fecha).strip().replace("T", " ")
    if len(fecha) == 10:                 # solo fecha
        fecha += " 00:00:00"
    elif len(fecha) == 16:               # fecha + hora exacta
        fecha += ":00"
    elif len(fecha) == 19:
        pass
    else:
        fecha = fecha[:19]
    return fecha


def registrar_venta(producto_id, cantidad, precio_venta_unitario,
                    fecha_venta=None, notas=None):
    """Registra una venta y CONGELA el coste por pieza del momento.
    Devuelve el id de la venta creada.
    """
    prod = get_producto(producto_id)
    if not prod:
        raise ValueError(f"El producto {producto_id} no existe")
    costo = float(prod.get("coste_total") or 0)   # coste por pieza actual
    fil_precio_id = prod.get("precio_id")          # versión de precio vigente
    cantidad = max(1, int(cantidad))
    fecha = _normalizar_fecha(fecha_venta)
    with db_cursor(commit=True) as cur:
        cur.execute(
            """INSERT INTO ventas
               (producto_id, cantidad, precio_venta_unitario, coste_unitario,
                filamento_precio_id, fecha_venta, notas)
               VALUES (?, ?, ?, ?, ?, COALESCE(?, datetime('now')), ?)""",
            (producto_id, cantidad, float(precio_venta_unitario), costo,
             fil_precio_id, fecha, notas or None),
        )
        return cur.lastrowid


def get_ventas(desde=None, hasta=None, producto_id=None):
    """Ventas con filtros opcionales, cronológico inverso."""
    sql = """
        SELECT v.*, p.nombre AS producto_nombre, p.imagen AS producto_imagen,
               p.cantidad_lote, p.activo AS producto_activo
        FROM ventas v
        JOIN productos p ON v.producto_id = p.id
        WHERE 1=1
    """
    params = []
    if desde:
        sql += " AND date(v.fecha_venta) >= date(?)"
        params.append(desde)
    if hasta:
        sql += " AND date(v.fecha_venta) <= date(?)"
        params.append(hasta)
    if producto_id:
        sql += " AND v.producto_id = ?"
        params.append(producto_id)
    sql += " ORDER BY v.fecha_venta DESC, v.id DESC"
    return query_all(sql, params)


def get_venta(venta_id):
    return query_one(
        """SELECT v.*, p.nombre AS producto_nombre, p.imagen AS producto_imagen
           FROM ventas v JOIN productos p ON v.producto_id = p.id
           WHERE v.id=?""",
        (venta_id,),
    )


def actualizar_venta(venta_id, cantidad, precio_venta_unitario,
                     fecha_venta=None, notas=None):
    """Actualiza cantidad / precio / fecha / notas de una venta.
    El coste_unitario (snapshot) se conserva: refleja el coste del momento.
    """
    fecha = _normalizar_fecha(fecha_venta)
    with db_cursor(commit=True) as cur:
        cur.execute(
            """UPDATE ventas SET
               cantidad=?, precio_venta_unitario=?,
               fecha_venta=COALESCE(?, fecha_venta), notas=?
               WHERE id=?""",
            (max(1, int(cantidad)), float(precio_venta_unitario),
             fecha, notas or None, venta_id),
        )


def eliminar_venta(venta_id):
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM ventas WHERE id=?", (venta_id,))


def calcular_resumen_ventas(ventas):
    """Totales del conjunto de ventas: ingresos, costes, beneficio, margen."""
    if not ventas:
        return {"ingresos": 0.0, "costes": 0.0, "beneficio": 0.0,
                "margen": 0.0, "unidades": 0}
    ingresos = sum(float(v["cantidad"]) * float(v["precio_venta_unitario"])
                   for v in ventas)
    costes = sum(float(v["cantidad"]) * float(v["coste_unitario"])
                 for v in ventas)
    beneficio = ingresos - costes
    margen = (beneficio / ingresos) if ingresos else 0.0
    unidades = sum(int(v["cantidad"]) for v in ventas)
    return {
        "ingresos": round(ingresos, 2),
        "costes": round(costes, 2),
        "beneficio": round(beneficio, 2),
        "margen": round(margen, 4),
        "unidades": unidades,
    }


# ---------------------------------------------------------------------------
# Informes / agregaciones de ventas
# ---------------------------------------------------------------------------
def _filtros_fecha(sql, params, desde, hasta):
    if desde:
        sql += " AND date(v.fecha_venta) >= date(?)"
        params.append(desde)
    if hasta:
        sql += " AND date(v.fecha_venta) <= date(?)"
        params.append(hasta)
    return sql, params


def get_ventas_por_dia(desde=None, hasta=None):
    """Serie temporal: unidades, ingresos, costes y beneficio por día."""
    sql = """
        SELECT date(v.fecha_venta) AS dia,
               COUNT(*) AS numero_ventas,
               SUM(v.cantidad) AS unidades,
               ROUND(SUM(v.cantidad * v.precio_venta_unitario), 2) AS ingresos,
               ROUND(SUM(v.cantidad * v.coste_unitario), 2) AS costes,
               ROUND(SUM(v.cantidad * (v.precio_venta_unitario - v.coste_unitario)), 2) AS beneficio
        FROM ventas v
        WHERE 1=1
    """
    params = []
    sql, params = _filtros_fecha(sql, params, desde, hasta)
    sql += " GROUP BY date(v.fecha_venta) ORDER BY dia"
    return query_all(sql, params)


def get_por_producto(desde=None, hasta=None):
    """Agrupado por producto (sin límite): unidades, ingresos, costes, beneficio."""
    sql = """
        SELECT p.id, p.nombre, p.imagen,
               SUM(v.cantidad) AS unidades,
               ROUND(SUM(v.cantidad * v.precio_venta_unitario), 2) AS ingresos,
               ROUND(SUM(v.cantidad * v.coste_unitario), 2) AS costes,
               ROUND(SUM(v.cantidad * (v.precio_venta_unitario - v.coste_unitario)), 2) AS beneficio
        FROM ventas v
        JOIN productos p ON v.producto_id = p.id
        WHERE 1=1
    """
    params = []
    sql, params = _filtros_fecha(sql, params, desde, hasta)
    sql += " GROUP BY p.id, p.nombre, p.imagen ORDER BY ingresos DESC"
    return query_all(sql, params)


def get_top_productos(desde=None, hasta=None, limit=6):
    """Top N productos por ingresos."""
    return get_por_producto(desde, hasta)[:limit]