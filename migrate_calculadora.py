"""Script de migración: añade columnas para la calculadora avanzada."""
import database as db

def migrate():
    conn = db._connect()
    cur = conn.cursor()
    cols_productos = {r[1] for r in cur.execute("PRAGMA table_info(productos)").fetchall()}
    print("🔄 Migrando base de datos para calculadora avanzada...")
    nuevas_columnas = [
        ("purga_gramos", "REAL DEFAULT 0"),
        ("numero_placas", "INTEGER DEFAULT 1"),
        ("piezas_por_placa", "INTEGER DEFAULT NULL"),
        ("tiempo_preparacion_min", "REAL DEFAULT 0"),
        ("tiempo_acabado_min", "REAL DEFAULT 0"),
        ("tiempo_gestion_min", "REAL DEFAULT 0"),
        ("tarifa_personal", "REAL DEFAULT NULL"),
        ("riesgo_fallo", "REAL DEFAULT NULL"),
    ]
    for col, tipo in nuevas_columnas:
        if col not in cols_productos:
            cur.execute(f"ALTER TABLE productos ADD COLUMN {col} {tipo}")
            print(f"  + Añadida columna '{col}'")
        else:
            print(f"  ✓ '{col}' ya existe")
    parametros_nuevos = [
        ("tarifa_personal", 15.0, "Tarifa por tu tiempo", "€/h"),
        ("riesgo_fallo_defecto", 0.08, "Riesgo de fallo por defecto", "%"),
        ("margen_sobre_venta", 0.30, "Margen de beneficio sobre venta", "%"),
        ("iva", 0.21, "IVA", "%"),
        ("consumo_boquilla", 0.05, "Coste desgaste boquilla", "€/h"),
        ("consumo_placa", 0.02, "Coste desgaste placa", "€/h"),
        ("consumo_mantenimiento", 0.03, "Coste mantenimiento", "€/h"),
    ]
    for clave, valor, desc, unidad in parametros_nuevos:
        existe = cur.execute("SELECT 1 FROM parametros WHERE clave=?", (clave,)).fetchone()
        if not existe:
            cur.execute("INSERT INTO parametros (clave, valor, descripcion, unidad, editable) VALUES (?,?,?,?,1)", (clave, valor, desc, unidad))
            print(f"  + Añadido parámetro '{clave}' = {valor}")
        else:
            print(f"  ✓ '{clave}' ya existe")
    conn.commit(); conn.close()
    print("✅ Migración completada.")

if __name__ == "__main__":
    migrate()
