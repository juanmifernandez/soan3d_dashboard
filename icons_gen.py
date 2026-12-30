"""Genera los iconos PWA de SOAN 3D a partir del logo.

Usa el color de fondo del propio logo (esquina) como color de relleno,
centra el logo completo y genera versiones:
  - any:            192 / 512
  - maskable:       192 / 512  (logo al 80% -> zona de seguridad)
  - apple-touch:    180
  - favicon:        64 / 32
Ejecutar:  python icons_gen.py
"""
import os
from PIL import Image, ImageOps

BASE = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(BASE, "static", "img", "logo.jpg")
OUT = os.path.join(BASE, "static", "img", "icons")


def _fondo(img):
    """Color de fondo dominante (esquinas) del logo."""
    w, h = img.size
    esquinas = [img.getpixel(p) for p in [(2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)]]
    return tuple(sum(c[i] for c in esquinas) // len(esquinas) for i in range(3))


def _icono_plano(logo, size, fill, escala):
    """Cuadra el logo centrado sobre un fondo de relleno, con `escala` del tamaño total."""
    canvas = Image.new("RGB", (size, size), fill)
    # Escalar el logo para que quepa, manteniendo proporción, al 100% del cuadro y luego
    # aplicar la escala de seguridad (1 = hasta los bordes).
    escala_ajuste = size * escala
    ratio = min(escala_ajuste / logo.width, escala_ajuste / logo.height)
    nuevo = logo.resize((int(logo.width * ratio), int(logo.height * ratio)), Image.LANCZOS)
    x = (size - nuevo.width) // 2
    y = (size - nuevo.height) // 2
    canvas.paste(nuevo, (x, y))
    return canvas


def main():
    logo = Image.open(LOGO).convert("RGB")
    fill = _fondo(logo)
    os.makedirs(OUT, exist_ok=True)

    # "any": logo a tope (ocupa casi todo el cuadro)
    for size in (192, 512):
        _icono_plano(logo, size, fill, 1.0).save(os.path.join(OUT, f"icon-{size}.png"))

    # "maskable": logo dentro de la zona segura (80 %)
    for size in (192, 512):
        _icono_plano(logo, size, fill, 0.80).save(os.path.join(OUT, f"icon-maskable-{size}.png"))

    # apple-touch-icon 180 (estilo 'any')
    _icono_plano(logo, 180, fill, 1.0).save(os.path.join(OUT, "icon-180.png"))

    # favicons
    for size in (64, 32):
        _icono_plano(logo, size, fill, 0.80).save(os.path.join(OUT, f"favicon-{size}.png"))

    print("Iconos generados en", OUT)
    for f in sorted(os.listdir(OUT)):
        print("  -", f)


if __name__ == "__main__":
    main()