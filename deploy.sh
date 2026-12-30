#!/usr/bin/env bash
# ============================================================
#  SOAN 3D Dashboard — despliegue con Docker Compose
#
#  Uso:
#    ./deploy.sh          # actualiza y despliega (rebuild)
#    ./deploy.sh --no-build   # solo levanta/reinicia sin reconstruir
# ============================================================
set -euo pipefail

cd "$(dirname "$0")"

echo "🚀 SOAN 3D — despliegue con Docker"

# 1) Asegurar carpetas de volúmenes
mkdir -p data static/img/productos
touch static/img/productos/.gitkeep

# 2) Pull desde Git (si es un repo)
if [ -d .git ]; then
  echo "📥 git pull..."
  git pull origin main
fi

# 3) Build + up (o solo up)
if [ "${1:-}" = "--no-build" ]; then
  echo "♻️  docker compose up -d (sin rebuild)..."
  docker compose up -d
else
  echo "🐳 docker compose up -d --build..."
  docker compose up -d --build
fi

# 4) Limpiar imágenes/redes huérfanas
docker image prune -f >/dev/null 2>&1 || true

echo ""
echo "✅ Listo. Comprueba:"
echo "   docker compose logs -f soan3d"
echo "   http://<IP-del-servidor>:5000"