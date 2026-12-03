#!/usr/bin/env python3
"""Launcher de la Calculadora CW: esto es lo que se empaqueta con PyInstaller y casi nunca cambia.

Al arrancar:
  1. Se asegura de tener calculadora_cw.py en la carpeta de datos del usuario (copia la que viene adentro del .exe).
  2. Si hay internet, mira version.txt en tu repo; si es más nuevo, baja calculadora_cw.py, comprueba que compile y lo reemplaza.
  3. Ejecuta calculadora_cw.py. Si una actualización rota se cae al arrancar, vuelve sola a la versión anterior.
Sin internet, o si algo falla al actualizar, abre la versión que ya tiene (nunca bloquea más de TIMEOUT segundos).

Para publicar una actualización: subí el nuevo calculadora_cw.py al repo y subí el número de version.txt.
"""
import os
import runpy
import shutil
import sys
import time
import urllib.request

# >>> CAMBIÁ ESTO por tu repo público (carpeta donde están calculadora_cw.py y version.txt)
# ─── CONFIGURACIÓN ──────────────────────────────

APP_NAME = "Arithmos"  # Nombre de la aplicación

REPO = os.environ.get(
    "CW_REPO",
    "https://raw.githubusercontent.com/choclomanteca/calculadoragod/main"
)

APP = "calculadora_cw.py"
VER = "version.txt"
TIMEOUT = 4

# ───────────────────────────────────────────────


def _dependencias():
    """No se llama nunca: solo hace que PyInstaller detecte y empaquete las librerías que usa la calculadora."""
    import tkinter  # noqa: F401
    import numpy  # noqa: F401
    import sympy  # noqa: F401
    import mpmath  # noqa: F401
    import matplotlib  # noqa: F401
    import matplotlib.backends.backend_tkagg  # noqa: F401
    import PIL.Image  # noqa: F401
    import PIL.ImageDraw  # noqa: F401


def carpeta_app():
    if os.name == "nt":
        base = os.environ.get("APPDATA")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = os.path.join(base or os.path.expanduser("~"), "CalculadoraCW", "app")
    os.makedirs(d, exist_ok=True)
    return d


def leer_version(path):
    try:
        with open(path, encoding="utf-8") as f:
            return int(f.read().strip())
    except Exception:
        return 0


def descargar(nombre):
    req = urllib.request.Request(f"{REPO}/{nombre}?t={int(time.time())}",     # ?t= evita la caché de GitHub
                                 headers={
    "User-Agent": f"{APP_NAME}-updater",
    "Cache-Control": "no-cache"
})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read()


def escribir(path, data):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)                     # reemplazo atómico: nunca queda un archivo a medias


def preparar(d):
    """Copia la versión incluida en el .exe si la carpeta está vacía o si el .exe trae algo más nuevo."""
    aqui = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    app, ver = os.path.join(d, APP), os.path.join(d, VER)
    if os.path.exists(os.path.join(aqui, APP)) and (not os.path.exists(app) or
                                                  leer_version(os.path.join(aqui, VER)) > leer_version(ver)):
        shutil.copyfile(os.path.join(aqui, APP), app)
        shutil.copyfile(os.path.join(aqui, VER), ver)


def actualizar(d):
    """True si se instaló una versión nueva."""
    try:
        remota = int(descargar(VER).decode().strip())
        if remota <= leer_version(os.path.join(d, VER)):
            return False
        codigo = descargar(APP)
        compile(codigo, APP, "exec")          # si no compila, no se instala
        app = os.path.join(d, APP)
        if os.path.exists(app):
            shutil.copyfile(app, app + ".bak")
        escribir(app, codigo)
        escribir(os.path.join(d, VER), str(remota).encode())
        return True
    except Exception:
        return False


def main():
    d = carpeta_app()
    preparar(d)

    app = os.path.join(d, APP)

    # Modo desarrollo: buscar la calculadora junto al launcher.
    if not os.path.exists(app):
        base = os.path.dirname(os.path.abspath(__file__))

        candidatos = [
            os.path.join(base, "calculadora_cw_v6.py"),
            os.path.join(base, "calculadora_cw_v6_slim.py"),
            os.path.join(base, "calculadora_cw_v5.py"),
        ]

        local = next((p for p in candidatos if os.path.isfile(p)), None)

        if local:
            print(f"Modo desarrollo: ejecutando {local}")
            runpy.run_path(local, run_name="__main__")
            print("Ejecutando:", app)
            print("Tkinter disponible:", end=" ")

            try:
                import tkinter
                print(tkinter.Tk)
            except Exception as e:
                print("ERROR:", repr(e))
            return

        raise FileNotFoundError(
            f"No se encontró la calculadora instalada ni una versión local.\n"
            f"Carpeta de instalación: {d}"
        )

    nueva = actualizar(d)

    try:
        runpy.run_path(app, run_name="__main__")

    except Exception:
        if not (nueva and os.path.exists(app + ".bak")):
            raise

        shutil.copyfile(app + ".bak", app)
        runpy.run_path(app, run_name="__main__")

if __name__ == "__main__":
    main()