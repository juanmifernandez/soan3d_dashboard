"""Migración de datos desde el Excel original a la base de datos SQLite.

Uso:
    python migrate_excel.py [ruta_del_excel]

Si no se pasa ruta, usa la del archivo V2 en el directorio del proyecto.
Recrea la base de datos desde cero (¡borra los datos existentes!).
"""
import io
import os
import sys

try:
    import openpyxl
except ImportError:
    print("Se requiere openpyxl. Instala con: pip install openpyxl")
    sys.exit(1)

import database as db

DEFAULT_XLSX = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "Calculadora de Costes y Precios - Impresión 3D (SOAN 3D) V2.xlsx",
)


def _hms_to_minutes(td):
    if td is None:
        return 0.0
    try:
        return td.total_seconds() / 60.0
    except Exception:
        return 0.0


def migrate(xlsx_path):
    print("Leyendo:", xlsx_path)
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    cfg = wb["Configuración"]
    cat = wb["Catálogo"]

    # ---- Filamentos (filas 6..10 de Configuración) ----
    filamentos = {}
    for r in range(6, 100):
        nombre = cfg.cell(row=r, column=1).value
        precio = cfg.cell(row=r, column=2).value
        peso = cfg.cell(row=r, column=3).value
        if nombre and isinstance(precio, (int, float)):
            fid = db.add_filamento(str(nombre), float(precio), float(peso or 1000))
            filamentos[str(nombre)] = fid
    print("Filamentos importados:", len(filamentos), filamentos)

    # ---- Productos (filas 8..30 de Catálogo, solo los que tienen nombre y peso) ----
    n = 0
    for r in range(8, 100):
        nombre = cat.cell(row=r, column=1).value
        fila_filamento = cat.cell(row=r, column=3).value
        peso = cat.cell(row=r, column=4).value
        tiempo = cat.cell(row=r, column=5).value
        herrajes = cat.cell(row=r, column=6).value or 0
        pvp = cat.cell(row=r, column=13).value  # M
        link = cat.cell(row=r, column=2).value

        if not nombre:
            continue
        # Saltar filas derivadas sin peso real
        if not isinstance(peso, (int, float)):
            print(f"  - Sin peso (saltado): {nombre}")
            continue

        fid = filamentos.get(str(fila_filamento)) if fila_filamento else None

        # Detectar lotes de piezas idénticas ("19 LETRAS", "Marcapáginas HP (4)", etc.)
        import re
        m = re.match(r"^(\d+)\s*LETRAS", str(nombre), re.IGNORECASE)
        cantidad = int(m.group(1)) if m else 1
        # Si es un lote, el PVP del Excel era del conjunto: lo dejamos vacío
        # (se usará el sugerido por pieza) y el usuario fijará el precio por pieza.
        pvp_import = pvp if isinstance(pvp, (int, float)) else None
        if cantidad > 1:
            pvp_import = None

        db.add_producto({
            "nombre": str(nombre),
            "link": str(link) if link else None,
            "filamento_id": fid,
            "peso_gramos": float(peso),
            "tiempo_minutos": _hms_to_minutes(tiempo),
            "herrajes_extras": float(herrajes),
            "pvp_manual": pvp_import,
            "cantidad_lote": cantidad,
        })
        n += 1
        if cantidad > 1:
            print(f"  - Lote detectado: {nombre} → {cantidad} piezas/lote")
    print("Productos importados:", n)

    print("\nMigración completada. Parámetros y filamentos listos.")
    print("Parámetros:", db.get_parametros()[1])
    print("Productos en DB:", len(db.get_productos()))


if __name__ == "__main__":
    xlsx = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_XLSX
    # Reset completo de la base de datos
    if os.path.exists(db.Config.DATABASE):
        os.remove(db.Config.DATABASE)
    db.init_db()
    migrate(xlsx)