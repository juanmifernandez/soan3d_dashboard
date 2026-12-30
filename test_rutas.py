"""Prueba integral de todas las rutas de la aplicación."""
import sys
import database as db
import app as ap

c = ap.app.test_client()

fails = []
def check(name, cond, extra=""):
    status = "OK " if cond else "FAIL"
    print("[%s] %s %s" % (status, name, extra))
    if not cond:
        fails.append(name)

# --- Páginas principales ---
r = c.get("/")
check("GET /", r.status_code == 200)
check("GET / contiene KPIs", "Panel de control" in r.get_data(as_text=True))

r = c.get("/catalogo")
check("GET /catalogo", r.status_code == 200)
html = r.get_data(as_text=True)
check("catálogo muestra productos", "Conos en espiral" in html or "Flexi" in html)

r = c.get("/productos/nuevo")
check("GET /productos/nuevo", r.status_code == 200)

r = c.get("/configuracion")
check("GET /configuracion", r.status_code == 200)
html = r.get_data(as_text=True)
check("config muestra filamentos", "PLA" in html and "Superfilamento" in html)

r = c.get("/catalogo/exportar.csv")
check("GET /catalogo/exportar.csv", r.status_code == 200)
check("CSV tiene cabecera", "Coste/pza" in r.get_data(as_text=True) and "PVP lote" in r.get_data(as_text=True))

# --- API ---
r = c.get("/api/filamentos")
import json
data = json.loads(r.get_data(as_text=True))
check("API filamentos", r.status_code == 200 and len(data) >= 5)

r = c.get("/api/productos")
data = json.loads(r.get_data(as_text=True))
check("API productos", r.status_code == 200 and len(data) >= 10)

r = c.get("/api/calcular?peso=50&tiempo=150&herrajes=0&pvp=&coste_g=0.015")
data = json.loads(r.get_data(as_text=True))
# Conos en espiral: 50g PLA, 2:30h -> coste_total ~ 1.33
check("API calcular coincidne con Excel", abs(data["coste_total"] - 1.3322) < 0.01, "coste=%.4f" % data["coste_total"])

# --- Escribir: crear producto ---
r = c.post("/productos/nuevo", data={
    "nombre": "Producto de prueba",
    "link": "",
    "filamento_id": "1",
    "peso_gramos": "10",
    "tiempo_minutos": "0:30",
    "herrajes_extras": "0.5",
    "pvp_manual": "3",
}, follow_redirects=True)
check("POST crear producto", r.status_code == 200 and "Producto de prueba" in r.get_data(as_text=True))

# verificar cálculo del nuevo producto en DB
prods = db.get_productos()
nuevo = [p for p in prods if p["nombre"] == "Producto de prueba"][0]
check("producto creado calculado", abs(nuevo["coste_total"] - 0.7664) < 0.01, "coste=%.4f" % nuevo["coste_total"])
check("PVP manual respetado", nuevo["pvp_final"] == 3.0)
pid = nuevo["id"]

# --- Editar producto ---
r = c.post("/productos/%d/editar" % pid, data={
    "nombre": "Producto de prueba editado",
    "link": "",
    "filamento_id": "1",
    "peso_gramos": "20",
    "tiempo_minutos": "60",
    "herrajes_extras": "0.5",
    "pvp_manual": "",
}, follow_redirects=True)
check("POST editar producto", r.status_code == 200 and "Producto de prueba editado" in r.get_data(as_text=True))

# --- Duplicar ---
r = c.post("/productos/%d/duplicar" % pid, follow_redirects=True)
check("POST duplicar", r.status_code == 200 and "Producto de prueba editado (copia)" in r.get_data(as_text=True))

# --- Filamento: añadir y registrar precio histórico ---
r = c.post("/configuracion/filamentos", data={
    "nombre": "PLA Test historico",
    "precio_bobina": "19.5",
    "peso_bobina": "1000",
}, follow_redirects=True)
check("POST añadir filamento", r.status_code == 200 and "PLA Test historico" in r.get_data(as_text=True))
fid = [f for f in db.get_filamentos() if f["nombre"] == "PLA Test historico"][0]["id"]
hist = db.get_historial_precios(fid)
check("filamento con 1 precio historico", len(hist) == 1)

r = c.post("/configuracion/filamentos/%d/precio" % fid, data={
    "precio_bobina": "22.0", "peso_bobina": "1000",
}, follow_redirects=True)
check("POST registrar nuevo precio", r.status_code == 200)
hist = db.get_historial_precios(fid)
check("tiene 2 precios historicos", len(hist) == 2)
sf = [f for f in db.get_filamentos() if f["id"] == fid][0]
check("el precio actual es el nuevo", abs(sf["precio_bobina"] - 22.0) < 0.001)

# --- Parámetros ---
r = c.post("/configuracion/parametros", data={"multiplicador_beneficio": "1.6",
                                              "consumo_kw": "0.13",
                                              "precio_kwh": "0.16"}, follow_redirects=True)
check("POST parámetros", r.status_code == 200)
dd = db.get_params_dict()
check("parámetro actualizado", abs(dd["multiplicador_beneficio"] - 1.6) < 0.001)
# restaurar
db.update_parametros({"multiplicador_beneficio": 1.5})

# limpiar datos de prueba
db.delete_producto(pid)
for f in db.get_filamentos():
    if f["nombre"] == "PLA Test historico":
        db.delete_filamento(f["id"])
# eliminar la copia
for p in db.get_productos():
    if "(copia)" in p["nombre"]:
        db.delete_producto(p["id"])

# --- Verificación final: no quedan restos de pruebas ---
restos = [p for p in db.get_productos() if "prueba" in p["nombre"].lower() or "(copia)" in p["nombre"].lower()]
check("sin restos de pruebas", len(restos) == 0, "restos=%d" % len(restos))

print()
if fails:
    print("FALLARON %d comprobaciones: %s" % (len(fails), ", ".join(fails)))
    sys.exit(1)
print("TODAS LAS COMPROBACIONES SUPERADAS ✔")