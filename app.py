"""Aplicación web SOAN 3D - Dashboard de costes y precios de impresión 3D."""
import csv
import io
import os
import uuid
from datetime import datetime, timedelta

from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, jsonify, Response, abort,
)
from werkzeug.utils import secure_filename

import database as db

# Carpeta donde se guardan las imágenes subidas
IMAGENES_DIR = os.path.join("static", "img", "productos")
ALLOWED_IMG = {"png", "jpg", "jpeg", "gif", "webp", "avif"}


def _float_or_none(v):
    if v is None or v == "":
        return None
    return float(v)


def _int_or_none(v):
    if v is None or v == "":
        return None
    return int(float(v))


def _guardar_imagen_subida(file_storage):
    """Guarda la imagen subida y devuelve la URL local. None si no hay archivo."""
    if not file_storage or not file_storage.filename:
        return None
    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in ALLOWED_IMG:
        raise ValueError(f"Formato de imagen no permitido: .{ext}")
    os.makedirs(IMAGENES_DIR, exist_ok=True)
    nombre = f"{uuid.uuid4().hex}.{ext}"
    file_storage.save(os.path.join(IMAGENES_DIR, nombre))
    # URL siempre con "/" (independiente del separador de Windows)
    url = os.path.join(IMAGENES_DIR, nombre).replace(os.sep, "/")
    return f"/{url}"


def _procesar_imagen():
    """Determina el nuevo valor de imagen a partir del formulario.
    Devuelve:
      - str: nueva imagen (archivo subido o URL)
      - ""  : se pide borrar la imagen
      - None: sin cambios (conservar la actual)
    """
    f = request.files.get("imagen")
    url = request.form.get("imagen_url", "").strip()
    borrar = request.form.get("quitar_imagen") == "1"
    if f and f.filename:
        return _guardar_imagen_subida(f)  # puede lanzar ValueError
    if borrar:
        return ""
    if url:
        return url
    return None

app = Flask(__name__)
app.config.from_object("config.Config")
app.config["TEMPLATES_AUTO_RELOAD"] = True

PARAM_LABELS = {
    "consumo_kw": "Consumo impresora",
    "precio_kwh": "Precio electricidad",
    "coste_electrico_hora": "Coste eléctrico por hora",
    "margen_fallos": "Margen fallos / merma",
    "desgaste_maquina": "Desgaste máquina",
    "compensacion_tiempo": "Compensación tiempo máquina",
    "multiplicador_beneficio": "Multiplicador de beneficio",
}

# Parámetros almacenados en tanto por uno (0..1) pero que se muestran
# y editan como porcentaje (ej. margen_fallos = 0,1  ↔  se muestra "10 %").
PARAMS_PORCENTAJE = {"margen_fallos"}


@app.template_filter("eur")
def eur(v):
    try:
        return f"{float(v):,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "—"


@app.template_filter("pct")
def pct(v):
    try:
        return f"{float(v) * 100:.1f} %"
    except (TypeError, ValueError):
        return "—"


@app.template_filter("hhmm")
def hhmm(minutes):
    try:
        m = int(round(float(minutes)))
        return f"{m // 60}:{m % 60:02d}"
    except (TypeError, ValueError):
        return "—"


@app.template_filter("nf")
def nf(v, dec=2):
    try:
        return f"{float(v):,.{dec}f}"
    except (TypeError, ValueError):
        return "—"
# ---------------------------------------------------------------------------
# Página principal / dashboard
# ---------------------------------------------------------------------------
@app.route("/sw.js")
def service_worker():
    """Service worker servido desde la raíz (alcance completo de la app).
    Solo se activa en contextos seguros (HTTPS o localhost), como requiere el
    navegador; en LAN http://192.168.x.x simplemente no se registra."""
    sw_path = os.path.join(app.static_folder, "sw.js")
    with open(sw_path, "rb") as f:
        data = f.read()
    return Response(data, mimetype="application/javascript")


@app.route("/")
def index():
    productos = db.get_productos(activo=1)
    n = len(productos)
    coste_medio = sum(p["coste_total"] for p in productos) / n if n else 0
    pvp_medio = sum(p["pvp_final"] for p in productos) / n if n else 0
    beneficio_medio = sum(p["beneficio"] for p in productos) / n if n else 0
    margen_medio = sum(p["margen"] for p in productos) / n if n else 0
    bh_medio = sum(p["beneficio_hora"] for p in productos) / n if n else 0

    top_hora = sorted(productos, key=lambda p: p["beneficio_hora"], reverse=True)[:5]
    top_margen = sorted(productos, key=lambda p: p["margen"], reverse=True)[:5]

    # Distribución por filamento
    por_filamento = {}
    for p in productos:
        k = p["filamento_nombre"] or "Sin filamento"
        por_filamento[k] = por_filamento.get(k, 0) + 1

    # Desglose real del coste medio
    coste_medio_comp = {
        "material": (sum(p["coste_material"] for p in productos) / n) if n else 0,
        "electricidad": (sum(p["coste_electricidad"] for p in productos) / n) if n else 0,
        "fallos": (sum(p["coste_fallos"] for p in productos) / n) if n else 0,
        "desgaste": (sum(p["coste_desgaste"] for p in productos) / n) if n else 0,
        "herrajes": (sum(p["herrajes_extras"] for p in productos) / n) if n else 0,
    }

    return render_template(
        "index.html",
        kpis={
            "productos": n,
            "coste_medio": coste_medio,
            "pvp_medio": pvp_medio,
            "beneficio_medio": beneficio_medio,
            "margen_medio": margen_medio,
            "beneficio_hora_medio": bh_medio,
        },
        coste_comp=coste_medio_comp,
        top_hora=top_hora,
        top_margen=top_margen,
        por_filamento=por_filamento,
    )


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------
@app.route("/catalogo")
def catalogo():
    productos = db.get_productos()
    filamentos = [f for f in db.get_filamentos() if f["activo"]]
    return render_template("catalogo.html", productos=productos, filamentos=filamentos)


@app.route("/catalogo/exportar.csv")
def catalogo_export():
    productos = db.get_productos()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Nombre", "Filamento", "Piezas/lote", "Peso lote (g)",
                "Tiempo", "Coste/pza (€)", "PVP/pza (€)", "Beneficio/pza (€)",
                "Margen (%)", "€/h", "Coste lote (€)", "PVP lote (€)"])
    for p in productos:
        w.writerow([
            p["nombre"], p["filamento_nombre"] or "", p["cantidad_lote"],
            p["peso_gramos"], app.jinja_env.filters["hhmm"](p["tiempo_minutos"]),
            round(p["coste_total"], 2), round(p["pvp_final"], 2),
            round(p["beneficio"], 2), round(p["margen"] * 100, 1),
            round(p["beneficio_hora"], 2), round(p["coste_total_lote"], 2),
            round(p["pvp_final_lote"], 2),
        ])
    data = buf.getvalue()
    return Response(
        "\ufeff" + data,  # BOM para Excel
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=catalogo_soan3d.csv"},
    )
# ---------------------------------------------------------------------------
# Formulario de producto
# ---------------------------------------------------------------------------
def _parse_form_producto():
    # tiempo en formato "h:mm" o minutos
    t = request.form.get("tiempo_minutos", "").strip()
    if ":" in t:
        hh, mm = t.split(":")
        tiempo = int(hh) * 60 + int(mm)
    else:
        try:
            tiempo = float(t)
        except ValueError:
            tiempo = 0
    return {
        "nombre": request.form.get("nombre", "").strip(),
        "link": request.form.get("link", "").strip(),
        "filamento_id": request.form.get("filamento_id") or None,
        "peso_gramos": request.form.get("peso_gramos", "0"),
        "tiempo_minutos": tiempo,
        "herrajes_extras": request.form.get("herrajes_extras", "0"),
        "pvp_manual": request.form.get("pvp_manual", "").strip(),
        "cantidad_lote": request.form.get("cantidad_lote", "1"),
    }


@app.route("/productos/nuevo", methods=["GET", "POST"])
def producto_nuevo():
    filamentos = db.get_filamentos()
    if request.method == "POST":
        datos = _parse_form_producto()
        if not datos["nombre"]:
            flash("El nombre es obligatorio.", "error")
            return render_template("producto_form.html", producto=None,
                                   filamentos=filamentos, params=db.get_params_dict())
        try:
            datos["imagen"] = _procesar_imagen()
        except ValueError as e:
            flash(str(e), "error")
            return render_template("producto_form.html", producto=None,
                                   filamentos=filamentos, params=db.get_params_dict())
        pid = db.add_producto(datos)
        flash("Producto creado correctamente.", "ok")
        return redirect(url_for("catalogo"))
    return render_template("producto_form.html", producto=None,
                           filamentos=filamentos, params=db.get_params_dict())


@app.route("/productos/<int:pid>/editar", methods=["GET", "POST"])
def producto_editar(pid):
    producto = db.get_producto(pid)
    if not producto:
        abort(404)
    filamentos = db.get_filamentos()
    if request.method == "POST":
        datos = _parse_form_producto()
        if not datos["nombre"]:
            flash("El nombre es obligatorio.", "error")
            return render_template("producto_form.html", producto=producto,
                                   filamentos=filamentos, params=db.get_params_dict())
        try:
            datos["imagen"] = _procesar_imagen()
        except ValueError as e:
            flash(str(e), "error")
            return render_template("producto_form.html", producto=producto,
                                   filamentos=filamentos, params=db.get_params_dict())
        db.update_producto(pid, datos)
        flash("Producto actualizado.", "ok")
        return redirect(url_for("catalogo"))
    return render_template("producto_form.html", producto=producto,
                           filamentos=filamentos, params=db.get_params_dict())

@app.route("/productos/<int:pid>")
def producto_ficha(pid):
    """Ficha detallada de un producto (cálculo global del lote y por pieza)."""
    producto = db.get_producto(pid)
    if not producto:
        abort(404)
    params_dict = db.get_params_dict()
    return render_template("ficha.html", p=producto, params=params_dict)

@app.route("/productos/<int:pid>/duplicar", methods=["POST"])
def producto_duplicar(pid):
    new_id = db.duplicate_producto(pid)
    if new_id:
        flash("Producto duplicado.", "ok")
    return redirect(url_for("catalogo"))


@app.route("/productos/<int:pid>/toggle", methods=["POST"])
def producto_toggle(pid):
    db.toggle_producto(pid)
    return redirect(url_for("catalogo"))


@app.route("/productos/<int:pid>/eliminar", methods=["POST"])
def producto_eliminar(pid):
    db.delete_producto(pid)
    flash("Producto eliminado.", "ok")
    return redirect(url_for("catalogo"))
# ---------------------------------------------------------------------------
# Configuración
# ---------------------------------------------------------------------------
@app.route("/configuracion")
def configuracion():
    filamentos = db.get_filamentos()
    # Añadir historial de precios a cada filamento
    for f in filamentos:
        f["historial"] = db.get_historial_precios(f["id"])
    parametros_rows, params = db.get_parametros()
    return render_template("configuracion.html", filamentos=filamentos,
                           parametros=parametros_rows, params=params,
                           labels=PARAM_LABELS, param_pct=PARAMS_PORCENTAJE)


@app.route("/configuracion/parametros", methods=["POST"])
def configuracion_parametros():
    cambios = {}
    for clave, valor in request.form.items():
        if clave in PARAM_LABELS and valor != "":
            # Convertir porcentaje (10) a tanto por uno (0,1) al guardar
            if clave in PARAMS_PORCENTAJE:
                v = float(valor) / 100.0
            else:
                v = float(valor)
            cambios[clave] = v
    db.update_parametros(cambios)
    flash("Parámetros guardados. El catálogo se ha recalculado.", "ok")
    return redirect(url_for("configuracion"))


@app.route("/configuracion/filamentos", methods=["POST"])
def configuracion_filamento_nuevo():
    nombre = request.form.get("nombre", "").strip()
    precio = request.form.get("precio_bobina", "")
    peso = request.form.get("peso_bobina", "1000")
    if nombre and precio != "":
        try:
            db.add_filamento(nombre, float(precio), float(peso or 1000))
            flash(f"Filamento '{nombre}' añadido.", "ok")
        except Exception as e:
            flash(f"Error al añadir filamento: {e}", "error")
    else:
        flash("El nombre y el precio son obligatorios.", "error")
    return redirect(url_for("configuracion"))


@app.route("/configuracion/filamentos/<int:fid>/precio", methods=["POST"])
def configuracion_filamento_precio(fid):
    """Registra una nueva versión de precio (mantiene el histórico)."""
    precio = request.form.get("precio_bobina", "")
    peso = request.form.get("peso_bobina", "1000")
    if precio != "":
        try:
            db.add_precio_filamento(fid, float(precio), float(peso or 1000))
            flash("Nuevo precio registrado en el histórico.", "ok")
        except Exception as e:
            flash(f"Error: {e}", "error")
    else:
        flash("Indica el nuevo precio.", "error")
    return redirect(url_for("configuracion"))


@app.route("/configuracion/filamentos/<int:fid>/renombrar", methods=["POST"])
def configuracion_filamento_renombrar(fid):
    nombre = request.form.get("nombre", "").strip()
    if nombre:
        db.rename_filamento(fid, nombre)
        flash("Filamento renombrado.", "ok")
    return redirect(url_for("configuracion"))


@app.route("/configuracion/filamentos/<int:fid>/toggle", methods=["POST"])
def configuracion_filamento_toggle(fid):
    db.toggle_filamento(fid)
    return redirect(url_for("configuracion"))


@app.route("/configuracion/filamentos/<int:fid>/eliminar", methods=["POST"])
def configuracion_filamento_eliminar(fid):
    db.delete_filamento(fid)
    flash("Filamento eliminado.", "ok")
    return redirect(url_for("configuracion"))


# ---------------------------------------------------------------------------
# API JSON (para tiempo real y futuro)
# ---------------------------------------------------------------------------
@app.route("/api/calcular")
def api_calcular():
    """Devuelve el cálculo para un producto dados los datos en query string."""
    p = {
        "peso_gramos": request.args.get("peso", 0, type=float),
        "tiempo_minutos": request.args.get("tiempo", 0, type=float),
        "herrajes_extras": request.args.get("herrajes", 0, type=float),
        "pvp_manual": request.args.get("pvp"),
        "coste_por_gramo": request.args.get("coste_g", 0, type=float),
        "cantidad_lote": request.args.get("cantidad", 1, type=int),
    }
    return jsonify(db.calcular_producto(p))


@app.route("/api/filamentos")
def api_filamentos():
    return jsonify(db.get_filamentos())


@app.route("/api/productos")
def api_productos():
    return jsonify(db.get_productos(activo=1))


# ---------------------------------------------------------------------------
# Ventas
# ---------------------------------------------------------------------------
@app.route("/ventas/registrar")
def ventas_registrar():
    """Página de registro rápido de ventas (mobile-first, para mercadillo)."""
    productos = db.get_productos(activo=1)
    hoy = datetime.now().strftime("%Y-%m-%d")
    return render_template("ventas_registrar.html", productos=productos, hoy=hoy)


@app.route("/ventas/historial")
def ventas_historial():
    """Historial de ventas con filtros por fecha y producto."""
    desde = request.args.get("desde", "")
    hasta = request.args.get("hasta", "")
    producto_id = request.args.get("producto_id", type=int)
    ventas = db.get_ventas(desde=desde or None, hasta=hasta or None,
                           producto_id=producto_id)
    resumen = db.calcular_resumen_ventas(ventas)
    productos = db.get_productos(activo=1)
    return render_template(
        "ventas_historial.html",
        ventas=ventas, resumen=resumen, productos=productos,
        desde=desde, hasta=hasta, producto_id=producto_id or "",
    )


@app.route("/api/ventas", methods=["GET", "POST"])
def api_ventas():
    """API JSON: listar (GET) o crear (POST) ventas."""
    if request.method == "GET":
        desde = request.args.get("desde", "")
        hasta = request.args.get("hasta", "")
        producto_id = request.args.get("producto_id", type=int)
        ventas = db.get_ventas(desde=desde or None, hasta=hasta or None,
                               producto_id=producto_id)
        return jsonify({"ventas": ventas,
                        "resumen": db.calcular_resumen_ventas(ventas)})
    data = request.get_json(silent=True) or {}
    if not data.get("producto_id"):
        return jsonify({"error": "producto_id es obligatorio"}), 400
    try:
        vid = db.registrar_venta(
            producto_id=data["producto_id"],
            cantidad=data.get("cantidad", 1),
            precio_venta_unitario=data.get("precio_venta_unitario"),
            fecha_venta=data.get("fecha_venta"),
            notas=data.get("notas"),
        )
        return jsonify({"id": vid}), 201
    except (TypeError, ValueError) as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/ventas/batch", methods=["POST"])
def api_ventas_batch():
    """Registra varias ventas (carrito) de una vez, con la misma fecha.
    Abre un lead: cada item genera una venta con su snapshot de coste,
    exactamente igual que si se registraran por separado."""
    data = request.get_json(silent=True) or {}
    items = data.get("items") or []
    fecha = data.get("fecha_venta")
    notas = data.get("notas")
    if not items:
        return jsonify({"error": "El carrito está vacío"}), 400
    ids = []
    try:
        for item in items:
            if not item.get("producto_id"):
                continue
            vid = db.registrar_venta(
                producto_id=item["producto_id"],
                cantidad=item.get("cantidad", 1),
                precio_venta_unitario=item.get("precio_venta_unitario"),
                fecha_venta=fecha,
                notas=notas,
            )
            ids.append(vid)
        if not ids:
            return jsonify({"error": "Ningún producto válido en el carrito"}), 400
        return jsonify({"ids": ids, "total": len(ids)}), 201
    except (TypeError, ValueError) as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/ventas/hoy")
def api_ventas_hoy():
    """Resumen de ventas del día actual (para el banner de la página)."""
    hoy = datetime.now().strftime("%Y-%m-%d")
    ventas = db.get_ventas(desde=hoy, hasta=hoy)
    resumen = db.calcular_resumen_ventas(ventas)
    return jsonify({
        "ingresos": resumen["ingresos"],
        "unidades": resumen["unidades"],
        "numero_ventas": len(ventas),
    })


@app.route("/api/ventas/<int:venta_id>", methods=["GET", "PUT", "DELETE"])
def api_venta_detalle(venta_id):
    """Obtener, editar (PUT) o eliminar (DELETE) una venta."""
    if request.method == "GET":
        v = db.get_venta(venta_id)
        if not v:
            abort(404)
        return jsonify(v)
    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        try:
            db.actualizar_venta(
                venta_id,
                cantidad=data.get("cantidad", 1),
                precio_venta_unitario=data.get("precio_venta_unitario"),
                fecha_venta=data.get("fecha_venta"),
                notas=data.get("notas"),
            )
            return jsonify({"ok": True})
        except (TypeError, ValueError) as e:
            return jsonify({"error": str(e)}), 400
    db.eliminar_venta(venta_id)
    return jsonify({"ok": True})


@app.route("/ventas/export/csv")
def ventas_export_csv():
    """Exporta las ventas filtradas a CSV (BOM para Excel)."""
    desde = request.args.get("desde", "")
    hasta = request.args.get("hasta", "")
    producto_id = request.args.get("producto_id", type=int)
    ventas = db.get_ventas(desde=desde or None, hasta=hasta or None,
                           producto_id=producto_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Fecha", "Producto", "Cantidad", "Precio unit. (€)",
                "Coste unit. (€)", "Beneficio unit. (€)", "Beneficio total (€)",
                "Notas"])
    for v in ventas:
        precio = float(v["precio_venta_unitario"])
        coste = float(v["coste_unitario"])
        cant = int(v["cantidad"])
        w.writerow([
            v["fecha_venta"], v["producto_nombre"], cant,
            f"{precio:.2f}", f"{coste:.4f}", f"{precio - coste:.2f}",
            f"{(precio - coste) * cant:.2f}", v["notas"] or "",
        ])
    data = buf.getvalue()
    return Response(
        "\ufeff" + data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=ventas_soan3d.csv"},
    )


@app.route("/ventas/informe")
def ventas_informe():
    """Informe de ventas con gráficos, comparativas y desglose por producto."""
    hoy = datetime.now()
    desde = request.args.get("desde", "")
    hasta = request.args.get("hasta", "")
    if not desde:
        desde = hoy.replace(day=1).strftime("%Y-%m-%d")
    if not hasta:
        hasta = hoy.strftime("%Y-%m-%d")

    ventas = db.get_ventas(desde=desde, hasta=hasta)
    resumen = db.calcular_resumen_ventas(ventas)
    por_dia = db.get_ventas_por_dia(desde=desde, hasta=hasta)
    por_producto = db.get_por_producto(desde=desde, hasta=hasta)
    top = por_producto[:6]

    # Margen "teórico": ventas valoradas al PVP actual del catálogo.
    # Muestra el impacto de los descuentos / precios reales de mercadillo.
    catalogo = {p["id"]: p for p in db.get_productos(activo=1)}
    teo_ingresos = sum(
        float(v["cantidad"]) * float(catalogo[v["producto_id"]]["pvp_final"])
        for v in ventas if v["producto_id"] in catalogo
    ) + sum(
        float(v["cantidad"]) * float(v["precio_venta_unitario"])
        for v in ventas if v["producto_id"] not in catalogo
    )
    teo_costes = sum(float(v["cantidad"]) * float(v["coste_unitario"])
                     for v in ventas)
    teo_beneficio = teo_ingresos - teo_costes
    teo_margen = (teo_beneficio / teo_ingresos) if teo_ingresos else 0.0

    # Periodo anterior de la misma duración (para comparativa)
    d1 = datetime.strptime(desde, "%Y-%m-%d")
    d2 = datetime.strptime(hasta, "%Y-%m-%d")
    duracion = (d2 - d1).days + 1
    prev_desde = (d1 - timedelta(days=duracion)).strftime("%Y-%m-%d")
    prev_hasta = (d1 - timedelta(days=1)).strftime("%Y-%m-%d")
    prev_resumen = db.calcular_resumen_ventas(
        db.get_ventas(desde=prev_desde, hasta=prev_hasta)
    )

    def pct_vs_prev(actual, prev):
        if not prev:
            return None
        return round((actual - prev) / prev * 100, 1)

    prev = {
        "ingresos": prev_resumen["ingresos"],
        "unidades": prev_resumen["unidades"],
        "beneficio": prev_resumen["beneficio"],
        "pct_ingresos": pct_vs_prev(resumen["ingresos"], prev_resumen["ingresos"]),
        "pct_unidades": pct_vs_prev(resumen["unidades"], prev_resumen["unidades"]),
        "pct_beneficio": pct_vs_prev(resumen["beneficio"], prev_resumen["beneficio"]),
        "desde": prev_desde,
        "hasta": prev_hasta,
    }

    # Rangos rápidos del selector
    def iso(d):
        return d.strftime("%Y-%m-%d")

    presets = [
        {"label": "Últimos 7 días", "desde": iso(hoy - timedelta(days=6)),
         "hasta": iso(hoy), "activo": desde == iso(hoy - timedelta(days=6))},
        {"label": "Este mes", "desde": iso(hoy.replace(day=1)),
         "hasta": iso(hoy), "activo": desde == iso(hoy.replace(day=1))},
        {"label": "Mes anterior",
         "desde": iso((hoy.replace(day=1) - timedelta(days=1)).replace(day=1)),
         "hasta": iso(hoy.replace(day=1) - timedelta(days=1)),
         "activo": desde == iso((hoy.replace(day=1) - timedelta(days=1)).replace(day=1))},
        {"label": "Este año", "desde": iso(hoy.replace(month=1, day=1)),
         "hasta": iso(hoy), "activo": desde == iso(hoy.replace(month=1, day=1))},
    ]

    return render_template(
        "ventas_informe.html",
        resumen=resumen, prev=prev, por_dia=por_dia, top=top,
        por_producto=por_producto, teo_margen=teo_margen,
        teo_beneficio=round(teo_beneficio, 2),
        desde=desde, hasta=hasta, presets=presets,
    )


@app.route("/ventas/export/informe.csv")
def ventas_export_informe_csv():
    """Desglose por producto del informe (CSV con BOM para Excel)."""
    desde = request.args.get("desde", "")
    hasta = request.args.get("hasta", "")
    por_producto = db.get_por_producto(desde=desde or None, hasta=hasta or None)
    resumen = db.calcular_resumen_ventas(
        db.get_ventas(desde=desde or None, hasta=hasta or None)
    )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Producto", "Unidades", "Ingresos (€)", "Costes (€)",
                "Beneficio (€)", "Margen (%)", "% de ingresos"])
    total_ingresos = resumen["ingresos"] or 0.0
    for r in por_producto:
        benef = float(r["beneficio"])
        ingresos = float(r["ingresos"])
        margen = (benef / ingresos) if ingresos else 0.0
        pct_ventas = (ingresos / total_ingresos) if total_ingresos else 0.0
        w.writerow([
            r["nombre"], r["unidades"], f"{ingresos:.2f}", f"{r['costes']:.2f}",
            f"{benef:.2f}", f"{margen * 100:.1f}", f"{pct_ventas * 100:.1f}",
        ])
    w.writerow([])
    w.writerow(["TOTAL", resumen["unidades"], f"{resumen['ingresos']:.2f}",
                f"{resumen['costes']:.2f}", f"{resumen['beneficio']:.2f}",
                f"{resumen['margen'] * 100:.1f}", "100.0"])
    data = buf.getvalue()
    return Response(
        "\ufeff" + data,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=informe_ventas_soan3d.csv"},
    )


# ---------------------------------------------------------------------------
# Calculadora avanzada de impresión 3D
# ---------------------------------------------------------------------------
def _leer_datos_calculadora(json_data):
    """Convierte el JSON de la calculadora a campos de producto (extendido)."""
    d = dict(json_data or {})
    fi = _int_or_none(d.get("filamento_id"))
    return {
        "nombre": d.get("nombre") or "",
        "link": d.get("link") or None,
        "filamento_id": fi,
        "peso_gramos": float(d.get("peso_gramos") or 0),
        "tiempo_minutos": float(d.get("tiempo_minutos") or 0),
        "herrajes_extras": float(d.get("herrajes_extras") or 0),
        "cantidad_lote": max(1, int(d.get("piezas_por_placa") or 1)),
        "purga_gramos": float(d.get("purga_gramos") or 0),
        "numero_placas": max(1, int(d.get("numero_placas") or 1)),
        "piezas_por_placa": _int_or_none(d.get("piezas_por_placa")) or None,
        "tiempo_preparacion_min": float(d.get("tiempo_preparacion_min") or 0),
        "tiempo_acabado_min": float(d.get("tiempo_acabado_min") or 0),
        "tiempo_gestion_min": float(d.get("tiempo_gestion_min") or 0),
        "tarifa_personal": _float_or_none(d.get("tarifa_personal")),
        "riesgo_fallo": _float_or_none(d.get("riesgo_fallo")),
    }


@app.route("/calculadora")
def calculadora():
    """Página de la calculadora avanzada de impresión 3D."""
    filamentos = db.get_filamentos()
    params_rows, params = db.get_parametros()
    return render_template(
        "calculadora.html",
        filamentos=filamentos,
        params=params,
        params_rows=params_rows,
    )


@app.route("/api/calculadora/calcular", methods=["POST"])
def api_calculadora_calcular():
    """Devuelve el cálculo extendido para los datos enviados."""
    data = request.get_json(silent=True) or {}
    # Adjuntar el coste por gramo si viene filamento
    filamento_id = data.get("filamento_id")
    cpg = data.get("coste_por_gramo")
    if cpg is None and filamento_id:
        for f in db.get_filamentos():
            if f["id"] == int(filamento_id):
                cpg = f.get("coste_por_gramo")
                break
    p = _leer_datos_calculadora(data)
    p["coste_por_gramo"] = cpg or 0
    params = db.get_params_dict()
    # El margen/iva/tarifa/riesgo pueden venir del formulario (opcional)
    for k in ("margen_sobre_venta", "iva"):
        if data.get(k) is not None:
            params[k] = float(data[k])
    if data.get("tarifa_personal") is not None:
        params["tarifa_personal"] = float(data["tarifa_personal"])
    if data.get("riesgo_fallo") is not None:
        params["riesgo_fallo_defecto"] = float(data["riesgo_fallo"])
    try:
        r = db.calcular_producto_extendido(p, params)
        return jsonify(r)
    except Exception as e:  # pragma: no cover
        return jsonify({"error": str(e)}), 400


@app.route("/api/calculadora/guardar-producto", methods=["POST"])
def api_calculadora_guardar_producto():
    """Crea un producto desde la calculadora (con campos extendidos)."""
    data = request.get_json(silent=True) or {}
    nombre = (data.get("nombre") or "").strip()
    if not nombre:
        return jsonify({"error": "El nombre del producto es obligatorio"}), 400

    fi = _int_or_none(data.get("filamento_id"))
    cpg = data.get("coste_por_gramo")
    if cpg is None and fi:
        for f in db.get_filamentos():
            if f["id"] == fi:
                cpg = f.get("coste_por_gramo")
                break

    p = _leer_datos_calculadora(data)
    p["nombre"] = nombre
    # Para que el motor detecte modo extendido y el coste sea correcto
    p["coste_por_gramo"] = cpg or 0

    # Guardar el precio sugerido (por pieza, sin IVA) como PVP manual propuesto
    params = db.get_params_dict()
    r = db.calcular_producto_extendido(p, params)
    sugerido = round(r["precio_por_pieza"], 2)

    pid = db.add_producto_extendido(p)
    return jsonify({"id": pid, "precio_sugerido": sugerido}), 201


if __name__ == "__main__":
    db.init_db()
    app.run(host="127.0.0.1", port=5000, debug=True)