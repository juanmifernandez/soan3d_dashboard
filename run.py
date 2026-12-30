"""Arranque de la aplicación SOAN 3D.

Inicializa la base de datos (si no existe) y lanza el servidor web.

Uso:
    python run.py              # desarrollo: escucha en la LAN (0.0.0.0:5000)
    python run.py --lan        # igual que el modo anterior (alias)
    python run.py --local      # solo 127.0.0.1 (aislado, con debug activo)
    python run.py --prod       # producción (Waitress) en 0.0.0.0:5000
"""
import socket
import sys

import database as db

HOST_ALL = "0.0.0.0"      # todas las interfaces (LAN incluida)
HOST_LOCAL = "127.0.0.1"  # solo este equipo
PORT = 5000


def _lan_ips():
    """Devuelve las direcciones IPv4 de la LAN (sin 127.0.0.1 ni 169.254.x.x).

    Prima la IP principal (la que el sistema usa para salir a internet) y
    después las IPs privadas clásicas (192.168.x, 10.x, 172.16-31.x).
    """
    candidatas = []

    # 1) La IP que el sistema usaría para salir a internet (UDP "connect" no
    #    envía paquetes; solo consulta la ruta del sistema operativo).
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
            candidatas.append(ip)
    except OSError:
        pass

    # 2) Barrido de interfaces del equipo
    try:
        for addr in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = addr[4][0]
            if ip.startswith("127.") or ip.startswith("169.254."):
                continue
            if ip not in candidatas:
                candidatas.append(ip)
    except socket.gaierror:
        pass

    # 3) Ordenar: privadas clásicas primero, resto después
    def _peso(ip):
        if ip.startswith("192.168."):
            return 0
        if ip.startswith("10."):
            return 1
        if ip.startswith("172."):
            return 2
        return 3

    return sorted(candidatas, key=_peso)


def _print_acceso():
    """Imprime las direcciones desde las que se puede acceder."""
    ips = _lan_ips()
    print(f"  · Este equipo :  http://127.0.0.1:{PORT}")
    for ip in ips:
        print(f"  · En la LAN   :  http://{ip}:{PORT}")
    if not ips:
        print("  · En la LAN   :  no se pudo detectar la IP automáticamente.")
        print(f"    Abre `ipconfig` y busca el IPv4; usa http://<esa-IP>:{PORT}")


if __name__ == "__main__":
    db.init_db()

    if "--prod" in sys.argv:
        from waitress import serve
        import app as ap
        print("SOAN 3D · producción (Waitress)")
        _print_acceso()
        serve(ap.app, host=HOST_ALL, port=PORT, threads=4)
    else:
        import app as ap
        if "--local" in sys.argv:
            host = HOST_LOCAL
            debug = True
            print("SOAN 3D · desarrollo (solo 127.0.0.1, debug activo)")
        else:
            host = HOST_ALL
            # Con debug activo y 0.0.0.0, el depurador interactivo sería
            # accesible desde la LAN; lo desactivamos por seguridad
            # (los templates ya se recargan solos con TEMPLATES_AUTO_RELOAD).
            debug = False
            print("SOAN 3D · desarrollo (LAN, con recarga automática de plantillas)")
        _print_acceso()
        ap.app.run(host=host, port=PORT, debug=debug)