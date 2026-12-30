# 🐳 Despliegue de SOAN 3D Dashboard con Docker

Este proyecto está preparado para desplegarse con **Docker Compose** en cualquier servidor (por ejemplo, tu Debian). Los datos (base de datos SQLite e imágenes subidas) se guardan en **volúmenes persistentes**, así que sobreviven a recrear o actualizar el contenedor.

---

## 📁 Estructura de archivos Docker

| Archivo | Función |
|---|---|
| `Dockerfile` | Imagen de producción (Python 3.11 + Waitress), usuario no-root |
| `docker-compose.yml` | Orquestación: puertos, volúmenes, healthcheck |
| `.dockerignore` | Excluye datos y no-código del contexto de build |
| `.gitignore` | No subir DB, imágenes, entornos ni secretos a Git |
| `.env.example` | Plantilla de variables de entorno (cópiala a `.env`) |
| `deploy.sh` | Script de despliegue/actualización (git pull + compose) |

---

## 🚀 Primer despliegue (en el servidor)

Requisito: tener instalados **Docker** y **Docker Compose**.

```bash
# 1) Clonar el repositorio
git clone https://github.com/TU-USUARIO/soan3d_dashboard.git
cd soan3d_dashboard

# 2) (Opcional) Migrar la base de datos existente desde tu PC:
#    scp C:/juanmi/SOAN3D/soan3d_dashboard/data/soan3d.db \
#        usuario@servidor:/home/TU/servidor/soan3d_dashboard/data/

# 3) Levantar con Docker Compose
docker compose up -d --build

# 4) Ver los logs
docker compose logs -f soan3d
# Deberías ver:  "SOAN 3D · producción (Waitress)"
```

Accede desde el navegador: `http://<IP-del-servidor>:5000`

> 💡 Si no tienes base de datos previa, el contenedor la crea automáticamente al arrancar (`run.py` llama a `db.init_db()`).

---

## 🔄 Actualizar la aplicación (tras cambios en tu PC)

### En tu PC (Windows)
```bash
git add .
git commit -m "Descripción del cambio"
git push origin main
```

### En el servidor
```bash
cd soan3d_dashboard
./deploy.sh
# o manualmente:
# git pull origin main && docker compose up -d --build
```

> Si **no** cambió `Dockerfile` ni `requirements.txt`, el build usa caché y tarda segundos.

---

## ♻️ Comandos útiles

```bash
docker compose logs -f soan3d          # logs en tiempo real
docker compose logs --tail=100 soan3d  # últimas 100 líneas
docker compose restart soan3d          # reiniciar
docker compose down                     # detener (conserva volúmenes)
docker compose down -v                 # ⚠️ detener Y BORRAR volúmenes (DB incluida)
docker compose exec soan3d bash         # entrar al contenedor
docker stats soan3d                     # uso de recursos
```

---

## 💾 Backups de la base de datos

La DB vive en `./data/soan3d.db` (fuera del contenedor). Para respaldarla, copia ese archivo mientras el servicio está detenido o usando `sqlite3` (backup seguro en caliente):

```bash
# Backup sencillo (mientras está parado)
docker compose down
cp data/soan3d.db backups/soan3d_$(date +%Y%m%d).db
docker compose up -d

# O backup en caliente con sqlite3
sqlite3 data/soan3d.db ".backup 'backups/soan3d_$(date +%Y%m%d).db'"
```

Sugerencia: programa un cron en el host para backups automáticos:
```bash
crontab -e
# 0 3 * * * sqlite3 /ruta/soan3d/data/soan3d.db ".backup '/ruta/backups/soan3d_$(date +\%Y\%m\%d).db'"
```

---

## 🔌 Nginx Proxy Manager + Cloudflare (HTTPS)

Como la app expone el puerto **5000**, en NPM crea un *Proxy Host*:

- **Domain**: `ventas.soan3d.com`
- **Scheme**: `http`
- **Forward Hostname / IP**: 
  - Si NPM está en el **mismo servidor**: `127.0.0.1` o `172.17.0.1` (gateway de Docker)
  - Si NPM está en **otra máquina**: `<IP-LAN-del-servidor>`
- **Forward Port**: `5000`
- **Websockets**: ON
- **SSL**: Let's Encrypt + **Force SSL ON**

En Cloudflare: registro DNS `ventas` → tipo `A` → IP pública del servidor (proxy 🟠 ON).

Con HTTPS activo, la **PWA** (instalable en móvil) funcionará automáticamente.

---

## 🔐 Seguridad

- El contenedor corre como **usuario no-root** (`appuser`).
- Está configurado un **healthcheck** para reinicio automático si la app deja de responder.
- Cambia la `SECRET_KEY` en el archivo `.env` (cópialo desde `.env.example`):
  ```bash
  cp .env.example .env
  # edita SECRET_KEY con: python -c "import secrets; print(secrets.token_hex(32))"
  ```
  Luego reinicia: `docker compose up -d`
- Si la expones a internet, valora añadir autenticación (HTTP Basic en NPM, o login en la app).

---

## ⚠️ Notas importantes

- **Volúmenes**: `./data` y `./static/img/productos` son volúmenes locales. No los borres con `docker compose down -v` a menos que quieras perder la DB.
- **Zona horaria**: por defecto `TZ=Europe/Madrid`. Ajústala en `docker-compose.yml` o `.env` según tu zona.
- **Windows**: si desarrollas en Windows pero despliegas en Linux, no hay problema; las rutas son relativas y Docker las monta correctamente.