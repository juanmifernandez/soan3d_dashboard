# ============================================================
#  SOAN 3D Dashboard — imagen de producción (Python + Waitress)
# ============================================================

FROM python:3.11-slim

# Evita buffers de Python en logs y archivos .pyc
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Directorio de trabajo dentro del contenedor
WORKDIR /app

# setpriv (parte de util-linux) lo usa el entrypoint para bajar a appuser
RUN apt-get update && apt-get install -y --no-install-recommends util-linux && \
    rm -rf /var/lib/apt/lists/*

# 1) Instalar dependencias (se cachean mientras requirements.txt no cambie)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Copiar el código de la aplicación
COPY . .

# 3) Preparar carpetas persistentes (se montarán como volúmenes)
RUN mkdir -p /app/data /app/static/img/productos

# 4) Usuario no-root para la aplicación (el entrypoint baja a este usuario)
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app

# 5) Entrypoint: arregla permisos (como root) y lanza la app como appuser
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]

# Puerto de Waitress
EXPOSE 5000

# Comando por defecto (el entrypoint lo lanza como appuser)
CMD ["python", "run.py", "--prod"]