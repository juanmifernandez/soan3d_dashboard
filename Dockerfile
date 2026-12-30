# ============================================================
#  SOAN 3D Dashboard — imagen de producción (Python + Waitress)
# ============================================================

FROM python:3.11-slim

# Evita buffers de Python en logs y archivos .pyc
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Directorio de trabajo dentro del contenedor
WORKDIR /app

# 1) Instalar dependencias (se cachean mientras requirements.txt no cambie)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) Copiar el código de la aplicación
COPY . .

# 3) Preparar carpetas persistentes (se montarán como volúmenes)
RUN mkdir -p /app/data /app/static/img/productos

# 4) Usuario no-root por seguridad
RUN useradd -m -u 1000 appuser && \
    chown -R appuser:appuser /app
USER appuser

# Puerto de Waitress
EXPOSE 5000

# Arranque en modo producción (Waitress, escucha en 0.0.0.0:5000)
CMD ["python", "run.py", "--prod"]