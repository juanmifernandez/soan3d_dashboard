#!/bin/sh
# ============================================================
#  SOAN 3D Dashboard — entrypoint
#
#  Se ejecuta como root. Crea y arregla los permisos de los
#  volúmenes persistentes (data e imágenes) y después baja a
#  `appuser` (UID 1000) para lanzar la aplicación.
#
#  De este modo los permisos se corrigen SIEMPRE, en cualquier
#  host, sin depender de chown manuales ni del propietario que
#  tenga la carpeta montada.
# ============================================================
set -e

# 1) Carpetas persistentes
mkdir -p /app/data /app/static/img/productos

# 2) Asegurar que pertenezcan a appuser (UID 1000)
chown -R appuser:appuser /app/data /app/static/img/productos

# 3) Bajar de root a appuser y ejecutar la aplicación
exec setpriv --reuid=1000 --regid=1000 --clear-groups \
    python run.py --prod "$@"