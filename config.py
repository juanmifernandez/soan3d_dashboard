"""Configuración de la aplicación SOAN 3D."""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Base de datos SQLite
DB_PATH = os.path.join(BASE_DIR, "data", "soan3d.db")

# Plantilla para no romper si la DB no existe aún
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "soan3d-dashboard-secret-change-me")
    DATABASE = DB_PATH