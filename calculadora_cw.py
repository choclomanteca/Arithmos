#!/usr/bin/env python3
"""Arithmos - Calculadora científica

Requisitos: Python 3.8+ con tkinter. Las demás librerías (sympy, numpy, matplotlib, pillow) se instalan solas
la primera vez que se ejecuta (necesita internet). Se ejecuta con:  python Arithmos.py
Atajos: Ctrl+K constantes · Ctrl+E calculadoras · Ctrl+G gráficos · Ctrl+H historial · Ctrl+M variables
        Ctrl+F funciones · Ctrl+T tema · Ctrl+R DEG/RAD · Ctrl+D S⇔D · Ctrl+N formato de salida
        Ctrl+Z/Y deshacer/rehacer · Ctrl+C/V copiar/pegar · Ctrl+, configuración · F1 ayuda
"""
import re, os, sys, io, json, base64, math, random, copy, string, shutil, subprocess, threading, queue
from fractions import Fraction
import unicodedata
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(100000)      # Python 3.11+ limita str(int) a 4300 cifras
try:
    threading.stack_size(32 * 1024 * 1024)   # sympy es recursivo: hilos con pila grande
except Exception:
    pass

# ------------------------------------------------ primer arranque: librerías ---
def _asegurar_librerias():
    """Si falta alguna librería, la instala con pip (mostrando el progreso) y sigue. Se ejecuta antes de importarlas."""
    import importlib
    import importlib.util
    import queue
    import threading
    import time
    req = (("sympy", "sympy"), ("numpy", "numpy"), ("matplotlib", "matplotlib"), ("PIL", "pillow"))
    faltan = [pk for mod, pk in req if importlib.util.find_spec(mod) is None]
    forzar_venv = os.environ.get("ARITHMO_FORCE_VENV") == "1"          # solo para pruebas
    if not faltan and not forzar_venv:
        return
    if sys.version_info < (3, 8):
        sys.exit("Esta calculadora necesita Python 3.8 o más nuevo.")

    def salir(msg):
        print("\n" + msg)
        if sys.stdin and sys.stdin.isatty():
            try:
                input("\nPresioná Enter para salir…")
            except Exception:
                pass
        sys.exit(1)

    try:
        import tkinter  # noqa: F401  (tkinter no se instala con pip)
    except Exception:
        salir("Falta tkinter, la librería gráfica que trae Python. No se puede instalar con pip. Instalala así:\n"
              "  · Windows: reinstalá Python (python.org) tildando «tcl/tk and IDLE».\n"
              "  · Ubuntu/Debian: sudo apt install python3-tk\n"
              "  · Fedora: sudo dnf install python3-tkinter\n"
              "  · macOS (Homebrew): brew install python-tk\n"
              "Después volvé a ejecutar este archivo.")
    base = (os.environ.get("APPDATA") or os.path.expanduser("~")) if os.name == "nt" else (
        os.path.expanduser("~/Library/Application Support") if sys.platform == "darwin" else (os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")))
    venv = os.path.join(base, "Arithmos", "venv")
    vpy = os.path.join(venv, "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")

    def reejecutar(py):
        env = dict(os.environ, ARITHMO_BOOT="1")
        env.pop("ARITHMO_FORCE_VENV", None)
        if os.name == "nt":
            sys.exit(subprocess.call([py, os.path.abspath(__file__)] + sys.argv[1:], env=env))
        os.execve(py, [py, os.path.abspath(__file__)] + sys.argv[1:], env)

    # ¿ya hay un entorno propio con todo instalado de una vez anterior?
    if os.path.exists(vpy) and not os.environ.get("ARITHMO_BOOT"):
        try:
            if subprocess.call([vpy, "-c", "import sympy, numpy, matplotlib, PIL, tkinter"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
                reejecutar(vpy)
        except Exception:
            pass

    class Splash:
        def __init__(self):
            self.ok = False
            try:
                import tkinter as tk
                from tkinter import ttk
                self.root = tk.Tk()
                self.root.title("Arithmos — primera ejecución")
                self.root.geometry("540x170")
                self.root.resizable(False, False)
                tk.Label(self.root, text="Preparando Arithmos", font=("Helvetica", 13, "bold")).pack(pady=(14, 2))
                self.l1 = tk.Label(self.root, text="", wraplength=500)
                self.l1.pack()
                self.l2 = tk.Label(self.root, text="", font=("Courier", 8), fg="#666", wraplength=510)
                self.l2.pack(pady=4)
                self.pb = ttk.Progressbar(self.root, mode="indeterminate", length=480)
                self.pb.pack(pady=8)
                self.pb.start(12)
                self.root.update()
                self.ok = True
            except Exception:
                self.ok = False

        def say(self, a, b=""):
            print(a, b[:150])
            if self.ok:
                try:
                    self.l1.config(text=a)
                    self.l2.config(text=b[-140:])
                    self.root.update()
                except Exception:
                    self.ok = False

        def close(self):
            if self.ok:
                try:
                    self.root.destroy()
                except Exception:
                    pass

    ui = Splash()

    def pip(py, paquetes, extra=()):
        cmd = [py, "-m", "pip", "install", "--disable-pip-version-check", "--progress-bar", "off"] + list(extra) + list(paquetes)
        kw = {"creationflags": 0x08000000} if os.name == "nt" else {}
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", **kw)
        q, out = queue.Queue(), []

        def lector():
            for line in p.stdout:
                q.put(line)
        th = threading.Thread(target=lector, daemon=True)
        th.start()
        while p.poll() is None or th.is_alive() or not q.empty():
            try:
                line = q.get(timeout=0.1)
                out.append(line)
                if line.strip():
                    ui.say("Instalando librerías: " + ", ".join(paquetes) + "  (la primera vez tarda uno o dos minutos)", line.strip())
            except queue.Empty:
                if ui.ok:
                    try:
                        ui.root.update()
                    except Exception:
                        ui.ok = False
        return p.returncode, "".join(out)

    def gestionado(txt):
        return "externally-managed" in txt.lower() or "externally managed" in txt.lower()

    paquetes = faltan or [pk for mod, pk in req]
    rc, out = (1, "externally-managed-environment (forzado)") if forzar_venv else pip(sys.executable, paquetes)
    if rc and "No module named pip" in out:
        ui.say("Instalando pip…")
        subprocess.call([sys.executable, "-m", "ensurepip", "--upgrade"])
        rc, out = pip(sys.executable, paquetes)
    usuario = False
    if rc and not gestionado(out) and re.search(r"permission|denied|errno 13", out, re.I):
        ui.say("Reintentando en tu carpeta de usuario…")
        rc, out = pip(sys.executable, paquetes, ["--user"])
        usuario = not rc
    if rc and gestionado(out):                                   # Linux con Python «gestionado por el sistema» (PEP 668)
        ui.say("Python del sistema protegido: creando un entorno propio de la calculadora…", venv)
        try:
            subprocess.check_call([sys.executable, "-m", "venv", "--system-site-packages", venv])
        except Exception:
            ui.close()
            salir("No pude crear un entorno virtual. En Ubuntu/Debian instalá:  sudo apt install python3-venv python3-full\n"
                  "o instalá a mano:  pip install --break-system-packages sympy numpy matplotlib pillow")
        rc, out = pip(vpy, [pk for mod, pk in req])
        if rc:
            ui.close()
            salir("No se pudieron instalar las librerías en el entorno propio.\n" + out[-600:])
        ui.say("Listo. Abriendo la calculadora…")
        ui.close()
        reejecutar(vpy)
    if rc:
        ui.close()
        salir("No se pudieron instalar las librerías (¿hay conexión a internet?).\nInstalalas a mano con:\n"
              "  python -m pip install sympy numpy matplotlib pillow\n\nÚltimas líneas del instalador:\n" + out[-600:])
    if usuario:
        import site
        site.addsitedir(site.getusersitepackages())
    importlib.invalidate_caches()
    quedan = [pk for mod, pk in req if importlib.util.find_spec(mod) is None]
    if quedan:
        ui.close()
        salir("Se instaló, pero Python todavía no encuentra: " + ", ".join(quedan) + ". Cerrá y volvé a abrir este archivo.")
    ui.say("Listo. Abriendo la calculadora…")
    ui.close()


_asegurar_librerias()



def configurar_icono(root):
    import urllib.request

    carpeta = os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Arithmos"
    )
    os.makedirs(carpeta, exist_ok=True)

    icono = os.path.join(carpeta, "arithmos.ico")

    if not os.path.isfile(icono):
        url = "https://raw.githubusercontent.com/choclomanteca/Arithmos/main/arithmos.ico"

        try:
            temporal = icono + ".tmp"
            urllib.request.urlretrieve(url, temporal)
            os.replace(temporal, icono)
        except Exception:
            try:
                if os.path.exists(temporal):
                    os.remove(temporal)
            except Exception:
                pass
            return

    try:
        root.iconbitmap(default=icono)
    except Exception:
        pass


import sympy as sp
from sympy.parsing.sympy_parser import (parse_expr, standard_transformations,
                                        implicit_multiplication, convert_xor)
try:
    import tkinter as tk
    from tkinter import font as tkfont, ttk, messagebox, simpledialog, filedialog
    import numpy as np
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.mathtext import MathTextParser
except ImportError:          # permite probar el motor sin interfaz
    tk = None
try:
    from PIL import Image, ImageDraw
    HAVE_PIL = True
except Exception:
    HAVE_PIL = False

TRANS = standard_transformations + (implicit_multiplication, convert_xor)
X = sp.Symbol("x")
VARS = ["A", "B", "C", "D", "E", "F", "M"]

# ------------------------------------------------ v7: variables con nombre, colores, bases ---
UVARS = set()
UV_RESERVADOS = {"Ans", "ANSV", "pi", "oo", "inf", "infty", "Abs", "Eq", "sigma", "prodf"}


def valid_uvar(n):
    """Nombre válido para una variable propia: letras y números, mínimo 2 caracteres (R1, fc, vout…)."""
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9]{1,15}", n)) and n not in FUNCS and n not in NODEDEF \
        and n not in CUSTOM and n not in UV_RESERVADOS


BAND_HEX = {"Negro": "#151515", "Marrón": "#8B4513", "Rojo": "#E02020", "Naranja": "#FF8C00", "Amarillo": "#FFD400",
            "Verde": "#2E9E4F", "Azul": "#1E50C8", "Violeta": "#8A2BE2", "Gris": "#8A8A8A", "Blanco": "#FFFFFF",
            "Oro": "#D4AF37", "Plata": "#C0C0C0"}


class Swatches(list):
    """Lista de nombres de colores de banda: se muestra con cuadraditos en las calculadoras."""

    def __str__(self):
        return " - ".join(self)


B_DIG = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def base_parse(s, b):
    """Texto en base b (2 a 62, con signo y parte fraccionaria) → Fraction exacta."""
    if not 2 <= b <= 62:
        raise ValueError("La base tiene que estar entre 2 y 62.")
    s = s.strip().replace(" ", "").replace("_", "").replace(",", ".")
    neg = s.startswith("-")
    s = s.lstrip("+-")
    if s[:2].lower() in ("0x", "0b", "0o") and b == {"x": 16, "b": 2, "o": 8}[s[1].lower()]:
        s = s[2:]
    if not s or s == ".":
        raise ValueError("Falta el número.")
    ip, _, fp = s.partition(".")
    alpha = B_DIG if b > 36 else B_DIG[:36]

    def dig(c):
        k = alpha.find(c if b > 36 else c.upper())
        if k < 0 or k >= b:
            raise ValueError(f"El dígito «{c}» no existe en base {b}.")
        return k
    v = Fraction(0)
    for c in ip:
        v = v * b + dig(c)
    w = Fraction(1, b)
    for c in fp:
        v += dig(c) * w
        w /= b
    return -v if neg else v


def base_fmt(v, b, nd=16):
    """Fraction → texto en base b; marca el período entre paréntesis o corta con «…»."""
    neg, v = v < 0, abs(v)
    ip, fp = int(v), v - int(v)
    out = ""
    while ip:
        ip, r = divmod(ip, b)
        out = B_DIG[r] + out
    out = out or "0"
    if fp:
        fr, seen = "", {}
        while fp and len(fr) < nd:
            if fp in seen:
                k = seen[fp]
                fr = fr[:k] + "(" + fr[k:] + ")"
                fp = 0
                break
            seen[fp] = len(fr)
            fp *= b
            d = int(fp)
            fr += B_DIG[d]
            fp -= d
        out += "." + fr + ("…" if fp else "")
    return ("-" if neg else "") + out


def tf_step(num, den, n=3000):
    """Respuesta al escalón de H(s) = num/den (coeficientes de mayor a menor grado), integrando el espacio de estados con RK4."""
    num, den = np.trim_zeros(np.asarray(num, float), "f"), np.trim_zeros(np.asarray(den, float), "f")
    if den.size < 2 or num.size == 0 or num.size > den.size:
        return None
    a = den / den[0]
    b = np.concatenate([np.zeros(den.size - num.size), num]) / den[0]
    k = den.size - 1
    D = b[0]
    A = np.zeros((k, k))
    A[0, :] = -a[1:]
    if k > 1:
        A[1:, :-1] = np.eye(k - 1)
    B = np.zeros(k)
    B[0] = 1.0
    C = b[1:] - D * a[1:]
    p = np.roots(a)
    mod = np.abs(p)[np.abs(p) > 1e-9]
    if np.all(p.real < -1e-12):
        T = min(12.0 / (-p.real).min(), 1e9)
    else:
        T = 20.0 / mod.min() if mod.size else 10.0
    steps = int(min(max(n, T * (mod.max() if mod.size else 1.0) * 20), 40000))
    t = np.linspace(0, T, steps + 1)
    h = t[1] - t[0]
    x, y = np.zeros(k), np.empty(steps + 1)
    y[0] = D
    with np.errstate(all="ignore"):
        for i in range(steps):
            k1 = A @ x + B
            k2 = A @ (x + h / 2 * k1) + B
            k3 = A @ (x + h / 2 * k2) + B
            k4 = A @ (x + h * k3) + B
            x = x + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            y[i + 1] = C @ x + D
    y[~np.isfinite(y)] = np.nan
    return t, y


# ------------------------------------------------ v7: procedimiento del cálculo ---
def _pf(e):
    s = str(e).replace("**", "^").replace("*", "·")
    return re.sub(r"\boo\b", "∞", s)


def split_top(s):
    parts, depth, cur = [], 0, ""
    for ch in s:
        depth += ch in "([{"
        depth -= ch in ")]}"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p.strip() for p in parts]


INT_ES = {"Constant": "integral de una constante", "ConstantTimes": "se saca la constante fuera de la integral", "Power": "regla de la potencia",
          "Add": "la integral de una suma es la suma de las integrales", "U": "sustitución (cambio de variable)", "Parts": "integración por partes",
          "Exp": "exponencial", "Log": "logaritmo", "Reciprocal": "1/x → ln|x|", "Trig": "integral trigonométrica directa", "ArcTan": "arcotangente",
          "Rewrite": "se reescribe el integrando", "Alternatives": "se elige uno de los caminos posibles", "DontKnow": "sin método elemental",
          "PartialFractions": "fracciones parciales", "TrigSubstitution": "sustitución trigonométrica", "Sqrt": "raíz", "Heaviside": "función escalón",
          "Piecewise": "función por tramos", "Mul": "producto", "NonElementary": "función no elemental"}


def integral_rules(f, v, limit=14):
    try:
        from sympy.integrals.manualintegrate import integral_steps
        lines = []

        def walk(r, d):
            if len(lines) >= limit or r is None:
                return
            nm = type(r).__name__.replace("Rule", "")
            lines.append("  " * d + f"{INT_ES.get(nm, nm)}: ∫ {_pf(getattr(r, 'integrand', ''))} d{v}")
            for k, val in vars(r).items():
                if hasattr(val, "integrand") and k != "integrand":
                    walk(val, d + 1)
                elif isinstance(val, (list, tuple)):
                    for x in val:
                        if hasattr(x, "integrand"):
                            walk(x, d + 1)
        walk(integral_steps(f, v), 0)
        return lines
    except Exception:
        return []


_DER = {"sin": "cos(u)·u′", "cos": "−sin(u)·u′", "tan": "u′/cos²(u)", "exp": "exp(u)·u′", "log": "u′/u", "asin": "u′/√(1−u²)", "acos": "−u′/√(1−u²)",
        "atan": "u′/(1+u²)", "sinh": "cosh(u)·u′", "cosh": "sinh(u)·u′", "tanh": "u′/cosh²(u)", "Abs": "signo(u)·u′"}


def diff_rules(f, v, d=0, out=None):
    out = [] if out is None else out
    if len(out) >= 16 or d > 3:
        return out
    ind = "  " * d
    if not f.has(v):
        out.append(ind + f"{_pf(f)} no depende de {v}: su derivada es 0")
    elif f == v:
        out.append(ind + f"d{v}/d{v} = 1")
    elif f.is_Add:
        out.append(ind + "Regla de la suma: se deriva término a término")
        for t in f.args:
            diff_rules(t, v, d + 1, out)
    elif f.is_Mul:
        c, rest = f.as_independent(v)
        if c != 1:
            out.append(ind + f"Constante {_pf(c)} fuera de la derivada; se deriva {_pf(rest)}")
            diff_rules(rest, v, d + 1, out)
        else:
            out.append(ind + "Regla del producto: (u·w)′ = u′·w + u·w′ con " + " ; ".join(_pf(a) for a in f.args))
            for a in f.args:
                diff_rules(a, v, d + 1, out)
    elif f.is_Pow:
        b, e = f.args
        if not e.has(v):
            out.append(ind + f"Potencia con cadena: ({_pf(b)})^{_pf(e)} → {_pf(e)}·({_pf(b)})^({_pf(e - 1)})·({_pf(b)})′")
            if b != v:
                diff_rules(b, v, d + 1, out)
        elif not b.has(v):
            out.append(ind + f"Exponencial de base {_pf(b)}: a^u → a^u·ln(a)·u′, con u = {_pf(e)}")
            diff_rules(e, v, d + 1, out)
        else:
            out.append(ind + "u^w con ambos variables: se usa u^w·(w′·ln u + w·u′/u)")
    elif f.is_Function and len(f.args) == 1:
        u = f.args[0]
        out.append(ind + f"Regla de la cadena con {f.func.__name__}(u), u = {_pf(u)}: {_DER.get(f.func.__name__, 'f′(u)·u′')}")
        if u != v:
            diff_rules(u, v, d + 1, out)
    else:
        out.append(ind + f"{_pf(f)}: se deriva directamente")
    return out


def _tolerant(fn):
    def g(*a, **kw):
        try:
            return fn(*a, **kw)
        except TypeError:
            kw.pop("evaluate", None)
            return fn(*a, **kw)
    return g


def _lazy_env(env, deg):
    """Funciones que construyen el nodo sin evaluarlo, para poder mostrar cada operación."""
    conv = (lambda a: a * sp.pi / 180) if deg else (lambda a: a)
    E = {k: (_tolerant(v) if callable(v) and not isinstance(v, (sp.Basic, type)) else v) for k, v in env.items()}
    for nm, fn in (("sin", sp.sin), ("cos", sp.cos), ("tan", sp.tan)):
        E[nm] = lambda a, fn=fn, **kw: fn(conv(a), evaluate=False)
    for nm, fn in (("sinh", sp.sinh), ("cosh", sp.cosh), ("tanh", sp.tanh), ("exp", sp.exp), ("Abs", sp.Abs)):
        E[nm] = lambda a, fn=fn, **kw: fn(a, evaluate=False)
    E["sqrt"] = lambda a, **kw: sp.Pow(a, sp.Rational(1, 2), evaluate=False)
    E["ln"] = E["log"] = lambda a, b=None, **kw: sp.log(a, evaluate=False) if b is None else sp.log(a, b)
    return E


def proc_steps(ctx, deg, res):
    """Pasos del cálculo → [(etiqueta, texto)]."""
    if not ctx or not ctx.get("src"):
        return []
    src = ctx["src"].split("->")[0].strip()
    env = make_env(deg, ctx.get("mem") or {}, ctx.get("ans", 0))
    close = lambda t: t + ")" * max(0, t.count("(") - t.count(")"))
    pe = lambda t, **kw: parse_expr(close(t), local_dict=kw.pop("env", env), transformations=TRANS, **kw)
    out = []

    def add(t):
        if not out or out[-1][1] != t:
            out.append((f"Paso {len(out) + 1}", t))
    try:
        m = re.fullmatch(r"(integrate|diff|limit|sigma|prodf|solve|raices|raicesn|expand|factor|simplify|apart|taylor)\((.*)\)", src, re.S)
        if m:
            _proc_call(m.group(1), split_top(m.group(2)), pe, add, res)
        else:
            _proc_expr(src, pe, add, deg, env)
    except Exception:
        if not out:
            out.append(("Procedimiento", "no disponible para esta expresión"))
    if res is not None and not isinstance(res, str):
        add("Resultado: " + _pf(res) + (f"  ≈ {sp.N(res, 12)}" if isinstance(res, sp.Basic) and not res.free_symbols and not res.is_Integer and not isinstance(res, sp.Float) else ""))
    return out[:40]


def _proc_expr(src, pe, add, deg, env):
    if deg and re.search(r"\b(sin|cos|tan)\(", src):
        add("Modo DEG: las funciones trigonométricas toman grados (sin(x) = sin(π·x/180))")
    try:
        e = pe(src, env=_lazy_env(env, deg), evaluate=False)
    except Exception:
        e = pe(src)
    add("Expresión interpretada: " + _pf(e))
    steps = []

    def walk(n):
        if n.is_Atom or not n.args:
            return n
        kids = [walk(a) for a in n.args]
        try:
            shown = n.func(*kids, evaluate=False)
        except Exception:
            shown = n.func(*kids)
        try:
            val = n.func(*kids)
        except Exception:
            val = shown
        if shown != val and _pf(shown) != _pf(val) and not (n.is_Mul and len(kids) == 2 and kids[0] == -1 and kids[1].is_Number):
            steps.append(f"{_pf(shown)} = {_pf(val)}")
        return val
    walk(e)
    if len(steps) >= 2:
        add("Se resuelve de adentro hacia afuera: paréntesis → funciones y potencias → × ÷ → + −")
    for s in steps[:25]:
        add(s)
    if len(steps) > 25:
        add("… (siguen más operaciones)")
    if not steps:
        add("No hay operaciones por resolver: es un valor directo")


def _proc_call(name, args, pe, add, res=None):
    v = X
    if name == "integrate":
        f = pe(args[0])
        v = pe(args[1]) if len(args) > 1 else X
        defi = len(args) == 4
        a, b = (pe(args[2]), pe(args[3])) if defi else (None, None)
        add(f"Integral: ∫ {_pf(f)} d{v}" + (f" entre {a} y {b}" if defi else ""))
        for ln in integral_rules(f, v):
            add(ln)
        F = res if (not defi and isinstance(res, sp.Basic)) else sp.integrate(f, v)
        add(f"Primitiva: F({v}) = {_pf(F)}" + ("" if defi else " + C"))
        if defi:
            Fa, Fb = F.subs(v, a), F.subs(v, b)
            add(f"Regla de Barrow: F({_pf(b)}) − F({_pf(a)}) = ({_pf(Fb)}) − ({_pf(Fa)})")
            add(f"= {_pf(sp.simplify(Fb - Fa))}")
        else:
            try:
                add("Comprobación: F′ = f ✓" if sp.simplify(sp.diff(F, v) - f) == 0 else "Comprobación: F′ difiere de f en una forma equivalente")
            except Exception:
                pass
    elif name == "diff":
        f = pe(args[0])
        v = pe(args[1]) if len(args) > 1 else X
        n = int(args[2]) if len(args) > 2 else 1
        add(f"Derivada de {_pf(f)} respecto de {v}" + (f" ({n} veces)" if n > 1 else ""))
        for ln in diff_rules(f, v):
            add(ln)
        g = f
        for k in range(1, n + 1):
            g = sp.diff(g, v)
            if n > 1:
                add(f"Derivada de orden {k}: {_pf(g)}")
        add("Simplificada: " + _pf(sp.simplify(g)))
    elif name == "limit":
        f, v, p = pe(args[0]), pe(args[1]), pe(args[2])
        add(f"Límite de {_pf(f)} cuando {v} → {_pf(p)}")
        try:
            val = f.subs(v, p)
            if val.is_finite and val is not sp.nan:
                add(f"Sustitución directa: f({_pf(p)}) = {_pf(val)}")
            else:
                add("Sustituir da una indeterminación o infinito: hay que simplificar, factorizar o usar series")
        except Exception:
            add("La sustitución directa no se puede evaluar")
        pts = [(10.0 ** k) for k in range(1, 6)] if p in (sp.oo, -sp.oo) else None
        if p in (sp.oo, -sp.oo):
            sg = 1 if p == sp.oo else -1
            for h in (10, 100, 1000, 10 ** 5):
                add(f"{v} = {sg * h}: f ≈ {sp.N(f.subs(v, sg * h), 8)}")
        else:
            for h in (sp.Rational(1, 10), sp.Rational(1, 1000), sp.Rational(1, 100000)):
                try:
                    add(f"{v} = {_pf(p)} ± {h}: f ≈ {sp.N(f.subs(v, p - h), 8)} (izq.) / {sp.N(f.subs(v, p + h), 8)} (der.)")
                except Exception:
                    break
    elif name in ("sigma", "prodf"):
        f, k, a, b = (pe(x) for x in args[:4])
        op = "Sumatoria" if name == "sigma" else "Productoria"
        sym = "+" if name == "sigma" else "·"
        add(f"{op} de {_pf(f)} con {k} desde {_pf(a)} hasta {_pf(b)}")
        try:
            n_end = None if b in (sp.oo, -sp.oo) else int(b - a)
            idx = list(range(int(a), int(a) + (min(n_end, 5) if n_end is not None else 5) + 1))
            terms = [f.subs(k, i) for i in idx]
            add(f" {sym} ".join(_pf(t) for t in terms) + (f" {sym} … {sym} {_pf(f.subs(k, b))}" if n_end is not None and n_end > 5 else (f" {sym} …" if n_end is None else "")))
        except Exception:
            pass
    elif name in ("solve", "raices", "raicesn"):
        _proc_solve(name, args, pe, add)
    elif name == "taylor":
        f, v, a, n = pe(args[0]), pe(args[1]), pe(args[2]), int(pe(args[3]))
        add(f"Polinomio de Taylor de grado {n} en {v} = {_pf(a)}: Σ f⁽ᵏ⁾({_pf(a)})/k! · ({v} − {_pf(a)})ᵏ")
        g = f
        for kk in range(0, min(n, 6) + 1):
            add(f"k = {kk}: f⁽ᵏ⁾({_pf(a)}) = {_pf(sp.simplify(g.subs(v, a)))}")
            g = sp.diff(g, v)
    else:
        f = pe(args[0])
        what = {"expand": "se desarrollan productos y potencias", "factor": "se factoriza", "simplify": "se simplifica algebraicamente",
                "apart": "se descompone en fracciones parciales"}[name]
        add(f"{name}: {what}")
        add("Partiendo de: " + _pf(f))


def _proc_solve(name, args, pe, add):
    x = X
    if name == "solve":
        e = pe(args[0])
        x = pe(args[1]) if len(args) > 1 else X
        e0 = e.lhs - e.rhs if isinstance(e, sp.Equality) else e
        if isinstance(e, sp.Equality):
            add(f"Se pasa todo a un lado: {_pf(e.lhs)} − ({_pf(e.rhs)}) = 0  →  {_pf(sp.expand(e0))} = 0")
    else:
        e0 = pe(args[0]) if len(args) == 1 and not re.fullmatch(r"[-\d.,\s]+", args[0]) else sum(pe(c) * x ** (len(args) - 1 - i) for i, c in enumerate(args))
        add(f"Polinomio: {_pf(sp.expand(e0))} = 0")
    P = sp.Poly(e0, x) if e0.is_polynomial(x) else None
    if P is not None:
        add(f"Es un polinomio de grado {P.degree()}")
        cs = P.all_coeffs()
        if P.degree() == 2:
            a, b, c = cs
            add(f"a = {_pf(a)}, b = {_pf(b)}, c = {_pf(c)}  →  Δ = b² − 4ac = {_pf(b * b - 4 * a * c)}")
            add(f"x = (−b ± √Δ)/(2a) = ({_pf(-b)} ± √({_pf(b * b - 4 * a * c)}))/(2·{_pf(a)})")
        elif P.degree() >= 2:
            add("Factorización: " + _pf(sp.factor(e0)) + "  → se iguala cada factor a 0")
    else:
        add("No es un polinomio: se despeja la incógnita con métodos algebraicos o numéricos")



# ------------------------------------------------ números gigantes ---
LIMIT_BITS = 100_000     # potencias de hasta ~30000 cifras se calculan; más, quedan como expresión
BIG_DIGITS = 300         # más de 300 cifras: notación científica


def _guard_power(orig):
    def f(self, expt):
        try:
            if isinstance(expt, sp.Rational) and expt.q > 0:
                bb = max(abs(int(self.p)).bit_length(), int(getattr(self, "q", 1)).bit_length())
                if bb > 1 and abs(int(expt.p)) * bb // int(expt.q) > LIMIT_BITS:
                    return None            # Pow queda sin evaluar: 10**(10**100)
        except Exception:
            pass
        return orig(self, expt)
    return f


sp.Integer._eval_power = _guard_power(sp.Integer._eval_power)
sp.Rational._eval_power = _guard_power(sp.Rational._eval_power)

_MAGC = {}


def mag10(r):
    """log10|r| aproximado (puede ser inf). None si no se pudo estimar a tiempo."""
    L = math.log10(2)
    try:
        if isinstance(r, sp.Integer):
            return 0.0 if r == 0 else (abs(int(r)).bit_length() - 1) * L
        if isinstance(r, sp.Rational):
            return (abs(int(r.p)).bit_length() - int(r.q).bit_length()) * L
        if isinstance(r, sp.Float):
            m = r._mpf_
            return 0.0 if not m[1] else (m[2] + m[3] - 1) * L
    except Exception:
        return None
    if r in _MAGC:
        return _MAGC[r]

    def calc():
        v = sp.N(sp.log(sp.Abs(r), 10), 15)
        if not v.is_real:
            return 0.0
        try:
            return float(v)
        except OverflowError:
            return math.inf
    val = tmo(calc, 2.5, None)
    if len(_MAGC) > 300:
        _MAGC.clear()
    _MAGC[r] = val
    return val


def compact(s, latex=False):
    """Acorta enteros larguísimos: 1000…0 → 10^100 ; 123456… → 1.23456…×10^n."""
    def f(m):
        t = m.group(0)
        n = len(t) - 1
        if t[0] == "1" and set(t[1:]) <= {"0"}:
            return f"10^{{{n}}}" if latex else f"(10^{n})"
        return f"{t[0]}.{t[1:6]}\\cdot 10^{{{n}}}" if latex else f"({t[0]}.{t[1:6]}…×10^{n})"
    return re.sub(r"\d{30,}", f, s)


def run_limited(fn, secs=8.0):
    box = {}

    def w():
        try:
            box["v"] = fn()
        except BaseException as e:
            box["e"] = e
    th = threading.Thread(target=w, daemon=True)
    th.start()
    th.join(secs)
    if th.is_alive():
        raise TimeoutError("timeout")
    if "e" in box:
        raise box["e"]
    return box["v"]


def _sfact(n, *a):
    n = sp.sympify(n)
    if n.is_Integer and n > 20000:
        return sp.factorial(n, evaluate=False)
    return sp.factorial(n, *a)


def fold(s):
    """Minúsculas y sin tildes, conservando el largo (búsqueda sin distinguir acentos)."""
    out = []
    for c in s:
        b = unicodedata.normalize("NFD", c)[:1].lower()
        out.append(b if len(b) == 1 else (c.lower()[:1] or c))
    return "".join(out)

# ------------------------------------------------------------- constantes ---
# (clave, símbolo, subíndice, nombre, valor, unidad)
CONSTS = [
 ("Matemáticas", [
  ("pi", "π", "", "Pi", "pi", ""), ("inf", "∞", "", "Infinito (también se escribe oo o inf)", "oo", ""), ("e", "e", "", "Número de Euler", "E", ""),
  ("i", "i", "", "Unidad imaginaria", "I", ""), ("phi", "φ", "", "Razón áurea", "GoldenRatio", ""),
  ("gam", "γ", "", "Euler–Mascheroni", "EulerGamma", ""), ("s2", "√2", "", "Raíz de 2", "sqrt(2)", ""),
  ("s3", "√3", "", "Raíz de 3", "sqrt(3)", ""), ("ln2", "ln2", "", "Logaritmo natural de 2", "log(2)", ""),
  ("ln10", "ln10", "", "Logaritmo natural de 10", "log(10)", ""), ("cat", "G", "Cat", "Constante de Catalan", "Catalan", ""),
  ("z3", "ζ", "(3)", "Constante de Apéry", "zeta(3)", "")]),
 ("Física fundamental (CODATA 2018)", [
  ("c", "c", "", "Velocidad de la luz (exacta)", "299792458", "m/s"),
  ("h", "h", "", "Constante de Planck (exacta)", "6.62607015e-34", "J·s"),
  ("hb", "ħ", "", "Planck reducida", "1.054571817e-34", "J·s"),
  ("qe", "q", "e", "Carga elemental (exacta)", "1.602176634e-19", "C"),
  ("kB", "k", "B", "Constante de Boltzmann (exacta)", "1.380649e-23", "J/K"),
  ("NA", "N", "A", "Número de Avogadro (exacto)", "6.02214076e23", "1/mol"),
  ("G", "G", "", "Constante gravitatoria", "6.67430e-11", "m³/(kg·s²)"),
  ("e0", "ε", "0", "Permitividad del vacío", "8.8541878128e-12", "F/m"),
  ("u0", "μ", "0", "Permeabilidad del vacío", "1.25663706212e-6", "N/A²"),
  ("Z0", "Z", "0", "Impedancia del vacío", "376.730313668", "Ω"),
  ("al", "α", "", "Constante de estructura fina", "7.2973525693e-3", ""),
  ("sig", "σ", "", "Stefan–Boltzmann", "5.670374419e-8", "W/(m²·K⁴)"),
  ("wien", "b", "", "Desplazamiento de Wien", "2.897771955e-3", "m·K")]),
 ("Atómica y nuclear", [
  ("me", "m", "e", "Masa del electrón", "9.1093837015e-31", "kg"),
  ("mp", "m", "p", "Masa del protón", "1.67262192369e-27", "kg"),
  ("mn", "m", "n", "Masa del neutrón", "1.67492749804e-27", "kg"),
  ("mu", "m", "u", "Unidad de masa atómica", "1.66053906660e-27", "kg"),
  ("md", "m", "d", "Masa del deuterón", "3.3435837724e-27", "kg"),
  ("ma", "m", "α", "Masa de la partícula alfa", "6.6446573357e-27", "kg"),
  ("mmu", "m", "μ", "Masa del muón", "1.883531627e-28", "kg"),
  ("mec2", "m", "ec²", "Energía en reposo del electrón", "0.51099895000", "MeV"),
  ("mpc2", "m", "pc²", "Energía en reposo del protón", "938.27208816", "MeV"),
  ("mnc2", "m", "nc²", "Energía en reposo del neutrón", "939.56542052", "MeV"),
  ("uc2", "uc²", "", "Unidad de masa atómica en energía", "931.49410242", "MeV"),
  ("eV", "eV", "", "Electronvolt", "1.602176634e-19", "J"),
  ("MeV", "MeV", "", "Megaelectronvolt", "1.602176634e-13", "J"),
  ("a0", "a", "0", "Radio de Bohr", "5.29177210903e-11", "m"),
  ("re", "r", "e", "Radio clásico del electrón", "2.8179403262e-15", "m"),
  ("lc", "λ", "C", "Longitud de Compton del electrón", "2.42631023867e-12", "m"),
  ("Rinf", "R", "∞", "Constante de Rydberg", "10973731.568160", "1/m"),
  ("Ry", "Ry", "", "Energía de Rydberg", "13.605693122994", "eV"),
  ("Eh", "E", "h", "Energía de Hartree", "4.3597447222071e-18", "J"),
  ("muB", "μ", "B", "Magnetón de Bohr", "9.2740100783e-24", "J/T"),
  ("muN", "μ", "N", "Magnetón nuclear", "5.0507837461e-27", "J/T"),
  ("barn", "barn", "", "Barn (exacto)", "1e-28", "m²"),
  ("Ci", "Ci", "", "Curie (exacto)", "3.7e10", "Bq")]),
 ("Termodinámica y química", [
  ("R", "R", "", "Constante de los gases", "8.314462618", "J/(mol·K)"),
  ("F", "F", "", "Constante de Faraday", "96485.33212", "C/mol"),
  ("Ratm", "R", "atm", "Constante de los gases en L·atm", "0.082057366", "L·atm/(mol·K)"),
  ("Vm", "V", "m", "Volumen molar (273,15 K; 101325 Pa)", "22.41396954e-3", "m³/mol"),
  ("Vm2", "V", "m'", "Volumen molar (273,15 K; 100 kPa)", "22.71095464e-3", "m³/mol"),
  ("T0", "T", "0", "0 °C en kelvin", "273.15", "K"),
  ("atm", "atm", "", "Atmósfera estándar (exacta)", "101325", "Pa")]),
 ("Astronomía y Tierra", [
  ("GMs", "GM", "☉", "Parámetro gravitatorio solar (IAU nominal)", "1.3271244e20", "m³/s²"),
  ("Ms", "M", "☉", "Masa del Sol", "1.98841e30", "kg"),
  ("Rs", "R", "☉", "Radio del Sol (IAU nominal)", "6.957e8", "m"),
  ("Ls", "L", "☉", "Luminosidad solar (IAU nominal)", "3.828e26", "W"),
  ("Me", "M", "⊕", "Masa de la Tierra", "5.9722e24", "kg"),
  ("Re", "R", "⊕", "Radio ecuatorial terrestre (IAU nominal)", "6.3781e6", "m"),
  ("Mm", "M", "luna", "Masa de la Luna", "7.342e22", "kg"),
  ("Rm", "R", "luna", "Radio de la Luna", "1.7374e6", "m"),
  ("dTL", "d", "T-L", "Distancia media Tierra–Luna", "3.844e8", "m"),
  ("AU", "AU", "", "Unidad astronómica (exacta)", "149597870700", "m"),
  ("ly", "ly", "", "Año luz (exacto)", "9460730472580800", "m"),
  ("pc", "pc", "", "Parsec", "3.0856775814914e16", "m")]),
 ("Electrónica y estado sólido", [
  ("VT", "V", "T", "Tensión térmica kT/q a 300 K", "1.380649e-23*300/1.602176634e-19", "V"),
  ("phi0", "Φ", "0", "Cuanto de flujo magnético", "2.067833848e-15", "Wb"),
  ("G0", "G", "0", "Cuanto de conductancia", "7.748091729e-5", "S"),
  ("RK", "R", "K", "Constante de von Klitzing", "25812.80745", "Ω"),
  ("KJ", "K", "J", "Constante de Josephson", "483597.8484e9", "Hz/V"),
  ("EgSi", "E", "g,Si", "Banda prohibida del Si (300 K, adoptada)", "1.12", "eV"),
  ("EgGe", "E", "g,Ge", "Banda prohibida del Ge (300 K, adoptada)", "0.66", "eV"),
  ("niSi", "n", "i,Si", "Concentración intrínseca del Si (adoptada)", "1.0e16", "1/m³")]),
 ("Valores adoptados (convenciones usuales)", [
  ("gn", "g", "n", "Gravedad estándar (exacta)", "9.80665", "m/s²"),
  ("rhoag", "ρ", "agua", "Densidad del agua", "1000", "kg/m³"),
  ("cag", "c", "agua", "Calor específico del agua", "4186", "J/(kg·K)"),
  ("Lf", "L", "f", "Calor latente de fusión del hielo", "3.34e5", "J/kg"),
  ("Lv", "L", "v", "Calor latente de vaporización del agua", "2.26e6", "J/kg"),
  ("rhoai", "ρ", "aire", "Densidad del aire (ISA, nivel del mar)", "1.225", "kg/m³"),
  ("cpai", "c", "p,aire", "Calor específico del aire", "1005", "J/(kg·K)"),
  ("gair", "γ", "aire", "Índice adiabático del aire", "1.4", ""),
  ("vson", "v", "son", "Velocidad del sonido en aire a 20 °C", "343", "m/s"),
  ("Tisa", "T", "ISA", "Temperatura ISA nivel del mar", "288.15", "K"),
  ("vn", "v", "n,t", "Velocidad del neutrón térmico", "2200", "m/s"),
  ("En", "E", "n,t", "Energía del neutrón térmico", "0.0253", "eV"),
  ("Ef", "E", "fis", "Energía por fisión de U-235 (aprox.)", "200", "MeV"),
  ("r0", "r", "0", "Constante de radio nuclear r₀", "1.2e-15", "m")]),
]
CINFO = {k[0]: k for _, lst in CONSTS for k in lst}


def cval(v):
    if re.fullmatch(r"[-+]?\d[\d.]*([eE][-+]?\d+)?", v):
        return sp.Float(v, 20) if ("." in v or "e" in v.lower()) else sp.Integer(v)
    return sp.sympify(v)


CONST_ENV = {"K_" + k: cval(v[4]) for k, v in CINFO.items()}

# ----------------------------------------------------------------- temas ---
def T(bg, disp, fg, mute, num, fn, op, sp_, eq, kfg, opfg, shift, err, ear=None, **sug):
    return dict(bg=bg, disp=disp, fg=fg, mute=mute, num=num, fn=fn, op=op, sp=sp_, eq=eq, kfg=kfg, opfg=opfg,
                shift=shift, err=err, ear=ear or op, **sug)


THEMES = {
    "Oscuro": T("#1c1c1e", "#101012", "#f2f2f2", "#8e8e93", "#3a3a3c", "#2c2c2e", "#ff9f0a", "#48484a", "#30d158", "#ffffff", "#ffffff", "#ff9f0a", "#ff453a"),
    "Claro": T("#e5e5ea", "#ffffff", "#111111", "#6c6c70", "#ffffff", "#d1d1d6", "#ff9500", "#c7c7cc", "#34c759", "#111111", "#ffffff", "#d9480f", "#d70015"),
    "LCD": T("#2b2f2a", "#b7c7a0", "#1a2412", "#4a5a3a", "#3d443a", "#343a31", "#7a8f4e", "#4b5346", "#a3b55c", "#e8efd8", "#1a2412", "#d6e08a", "#8b1a1a"),
    "Medianoche": T("#0b1220", "#0f1a30", "#e6edf7", "#7f93b5", "#1b2a4a", "#16233f", "#4cc9f0", "#27406e", "#7ae582", "#e6edf7", "#0b1220", "#4cc9f0", "#ff6b6b"),
    "Gatito": T("#ffe4ee", "#fff8fb", "#5a2a3c", "#c08aa0", "#ffffff", "#ffd1e3", "#ff8fb8", "#ffc2d9", "#ff6fa5", "#6b2a46", "#ffffff", "#d6336c", "#e03131",
                ear="#ff9ec4", style="Redondeado", deco="Gato", kfont="Redondeada"),
    "Dracula": T("#282a36", "#1e1f29", "#f8f8f2", "#6272a4", "#44475a", "#383a4a", "#bd93f9", "#4b4f66", "#50fa7b", "#f8f8f2", "#282a36", "#ffb86c", "#ff5555"),
    "Nord": T("#2e3440", "#242933", "#eceff4", "#81a1c1", "#434c5e", "#3b4252", "#88c0d0", "#4c566a", "#a3be8c", "#eceff4", "#2e3440", "#ebcb8b", "#bf616a"),
    "Solarized": T("#002b36", "#001f27", "#93a1a1", "#586e75", "#073642", "#0a3d4a", "#268bd2", "#124b59", "#859900", "#eee8d5", "#fdf6e3", "#b58900", "#dc322f"),
    "Solarized claro": T("#eee8d5", "#fdf6e3", "#586e75", "#93a1a1", "#fdf6e3", "#e4ddc8", "#cb4b16", "#d8d1bb", "#859900", "#073642", "#fdf6e3", "#268bd2", "#dc322f"),
    "Matrix": T("#020a02", "#000000", "#33ff55", "#1f7a30", "#06210a", "#041a07", "#0f6b1e", "#0a3a12", "#1fbf3a", "#33ff55", "#c8ffd2", "#9dff6a", "#ff3b3b",
                style="Neón", kfont="Mono"),
    "Cyberpunk": T("#0d0221", "#12043a", "#00f0ff", "#7a5cff", "#1b0b4b", "#150535", "#ff2a95", "#2b1175", "#f9f002", "#e8f9ff", "#0d0221", "#f9f002", "#ff3355",
                   style="Neón"),
    "Café": T("#3b2a22", "#2a1c16", "#f5e6d3", "#b08968", "#5a4036", "#4a3329", "#c68b59", "#6f5043", "#a3b18a", "#f5e6d3", "#2a1c16", "#e6b17e", "#e5604d"),
    "Atardecer": T("#2d1b3d", "#1f1229", "#ffe8d6", "#b5838d", "#4a2c5e", "#3b2350", "#ff7b54", "#5a3a70", "#ffb26b", "#ffe8d6", "#2d1b3d", "#ffd56b", "#ff4d6d"),
    "Menta": T("#e0f5ef", "#f5fffc", "#0b3d33", "#5fa392", "#ffffff", "#c5ebe0", "#2bb59a", "#b3e0d3", "#1f9d84", "#0b3d33", "#ffffff", "#0f766e", "#d9480f"),
}
# tema secreto: se desbloquea con el código Konami (↑ ↑ ↓ ↓ ← → ← → B A)
SECRET = {
    "CS 1.6": T("#4a5942", "#2e3829", "#ffb000", "#8a9a7e", "#5a6a50", "#53624a", "#7a8c6e", "#3e4a37", "#96a28d", "#d8dede", "#2e3829", "#ffb000", "#ff4000",
                style="Biselado", deco="Ninguna", kfont="Sans", dfont="Sans"),
}


def shade(c, f):
    c = c.lstrip("#")
    r, g, b = [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    if f < 1:
        r, g, b = [int(v * f) for v in (r, g, b)]
    else:
        r, g, b = [int(min(255, v + (255 - v) * (f - 1))) for v in (r, g, b)]
    return f"#{r:02x}{g:02x}{b:02x}"


# ------------------------------------------------------- modelo del editor ---
# ------------------------------------------------ v11: paréntesis libres, coma decimal, separadores ---
DEC = {"comma": False, "sep": ","}        # coma como separador decimal (entrada) y separador de argumentos ("," o ";")
PCFG = {"free": True, "auto": True}       # paréntesis libres como en VS Code, con cierre automático


def dec_sep():
    """Carácter que separa argumentos al escribir: con coma decimal es siempre ';'."""
    return ";" if (DEC["comma"] or DEC["sep"] == ";") else ","


def _dec_items(items):
    """Ítems del editor → ítems con la notación del motor: decimal '.', separador ','."""
    if DEC["comma"]:
        return [("." if x == "," else "," if x == ";" else x) if isinstance(x, str) else x for x in items]
    if ";" in items:
        return [("," if x == ";" else x) if isinstance(x, str) else x for x in items]
    return items


def _dec_text(t):
    """Texto escrito a mano (campos de calculadoras, gráficos…) → notación del motor."""
    if DEC["comma"]:
        return t.replace(",", ".").replace(";", ",")
    if re.fullmatch(r"[-+]?\d+,\d+", t):
        return t.replace(",", ".")
    return t.replace(";", ",")


def _pre_in(s):
    return pre(_dec_text(s))


# ------------------------------------------------ v13: moverse y borrar por términos también en los campos de texto ---
def _term_edge(s, i, d):
    """Posición (en el texto s) del borde del término que hay desde i hacia d (-1 atrás, 1 adelante).
    Término = nombre/número (letras, dígitos, . _), grupo entre paréntesis, o un solo signo. Los espacios se saltean."""
    isw = lambda c: c.isalnum() or c in "._"
    n = len(s)
    if d < 0:
        j = i
        while j > 0 and s[j - 1] == " ":
            j -= 1
        if j == 0:
            return 0
        if s[j - 1] == ")":
            depth = 0
            for k in range(j - 1, -1, -1):
                depth += (s[k] == ")") - (s[k] == "(")
                if depth == 0:
                    return k
            return j - 1
        if isw(s[j - 1]):
            while j > 0 and isw(s[j - 1]):
                j -= 1
            return j
        return j - 1
    j = i
    while j < n and s[j] == " ":
        j += 1
    if j >= n:
        return n
    if s[j] == "(":
        depth = 0
        for k in range(j, n):
            depth += (s[k] == "(") - (s[k] == ")")
            if depth == 0:
                return k + 1
        return j + 1
    if isw(s[j]):
        while j < n and isw(s[j]):
            j += 1
        return j
    return j + 1


def install_entry_qol(root):
    """Atajos de edición para TODOS los campos de texto (calculadoras, Gráficos, Bode, Espectro…): Ctrl+Retroceso / Ctrl+Supr borran un término,
    Ctrl+← / Ctrl+→ saltan de a términos y Ctrl+A selecciona todo."""
    def ok(w):
        return str(w.cget("state")) == "normal"

    def bs(e):
        w = e.widget
        if not ok(w):
            return
        if w.selection_present():
            w.delete("sel.first", "sel.last")
        else:
            i = w.index("insert")
            w.delete(_term_edge(w.get(), i, -1), i)
        return "break"

    def dl(e):
        w = e.widget
        if not ok(w):
            return
        if w.selection_present():
            w.delete("sel.first", "sel.last")
        else:
            i = w.index("insert")
            w.delete(i, _term_edge(w.get(), i, 1))
        return "break"

    def mv(e, d):
        w = e.widget
        w.selection_clear()
        w.icursor(_term_edge(w.get(), w.index("insert"), d))
        return "break"

    def sel_all(e):
        w = e.widget
        w.selection_range(0, "end")
        w.icursor("end")
        return "break"
    root.bind_class("Entry", "<Control-BackSpace>", bs)
    root.bind_class("Entry", "<Control-Delete>", dl)
    for seq, d in (("<Control-Left>", -1), ("<<PrevWord>>", -1), ("<Control-Right>", 1), ("<<NextWord>>", 1)):    # Tk 8.6 ata Ctrl+flechas a eventos virtuales
        root.bind_class("Entry", seq, lambda e, d=d: mv(e, d))
    root.bind_class("Entry", "<Control-a>", sel_all)
    root.bind_class("Entry", "<Control-A>", sel_all)


class Row:
    def __init__(self, parent=None):
        self.items, self.parent = [], parent


class Node:
    def __init__(self, kind, nr=0, **d):
        self.kind, self.d, self.row = kind, d, None
        self.rows = [Row(self) for _ in range(nr)]


NODEDEF = {"sqrt": ("sqrt", 1, {}), "abs": ("abs", 1, {}), "root": ("root", 2, {}), "cbrt": ("root", 2, {}),
           "int": ("int", 2, {}), "dint": ("int", 4, {}), "diff": ("diff", 2, {"n": 1}), "diff2": ("diff", 2, {"n": 2}),
           "sum": ("sum", 4, {"s": "Σ"}), "prod": ("sum", 4, {"s": "Π"}), "lim": ("lim", 3, {})}
FUNCS = set("""sin cos tan asin acos atan sinh cosh tanh asinh acosh atanh cot sec csc ln log log10 log2 exp
nCr nPr fact gcd lcm mod floor ceil sign isprime factorint nextprime re im conj arg atan2 gamma erf
mean median stdev variance expand factor simplify apart trigsimp solve nsolve taylor
Matrix det inv transpose dot cross norm par db dbp undb e12 e24 e48 e96 e192 dft idft fft bin hex oct bitand bitor bitxor shl shr
rand randint pol rec deg rad rnd raices raicesn""".split())
CUSTOM = {}                 # funciones personalizadas: nombre -> (parámetros, expresión)
NAMES = []


def refresh_names():
    global NAMES
    NAMES = sorted(FUNCS | set(NODEDEF) | {"Abs"} | set(CUSTOM), key=len, reverse=True)


refresh_names()
GROUPS = {"paren", "func", "abs", "sqrt", "root", "int", "diff", "sum", "lim"}
MULTI = {"int", "diff", "sum", "lim"}
VERT = {"frac": {(0, "d"): 1, (1, "u"): 0},
        "int": {(0, "u"): 3, (1, "u"): 3, (2, "u"): 0, (3, "d"): 0, (0, "d"): 2, (1, "d"): 2},
        "sum": {(0, "u"): 3, (1, "u"): 3, (2, "u"): 0, (3, "d"): 0, (0, "d"): 2, (1, "d"): 2},
        "lim": {(0, "d"): 1, (1, "u"): 0, (2, "u"): 0}}


def adopt(items, row):
    for it in items:
        if isinstance(it, Node):
            it.row = row


class Editor:
    auto_exit_pow = False

    def __init__(self):
        self.clear()

    def clear(self):
        self.root = Row()
        self.row, self.i = self.root, 0

    # -- inserción básica
    def put(self, it):
        self.row.items.insert(self.i, it)
        if isinstance(it, Node):
            it.row = self.row
        self.i += 1

    def enter(self, nd, k=0):
        self.row, self.i = nd.rows[k], 0

    def atom(self, key):
        self.put(Node("atom", 0, key=key))

    def named(self, name):
        name = {"Abs": "abs"}.get(name, name)
        if name in NODEDEF:
            kind, n, d = NODEDEF[name]
            nd = Node(kind, n, **d)
            k = 0
            if name == "cbrt":
                nd.rows[0].items, k = ["3"], 1
            self.put(nd)
            self.enter(nd, k)
        else:
            nd = Node("func", 1, name=name)
            self.put(nd)
            self.enter(nd)

    def pow_(self, content=None):
        nd = Node("pow", 1)
        if content:
            nd.rows[0].items = list(content)
        self.put(nd)
        if content is None:
            self.enter(nd)

    @staticmethod
    def operand(it):
        return isinstance(it, Node) or it.isalnum() or it in ".!%" or (it == "," and DEC["comma"])

    @staticmethod
    def _group_start(its, p):
        """its[p] es ')': índice del '(' que lo abre (o p si no tiene par)."""
        d = 0
        for k in range(p, -1, -1):
            if its[k] == ")":
                d += 1
            elif its[k] == "(":
                d -= 1
                if d == 0:
                    return k
        return p

    @staticmethod
    def _group_end(its, p):
        """its[p] es '(': índice siguiente al ')' que lo cierra (o p + 1 si no tiene par)."""
        d = 0
        for k in range(p, len(its)):
            if its[k] == "(":
                d += 1
            elif its[k] == ")":
                d -= 1
                if d == 0:
                    return k + 1
        return p + 1

    def frac(self):
        r, j = self.row, self.i
        while j > 0:
            it = r.items[j - 1]
            if PCFG["free"] and it == ")":
                k = self._group_start(r.items, j - 1)
                if k == j - 1:
                    break
                j = k
            elif self.operand(it):
                j -= 1
            else:
                break
        num = r.items[j:self.i]
        del r.items[j:self.i]
        self.i = j
        nd = Node("frac", 2)
        nd.rows[0].items = num
        adopt(num, nd.rows[0])
        self.put(nd)
        self.enter(nd, 1 if num else 0)

    # -- teclado
    def type(self, ch):
        n_ = self.row.parent
        if self.auto_exit_pow and ch in "+-*×÷" and n_ is not None and n_.kind == "pow" and self.row.items:
            self.leave(1)
        if DEC["comma"] and ch in ".,":              # con coma decimal, la coma y el punto del teclado escriben la coma decimal
            self.put(",")
            return
        if ch == ";":
            ch = ","                                  # ';' siempre separa argumentos
        if ch == "(":
            self.lparen()
        elif ch == ")":
            self.rparen()
        elif ch == ",":
            self.comma()
        elif ch == "/":
            self.frac()
        elif ch == "^":
            self.pow_()
        elif ch == "|":
            if self.row.parent is not None and self.row.parent.kind == "abs":
                self.rparen()
            else:
                self.named("abs")
        elif ch == "∞":
            self.atom("inf")
        elif ch == ">" and self.i and self.row.items[self.i - 1] == "-":
            self.row.items[self.i - 1] = "→"
        else:
            self.put(ch)
            it = self.row.items
            if ch == "i" and self.i >= 2 and it[self.i - 2] == "p" and \
                    (self.i < 3 or not (isinstance(it[self.i - 3], str) and it[self.i - 3].isalpha())):
                del it[self.i - 2:self.i]
                self.i -= 2
                self.atom("pi")
            else:
                al = lambda x: isinstance(x, str) and x.isalpha()
                if ch == "o" and self.i >= 2 and it[self.i - 2] == "o" and not (self.i >= 3 and al(it[self.i - 3])):
                    del it[self.i - 2:self.i]                  # oo → ∞
                    self.i -= 2
                    self.atom("inf")
                elif ch == "f" and self.i >= 3 and it[self.i - 3:self.i - 1] == ["i", "n"] and not (self.i >= 4 and al(it[self.i - 4])):
                    del it[self.i - 3:self.i]                  # inf → ∞
                    self.i -= 3
                    self.atom("inf")

    def lparen(self):
        r, j = self.row, self.i
        while j > 0 and isinstance(r.items[j - 1], str) and r.items[j - 1].isalnum():
            j -= 1
        t = "".join(r.items[j:self.i])
        for nm in NAMES:
            if t.endswith(nm):
                before = t[:len(t) - len(nm)]
                if nm in ("re", "im") and before and before[-1].isalpha():
                    continue
                del r.items[self.i - len(nm):self.i]
                self.i -= len(nm)
                return self.named(nm)
        if PCFG["free"]:                              # paréntesis libre: un carácter más, se puede abrir y cerrar donde sea
            nxt = r.items[self.i] if self.i < len(r.items) else None
            self.put("(")
            if PCFG["auto"] and (nxt is None or (isinstance(nxt, str) and nxt in ")+-*×÷/=,;^|→")):
                self.put(")")
                self.i -= 1                           # el cursor queda entre los dos
            return
        nd = Node("paren", 1)
        self.put(nd)
        self.enter(nd)

    def rparen(self):
        r = self.row
        if PCFG["free"]:
            its = r.items
            antes = its[:self.i]
            depth = antes.count("(") - antes.count(")")
            sobra = its.count("(") - its.count(")")
            if depth > 0 and self.i < len(its) and its[self.i] == ")" and sobra <= 0:
                self.i += 1                           # pisa el ')' que ya estaba (cierre automático)
                return True
            if depth > 0 or r.parent is None:
                self.put(")")                         # se puede cerrar aunque no haya con qué (se marca al calcular)
                return True
        while r.parent is not None:
            n = r.parent
            if n.kind in GROUPS:
                self.row, self.i = n.row, n.row.items.index(n) + 1
                return True
            r = n.row
        return False

    def comma(self):
        n = self.row.parent
        if n is not None and n.kind in MULTI and self.row is not n.rows[-1]:
            self.leave(1)
        else:
            self.put(dec_sep())

    # -- navegación
    def leave(self, d):
        r = self.row
        n = r.parent
        if n is None:
            return
        k = n.rows.index(r)
        if d > 0:
            if k + 1 < len(n.rows):
                self.row, self.i = n.rows[k + 1], 0
            else:
                self.row, self.i = n.row, n.row.items.index(n) + 1
        else:
            if k > 0:
                self.row = n.rows[k - 1]
                self.i = len(self.row.items)
            else:
                self.row, self.i = n.row, n.row.items.index(n)

    def right(self):
        r = self.row
        if self.i < len(r.items):
            it = r.items[self.i]
            if isinstance(it, Node) and it.rows:
                self.row, self.i = it.rows[0], 0
            else:
                self.i += 1
        else:
            self.leave(1)

    def left(self):
        r = self.row
        if self.i > 0:
            it = r.items[self.i - 1]
            if isinstance(it, Node) and it.rows:
                self.row = it.rows[-1]
                self.i = len(self.row.items)
            else:
                self.i -= 1
        else:
            self.leave(-1)

    def vert(self, d):
        r = self.row
        while r.parent is not None:
            n = r.parent
            t = VERT.get(n.kind, {}).get((n.rows.index(r), d))
            if t is not None and t < len(n.rows):
                self.row = n.rows[t]
                self.i = min(self.i, len(self.row.items))
                return True
            r = n.row
        return False

    def home(self):
        self.row, self.i = self.root, 0

    def end(self):
        self.row, self.i = self.root, len(self.root.items)

    def back(self):
        r, i = self.row, self.i
        if PCFG["free"] and 0 < i < len(r.items) and r.items[i - 1] == "(" and r.items[i] == ")" \
                and r.items.count("(") == r.items.count(")"):
            del r.items[i - 1:i + 1]                  # "(|)" → borra el par entero, como VS Code
            self.i -= 1
            return
        if i > 0:
            it = r.items[i - 1]
            if isinstance(it, Node) and it.rows and any(x.items for x in it.rows):
                self.row = it.rows[-1]
                self.i = len(self.row.items)
            else:
                del r.items[i - 1]
                self.i -= 1
        elif r.parent is not None:
            n = r.parent
            if all(not x.items for x in n.rows):
                pr = n.row
                j = pr.items.index(n)
                del pr.items[j]
                self.row, self.i = pr, j
            else:
                self.leave(-1)

    def del_term(self, d):
        """Ctrl+Retroceso (d = -1) / Ctrl+Supr (d = 1): borra un término entero: número, nombre, grupo entre paréntesis, fracción…"""
        r, i = self.row, self.i
        its = r.items
        isw = lambda x: isinstance(x, str) and (x.isalnum() or x == "." or (x == "," and DEC["comma"]))
        if d < 0:
            if i == 0:
                return self.back()
            it = its[i - 1]
            j = i - 1
            if it == ")":
                j = self._group_start(its, i - 1)
            elif isw(it):
                while j > 0 and isw(its[j - 1]):
                    j -= 1
            del its[j:i]
            self.i = j
        else:
            if i >= len(its):
                return
            it = its[i]
            k = i + 1
            if it == "(":
                k = self._group_end(its, i)
            elif isw(it):
                while k < len(its) and isw(its[k]):
                    k += 1
            del its[i:k]

    def jump_term(self, d):
        """Ctrl+← (d = -1) / Ctrl+→ (d = 1): salta un término entero (número, nombre, grupo entre paréntesis, fracción…) sin entrar en él."""
        r, i = self.row, self.i
        its = r.items
        isw = lambda x: isinstance(x, str) and (x.isalnum() or x == "." or (x == "," and DEC["comma"]))
        if d < 0:
            if i == 0:
                return self.leave(-1)
            it = its[i - 1]
            j = i - 1
            if it == ")":
                j = self._group_start(its, i - 1)
            elif isw(it):
                while j > 0 and isw(its[j - 1]):
                    j -= 1
            self.i = j
        else:
            if i >= len(its):
                return self.leave(1)
            it = its[i]
            k = i + 1
            if it == "(":
                k = self._group_end(its, i)
            elif isw(it):
                while k < len(its) and isw(its[k]):
                    k += 1
            self.i = k

    def in_solve(self):
        n = self.row.parent
        return n is not None and n.kind == "func" and n.d.get("name") == "solve"


# ------------------------------------------------- de modelo a expresión ---
RKM = {"p": Fraction(1, 10**12), "n": Fraction(1, 10**9), "u": Fraction(1, 10**6), "µ": Fraction(1, 10**6),
       "m": Fraction(1, 1000), "R": Fraction(1), "k": Fraction(1000), "M": Fraction(10**6),
       "G": Fraction(10**9), "T": Fraction(10**12)}


_NOSUF = []


def split_letters(run):
    out, i = [], 0
    while i < len(run):
        for tk_ in ("infty", "inf", "oo", "Ans", "pi"):
            if run.startswith(tk_, i):
                out.append(tk_)
                i += len(tk_)
                break
        else:
            out.append(run[i])
            i += 1
    return "*".join(out)


def row_str(row):
    s = _row_str0(row)
    d = s.count("(") - s.count(")")
    return s + ")" * d if d > 0 else s     # los paréntesis que faltan se cierran solos


def _row_str0(row):
    items, out, i = _dec_items(row.items), [], 0
    while i < len(items):
        it = items[i]
        if isinstance(it, Node):
            out.append(node_str(it))
            i += 1
            continue
        if it.isdigit() and not (i and isinstance(items[i - 1], str) and (items[i - 1].isalnum() or items[i - 1] == ".")):
            j = i
            while j < len(items) and isinstance(items[j], str):
                j += 1
            txt = "".join(items[i:j])
            m = re.match(r"(\d+)([pnuµmkMGTR])(\d+)(?![A-Za-z\d])", txt)
            if m:                                   # código RKM: 4k23 -> 4230
                v = Fraction(f"{m.group(1)}.{m.group(3)}") * RKM[m.group(2)]
            else:                                   # sufijo: 10k -> 10000 (no M: es la memoria M)
                m = re.match(r"(\d+(?:\.\d+)?)([pnuµkGT])(?![A-Za-z\d(])", txt)
                v = Fraction(m.group(1)) * RKM[m.group(2)] if m and m.group(2) not in _NOSUF else None
            if v is not None:
                out.append(f"({v.numerator}/{v.denominator})")
                i += m.end()
                continue
        if it.isalpha():
            if UVARS:
                k = i
                while k < len(items) and isinstance(items[k], str) and items[k].isalnum():
                    k += 1
                txt = "".join(items[i:k])
                nm = next((n for n in sorted(UVARS, key=len, reverse=True) if txt.startswith(n)), None)
                if nm:
                    out.append(nm)
                    i += len(nm)
                    continue
            j = i
            while j < len(items) and isinstance(items[j], str) and items[j].isalpha():
                j += 1
            out.append(split_letters("".join(items[i:j])))
            if j < len(items) and isinstance(items[j], str) and items[j].isdigit():
                out.append("*")
            i = j
            continue
        out.append(it)
        i += 1
    return "".join(out)


def node_str(n):
    k = n.kind
    if k in ("int", "diff", "sum", "lim"):
        var = row_str(n.rows[1])
        _NOSUF.append(var)
        try:
            R = [row_str(r) for r in n.rows]
        finally:
            _NOSUF.pop()
    else:
        R = [row_str(r) for r in n.rows]
    if k == "atom":
        return "K_" + n.d["key"]
    if k == "frac":
        return f"(({R[0]})/({R[1]}))"
    if k == "pow":
        return f"**({R[0]})"
    if k == "sqrt":
        return f"sqrt({R[0]})"
    if k == "root":
        return f"root({R[1]},{R[0]})"
    if k == "paren":
        return f"({R[0]})"
    if k == "abs":
        return f"Abs({R[0]})"
    if k == "func":
        a = R[0]
        if n.d["name"] == "solve":
            parts, depth, cur = [], 0, ""
            for ch in a:
                depth += ch in "([" ; depth -= ch in ")]"
                if ch == "," and depth == 0:
                    parts.append(cur)
                    cur = ""
                else:
                    cur += ch
            parts.append(cur)
            if "=" in parts[0]:
                l, r = parts[0].split("=", 1)
                parts[0] = f"Eq({l},{r})"
            a = ",".join(parts)
        return f"{n.d['name']}({a})"
    if k == "int":
        return f"integrate({','.join(R)})"
    if k == "diff":
        return f"diff({R[0]},{R[1]}{',2' if n.d['n'] == 2 else ''})"
    if k == "sum":
        return f"{'sigma' if n.d['s'] == 'Σ' else 'prodf'}({','.join(R)})"
    if k == "lim":
        return f"limit({','.join(R)})"
    return ""


def pre(s):
    for a, b in [("×", "*"), ("÷", "/"), ("−", "-"), ("π", "pi"), ("√", "sqrt"), ("Ans", "ANSV"),
                 ("→", "->"), ("%", "*(1/100)"), ("∞", "oo")]:
        s = s.replace(a, b)
    return s


# ---------------------------------------------------------------- motor ---
E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2, 10.0]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6,
       6.2, 6.8, 7.5, 8.2, 9.1, 10.0]


def eseries(x, vals):
    x = abs(float(x))
    dec = 10 ** math.floor(math.log10(x))
    m = x / dec
    return sp.Float(min(list(vals) + [10.0], key=lambda v: abs(math.log(v / m))) * dec)


def make_env(deg, mem, ans):
    conv = (lambda a: a * sp.pi / 180) if deg else (lambda a: a)
    inv = (lambda r: r * 180 / sp.pi) if deg else (lambda r: r)
    I_ = lambda x: int(x)
    d = dict(
        sin=lambda a: sp.sin(conv(a)), cos=lambda a: sp.cos(conv(a)), tan=lambda a: sp.tan(conv(a)),
        cot=lambda a: sp.cot(conv(a)), sec=lambda a: sp.sec(conv(a)), csc=lambda a: sp.csc(conv(a)),
        asin=lambda a: inv(sp.asin(a)), acos=lambda a: inv(sp.acos(a)), atan=lambda a: inv(sp.atan(a)),
        atan2=lambda y, x: inv(sp.atan2(y, x)),
        sinh=sp.sinh, cosh=sp.cosh, tanh=sp.tanh, asinh=sp.asinh, acosh=sp.acosh, atanh=sp.atanh,
        ln=sp.log, log=sp.log, log10=lambda a: sp.log(a, 10), log2=lambda a: sp.log(a, 2), exp=sp.exp,
        sqrt=sp.sqrt, cbrt=sp.cbrt, root=sp.root, Abs=sp.Abs, sign=sp.sign,
        nCr=sp.binomial, nPr=lambda n, r: sp.factorial(n) / sp.factorial(n - r), fact=sp.factorial,
        gcd=sp.gcd, lcm=sp.lcm, mod=sp.Mod, floor=sp.floor, ceil=sp.ceiling, rnd=lambda x, n=0: sp.Float(round(float(x), I_(n))),
        isprime=lambda n: sp.Symbol("Sí" if sp.isprime(n) else "No"), factorint=lambda n: sp.Mul(*[sp.Pow(sp.Integer(p), e, evaluate=False) for p, e in sorted(sp.factorint(n).items())], evaluate=False),
        nextprime=sp.nextprime, re=sp.re, im=sp.im, conj=sp.conjugate, arg=lambda z: inv(sp.arg(z)),
        gamma=sp.gamma, erf=sp.erf,
        mean=lambda *a: sp.Add(*a) / len(a),
        median=lambda *a: (lambda s: s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2)(sorted(a, key=float)),
        variance=lambda *a: sum((x - sp.Add(*a) / len(a)) ** 2 for x in a) / (len(a) - 1),
        stdev=lambda *a: sp.sqrt(sum((x - sp.Add(*a) / len(a)) ** 2 for x in a) / (len(a) - 1)),
        expand=sp.expand, factor=sp.factor, simplify=sp.simplify, apart=sp.apart, trigsimp=sp.trigsimp,
        solve=sp.solve, nsolve=sp.nsolve, Eq=sp.Eq, taylor=lambda f, v, a, n: sp.series(f, v, a, I_(n) + 1).removeO(),
        Matrix=sp.Matrix, det=lambda M: M.det(), inv=lambda M: M.inv(), transpose=lambda M: M.T,
        dot=lambda a, b: a.dot(b), cross=lambda a, b: a.cross(b), norm=lambda a: a.norm(),
        par=lambda *a: 1 / sum(1 / x for x in a), db=lambda x: 20 * sp.log(x, 10), dbp=lambda x: 10 * sp.log(x, 10),
        undb=lambda x: sp.Integer(10) ** (x / 20), e12=lambda x: eseries(x, E12), e24=lambda x: eseries(x, E24),
        bin=lambda n: sp.Symbol(format(I_(n), "b")), hex=lambda n: sp.Symbol(format(I_(n), "X")), oct=lambda n: sp.Symbol(format(I_(n), "o")),
        bitand=lambda a, b: sp.Integer(I_(a) & I_(b)), bitor=lambda a, b: sp.Integer(I_(a) | I_(b)),
        bitxor=lambda a, b: sp.Integer(I_(a) ^ I_(b)), shl=lambda a, b: sp.Integer(I_(a) << I_(b)), shr=lambda a, b: sp.Integer(I_(a) >> I_(b)),
        rand=lambda: sp.Float(random.random(), 10), randint=lambda a, b: sp.Integer(random.randint(I_(a), I_(b))),
        pol=lambda x, y: sp.Tuple(sp.sqrt(x ** 2 + y ** 2), inv(sp.atan2(y, x))),
        rec=lambda r, t: sp.Tuple(r * sp.cos(conv(t)), r * sp.sin(conv(t))),
        deg=lambda x: x * 180 / sp.pi, rad=lambda x: x * sp.pi / 180,
        diff=sp.diff, limit=sp.limit,
        integrate=lambda f, v, a=None, b=None: sp.integrate(f, v) if a is None else sp.integrate(f, (v, a, b)),
        sigma=lambda f, k, a, b: sp.summation(f, (k, a, b)), prodf=lambda f, k, a, b: sp.product(f, (k, a, b)),
        e=sp.E, ANSV=ans)
    d.update(raices=lambda *a: poly_roots(a, False), raicesn=lambda *a: poly_roots(a, True), oo=sp.oo, inf=sp.oo, infty=sp.oo)
    d.update(CONST_ENV)
    d.update(fact=_sfact, factorial=_sfact)
    d.update(e48=lambda x: eseries(x, E48), e96=lambda x: eseries(x, E96), e192=lambda x: eseries(x, E192), dft=dft_fn, idft=idft_fn, fft=dft_fn)
    d.update(mem)
    for c in string.ascii_letters:
        d.setdefault(c, sp.Symbol(c))
    for nm, (ps, tx) in CUSTOM.items():
        d[nm] = mkfun(ps, tx, d)
    return d


def mkfun(params, text, env):
    def f(*args):
        loc = dict(env)
        loc.update(dict(zip(params, args)))
        t = rkm_text(pre(text))
        t += ")" * max(0, t.count("(") - t.count(")"))
        return parse_expr(t, local_dict=loc, transformations=TRANS)
    return f


def poly_roots(a, numeric=False):
    """Raíces de un polinomio de cualquier grado. raices(x^3-6x^2+11x-6) o raices(1,-6,11,-6)."""
    if len(a) == 1 and isinstance(a[0], sp.Basic) and a[0].free_symbols:
        e = sp.expand(a[0])
        v = X if X in e.free_symbols else sorted(e.free_symbols, key=str)[0]
        p = sp.Poly(e, v)
    else:
        cs = [sp.nsimplify(c, rational=True) if isinstance(c, sp.Float) else c for c in a]
        p = sp.Poly(cs, X)
    n = p.degree()
    if n < 1:
        raise ValueError("grado 0")
    key = lambda z: (round(float(sp.re(sp.N(z))), 9), float(sp.im(sp.N(z))))
    if not numeric:
        ex = sp.roots(p, multiple=True)
        if len(ex) == n and all(sp.count_ops(r) <= 40 for r in ex):
            return sorted(ex, key=key)
    return sorted([sp.N(r, 15) for r in p.nroots(n=15, maxsteps=500)], key=key)


def ser(row):
    return [it if isinstance(it, str) else {"k": it.kind, "d": it.d, "r": [ser(r) for r in it.rows]} for it in row.items]


def deser(lst, parent=None):
    row = Row(parent)
    for it in lst:
        if isinstance(it, str):
            row.items.append(it)
        else:
            nd = Node(it["k"], 0, **it["d"])
            nd.rows = [deser(r, nd) for r in it["r"]]
            nd.row = row
            row.items.append(nd)
    return row


def evaluate(s, deg, mem, ans):
    """s: cadena ya pasada por pre(). Devuelve (resultado, variable_guardada|None)."""
    var = None
    if "->" in s:
        s, var = s.rsplit("->", 1)
        var = var.strip().replace("*", "")
        if var not in mem and not valid_uvar(var):
            raise ValueError("variable")
    s = s + ")" * max(0, s.count("(") - s.count(")"))
    res = parse_expr(s, local_dict=make_env(deg, mem, ans), transformations=TRANS)
    if isinstance(res, sp.Basic) and res.free_symbols and sp.count_ops(res) < 200:
        res = sp.simplify(res)
    return res, var


def ltx(e):
    return sp.latex(e, inv_trig_style="power").replace("\\limits", "")


def valid_math(l):
    try:
        MathTextParser("path").parse(f"${l}$")
        return True
    except Exception:
        return False


# ------------------------------------------------------------ calculadoras ---
SI = [(1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")]
SI_IN = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}


def eng(x, unit="", dig=4):
    """Notación de ingeniería: 4700 -> '4.7 kΩ'."""
    if x is None:
        return "—"
    if isinstance(x, str):
        return x
    if x == 0 or not math.isfinite(x):
        return f"{x:g} {unit}".strip()
    a = abs(x)
    f, p = 1e-15, "f"
    for ff, pp in SI:
        if a >= ff * 0.9999:
            f, p = ff, pp
            break
    return f"{x / f:.{dig}g} {p}{unit}".strip()


class Plain(float):
    """Número que se muestra sin prefijo SI ni unidad (equivalencias de un conversor)."""


OUT_FMTS = ["Auto", "Normal", "Científica", "Técnica", "Prefijo SI"]
SI_PREF = {12: "T", 9: "G", 6: "M", 3: "k", 0: "", -3: "m", -6: "µ", -9: "n", -12: "p", -15: "f"}


def _trim(s):
    return s.rstrip("0").rstrip(".") if "." in s else s


def fmt_value(x, mode="Auto", d=10, unit="", dec_sep=".", thou=False):
    """Formatea un número real. Devuelve (latex, texto).
    Auto: lo que decida Python; Normal: decimal sin exponente; Científica: a·10^n con 1 ≤ |a| < 10;
    Técnica (ingeniería): exponente múltiplo de 3; Prefijo SI: 4.7 k, 220 µ, ..."""
    if x is None or isinstance(x, bool) or not math.isfinite(x):
        s = str(x)
        return s, s
    x = float(x)

    def seps(s):
        if "." in s:
            ip, fp = s.split(".")
        else:
            ip, fp = s, ""
        sign = ""
        if ip.startswith("-"):
            sign, ip = "-", ip[1:]
        if thou and ip.isdigit() and len(ip) > 3:
            ip = f"{int(ip):,}".replace(",", " ")
        return sign + ip, fp

    def join(s, latex):
        ip, fp = seps(s)
        dot = ("{,}" if latex else ",") if dec_sep == "," else "."
        sp_ = "\\," if latex else ""
        ip = ip.replace(" ", sp_ if latex else " ")
        return ip + (dot + fp if fp else "")

    def result(m, e, si=False):
        mp, ml = join(m, False), join(m, True)
        if si and e in SI_PREF:
            p = SI_PREF[e]
            return ml + (f"\\,\\mathrm{{{p}}}" if p else ""), (mp + (" " + p if p else "")) + (unit and (("" if p else " ") + unit) or "")
        if e == 0:
            return ml, mp + (" " + unit if unit else "")
        return ml + f"\\cdot 10^{{{e}}}", mp + f"×10^{e}" + (" " + unit if unit else "")

    if x == 0:
        return result("0", 0)
    e10 = math.floor(math.log10(abs(x)))
    if mode == "Auto":
        s = f"{x:.{d}g}"
        if "e" in s:
            m, e = s.split("e")
            return result(_trim(m), int(e))
        return result(s, 0)
    if mode == "Normal" and abs(e10) <= 25:
        s = _trim(f"{x:.{max(0, d - 1 - e10)}f}")
        return result(s, 0)
    step = 1 if mode == "Científica" else 3
    for _ in range(2):
        e = e10 if step == 1 else 3 * (e10 // 3)
        nb = e10 - e + 1
        m = _trim(f"{x / 10 ** e:.{max(0, d - nb)}f}")
        if abs(float(m)) >= 10 ** nb:           # 9.9999 → 10.000: pasar a la década siguiente
            e10 += 1
            continue
        break
    return result(m, e, si=(mode == "Prefijo SI"))


def rkm_text(s):
    """Convierte 4k7 -> 4700, 10k -> 10000, 2.2u -> 2.2e-6 en texto plano (campos de las calculadoras)."""
    def two(m):
        v = Fraction(f"{m.group(1)}.{m.group(3)}") * Fraction(SI_IN.get(m.group(2), 1) if m.group(2) != "R" else 1).limit_denominator(10**13)
        return f"({v.numerator}/{v.denominator})"

    def one(m):
        v = Fraction(m.group(1)) * Fraction(SI_IN[m.group(2)]).limit_denominator(10**13)
        return f"({v.numerator}/{v.denominator})"
    s = re.sub(r"(?<![\w.])(\d+)([pnuµmkMGTR])(\d+)(?![A-Za-z\d])", two, s)
    return re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)([pnuµmkMGT])(?![A-Za-z\d(])", one, s)


def to_float(text, deg=True, mem=None, ans=0):
    t = _dec_text(text.strip())
    if not t:
        raise ValueError("campo vacío")
    t = rkm_text(pre(t))
    t = t + ")" * max(0, t.count("(") - t.count(")"))
    v = parse_expr(t, local_dict=make_env(deg, mem or {v: sp.Integer(0) for v in VARS}, sp.sympify(ans)), transformations=TRANS)
    return float(sp.N(v))


CALCS = []


def calc(cat, name, desc, fields):
    def deco(fn):
        CALCS.append(dict(cat=cat, name=name, desc=desc, fields=fields, fn=fn))
        return fn
    return deco


def N_(k, l, d, u=""):
    return (k, l, d, u, "n")


def O_(k, l, d="", u=""):
    return (k, l, d, u, "o")


def C_(k, l, opts, d=None):
    return (k, l, d or opts[0], "", "c:" + "|".join(opts))


def T_(k, l, d):
    return (k, l, d, "", "t")


def row(label, val, unit=""):
    return (label, val, unit)


def nums(text):
    return [to_float(p) for p in re.split(r"[;,\s]+", text.strip()) if p]


E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]
E96 = [1.00, 1.02, 1.05, 1.07, 1.10, 1.13, 1.15, 1.18, 1.21, 1.24, 1.27, 1.30, 1.33, 1.37, 1.40, 1.43, 1.47, 1.50, 1.54, 1.58,
       1.62, 1.65, 1.69, 1.74, 1.78, 1.82, 1.87, 1.91, 1.96, 2.00, 2.05, 2.10, 2.15, 2.21, 2.26, 2.32, 2.37, 2.43, 2.49, 2.55,
       2.61, 2.67, 2.74, 2.80, 2.87, 2.94, 3.01, 3.09, 3.16, 3.24, 3.32, 3.40, 3.48, 3.57, 3.65, 3.74, 3.83, 3.92, 4.02, 4.12,
       4.22, 4.32, 4.42, 4.53, 4.64, 4.75, 4.87, 4.99, 5.11, 5.23, 5.36, 5.49, 5.62, 5.76, 5.90, 6.04, 6.19, 6.34, 6.49, 6.65,
       6.81, 6.98, 7.15, 7.32, 7.50, 7.68, 7.87, 8.06, 8.25, 8.45, 8.66, 8.87, 9.09, 9.31, 9.53, 9.76]
SERIES = {"E12": E12, "E24": E24, "E96": E96}


_nums0 = nums


def nums(text):
    if DEC["comma"]:
        return [to_float(p) for p in re.split(r"[;\s]+", text.strip()) if p]
    return _nums0(text.replace(";", ","))


def nearest(x, ser="E24"):
    vals = SERIES[ser] + [10.0]
    dec = 10 ** math.floor(math.log10(abs(x)))
    m = x / dec
    return min(vals, key=lambda v: abs(math.log(v / m))) * dec


# ---- Electrónica
@calc("Electrónica", "Ley de Ohm y potencia", "Completá exactamente DOS de los cuatro valores; se calculan los otros dos.",
      [O_("V", "Tensión V", "12", "V"), O_("I", "Corriente I", "", "A"), O_("R", "Resistencia R", "1k", "Ω"), O_("P", "Potencia P", "", "W")])
def _ohm(v):
    V, I, R, P = v["V"], v["I"], v["R"], v["P"]
    g = {k for k in "VIRP" if v[k] is not None}
    if len(g) != 2:
        raise ValueError("Completá exactamente dos valores.")
    if g == {"V", "I"}: R, P = V / I, V * I
    elif g == {"V", "R"}: I, P = V / R, V * V / R
    elif g == {"V", "P"}: I, R = P / V, V * V / P
    elif g == {"I", "R"}: V, P = I * R, I * I * R
    elif g == {"I", "P"}: V, R = P / I, P / (I * I)
    else: V, I = math.sqrt(P * R), math.sqrt(P / R)
    return [row("Tensión", V, "V"), row("Corriente", I, "A"), row("Resistencia", R, "Ω"), row("Potencia", P, "W")]


@calc("Electrónica", "Divisor resistivo", "Vout = Vin·R2/(R1+R2); con carga opcional en paralelo con R2.",
      [N_("vin", "Vin", "12", "V"), N_("r1", "R1", "10k", "Ω"), N_("r2", "R2", "4k7", "Ω"), O_("rl", "R carga (opcional)", "", "Ω")])
def _div(v):
    r2 = v["r2"] if v["rl"] is None else v["r2"] * v["rl"] / (v["r2"] + v["rl"])
    vo = v["vin"] * r2 / (v["r1"] + r2)
    i = v["vin"] / (v["r1"] + r2)
    return [row("Vout", vo, "V"), row("Relación Vout/Vin", vo / v["vin"]), row("Corriente del divisor", i, "A"),
            row("Potencia en R1", i * i * v["r1"], "W"), row("Potencia en R2", vo * vo / v["r2"], "W"),
            row("Impedancia de salida", v["r1"] * r2 / (v["r1"] + r2), "Ω")]


@calc("Electrónica", "Resistencias en serie y paralelo", "Lista de valores separados por coma o espacio (acepta 4k7, 10k, 2M2...).",
      [T_("vals", "Valores", "1k, 2k2, 4k7")])
def _sp(v):
    r = nums(v["vals"])
    return [row("Serie", sum(r), "Ω"), row("Paralelo", 1 / sum(1 / x for x in r), "Ω"), row("Cantidad", float(len(r)))]


@calc("Electrónica", "Resistor para LED", "R = (Vs − Vf)/If, con el valor normalizado más cercano.",
      [N_("vs", "Tensión de fuente", "5", "V"), N_("vf", "Vf del LED", "2", "V"), N_("i", "Corriente deseada", "20m", "A"),
       C_("ser", "Serie", ["E24", "E12", "E48", "E96", "E192"])])
def _led(v):
    r = (v["vs"] - v["vf"]) / v["i"]
    rn = nearest(r, v["ser"])
    i = (v["vs"] - v["vf"]) / rn
    return [row("R exacta", r, "Ω"), row(f"R normalizada {v['ser']}", rn, "Ω"), row("Corriente real", i, "A"),
            row("Potencia en R", i * i * rn, "W"), row("Potencia total", v["vs"] * i, "W")]


@calc("Electrónica", "Valor normalizado más cercano (E12/E24/E96)", "Busca el valor de la serie más cercano y los vecinos.",
      [N_("x", "Valor", "4.8k"), C_("ser", "Serie", ["E24", "E12", "E6", "E3", "E48", "E96", "E192"])])
def _ser(v):
    x, vals = v["x"], SERIES[v["ser"]] + [10.0]
    dec = 10 ** math.floor(math.log10(abs(x)))
    below = max([c for c in vals if c * dec <= x * 1.0000001] or [vals[0]]) * dec
    above = min([c for c in vals if c * dec >= x * 0.9999999] or [10.0]) * dec
    n = nearest(x, v["ser"])
    return [row("Más cercano", n), row("Error", (n - x) / x * 100, "%"), row("Inferior", below), row("Superior", above)]


COL = ["Negro", "Marrón", "Rojo", "Naranja", "Amarillo", "Verde", "Azul", "Violeta", "Gris", "Blanco"]
MULT = {**{c: 10.0 ** i for i, c in enumerate(COL)}, "Oro": 0.1, "Plata": 0.01}
TOL = {"Marrón": 1, "Rojo": 2, "Verde": 0.5, "Azul": 0.25, "Violeta": 0.1, "Gris": 0.05, "Oro": 5, "Plata": 10, "Ninguno": 20}


@calc("Electrónica", "Código de colores → valor", "Decodifica resistencias de 4 o 5 bandas.",
      [C_("n", "Bandas", ["4", "5"]), C_("b1", "Banda 1", COL, "Marrón"), C_("b2", "Banda 2", COL, "Negro"),
       C_("b3", "Banda 3 (solo 5 bandas)", COL, "Negro"), C_("m", "Multiplicador", COL + ["Oro", "Plata"], "Rojo"),
       C_("t", "Tolerancia", list(TOL), "Oro")])
def _col(v):
    d = [COL.index(v["b1"]), COL.index(v["b2"])] + ([COL.index(v["b3"])] if v["n"] == "5" else [])
    val = int("".join(map(str, d))) * MULT[v["m"]]
    t = TOL[v["t"]]
    return [row("Valor", val, "Ω"), row("Tolerancia", float(t), "%"), row("Rango", f"{eng(val * (1 - t / 100), 'Ω')} … {eng(val * (1 + t / 100), 'Ω')}"),
            row("Bandas", Swatches([v["b1"], v["b2"]] + ([v["b3"]] if v["n"] == "5" else []) + [v["m"], v["t"]]))]


@calc("Electrónica", "Valor → código de colores", "Resistencia de 4 bandas (2 dígitos significativos).",
      [N_("x", "Valor", "4k7", "Ω"), C_("t", "Tolerancia", list(TOL), "Oro")])
def _col2(v):
    x = v["x"]
    e = math.floor(math.log10(x)) - 1
    dig = round(x / 10 ** e)
    if dig >= 100:
        dig, e = dig // 10, e + 1
    names = {-1: "Oro", -2: "Plata"}
    m = COL[e] if 0 <= e <= 9 else names.get(e)
    if m is None:
        raise ValueError("Valor fuera de rango para 4 bandas.")
    return [row("Bandas", Swatches([COL[dig // 10], COL[dig % 10], m, v["t"]]))]


@calc("Electrónica", "555 astable", "Oscilador libre: f = 1.44 / ((R1 + 2·R2)·C).",
      [N_("r1", "R1", "1k", "Ω"), N_("r2", "R2", "10k", "Ω"), N_("c", "C", "100n", "F")])
def _555a(v):
    r1, r2, c = v["r1"], v["r2"], v["c"]
    th, tl = 0.693 * (r1 + r2) * c, 0.693 * r2 * c
    return [row("Frecuencia", 1.44 / ((r1 + 2 * r2) * c), "Hz"), row("Período", th + tl, "s"), row("Tiempo en alto", th, "s"),
            row("Tiempo en bajo", tl, "s"), row("Ciclo de trabajo", (r1 + r2) / (r1 + 2 * r2) * 100, "%")]


@calc("Electrónica", "555 monoestable", "Pulso de salida: T = 1.1·R·C.", [N_("r", "R", "100k", "Ω"), N_("c", "C", "10u", "F")])
def _555m(v):
    return [row("Duración del pulso", 1.1 * v["r"] * v["c"], "s")]


@calc("Electrónica", "555 astable — diseño", "Dada f, ciclo de trabajo y C, calcula R1 y R2.",
      [N_("f", "Frecuencia", "1k", "Hz"), N_("d", "Ciclo de trabajo", "60", "%"), N_("c", "C", "100n", "F"),
       C_("t", "Topología", ["Estándar (D > 50%)", "Con diodo (cualquier D)"])])
def _555d(v):
    T, d = 1 / v["f"], v["d"] / 100
    if v["t"].startswith("Est"):
        if d <= 0.5:
            raise ValueError("Con la topología estándar el ciclo de trabajo debe ser > 50%.")
        r2 = T * (1 - d) / (0.693 * v["c"])
        r1 = T / (0.693 * v["c"]) - 2 * r2
    else:
        r1, r2 = d * T / (0.693 * v["c"]), (1 - d) * T / (0.693 * v["c"])
    return [row("R1", r1, "Ω"), row("R2", r2, "Ω"), row(f"R1 (E24)", nearest(r1), "Ω"), row("R2 (E24)", nearest(r2), "Ω")]


@calc("Electrónica", "Filtro RC (frecuencia de corte)", "fc = 1/(2πRC). Opcional: respuesta a una frecuencia dada.",
      [N_("r", "R", "10k", "Ω"), N_("c", "C", "10n", "F"), O_("f", "Frecuencia de prueba (opcional)", "", "Hz")])
def _rc(v):
    fc = 1 / (2 * math.pi * v["r"] * v["c"])
    out = [row("Frecuencia de corte", fc, "Hz"), row("Constante de tiempo τ", v["r"] * v["c"], "s"), row("Tiempo de subida 10–90%", 2.2 * v["r"] * v["c"], "s")]
    if v["f"]:
        h = 1 / math.sqrt(1 + (v["f"] / fc) ** 2)
        out += [row("Pasa-bajos |H|", h), row("Pasa-bajos", 20 * math.log10(h), "dB"), row("Pasa-bajos fase", -math.degrees(math.atan(v["f"] / fc)), "°"),
                row("Pasa-altos |H|", math.sqrt(1 - h * h)), row("Pasa-altos", 20 * math.log10(math.sqrt(1 - h * h)), "dB")]
    return out


@calc("Electrónica", "Filtro RC — diseño", "Dada fc y C calcula R (o al revés dejando uno en blanco).",
      [N_("fc", "fc", "1k", "Hz"), O_("c", "C", "100n", "F"), O_("r", "R", "", "Ω")])
def _rcd(v):
    if (v["c"] is None) == (v["r"] is None):
        raise ValueError("Dejá en blanco C o R (solo uno).")
    if v["r"] is None:
        r = 1 / (2 * math.pi * v["fc"] * v["c"])
        return [row("R", r, "Ω"), row("R (E24)", nearest(r), "Ω"), row("fc real con E24", 1 / (2 * math.pi * nearest(r) * v["c"]), "Hz")]
    c = 1 / (2 * math.pi * v["fc"] * v["r"])
    return [row("C", c, "F"), row("C (E12)", nearest(c, "E12"), "F"), row("fc real con E12", 1 / (2 * math.pi * v["r"] * nearest(c, "E12")), "Hz")]


@calc("Electrónica", "Filtro RL", "fc = R/(2πL), τ = L/R.", [N_("r", "R", "100", "Ω"), N_("l", "L", "10m", "H")])
def _rl(v):
    return [row("Frecuencia de corte", v["r"] / (2 * math.pi * v["l"]), "Hz"), row("Constante de tiempo τ", v["l"] / v["r"], "s")]


@calc("Electrónica", "Resonancia LC / RLC serie", "f0 = 1/(2π√LC), impedancia característica, Q y ancho de banda.",
      [N_("l", "L", "10m", "H"), N_("c", "C", "100n", "F"), O_("r", "R serie (opcional)", "10", "Ω")])
def _lc(v):
    f0 = 1 / (2 * math.pi * math.sqrt(v["l"] * v["c"]))
    z0 = math.sqrt(v["l"] / v["c"])
    out = [row("f0", f0, "Hz"), row("ω0", 2 * math.pi * f0, "rad/s"), row("Z0 = √(L/C)", z0, "Ω")]
    if v["r"]:
        q = z0 / v["r"]
        out += [row("Q (serie)", q), row("Ancho de banda", f0 / q, "Hz")]
    return out


@calc("Electrónica", "Filtro Sallen-Key 2º orden (pasa-bajos)", "Butterworth: diseño con ganancia unitaria o con componentes iguales.",
      [N_("fc", "fc", "1k", "Hz"), N_("c", "C base", "10n", "F")])
def _sk(v):
    r = 1 / (2 * math.pi * v["fc"] * v["c"])
    return [row("R1 = R2", r, "Ω"), row("C1 (realimentación) = √2·C", math.sqrt(2) * v["c"], "F"), row("C2 (a masa) = C/√2", v["c"] / math.sqrt(2), "F"),
            row("— Variante con C1=C2=C —", ""), row("R1 = R2", r, "Ω"), row("Ganancia necesaria K", 1.586), row("Rf/Rg = K−1", 0.586),
            row("R (E24)", nearest(r), "Ω")]


@calc("Electrónica", "Reactancia e impedancia", "Xc = 1/(2πfC), Xl = 2πfL.",
      [N_("f", "Frecuencia", "1k", "Hz"), O_("c", "C", "100n", "F"), O_("l", "L", "10m", "H"), O_("r", "R", "100", "Ω")])
def _x(v):
    w, out = 2 * math.pi * v["f"], []
    xc = 1 / (w * v["c"]) if v["c"] else 0
    xl = w * v["l"] if v["l"] else 0
    if v["c"]:
        out.append(row("Xc", xc, "Ω"))
    if v["l"]:
        out.append(row("Xl", xl, "Ω"))
    r = v["r"] or 0
    z = complex(r, xl - xc)
    return out + [row("|Z| serie (R + jXl − jXc)", abs(z), "Ω"), row("Fase", math.degrees(math.atan2(z.imag, z.real)), "°")]


@calc("Electrónica", "Amplificador operacional", "Ganancias inversor / no inversor y ancho de banda.",
      [N_("rin", "Rin (o Rg)", "10k", "Ω"), N_("rf", "Rf", "100k", "Ω"), O_("vin", "Vin", "0.1", "V"), O_("gbw", "GBW del op-amp", "1M", "Hz")])
def _op(v):
    gi, gn = -v["rf"] / v["rin"], 1 + v["rf"] / v["rin"]
    out = [row("Ganancia inversora", gi), row("Ganancia no inversora", gn), row("Ganancia inversora", 20 * math.log10(abs(gi)), "dB"),
           row("Ganancia no inversora", 20 * math.log10(gn), "dB")]
    if v["vin"] is not None:
        out += [row("Vout inversor", gi * v["vin"], "V"), row("Vout no inversor", gn * v["vin"], "V")]
    if v["gbw"]:
        out += [row("BW inversor", v["gbw"] / abs(gi), "Hz"), row("BW no inversor", v["gbw"] / gn, "Hz")]
    return out


@calc("Electrónica", "Regulador LM317", "Vout = 1.25·(1 + R2/R1) + Iadj·R2.  Con Vout deseada en blanco R2.",
      [N_("r1", "R1", "240", "Ω"), O_("r2", "R2", "720", "Ω"), O_("vo", "Vout deseada", "", "V")])
def _317(v):
    if (v["r2"] is None) == (v["vo"] is None):
        raise ValueError("Completá R2 o Vout (solo uno).")
    if v["r2"] is not None:
        return [row("Vout", 1.25 * (1 + v["r2"] / v["r1"]) + 50e-6 * v["r2"], "V")]
    r2 = (v["vo"] - 1.25) / (1.25 / v["r1"] + 50e-6)
    return [row("R2 necesaria", r2, "Ω"), row("R2 (E24)", nearest(r2), "Ω"), row("Vout con E24", 1.25 * (1 + nearest(r2) / v["r1"]) + 50e-6 * nearest(r2), "V")]


@calc("Electrónica", "Regulador lineal: disipación", "Potencia perdida y rendimiento.",
      [N_("vin", "Vin", "12", "V"), N_("vo", "Vout", "5", "V"), N_("i", "Corriente", "0.5", "A"), O_("th", "θ disipador+caja (°C/W)", "20"), O_("ta", "T ambiente (°C)", "25")])
def _lin(v):
    p = (v["vin"] - v["vo"]) * v["i"]
    out = [row("Potencia disipada", p, "W"), row("Rendimiento", v["vo"] / v["vin"] * 100, "%")]
    if v["th"] is not None and v["ta"] is not None:
        out.append(row("Temperatura de juntura aprox.", v["ta"] + p * v["th"], "°C"))
    return out


@calc("Electrónica", "Fuente reductora (Buck)", "Ciclo de trabajo, inductor y capacitor para conducción continua.",
      [N_("vin", "Vin", "12", "V"), N_("vo", "Vout", "5", "V"), N_("io", "Iout", "1", "A"), N_("f", "f de conmutación", "100k", "Hz"),
       N_("ri", "Rizado de corriente (% de Iout)", "30"), N_("rv", "Rizado de tensión", "50m", "V")])
def _buck(v):
    d = v["vo"] / v["vin"]
    di = v["ri"] / 100 * v["io"]
    L = v["vo"] * (1 - d) / (v["f"] * di)
    return [row("Ciclo de trabajo D", d * 100, "%"), row("L mínima", L, "H"), row("L (E12)", nearest(L, "E12"), "H"),
            row("Cout mínimo", di / (8 * v["f"] * v["rv"]), "F"), row("Corriente pico en L", v["io"] + di / 2, "A")]


@calc("Electrónica", "Fuente elevadora (Boost)", "D, inductor y capacitor para conducción continua.",
      [N_("vin", "Vin", "5", "V"), N_("vo", "Vout", "12", "V"), N_("io", "Iout", "0.5", "A"), N_("f", "f de conmutación", "100k", "Hz"),
       N_("ri", "Rizado de corriente (% de Iin)", "30"), N_("rv", "Rizado de tensión", "100m", "V")])
def _boost(v):
    d = 1 - v["vin"] / v["vo"]
    iin = v["io"] / (1 - d)
    di = v["ri"] / 100 * iin
    return [row("Ciclo de trabajo D", d * 100, "%"), row("Corriente de entrada", iin, "A"), row("L mínima", v["vin"] * d / (v["f"] * di), "H"),
            row("Cout mínimo", v["io"] * d / (v["f"] * v["rv"]), "F"), row("Corriente pico en L", iin + di / 2, "A")]


AWG_I = {0: 245, 2: 190, 4: 135, 6: 101, 8: 73, 10: 55, 12: 41, 14: 32, 16: 22, 18: 16, 20: 11, 22: 7, 24: 3.5, 26: 2.2}
IEC = [0.5, 0.75, 1, 1.5, 2.5, 4, 6, 10, 16, 25, 35, 50, 70, 95, 120, 150, 185, 240, 300]


def awg_area(n):
    d = 0.127 * 92 ** ((36 - n) / 39)
    return math.pi * d * d / 4, d


@calc("Electrónica", "Conductor: sección y caída de tensión", "Sección por caída de tensión y por densidad de corriente; sugiere AWG y sección comercial.",
      [N_("i", "Corriente", "10", "A"), N_("l", "Longitud (un sentido)", "20", "m"), N_("v", "Tensión del sistema", "12", "V"),
       N_("dv", "Caída máxima", "3", "%"), C_("mat", "Material", ["Cobre", "Aluminio"]), C_("loop", "Ida y vuelta", ["Sí", "No"]),
       N_("j", "Densidad de corriente admisible", "4", "A/mm²")])
def _cond(v):
    rho = 0.01724 if v["mat"] == "Cobre" else 0.0282
    ltot = v["l"] * (2 if v["loop"] == "Sí" else 1)
    s_dv = rho * ltot * v["i"] / (v["v"] * v["dv"] / 100)
    s_j = v["i"] / v["j"]
    s = max(s_dv, s_j)
    com = next((x for x in IEC if x >= s), IEC[-1])
    awg = next((n for n in range(40, -4, -1) if awg_area(n)[0] >= s), -3)
    r = rho * ltot / com
    return [row("Sección por caída de tensión", s_dv, "mm²"), row("Sección por densidad de corriente", s_j, "mm²"), row("Sección necesaria", s, "mm²"),
            row("Sección comercial (IEC)", float(com), "mm²"), row("AWG sugerido", f"{awg}  ({awg_area(awg)[0]:.3g} mm²)"),
            row("Resistencia del tramo", r, "Ω"), row("Caída real", r * v["i"], "V"), row("Caída real", r * v["i"] / v["v"] * 100, "%"),
            row("Pérdida en el cable", r * v["i"] ** 2, "W")]


@calc("Electrónica", "Tabla AWG", "Diámetro, sección, resistencia y corriente típica de un calibre AWG.", [N_("n", "AWG", "22")])
def _awg(v):
    n = int(v["n"])
    a, d = awg_area(n)
    near = min(AWG_I, key=lambda k: abs(k - n))
    return [row("Diámetro", d, "mm"), row("Sección", a, "mm²"), row("Resistencia a 20 °C (cobre)", 0.01724 * 1000 / a, "Ω/km"),
            row("Corriente típica (cableado de chasis)", f"~{AWG_I[near]} A (AWG {near}, orientativo)")]


DIEL = {"Aire (seco)": 3, "PVC": 20, "Polietileno": 40, "PTFE (teflón)": 60, "Silicona": 20, "Mica": 100, "Vidrio": 14, "Kapton": 118,
        "Epoxi": 20, "Papel aislante": 16, "Porcelana": 12, "Aceite mineral": 12, "FR-4": 20}


@calc("Electrónica", "Aislante: espesor según tensión", "Espesor mínimo = V·FS / rigidez dieléctrica (valores típicos orientativos).",
      [N_("v", "Tensión (pico)", "1k", "V"), C_("m", "Material", list(DIEL)), N_("fs", "Factor de seguridad", "5")])
def _ais(v):
    e = DIEL[v["m"]]
    return [row("Rigidez dieléctrica típica", e * 1e3, "V/mm"), row("Espesor mínimo", v["v"] * v["fs"] / (e * 1e3), "mm"),
            row("Tensión de ruptura con 1 mm", e * 1e3, "V"), row("Aviso", "Orientativo: la norma (distancias de fuga y aire) y la hoja de datos mandan.")]


@calc("Electrónica", "Capacitor: carga, energía y descarga RC", "Q = CV, E = ½CV², v(t) en carga y descarga.",
      [N_("c", "C", "100u", "F"), N_("v", "Tensión", "12", "V"), O_("r", "R (para RC)", "10k", "Ω"), O_("t", "Tiempo t", "1", "s")])
def _cap(v):
    out = [row("Carga Q", v["c"] * v["v"], "C"), row("Energía", 0.5 * v["c"] * v["v"] ** 2, "J")]
    if v["r"]:
        tau = v["r"] * v["c"]
        out += [row("τ = RC", tau, "s"), row("5τ (≈99.3%)", 5 * tau, "s")]
        if v["t"] is not None:
            out += [row("v(t) en carga", v["v"] * (1 - math.exp(-v["t"] / tau)), "V"), row("v(t) en descarga", v["v"] * math.exp(-v["t"] / tau), "V")]
    return out


@calc("Electrónica", "Decibeles", "Conversión entre relación, dB, dBm y dBV.", [N_("x", "Relación", "100"), C_("k", "Tipo", ["Potencia", "Tensión/corriente"])])
def _db(v):
    k = 10 if v["k"] == "Potencia" else 20
    d = k * math.log10(v["x"])
    return [row("Relación en dB", d, "dB"), row("dB → relación (inversa)", 10 ** (v["x"] / k)), row("dBm → mW (x como dBm)", 10 ** (v["x"] / 10), "mW"),
            row("dBV → V (x como dBV)", 10 ** (v["x"] / 20), "V")]


@calc("Electrónica", "Batería: autonomía", "Horas de uso con una eficiencia dada.",
      [N_("ah", "Capacidad", "2.5", "Ah"), N_("i", "Consumo", "150m", "A"), N_("e", "Eficiencia utilizable", "80", "%"), O_("v", "Tensión nominal", "3.7", "V")])
def _bat(v):
    h = v["ah"] * v["e"] / 100 / v["i"]
    out = [row("Autonomía", h, "h"), row("Autonomía", h / 24, "días"), row("Tasa C", v["i"] / v["ah"], "C")]
    if v["v"]:
        out.append(row("Energía útil", v["ah"] * v["v"] * v["e"] / 100, "Wh"))
    return out


@calc("Electrónica", "Onda: longitud y antena", "λ = c/f; cuarto y medio de onda con factor de velocidad.",
      [N_("f", "Frecuencia", "145M", "Hz"), N_("k", "Factor de velocidad", "0.95")])
def _ant(v):
    lam = 299792458 / v["f"]
    return [row("Longitud de onda", lam, "m"), row("λ/4", lam / 4 * v["k"], "m"), row("λ/2 (dipolo)", lam / 2 * v["k"], "m"), row("λ/4 en el vacío", lam / 4, "m")]


@calc("Electrónica", "Senoidal: RMS, pico y promedio", "Conversión entre valores de una onda senoidal.",
      [N_("x", "Valor", "230", "V"), C_("t", "Es", ["RMS", "Pico", "Pico a pico"])])
def _rms(v):
    pk = v["x"] * (math.sqrt(2) if v["t"] == "RMS" else 1 if v["t"] == "Pico" else 0.5)
    return [row("RMS", pk / math.sqrt(2), "V"), row("Pico", pk, "V"), row("Pico a pico", 2 * pk, "V"), row("Promedio (rectificada)", 2 * pk / math.pi, "V")]


@calc("Electrónica", "Diodo zener: resistor serie", "Rs = (Vin − Vz)/(Iz + Icarga).",
      [N_("vin", "Vin", "12", "V"), N_("vz", "Vz", "5.1", "V"), N_("iz", "Iz mínima", "5m", "A"), N_("il", "Icarga", "20m", "A")])
def _zen(v):
    rs = (v["vin"] - v["vz"]) / (v["iz"] + v["il"])
    return [row("Rs", rs, "Ω"), row("Rs (E24)", nearest(rs), "Ω"), row("Potencia en Rs", (v["vin"] - v["vz"]) ** 2 / rs, "W"),
            row("Potencia zener sin carga", v["vz"] * (v["vin"] - v["vz"]) / rs, "W")]


@calc("Electrónica", "Transformador ideal", "Relación de vueltas, tensiones y corrientes.",
      [N_("vp", "Vp", "220", "V"), N_("vs", "Vs", "12", "V"), O_("is", "Is (secundario)", "2", "A")])
def _tr(v):
    a = v["vp"] / v["vs"]
    out = [row("Relación Np/Ns", a)]
    if v["is"] is not None:
        out += [row("Ip", v["is"] / a, "A"), row("Potencia", v["vs"] * v["is"], "VA")]
    return out


@calc("Electrónica", "Disipador: temperatura de juntura", "Tj = Ta + P·(θjc + θcs + θsa).",
      [N_("p", "Potencia", "5", "W"), N_("jc", "θjc", "1.5", "°C/W"), N_("cs", "θcs", "0.5", "°C/W"), N_("sa", "θsa", "8", "°C/W"), N_("ta", "T ambiente", "25", "°C")])
def _dis(v):
    return [row("Tj", v["ta"] + v["p"] * (v["jc"] + v["cs"] + v["sa"]), "°C"), row("Tcaja", v["ta"] + v["p"] * (v["cs"] + v["sa"]), "°C"),
            row("θsa máximo para Tj = 125 °C", (125 - v["ta"]) / v["p"] - v["jc"] - v["cs"], "°C/W")]


# ---- Normas y conversiones
# ---- series E (IEC 60063)
E192 = [1.00, 1.01, 1.02, 1.04, 1.05, 1.06, 1.07, 1.09, 1.10, 1.11, 1.13, 1.14, 1.15, 1.17, 1.18, 1.20, 1.21, 1.23, 1.24, 1.26, 1.27, 1.29, 1.30, 1.32,
        1.33, 1.35, 1.37, 1.38, 1.40, 1.42, 1.43, 1.45, 1.47, 1.49, 1.50, 1.52, 1.54, 1.56, 1.58, 1.60, 1.62, 1.64, 1.65, 1.67, 1.69, 1.72, 1.74, 1.76,
        1.78, 1.80, 1.82, 1.84, 1.87, 1.89, 1.91, 1.93, 1.96, 1.98, 2.00, 2.03, 2.05, 2.08, 2.10, 2.13, 2.15, 2.18, 2.21, 2.23, 2.26, 2.29, 2.32, 2.34,
        2.37, 2.40, 2.43, 2.46, 2.49, 2.52, 2.55, 2.58, 2.61, 2.64, 2.67, 2.71, 2.74, 2.77, 2.80, 2.84, 2.87, 2.91, 2.94, 2.98, 3.01, 3.05, 3.09, 3.12,
        3.16, 3.20, 3.24, 3.28, 3.32, 3.36, 3.40, 3.44, 3.48, 3.52, 3.57, 3.61, 3.65, 3.70, 3.74, 3.79, 3.83, 3.88, 3.92, 3.97, 4.02, 4.07, 4.12, 4.17,
        4.22, 4.27, 4.32, 4.37, 4.42, 4.48, 4.53, 4.59, 4.64, 4.70, 4.75, 4.81, 4.87, 4.93, 4.99, 5.05, 5.11, 5.17, 5.23, 5.30, 5.36, 5.42, 5.49, 5.56,
        5.62, 5.69, 5.76, 5.83, 5.90, 5.97, 6.04, 6.12, 6.19, 6.26, 6.34, 6.42, 6.49, 6.57, 6.65, 6.73, 6.81, 6.90, 6.98, 7.06, 7.15, 7.23, 7.32, 7.41,
        7.50, 7.59, 7.68, 7.77, 7.87, 7.96, 8.06, 8.16, 8.25, 8.35, 8.45, 8.56, 8.66, 8.76, 8.87, 8.98, 9.09, 9.20, 9.31, 9.42, 9.53, 9.65, 9.76, 9.88]
E48 = E96[::2]
TOL_SERIES = {"E3": "±40 % o más", "E6": "±20 %", "E12": "±10 %", "E24": "±5 % (también ±1 %)", "E48": "±2 %", "E96": "±1 %",
              "E192": "±0,5 %, ±0,25 %, ±0,1 % y mejores"}
SERIES.update({"E3": [1.0, 2.2, 4.7], "E6": [1.0, 1.5, 2.2, 3.3, 4.7, 6.8], "E48": E48, "E192": E192})

CAP_TOL = {"B": "±0,1 pF", "C": "±0,25 pF", "D": "±0,5 pF", "F": "±1 %", "G": "±2 %", "H": "±3 %", "J": "±5 %", "K": "±10 %",
           "M": "±20 %", "P": "+100 / −0 %", "S": "+50 / −20 %", "Z": "+80 / −20 %"}
CAP_VOLT = {"0G": 4, "0J": 6.3, "1A": 10, "1C": 16, "1D": 20, "1E": 25, "1V": 35, "1H": 50, "1J": 63, "2A": 100, "2D": 200, "2E": 250,
            "2G": 400, "2W": 450, "2J": 630, "3A": 1000}
TANT_V = {"e": 2.5, "G": 4, "J": 6.3, "A": 10, "C": 16, "D": 20, "E": 25, "V": 35, "T": 50}
EIA198 = dict(zip("ABCDEFGHJKLMNPQRSTUVWXYZ", [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]))
EIA198.update({"a": 2.5, "b": 3.5, "d": 4.0, "e": 4.5, "f": 5.0, "t": 8.0, "y": 9.0})
RKM_MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3}


def cap_decode(code):
    """Código de capacitor → (valor en F, estilo, letra de tolerancia)."""
    s = code.strip().replace(" ", "").replace("µ", "u")
    m = re.fullmatch(r"(\d*)([pnum])(\d*)([A-Z]?)", s)
    if m and (m.group(1) or m.group(3)):                                   # 4n7, 100n, u47, 2u2, p47
        v = float(f"{m.group(1) or 0}.{m.group(3) or 0}") * RKM_MULT[m.group(2)]
        return v, "RKM (la letra hace de coma decimal y de prefijo)", m.group(4)
    m = re.fullmatch(r"(\d{2,3})(\d)([A-Z]?)", s)                           # 104, 472, 1042
    if m:
        mult = {8: 0.01, 9: 0.1}.get(int(m.group(2)), 10 ** int(m.group(2)))
        return int(m.group(1)) * mult * 1e-12, "EIA de 3/4 dígitos (cifras × multiplicador, en pF)", m.group(3)
    m = re.fullmatch(r"(\d{1,2})([A-Z]?)", s)                               # 47 → 47 pF
    if m:
        return int(m.group(1)) * 1e-12, "valor directo en pF", m.group(2)
    m = re.fullmatch(r"(\d*\.\d+)([A-Z]?)", s)                              # 0.1 → 0.1 µF
    if m:
        return float(m.group(1)) * 1e-6, "decimal sin unidad (se interpreta como µF)", m.group(2)
    m = re.fullmatch(r"([A-Za-z])(\d)", s)                                   # EIA-198 SMD: A3, S2
    if m and m.group(1) in EIA198:
        return EIA198[m.group(1)] * 10 ** int(m.group(2)) * 1e-12, "EIA-198 SMD (letra = mantisa, dígito = potencia de 10, en pF)", ""
    raise ValueError("Formato no reconocido. Probá 104, 104K, 4n7, 100n, u47, 47, 0.1 o A3.")


def rkm_code(x):
    """4.7e-9 → '4n7' · 100e-9 → '100n'."""
    for e, p in ((-12, "p"), (-9, "n"), (-6, "u"), (-3, "m")):
        if 1 <= x / 10.0 ** e < 1000:
            m = _trim(f"{x / 10.0 ** e:.3g}")
            return m.replace(".", p) if "." in m else m + p
    return f"{x:.3g}F"


def eia_code(pf):
    if pf < 10:
        return f"{round(pf * 10):02d}9" if pf >= 1 else None
    e = math.floor(math.log10(pf))
    mant, mult = round(pf / 10 ** (e - 1)), e - 1
    if mant >= 100:
        mant, mult = mant // 10, mult + 1
    return f"{mant:02d}{mult}" if mult <= 7 else None


@calc("Normas y conversiones", "Capacitor: código → valor", "Acepta 104, 104K, 472J, 4n7, 100n, u47, 2u2, 47, 0.1 y EIA-198 SMD (A3, S2…). Detecta el estilo solo.",
      [T_("code", "Código marcado", "104K")])
def _capd(v):
    val, style, tol = cap_decode(v["code"])
    near = nearest(val, "E12")
    return [row("Valor", val, "F"), row("En pF", Plain(val * 1e12)), row("En nF", Plain(val * 1e9)), row("En µF", Plain(val * 1e6)),
            row("Estilo detectado", style), row("Tolerancia", CAP_TOL.get(tol, "no indicada") + (f"  (letra {tol})" if tol else "")),
            row("Valor E12 más cercano", near, "F"), row("¿Es un valor de la serie E12?", "sí" if abs(near - val) / val < 0.01 else "no (puede ser E24 o especial)")]


@calc("Normas y conversiones", "Capacitor: valor → códigos", "Escribe el valor en los códigos usados en capacitores: EIA de 3 dígitos, RKM y con letra de tolerancia.",
      [N_("c", "Valor", "100n", "F"), C_("tol", "Tolerancia", ["J  ±5 %", "K  ±10 %", "M  ±20 %", "F  ±1 %", "G  ±2 %", "Z  +80/−20 %", "D  ±0,5 pF", "C  ±0,25 pF", "B  ±0,1 pF"])])
def _capc(v):
    x, pf, letter = v["c"], v["c"] * 1e12, v["tol"][0]
    e = eia_code(pf)
    out = [row("Valor", x, "F"), row("En pF", Plain(pf)), row("En nF", Plain(x * 1e9)), row("En µF", Plain(x * 1e6)), row("Código RKM", rkm_code(x))]
    if e:
        out += [row("Código EIA (3 dígitos)", e), row("Con tolerancia", e + letter), row("Comprobación del código", eng(cap_decode(e)[0], "F"))]
    else:
        out.append(row("Código EIA", "fuera de rango (usá RKM)"))
    out += [row("Serie E6 más cercana", nearest(x, "E6"), "F"), row("Serie E12 más cercana", nearest(x, "E12"), "F"), row("Serie E24 más cercana", nearest(x, "E24"), "F")]
    return out


@calc("Normas y conversiones", "Capacitor: tensión y tolerancia (códigos)", "Código de tensión EIA (1H = 50 V), letra de tolerancia y letra de tantalio.",
      [T_("vc", "Código de tensión EIA", "1H"), T_("tc", "Letra de tolerancia", "K"), T_("tl", "Letra de tensión (tantalio)", "A"), O_("vv", "Tensión de trabajo (opcional)", "", "V")])
def _capv(v):
    vc, tc, tl = v["vc"].upper(), v["tc"].upper(), v["tl"]
    out = [row("Tensión EIA", f"{CAP_VOLT[vc]:g} V" if vc in CAP_VOLT else "código desconocido"),
           row("Tolerancia", CAP_TOL.get(tc, "letra desconocida")),
           row("Tensión (tantalio)", f"{TANT_V[tl]:g} V" if tl in TANT_V else (f"{TANT_V[tl.upper()]:g} V" if tl.upper() in TANT_V else "letra desconocida"))]
    if v["vv"]:
        ok = sorted((val, c) for c, val in CAP_VOLT.items() if val >= v["vv"] * 1.0)
        if ok:
            out += [row("Capacitor de tensión mínima (código EIA)", f"{ok[0][1]} ({ok[0][0]:g} V)"), row("Con 20 % de margen", next((f"{c} ({val:g} V)" for val, c in ok if val >= v["vv"] * 1.2), "sin código")) ]
    out.append(row("Todos los códigos", "  ".join(f"{c}={val:g}V" for c, val in CAP_VOLT.items())))
    return out


EIA_CLASS2 = {"Z": 10, "Y": -30, "X": -55}
EIA_MAX = {"2": 45, "4": 65, "5": 85, "6": 105, "7": 125, "8": 150, "9": 200}
EIA_TOL = {"A": "±1,0 %", "B": "±1,5 %", "C": "±2,2 %", "D": "±3,3 %", "E": "±4,7 %", "F": "±7,5 %", "P": "±10 %", "R": "±15 %", "S": "±22 %", "T": "+22 / −33 %", "U": "+22 / −56 %", "V": "+22 / −82 %"}
DIEL_NOTES = {"X7R": "estable y común: desacople, filtros; pierde ~50–60 % de capacidad con tensión de polarización alta",
              "X5R": "como X7R pero hasta 85 °C; muy usado en SMD de alta capacidad",
              "Y5V": "muy inestable con temperatura y tensión: solo para desacople no crítico",
              "Z5U": "inestable; desacople general de bajo costo", "X7S": "similar a X7R con ±22 %", "X6S": "hasta 105 °C, ±22 %",
              "X8R": "hasta 150 °C (automotor)", "C0G": "clase 1: ultraestable, sin envejecimiento: filtros, osciladores, temporización", "NP0": "igual que C0G"}


@calc("Normas y conversiones", "Capacitor: dieléctrico / coeficiente de temperatura (EIA)", "Decodifica X7R, X5R, Y5V, Z5U, C0G/NP0 y otros códigos de 3 caracteres.",
      [T_("c", "Código", "X7R")])
def _capt(v):
    c = v["c"].strip().upper().replace("NPO", "NP0")
    out = []
    if c in ("C0G", "NP0"):
        out += [row("Clase", "1 (compensación de temperatura)"), row("Coeficiente", "0 ± 30 ppm/°C"), row("Rango de temperatura", "−55 … +125 °C")]
    elif len(c) == 3 and c[0] in EIA_CLASS2 and c[1] in EIA_MAX and c[2] in EIA_TOL:
        out += [row("Clase", "2/3 (alta permitividad)"), row("Temperatura mínima", f"{EIA_CLASS2[c[0]]:+d} °C"), row("Temperatura máxima", f"{EIA_MAX[c[1]]:+d} °C"),
                row("Variación de capacidad en el rango", EIA_TOL[c[2]])]
    else:
        raise ValueError("Código no reconocido (probá X7R, X5R, Y5V, Z5U, C0G, NP0).")
    if c in DIEL_NOTES:
        out.append(row("Uso típico", DIEL_NOTES[c]))
    return out


RES96_MULT = {"Z": 0.001, "Y": 0.01, "R": 0.01, "X": 0.1, "S": 0.1, "A": 1, "B": 10, "H": 10, "C": 100, "D": 1e3, "E": 1e4, "F": 1e5}


@calc("Normas y conversiones", "Resistor SMD: código ↔ valor (3/4 dígitos y EIA-96)", "Decodifica 472, 1002, 4R7, 01C (EIA-96)… o, si completás el valor, genera los códigos.",
      [T_("code", "Código marcado", "01C"), O_("val", "…o valor a codificar", "", "Ω")])
def _res(v):
    if v["val"] is not None:
        x = v["val"]
        e = math.floor(math.log10(x))
        out = [row("Valor", x, "Ω")]
        m3, m4 = round(x / 10 ** (e - 1)), round(x / 10 ** (e - 2))
        if e >= 1:
            out += [row("3 dígitos", f"{m3}{e - 1}"), row("4 dígitos", f"{m4}{e - 2}")] if e >= 2 else [row("3 dígitos", f"{m3}0")]
        for ee, p in ((9, "G"), (6, "M"), (3, "k"), (0, "R")):
            if x >= 10 ** ee:
                mm = _trim(f"{x / 10 ** ee:.3g}")
                out.append(row("RKM", mm.replace(".", p) if "." in mm else mm + p))
                break
        mant = x / 10 ** e * 100
        idx = min(range(96), key=lambda i: abs(math.log(E96[i] * 100 / mant)))
        mult = 10 ** round(math.log10(x / (E96[idx] * 100)))
        letter = next((l for l in "ZYXABCDEF" if abs(math.log(RES96_MULT[l] / mult)) < 1e-6), None)
        if letter:
            out.append(row("EIA-96 (valor E96 más cercano)", f"{idx + 1:02d}{letter}   →   {eng(E96[idx] * 100 * mult, 'Ω')}"))
        else:
            out.append(row("EIA-96", "fuera de rango"))
        return out
    s = v["code"].strip()
    m = re.fullmatch(r"(\d{2})([A-Za-z])", s)
    if m and 1 <= int(m.group(1)) <= 96 and m.group(2).upper() in RES96_MULT:
        val = E96[int(m.group(1)) - 1] * 100 * RES96_MULT[m.group(2).upper()]
        return [row("Valor", val, "Ω"), row("Estilo", "EIA-96 (tolerancia 1 %)"), row("Serie", "E96")]
    if re.fullmatch(r"\d{3,4}", s):
        val = int(s[:-1]) * 10 ** int(s[-1])
        return [row("Valor", float(val), "Ω"), row("Estilo", f"{len(s)} dígitos (cifras × 10^último dígito)"), row("Tolerancia típica", "5 % (3 dígitos) · 1 % (4 dígitos)")]
    return [row("Valor", to_float(s), "Ω"), row("Estilo", "RKM / valor directo")]


SMD = {"01005": ("0402", 0.4, 0.2, "1/32 W"), "0201": ("0603", 0.6, 0.3, "1/20 W"), "0402": ("1005", 1.0, 0.5, "1/16 W"), "0603": ("1608", 1.6, 0.8, "1/10 W"),
       "0805": ("2012", 2.0, 1.25, "1/8 W"), "1206": ("3216", 3.2, 1.6, "1/4 W"), "1210": ("3225", 3.2, 2.5, "1/2 W"), "1812": ("4532", 4.5, 3.2, "1 W"),
       "2010": ("5025", 5.0, 2.5, "3/4 W"), "2512": ("6332", 6.3, 3.2, "1 W")}


@calc("Normas y conversiones", "Encapsulados SMD: imperial ↔ métrico", "Código imperial (0805) o métrico (2012), medidas y potencia típica de resistores.",
      [C_("p", "Encapsulado (código imperial)", list(SMD), "0805"), T_("m", "…o código métrico", "")])
def _smd(v):
    key = v["p"]
    if v["m"].strip():
        key = next((k for k, d in SMD.items() if d[0] == v["m"].strip()), None)
        if not key:
            raise ValueError("Código métrico no reconocido: " + v["m"])
    met, l, w, p = SMD[key]
    return [row("Imperial", key), row("Métrico", met), row("Largo × ancho", f"{l} × {w} mm  ({l / 0.0254:.0f} × {w / 0.0254:.0f} mils)"),
            row("Potencia típica (resistor)", p)]


SWG = {6: 4.877, 7: 4.470, 8: 4.064, 9: 3.658, 10: 3.251, 11: 2.946, 12: 2.642, 13: 2.337, 14: 2.032, 15: 1.829, 16: 1.626, 17: 1.422, 18: 1.219, 19: 1.016,
       20: 0.914, 21: 0.813, 22: 0.711, 23: 0.610, 24: 0.559, 25: 0.508, 26: 0.457, 27: 0.417, 28: 0.376, 29: 0.345, 30: 0.315, 31: 0.295, 32: 0.274, 33: 0.254,
       34: 0.234, 35: 0.213, 36: 0.193, 37: 0.173, 38: 0.152, 39: 0.132, 40: 0.122}


@calc("Normas y conversiones", "Calibres de cable: AWG ↔ SWG ↔ mm ↔ mm²", "Completá UNO: AWG, SWG, diámetro o sección.",
      [O_("awg", "AWG", "22"), O_("swg", "SWG", ""), O_("d", "Diámetro", "", "mm"), O_("a", "Sección", "", "mm²")])
def _gauge(v):
    g = [k for k in ("awg", "swg", "d", "a") if v[k] is not None]
    if len(g) != 1:
        raise ValueError("Completá un solo campo.")
    if g[0] == "awg":
        d = 0.127 * 92 ** ((36 - v["awg"]) / 39)
    elif g[0] == "swg":
        n = int(round(v["swg"]))
        if n not in SWG:
            raise ValueError("SWG disponible: 6 a 40.")
        d = SWG[n]
    elif g[0] == "d":
        d = v["d"]
    else:
        d = math.sqrt(4 * v["a"] / math.pi)
    a = math.pi * d * d / 4
    awg = 36 - 39 * math.log(d / 0.127) / math.log(92)
    swg = min(SWG, key=lambda n: abs(SWG[n] - d))
    return [row("Diámetro", d, "mm"), row("Sección", a, "mm²"), row("AWG (exacto)", Plain(awg)), row("AWG más cercano", float(round(awg))),
            row("SWG más cercano", float(swg)), row("Diámetro SWG", SWG[swg], "mm"), row("Sección IEC comercial ≥", float(next((x for x in IEC if x >= a), IEC[-1])), "mm²"),
            row("Circular mils", a * 1973.525, "cmil"), row("Resistencia (Cu, 20 °C)", 0.01724 * 1000 / a, "Ω/km")]


@calc("Normas y conversiones", "Series de valores normalizados (E3 … E96)", "Los valores de una década de la serie elegida.",
      [C_("s", "Serie", ["E3", "E6", "E12", "E24", "E48", "E96", "E192"], "E12")])
def _eser(v):
    vals = SERIES[v["s"]]
    return [row(f"{v['s']} ({len(vals)} valores)", "  ".join(f"{x:g}" for x in vals)), row("Tolerancia típica", TOL_SERIES[v["s"]]),
            row("Razón entre valores", 10 ** (1 / len(vals)))]


UNITS = {}
CAT_ORDER = []


def _u(cat, d):
    CAT_ORDER.append(cat)
    for k, f in d.items():
        UNITS[k] = (cat, f)


_u("Longitud", {"m": 1, "km": 1e3, "cm": 1e-2, "mm": 1e-3, "um": 1e-6, "µm": 1e-6, "nm": 1e-9, "pm": 1e-12, "Å": 1e-10, "in": 0.0254, "ft": 0.3048, "yd": 0.9144,
                "mi": 1609.344, "nmi": 1852, "mil": 2.54e-5, "thou": 2.54e-5, "µin": 2.54e-8, "AU": 149597870700, "ly": 9460730472580800, "pc": 3.0856775814914e16})
_u("Masa", {"kg": 1, "g": 1e-3, "mg": 1e-6, "ug": 1e-9, "µg": 1e-9, "t": 1e3, "lb": 0.45359237, "oz": 0.028349523125, "gr": 6.479891e-5, "ct": 2e-4, "st": 6.35029318,
            "tnUS": 907.18474, "tnUK": 1016.0469088, "slug": 14.593903, "u": 1.66053906660e-27})
_u("Tiempo", {"s": 1, "ms": 1e-3, "us": 1e-6, "µs": 1e-6, "ns": 1e-9, "ps": 1e-12, "min": 60, "h": 3600, "d": 86400, "wk": 604800, "mo": 2629800, "yr": 3.15576e7})
_u("Frecuencia", {"Hz": 1, "mHz": 1e-3, "kHz": 1e3, "MHz": 1e6, "GHz": 1e9, "THz": 1e12, "rpm": 1 / 60, "bpm": 1 / 60, "rad/s": 1 / (2 * math.pi)})
_u("Tensión", {"V": 1, "mV": 1e-3, "uV": 1e-6, "µV": 1e-6, "nV": 1e-9, "kV": 1e3, "MV": 1e6})
_u("Corriente", {"A": 1, "mA": 1e-3, "uA": 1e-6, "µA": 1e-6, "nA": 1e-9, "pA": 1e-12, "kA": 1e3})
_u("Resistencia", {"Ω": 1, "ohm": 1, "mΩ": 1e-3, "kΩ": 1e3, "MΩ": 1e6, "GΩ": 1e9, "mohm": 1e-3, "kohm": 1e3, "Mohm": 1e6})
_u("Conductancia", {"S": 1, "mS": 1e-3, "uS": 1e-6, "µS": 1e-6, "mho": 1})
_u("Capacitancia", {"F": 1, "mF": 1e-3, "uF": 1e-6, "µF": 1e-6, "nF": 1e-9, "pF": 1e-12, "fF": 1e-15})
_u("Inductancia", {"H": 1, "mH": 1e-3, "uH": 1e-6, "µH": 1e-6, "nH": 1e-9, "pH": 1e-12})
_u("Carga eléctrica", {"C": 1, "mC": 1e-3, "uC": 1e-6, "µC": 1e-6, "nC": 1e-9, "pC": 1e-12, "Ah": 3600, "mAh": 3.6, "e": 1.602176634e-19, "Fd": 96485.33212})
_u("Energía", {"J": 1, "kJ": 1e3, "MJ": 1e6, "GJ": 1e9, "cal": 4.184, "kcal": 4184, "Wh": 3600, "mWh": 3.6, "kWh": 3.6e6, "MWh": 3.6e9, "eV": 1.602176634e-19,
               "keV": 1.602176634e-16, "MeV": 1.602176634e-13, "erg": 1e-7, "BTU": 1055.056, "therm": 1.05506e8, "ftlbf": 1.3558179, "tTNT": 4.184e9})
_u("Potencia", {"W": 1, "mW": 1e-3, "uW": 1e-6, "µW": 1e-6, "kW": 1e3, "MW": 1e6, "GW": 1e9, "hp": 745.69987, "CV": 735.49875, "BTU/h": 0.29307107, "TR": 3516.85})
_u("Presión", {"Pa": 1, "hPa": 100, "kPa": 1e3, "MPa": 1e6, "bar": 1e5, "mbar": 100, "atm": 101325, "psi": 6894.757, "mmHg": 133.322387, "Torr": 133.322368,
               "inHg": 3386.389, "kgf/cm2": 98066.5, "mH2O": 9806.65, "cmH2O": 98.0665, "inH2O": 249.0889, "ftH2O": 2989.067})
_u("Velocidad", {"m/s": 1, "km/h": 1 / 3.6, "mph": 0.44704, "kn": 0.514444, "ft/s": 0.3048, "ft/min": 0.00508, "Mach": 340.29, "c": 299792458})
_u("Aceleración", {"m/s2": 1, "gn": 9.80665, "ft/s2": 0.3048, "Gal": 0.01})
_u("Fuerza", {"N": 1, "kN": 1e3, "mN": 1e-3, "lbf": 4.4482216, "ozf": 0.27801385, "kgf": 9.80665, "dyn": 1e-5})
_u("Torque", {"N·m": 1, "Nm": 1, "kgf·m": 9.80665, "lbf·ft": 1.3558179483, "lbf·in": 0.11298483, "ozf·in": 0.00706155, "dyn·cm": 1e-7})
_u("Ángulo", {"rad": 1, "deg": math.pi / 180, "°": math.pi / 180, "grad": math.pi / 200, "rev": 2 * math.pi, "arcmin": math.pi / 10800, "arcsec": math.pi / 648000, "mrad": 1e-3})
_u("Área", {"m2": 1, "cm2": 1e-4, "mm2": 1e-6, "km2": 1e6, "ha": 1e4, "acre": 4046.8564224, "in2": 6.4516e-4, "ft2": 0.09290304, "yd2": 0.83612736, "mi2": 2589988.110336, "cmil": 5.067074790975e-10})
_u("Volumen", {"m3": 1, "L": 1e-3, "mL": 1e-6, "cm3": 1e-6, "mm3": 1e-9, "gal": 3.785411784e-3, "galUK": 4.54609e-3, "qt": 9.46352946e-4, "pt": 4.73176473e-4, "cup": 2.365882365e-4,
               "floz": 2.95735295625e-5, "tbsp": 1.478676478e-5, "tsp": 4.92892159e-6, "in3": 1.6387064e-5, "ft3": 0.028316846592, "bbl": 0.158987294928})
_u("Caudal", {"m3/s": 1, "L/s": 1e-3, "L/min": 1 / 60000, "mL/min": 1 / 6e7, "m3/h": 1 / 3600, "gpm": 6.30901964e-5, "cfm": 4.719474432e-4, "ft3/s": 0.028316846592})
_u("Densidad", {"kg/m3": 1, "g/cm3": 1000, "g/mL": 1000, "kg/L": 1000, "lb/ft3": 16.01846337, "lb/in3": 27679.9047, "lb/gal": 119.8264})
_u("Viscosidad dinámica", {"Pa·s": 1, "mPa·s": 1e-3, "cP": 1e-3, "P": 0.1})
_u("Viscosidad cinemática", {"m2/s": 1, "mm2/s": 1e-6, "cSt": 1e-6, "St": 1e-4})
_u("Campo magnético B", {"T": 1, "mT": 1e-3, "uT": 1e-6, "µT": 1e-6, "nT": 1e-9, "G": 1e-4})
_u("Campo magnético H", {"A/m": 1, "kA/m": 1e3, "Oe": 79.5774715})
_u("Flujo magnético", {"Wb": 1, "mWb": 1e-3, "µWb": 1e-6, "V·s": 1, "Mx": 1e-8})
_u("Actividad radiactiva", {"Bq": 1, "kBq": 1e3, "MBq": 1e6, "GBq": 1e9, "TBq": 1e12, "Ci": 3.7e10, "mCi": 3.7e7, "uCi": 3.7e4, "µCi": 3.7e4, "nCi": 37})
_u("Dosis absorbida", {"Gy": 1, "mGy": 1e-3, "µGy": 1e-6, "rd": 0.01})
_u("Dosis equivalente", {"Sv": 1, "mSv": 1e-3, "µSv": 1e-6, "uSv": 1e-6, "rem": 0.01, "mrem": 1e-5})
_u("Exposición a radiación", {"C/kg": 1, "R": 2.58e-4, "mR": 2.58e-7})
_u("Iluminancia", {"lx": 1, "fc": 10.763910417, "phot": 1e4})
_u("Concentración molar", {"mol/L": 1, "mmol/L": 1e-3, "µmol/L": 1e-6, "mol/m3": 1e-3})
_u("Datos", {"bit": 0.125, "kbit": 125, "Mbit": 125000, "Gbit": 1.25e8, "B": 1, "kB": 1e3, "MB": 1e6, "GB": 1e9, "TB": 1e12, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "TiB": 1024 ** 4})
_u("Velocidad de datos", {"bps": 1, "kbps": 1e3, "Mbps": 1e6, "Gbps": 1e9, "B/s": 8, "kB/s": 8e3, "MB/s": 8e6, "GB/s": 8e9})
TEMP = {"°C", "°F", "K", "°R", "°Re", "C", "F", "degC", "degF"}
FUEL = {"km/L": 1.0, "mpg": 0.425143707, "mpgUK": 0.354006189}


def convert_units(x, a, b):
    if a in TEMP and b in TEMP:
        k = (x + 273.15 if a in ("°C", "C", "degC") else (x - 32) * 5 / 9 + 273.15 if a in ("°F", "F", "degF")
             else x * 5 / 9 if a == "°R" else x * 1.25 + 273.15 if a == "°Re" else x)
        return (k - 273.15 if b in ("°C", "C", "degC") else (k - 273.15) * 9 / 5 + 32 if b in ("°F", "F", "degF")
                else k * 9 / 5 if b == "°R" else (k - 273.15) * 0.8 if b == "°Re" else k)
    if (a in FUEL or a == "L/100km") and (b in FUEL or b == "L/100km"):
        kml = 100 / x if a == "L/100km" else x * FUEL[a]
        return 100 / kml if b == "L/100km" else kml / FUEL[b]
    if a not in UNITS or b not in UNITS:
        raise ValueError("Unidad desconocida: " + (a if a not in UNITS else b))
    if UNITS[a][0] != UNITS[b][0]:
        raise ValueError(f"No se puede convertir {UNITS[a][0].lower()} a {UNITS[b][0].lower()}.")
    return x * UNITS[a][1] / UNITS[b][1]


@calc("Normas y conversiones", "Conversor de unidades (todas las equivalencias)", "Escribí los símbolos (m, in, kg, lb, psi, atm, µF, kΩ, Ci, rem, MB/s, °C, °F, mpg, L/100km…). Muestra la equivalencia en TODAS las unidades de esa magnitud.",
      [N_("x", "Valor", "1"), T_("a", "De", "atm"), T_("b", "A", "psi")])
def _unit(v):
    a, b = v["a"].strip(), v["b"].strip()
    r = convert_units(v["x"], a, b)
    out = [row(f"{v['x']:g} {a} =", Plain(r), b)]
    if a in UNITS:
        cat = UNITS[a][0]
        out.append(row(f"— Magnitud: {cat} —", ""))
        out += [row(f"  {v['x']:g} {a} en {u}", Plain(convert_units(v["x"], a, u))) for u, (c, f) in sorted(UNITS.items(), key=lambda kv: -kv[1][1]) if c == cat and u != a and u not in ("ohm", "kohm", "Mohm", "mohm", "uF", "uH", "uV", "uA", "uW", "uS", "uC", "um", "ug", "us", "uT", "uCi", "uSv", "Nm", "Fd")]
    elif a in TEMP:
        out += [row("— Temperatura —", "")] + [row(f"  en {u}", Plain(convert_units(v["x"], a, u))) for u in ("°C", "°F", "K", "°R", "°Re") if u != a]
    elif a in FUEL or a == "L/100km":
        out += [row("— Rendimiento de combustible —", "")] + [row(f"  en {u}", Plain(convert_units(v["x"], a, u))) for u in ("km/L", "mpg", "mpgUK", "L/100km") if u != a]
    return out


@calc("Normas y conversiones", "Unidades disponibles por magnitud", "Lista de todos los símbolos que entiende el conversor.", [C_("m", "Magnitud", ["(todas)"] + sorted(set(CAT_ORDER)) + ["Temperatura", "Rendimiento de combustible"])])
def _units_list(v):
    if v["m"] == "Temperatura":
        return [row("Temperatura", "°C  °F  K  °R  °Re  (también C, F, degC, degF)")]
    if v["m"].startswith("Rendimiento"):
        return [row("Rendimiento", "km/L  mpg  mpgUK  L/100km")]
    cats = CAT_ORDER if v["m"] == "(todas)" else [v["m"]]
    return [row(c, "  ".join(u for u, (cc, f) in UNITS.items() if cc == c)) for c in cats]



# ---- Física
@calc("Física", "Cinemática (MRUA)", "x = x0 + v0·t + ½at², v = v0 + at.",
      [N_("v0", "v0", "0", "m/s"), N_("a", "a", "9.81", "m/s²"), N_("t", "t", "3", "s"), N_("x0", "x0", "0", "m")])
def _kin(v):
    vf = v["v0"] + v["a"] * v["t"]
    x = v["x0"] + v["v0"] * v["t"] + 0.5 * v["a"] * v["t"] ** 2
    return [row("Velocidad final", vf, "m/s"), row("Posición", x, "m"), row("Desplazamiento", x - v["x0"], "m"), row("Velocidad media", (x - v["x0"]) / v["t"], "m/s")]


@calc("Física", "Tiro oblicuo", "Alcance, altura máxima y tiempo de vuelo.",
      [N_("v", "v0", "30", "m/s"), N_("a", "Ángulo", "45", "°"), N_("h", "Altura inicial", "0", "m"), N_("g", "g", "9.80665", "m/s²")])
def _proj(v):
    a = math.radians(v["a"])
    vy, vx = v["v"] * math.sin(a), v["v"] * math.cos(a)
    t = (vy + math.sqrt(vy * vy + 2 * v["g"] * v["h"])) / v["g"]
    return [row("Tiempo de vuelo", t, "s"), row("Alcance", vx * t, "m"), row("Altura máxima", v["h"] + vy * vy / (2 * v["g"]), "m"),
            row("Velocidad al llegar", math.hypot(vx, vy - v["g"] * t), "m/s")]


@calc("Física", "Energía y momento", "Ec = ½mv², Ep = mgh, p = mv.",
      [N_("m", "Masa", "1", "kg"), N_("v", "Velocidad", "10", "m/s"), N_("h", "Altura", "5", "m")])
def _en(v):
    ec, ep = 0.5 * v["m"] * v["v"] ** 2, v["m"] * 9.80665 * v["h"]
    return [row("Energía cinética", ec, "J"), row("Energía potencial", ep, "J"), row("Energía mecánica", ec + ep, "J"), row("Momento lineal", v["m"] * v["v"], "kg·m/s")]


@calc("Física", "Péndulo simple", "T = 2π√(L/g) (ángulos chicos).", [N_("l", "Longitud", "1", "m"), N_("g", "g", "9.80665", "m/s²")])
def _pen(v):
    t = 2 * math.pi * math.sqrt(v["l"] / v["g"])
    return [row("Período", t, "s"), row("Frecuencia", 1 / t, "Hz")]


@calc("Física", "Gases ideales (PV = nRT)", "Dejá UNA variable en blanco (SI: Pa, m³, mol, K).",
      [O_("p", "Presión", "101325", "Pa"), O_("v", "Volumen", "0.0224", "m³"), O_("n", "Moles", "1", "mol"), O_("t", "Temperatura", "", "K")])
def _gas(v):
    R = 8.314462618
    blank = [k for k in "pvnt" if v[k] is None]
    if len(blank) != 1:
        raise ValueError("Dejá exactamente un campo en blanco.")
    p, V, n, T = v["p"], v["v"], v["n"], v["t"]
    if blank[0] == "p": p = n * R * T / V
    elif blank[0] == "v": V = n * R * T / p
    elif blank[0] == "n": n = p * V / (R * T)
    else: T = p * V / (n * R)
    return [row("Presión", p, "Pa"), row("Volumen", V, "m³"), row("Moles", n, "mol"), row("Temperatura", T, "K"), row("Temperatura", T - 273.15, "°C")]


@calc("Física", "Relatividad especial", "Factor de Lorentz, dilatación, contracción y energía.",
      [N_("v", "Velocidad", "0.8"), C_("u", "Unidad", ["fracción de c", "m/s", "km/s"]), N_("m", "Masa en reposo", "1", "kg")])
def _rel(v):
    c = 299792458.0
    b = v["v"] if v["u"].startswith("frac") else v["v"] / c if v["u"] == "m/s" else v["v"] * 1e3 / c
    if not 0 <= b < 1:
        raise ValueError("La velocidad debe estar entre 0 y c.")
    g = 1 / math.sqrt(1 - b * b)
    return [row("β = v/c", b), row("γ", g), row("Dilatación: 1 s propio →", g, "s"), row("Contracción: 1 m propio →", 1 / g, "m"),
            row("Energía en reposo", v["m"] * c * c, "J"), row("Energía cinética", (g - 1) * v["m"] * c * c, "J"),
            row("Energía total", g * v["m"] * c * c, "J"), row("Momento", g * v["m"] * b * c, "kg·m/s")]


@calc("Física", "Desintegración radiactiva", "N(t) = N0·2^(−t/T½).",
      [N_("n0", "Cantidad inicial N0 (o A0)", "1000"), N_("th", "Semivida T½", "8.02", ""), N_("t", "Tiempo t", "30", ""),
       C_("u", "Unidad de tiempo (T½ y t)", ["días", "s", "min", "h", "años"])])
def _dec(v):
    f = {"s": 1, "min": 60, "h": 3600, "días": 86400, "años": 3.15576e7}[v["u"]]
    th, t = v["th"] * f, v["t"] * f
    lam = math.log(2) / th
    nt = v["n0"] * 2 ** (-t / th)
    return [row("N(t)", nt), row("Fracción restante", nt / v["n0"] * 100, "%"), row("λ", lam, "1/s"), row("Vida media τ", 1 / lam / f, v["u"]),
            row("Actividad inicial λN0", lam * v["n0"], "Bq"), row("Actividad en t", lam * nt, "Bq"), row("Tiempo hasta el 1%", th * math.log2(100) / f, v["u"])]


@calc("Física", "Atenuación de radiación (blindaje)", "I = I0·e^(−μx), capa hemirreductora y decirreductora.",
      [N_("mu", "μ (coef. de atenuación lineal)", "0.7", "1/cm"), N_("x", "Espesor", "2", "cm")])
def _shield(v):
    return [row("I/I0", math.exp(-v["mu"] * v["x"])), row("Atenuación", (1 - math.exp(-v["mu"] * v["x"])) * 100, "%"),
            row("HVL (capa hemirreductora)", math.log(2) / v["mu"], "cm"), row("TVL (capa decirreductora)", math.log(10) / v["mu"], "cm"),
            row("Camino libre medio", 1 / v["mu"], "cm")]


@calc("Física", "Masa ↔ energía (E = mc²)", "Conversión con unidades nucleares.",
      [N_("m", "Masa", "1", ""), C_("u", "Unidad", ["u (uma)", "kg", "g", "MeV/c²"])])
def _emc(v):
    c = 299792458.0
    kg = {"u (uma)": 1.66053906660e-27, "kg": 1.0, "g": 1e-3, "MeV/c²": 1.602176634e-13 / c ** 2}[v["u"]] * v["m"]
    e = kg * c * c
    return [row("Masa", kg, "kg"), row("Energía", e, "J"), row("Energía", e / 1.602176634e-19, "eV"), row("Energía", e / 3.6e6, "kWh"), row("Equivalente en TNT", e / 4.184e9, "t")]


@calc("Física", "Fotón: energía, frecuencia y λ", "Completá UNO de los tres.",
      [O_("l", "Longitud de onda", "500", "nm"), O_("f", "Frecuencia", "", "Hz"), O_("e", "Energía", "", "eV")])
def _ph(v):
    h, c, q = 6.62607015e-34, 299792458.0, 1.602176634e-19
    g = [k for k in "lfe" if v[k] is not None]
    if len(g) != 1:
        raise ValueError("Completá un solo campo.")
    f = c / (v["l"] * 1e-9) if g[0] == "l" else v["f"] if g[0] == "f" else v["e"] * q / h
    return [row("Frecuencia", f, "Hz"), row("Longitud de onda", c / f, "m"), row("Energía", h * f / q, "eV"), row("Energía", h * f, "J"), row("Momento", h * f / c, "kg·m/s")]


@calc("Física", "Cuerpo negro (Wien y Stefan–Boltzmann)", "λ_max y potencia radiada.", [N_("t", "Temperatura", "5772", "K"), O_("a", "Área", "1", "m²")])
def _bb(v):
    out = [row("λ máxima (Wien)", 2.897771955e-3 / v["t"], "m"), row("Emitancia radiante σT⁴", 5.670374419e-8 * v["t"] ** 4, "W/m²")]
    if v["a"]:
        out.append(row("Potencia total", 5.670374419e-8 * v["t"] ** 4 * v["a"], "W"))
    return out


@calc("Física", "Ley de Coulomb", "F, campo y energía potencial entre dos cargas puntuales.",
      [N_("q1", "q1", "1u", "C"), N_("q2", "q2", "-2u", "C"), N_("r", "Distancia", "0.1", "m")])
def _cou(v):
    k = 8.9875517923e9
    return [row("Fuerza", k * v["q1"] * v["q2"] / v["r"] ** 2, "N"), row("Campo de q1 en r", k * v["q1"] / v["r"] ** 2, "V/m"),
            row("Energía potencial", k * v["q1"] * v["q2"] / v["r"], "J"), row("Potencial de q1 en r", k * v["q1"] / v["r"], "V")]


@calc("Física", "Lente delgada", "1/f = 1/do + 1/di.", [N_("f", "Distancia focal", "10", "cm"), N_("do", "Distancia al objeto", "30", "cm")])
def _lens(v):
    di = 1 / (1 / v["f"] - 1 / v["do"])
    return [row("Distancia a la imagen", di, "cm"), row("Aumento", -di / v["do"]), row("Imagen", "real e invertida" if di > 0 else "virtual y derecha")]


@calc("Física", "Velocidad del sonido en el aire", "v = 331.3·√(1 + T/273.15).", [N_("t", "Temperatura", "20", "°C")])
def _snd(v):
    return [row("Velocidad del sonido", 331.3 * math.sqrt(1 + v["t"] / 273.15), "m/s")]


# ---- Química
ATOM = dict(H=1.008, D=2.014, He=4.0026, Li=6.94, Be=9.0122, B=10.81, C=12.011, N=14.007, O=15.999, F=18.998, Ne=20.180, Na=22.990, Mg=24.305,
            Al=26.982, Si=28.085, P=30.974, S=32.06, Cl=35.45, Ar=39.948, K=39.098, Ca=40.078, Sc=44.956, Ti=47.867, V=50.942, Cr=51.996,
            Mn=54.938, Fe=55.845, Co=58.933, Ni=58.693, Cu=63.546, Zn=65.38, Ga=69.723, Ge=72.630, As=74.922, Se=78.971, Br=79.904, Kr=83.798,
            Rb=85.468, Sr=87.62, Y=88.906, Zr=91.224, Nb=92.906, Mo=95.95, Tc=98.0, Ru=101.07, Rh=102.91, Pd=106.42, Ag=107.87, Cd=112.41,
            In=114.82, Sn=118.71, Sb=121.76, Te=127.60, I=126.90, Xe=131.29, Cs=132.91, Ba=137.33, La=138.91, Ce=140.12, Pr=140.91, Nd=144.24,
            Sm=150.36, Eu=151.96, Gd=157.25, Tb=158.93, Dy=162.50, Ho=164.93, Er=167.26, Tm=168.93, Yb=173.05, Lu=174.97, Hf=178.49,
            Ta=180.95, W=183.84, Re=186.21, Os=190.23, Ir=192.22, Pt=195.08, Au=196.97, Hg=200.59, Tl=204.38, Pb=207.2, Bi=208.98, Po=209.0,
            Rn=222.0, Ra=226.0, Th=232.04, U=238.03, Pu=244.0)


def parse_formula(s):
    s = s.replace("·", ".").replace("•", ".")
    total = {}
    for part in s.split("."):
        m = re.match(r"^(\d+)(.*)$", part)
        mult, body = (int(m.group(1)), m.group(2)) if m else (1, part)
        stack, i = [{}], 0
        while i < len(body):
            ch = body[i]
            if ch in "([":
                stack.append({})
                i += 1
            elif ch in ")]":
                j, n = i + 1, ""
                while j < len(body) and body[j].isdigit():
                    n += body[j]
                    j += 1
                top = stack.pop()
                for k, c in top.items():
                    stack[-1][k] = stack[-1].get(k, 0) + c * int(n or 1)
                i = j
            else:
                m = re.match(r"([A-Z][a-z]?)(\d*)", body[i:])
                if not m or m.group(1) not in ATOM:
                    raise ValueError(f"Elemento no reconocido cerca de '{body[i:i + 3]}'")
                stack[-1][m.group(1)] = stack[-1].get(m.group(1), 0) + int(m.group(2) or 1)
                i += len(m.group(0))
        for k, c in stack[0].items():
            total[k] = total.get(k, 0) + c * mult
    return total


@calc("Química", "Masa molar de una fórmula", "Admite paréntesis e hidratos: Ca(OH)2, CuSO4·5H2O, Al2(SO4)3.",
      [T_("f", "Fórmula", "H2SO4"), O_("m", "Masa de muestra (opcional)", "10", "g")])
def _mm(v):
    comp = parse_formula(v["f"])
    M = sum(ATOM[k] * c for k, c in comp.items())
    out = [row("Masa molar", M, "g/mol")]
    out += [row(f"  {k}: {c} átomo(s)", ATOM[k] * c / M * 100, "%") for k, c in comp.items()]
    if v["m"] is not None:
        n = v["m"] / M
        out += [row("Moles en la muestra", n, "mol"), row("Moléculas", n * 6.02214076e23)]
    return out


@calc("Química", "Molaridad y diluciones", "C1·V1 = C2·V2: dejá UNO en blanco.",
      [O_("c1", "C1", "2", "mol/L"), O_("v1", "V1", "", "L"), O_("c2", "C2", "0.5", "mol/L"), O_("v2", "V2", "1", "L")])
def _dil(v):
    b = [k for k in ("c1", "v1", "c2", "v2") if v[k] is None]
    if len(b) != 1:
        raise ValueError("Dejá exactamente un campo en blanco.")
    c1, v1, c2, v2 = v["c1"], v["v1"], v["c2"], v["v2"]
    if b[0] == "c1": c1 = c2 * v2 / v1
    elif b[0] == "v1": v1 = c2 * v2 / c1
    elif b[0] == "c2": c2 = c1 * v1 / v2
    else: v2 = c1 * v1 / c2
    return [row("C1", c1, "mol/L"), row("V1", v1, "L"), row("C2", c2, "mol/L"), row("V2", v2, "L"), row("Solvente a agregar", v2 - v1, "L")]


@calc("Química", "pH y pOH", "Completá UNO: pH, pOH, [H⁺] o [OH⁻] (a 25 °C).",
      [O_("ph", "pH", "3"), O_("poh", "pOH", ""), O_("h", "[H⁺]", "", "mol/L"), O_("oh", "[OH⁻]", "", "mol/L")])
def _ph2(v):
    g = [k for k in ("ph", "poh", "h", "oh") if v[k] is not None]
    if len(g) != 1:
        raise ValueError("Completá un solo campo.")
    ph = v["ph"] if g[0] == "ph" else 14 - v["poh"] if g[0] == "poh" else -math.log10(v["h"]) if g[0] == "h" else 14 + math.log10(v["oh"])
    return [row("pH", ph), row("pOH", 14 - ph), row("[H⁺]", 10 ** -ph, "mol/L"), row("[OH⁻]", 10 ** (ph - 14), "mol/L"),
            row("Carácter", "ácido" if ph < 7 else "básico" if ph > 7 else "neutro")]


@calc("Química", "Ácido o base débil", "pH con la ecuación cuadrática exacta (Ka o Kb).",
      [N_("k", "Ka (o Kb)", "1.8e-5"), N_("c", "Concentración", "0.1", "mol/L"), C_("t", "Es", ["Ácido débil", "Base débil"])])
def _weak(v):
    k, c = v["k"], v["c"]
    x = (-k + math.sqrt(k * k + 4 * k * c)) / 2
    ph = -math.log10(x) if v["t"].startswith("Á") else 14 + math.log10(x)
    return [row("pH", ph), row("Grado de ionización", x / c * 100, "%"), row("Concentración ionizada", x, "mol/L"), row("pKa/pKb", -math.log10(k))]


# ---- Matemática
def poly_rows(coefs):
    cs = [sp.nsimplify(c, rational=True) for c in coefs]
    while cs and cs[0] == 0:
        cs.pop(0)
    if len(cs) < 2:
        raise ValueError("El polinomio debe tener grado ≥ 1 (coeficiente principal distinto de 0).")
    p = sp.Poly(cs, X)
    n = p.degree()
    out = [row("Polinomio", sp.pretty(p.as_expr(), use_unicode=True).replace("\n", " ")), row("Grado", float(n))]
    exact = sp.roots(p, multiple=True)
    num = sorted(p.nroots(n=15, maxsteps=500), key=lambda z: (round(float(sp.re(z)), 9), float(sp.im(z))))
    if len(exact) == n and all(sp.count_ops(r) <= 70 for r in exact):
        for i, r in enumerate(sorted(exact, key=lambda z: (round(float(sp.re(sp.N(z))), 9), float(sp.im(sp.N(z)))))):
            out.append(row(f"x{i + 1} (exacta)", str(sp.simplify(r)) if sp.count_ops(r) < 25 else str(r)))
    elif len(exact) == n:
        out.append(row("Raíces exactas", "(forma exacta muy larga; ver aproximaciones)"))
    else:
        out.append(row("Raíces exactas", "no hay fórmula general en radicales para grado ≥ 5 (solo numéricas)" if n >= 5 else "no disponible"))
    for i, r in enumerate(num):
        z = complex(r)
        out.append(row(f"x{i + 1} ≈", f"{z.real:.10g}" if abs(z.imag) < 1e-12 else f"{z.real:.10g} {'+' if z.imag >= 0 else '−'} {abs(z.imag):.10g}i"))
    if n == 2:
        a, b, c = cs
        out.append(row("Discriminante", float(b * b - 4 * a * c)))
    out.append(row("Factorización", str(sp.factor(p.as_expr()))))
    out.append(row("Suma de raíces (−an−1/an)", float(-cs[1] / cs[0])))
    out.append(row("Producto de raíces", float((-1) ** n * cs[-1] / cs[0])))
    return out


@calc("Matemática", "Ecuación lineal  ax + b = 0", "Grado 1.", [N_("a", "a", "2"), N_("b", "b", "-6")])
def _p1(v):
    return poly_rows([v["a"], v["b"]])


@calc("Matemática", "Ecuación cuadrática  ax² + bx + c = 0", "Grado 2 (fórmula general).", [N_("a", "a", "1"), N_("b", "b", "-3"), N_("c", "c", "2")])
def _p2(v):
    return poly_rows([v["a"], v["b"], v["c"]])


@calc("Matemática", "Ecuación cúbica  ax³ + bx² + cx + d = 0", "Grado 3 (Cardano).", [N_("a", "a", "1"), N_("b", "b", "-6"), N_("c", "c", "11"), N_("d", "d", "-6")])
def _p3(v):
    return poly_rows([v["a"], v["b"], v["c"], v["d"]])


@calc("Matemática", "Ecuación cuártica  ax⁴ + bx³ + cx² + dx + e = 0", "Grado 4 (Ferrari).",
      [N_("a", "a", "1"), N_("b", "b", "-10"), N_("c", "c", "35"), N_("d", "d", "-50"), N_("e", "e", "24")])
def _p4(v):
    return poly_rows([v["a"], v["b"], v["c"], v["d"], v["e"]])


@calc("Matemática", "Polinomio de grado n", "Coeficientes de mayor a menor grado, separados por coma (ej: 1, 0, -5, 0, 4 → x⁴ − 5x² + 4). Cualquier grado.",
      [T_("c", "Coeficientes", "1, 0, 0, 0, 0, -1")])
def _pn(v):
    return poly_rows(nums(v["c"]))


@calc("Matemática", "Estadística de una lista", "Media, mediana, desvío, mínimo, máximo y suma.", [T_("l", "Datos", "2, 4, 4, 4, 5, 5, 7, 9")])
def _st(v):
    d = sorted(nums(v["l"]))
    n = len(d)
    m = sum(d) / n
    var = sum((x - m) ** 2 for x in d) / n
    return [row("n", float(n)), row("Suma", sum(d)), row("Media", m), row("Mediana", d[n // 2] if n % 2 else (d[n // 2 - 1] + d[n // 2]) / 2),
            row("Desvío poblacional", math.sqrt(var)), row("Desvío muestral", math.sqrt(var * n / (n - 1)) if n > 1 else 0.0),
            row("Mínimo", d[0]), row("Máximo", d[-1])]


@calc("Matemática", "Bases numéricas", "Escribí el número y su base (la que quieras, de 2 a 62); acepta negativos y parte fraccionaria. «Base de salida» también es libre.",
      [T_("x", "Número", "255"), T_("b", "Base de entrada", "10"), T_("o", "Base de salida (opcional)", "7")])
def _base(v):
    try:
        b = int(v["b"].strip())
        o = int(v["o"].strip()) if v["o"].strip() else None
    except ValueError:
        raise ValueError("Las bases tienen que ser números enteros de 2 a 62.")
    n = base_parse(v["x"], b)
    out = [row("Valor exacto", str(n) if n.denominator == 1 else f"{n.numerator}/{n.denominator}"), row("Decimal", base_fmt(n, 10))]
    if o is not None:
        if not 2 <= o <= 62:
            raise ValueError("La base de salida tiene que estar entre 2 y 62.")
        out.append(row(f"En base {o}", base_fmt(n, o)))
    for bb, nm in ((2, "Binario"), (3, "Ternario"), (8, "Octal"), (12, "Docenal"), (16, "Hexadecimal"), (20, "Vigesimal"), (32, "Base 32"), (36, "Base 36"), (60, "Sexagesimal (0-9 A-Z a-x)")):
        out.append(row(f"{nm} (base {bb})", base_fmt(n, bb)))
    return out


# ---- v7: electrónica, microcontroladores y redes
@calc("Electrónica", "Par de resistencias E12/E24/E96 para una relación", "Realimentación Vout = Vref·(1+R1/R2) o divisor Vout = Vin·R2/(R1+R2). Busca los 5 mejores pares normalizados.",
      [C_("t", "Esquema", ["Realimentación: Vout = Vref·(1+R1/R2)", "Divisor: Vout = Vin·R2/(R1+R2)"]), N_("vref", "Vref (o Vin)", "1.25", "V"),
       N_("vo", "Vout deseada", "5", "V"), C_("ser", "Serie", ["E24", "E96", "E192", "E48", "E12"]), N_("rmin", "R2 mínima", "1k", "Ω"), N_("rmax", "R2 máxima", "100k", "Ω")])
def _pair(v):
    import bisect
    fb = v["t"].startswith("Real")
    k = v["vo"] / v["vref"] - 1 if fb else v["vref"] / v["vo"] - 1
    if k <= 0:
        raise ValueError("Con ese esquema Vout debe ser " + ("mayor que Vref." if fb else "menor que Vin."))
    base = SERIES[v["ser"]]
    allv = sorted(b * 10.0 ** d for d in range(-1, 9) for b in base)
    out = {}
    for r2 in allv:
        if not v["rmin"] * 0.9999 <= r2 <= v["rmax"] * 1.0001:
            continue
        i = bisect.bisect_left(allv, k * r2)
        for r1 in allv[max(0, i - 1):i + 1]:
            vo = v["vref"] * (1 + r1 / r2) if fb else v["vref"] * r2 / (r1 + r2)
            out[(r1, r2)] = (abs(vo - v["vo"]) / v["vo"], vo)
    best = sorted(out.items(), key=lambda kv: (round(kv[1][0], 9), kv[0][0] + kv[0][1]))[:5]
    rows = [row("Relación R1/R2 necesaria", k)]
    for n, ((r1, r2), (e, vo)) in enumerate(best, 1):
        rows.append(row(f"{n}) R1 = {eng(r1, 'Ω')}   R2 = {eng(r2, 'Ω')}", f"Vout = {vo:.5g} V   error {e * 100:.3f} %"))
    return rows


@calc("Electrónica", "Ruido térmico (Johnson) de una resistencia", "vn = √(4·k·T·R·B), in = √(4·k·T·B/R).",
      [N_("r", "R", "10k", "Ω"), N_("b", "Ancho de banda", "20k", "Hz"), N_("t", "Temperatura", "25", "°C")])
def _jn(v):
    kT = 1.380649e-23 * (v["t"] + 273.15)
    vn = math.sqrt(4 * kT * v["r"] * v["b"])
    return [row("Tensión de ruido (RMS)", vn, "V"), row("Pico a pico (≈6.6σ)", vn * 6.6, "V"), row("Densidad espectral", math.sqrt(4 * kT * v["r"]), "V/√Hz"),
            row("Corriente de ruido (RMS)", math.sqrt(4 * kT * v["b"] / v["r"]), "A"), row("Relativo a 1 V", 20 * math.log10(vn), "dBV")]


@calc("Electrónica", "ADC / DAC: LSB, SNR y ENOB", "LSB = Vref/2^N; SNR ideal = 6.02·N + 1.76 dB; ENOB = (SINAD − 1.76)/6.02.",
      [N_("vref", "Vref (fondo de escala)", "3.3", "V"), N_("n", "Resolución", "12", "bits"), O_("sinad", "SINAD medida (opcional)", "", "dB"), O_("res", "Resolución buscada (opcional)", "", "V")])
def _adcq(v):
    n, lsb = v["n"], v["vref"] / 2 ** v["n"]
    out = [row("LSB", lsb, "V"), row("Niveles", float(2 ** int(n))), row("Ruido de cuantización (RMS)", lsb / math.sqrt(12), "V"),
           row("SNR ideal", 6.02 * n + 1.76, "dB"), row("Rango dinámico ideal", 6.02 * n, "dB")]
    if v["sinad"] is not None:
        out.append(row("ENOB", (v["sinad"] - 1.76) / 6.02, "bits"))
    if v["res"]:
        out.append(row("Bits necesarios para esa resolución", float(math.ceil(math.log2(v["vref"] / v["res"])))))
    return out


@calc("Microcontroladores", "Timer STM32: PSC y ARR", "f_out = f_clk/((PSC+1)·(ARR+1)). Lista las 3 mejores combinaciones: menor error y, a igual error, más resolución (ARR más grande).",
      [N_("fclk", "Reloj del timer", "72M", "Hz"), N_("f", "Frecuencia deseada", "1k", "Hz"), C_("bits", "Ancho del contador", ["16 bits", "32 bits"])])
def _tim(v):
    mx = 65535 if v["bits"].startswith("16") else 4294967295
    N = v["fclk"] / v["f"]
    if N < 2:
        raise ValueError("La frecuencia deseada es demasiado alta para ese reloj.")
    psc = np.arange(0, min(65535, int(N)) + 1, dtype=np.float64)
    arr = np.rint(N / (psc + 1)) - 1
    ok = (arr >= 1) & (arr <= mx)
    psc, arr = psc[ok], arr[ok]
    if psc.size == 0:
        raise ValueError("No hay PSC/ARR posibles: la frecuencia es muy baja para ese ancho de contador.")
    fo = v["fclk"] / ((psc + 1) * (arr + 1))
    err = np.abs(fo - v["f"]) / v["f"]
    order = np.lexsort((-arr, np.round(err, 12)))[:3]
    out = []
    for n, i in enumerate(order, 1):
        out.append(row(f"{n}) PSC = {int(psc[i])}   ARR = {int(arr[i])}", f"f = {eng(float(fo[i]), 'Hz', 8)}   error {err[i] * 1e6:.3g} ppm"))
    i = order[0]
    return out + [row("Paso del contador (1 tick)", (psc[i] + 1) / v["fclk"], "s"), row("Período", (psc[i] + 1) * (arr[i] + 1) / v["fclk"], "s"),
                  row("PWM: pasos de resolución", float(arr[i] + 1)), row("Duty 50 % → CCR", float(round((arr[i] + 1) / 2)))]


@calc("Microcontroladores", "UART: error de baudrate (BRR)", "USARTDIV = f_clk/(16·baud) con sobremuestreo ×16 (fracción de 4 bits) o f_clk/(8·baud) con ×8 (3 bits).",
      [N_("fclk", "Reloj del periférico (PCLK)", "72M", "Hz"), N_("baud", "Baudrate deseado", "115200", "bps"), C_("os", "Sobremuestreo", ["×16", "×8"])])
def _uart(v):
    os_ = 16 if v["os"].endswith("16") else 8
    fb = 4 if os_ == 16 else 3
    div = v["fclk"] / (os_ * v["baud"])
    q = int(round(div * 2 ** fb))
    if q < 2 ** fb:
        raise ValueError("El baudrate es demasiado alto para ese reloj.")
    mant, frac = divmod(q, 2 ** fb)
    real = v["fclk"] / (os_ * q / 2 ** fb)
    err = (real - v["baud"]) / v["baud"] * 100
    veredicto = "excelente" if abs(err) < 0.5 else "bien" if abs(err) < 2 else "justo (el receptor suma su propio error)" if abs(err) < 3 else "no usable"
    return [row("USARTDIV exacto", div), row("Mantisa / fracción", f"{mant} / {frac}"), row("BRR", f"0x{(mant << 4) | frac:04X}"),
            row("Baudrate real", real, "bps"), row("Error", err, "%"), row("Veredicto", veredicto)]


@calc("Microcontroladores", "ADC STM32: impedancia de fuente máxima", "R_AIN(máx) = Ts/(f_ADC·C_ADC·ln(2^(N+2))) − R_ADC (AN2834). Valores de ejemplo de la familia F1; mirá tu hoja de datos.",
      [N_("ts", "Tiempo de muestreo", "55.5", "ciclos"), N_("fadc", "Reloj del ADC", "12M", "Hz"), N_("cadc", "C_ADC", "8p", "F"), N_("radc", "R_ADC", "1k", "Ω"),
       N_("n", "Resolución", "12", "bits"), O_("rs", "R de tu fuente (para verificar)", "10k", "Ω")])
def _adcz(v):
    k = v["fadc"] * v["cadc"] * math.log(2 ** (v["n"] + 2))
    out = [row("R de fuente máxima", v["ts"] / k - v["radc"], "Ω"), row("Tiempo de muestreo", v["ts"] / v["fadc"], "s")]
    if v["rs"] is not None:
        need = (v["rs"] + v["radc"]) * k
        out.append(row("Ciclos mínimos para tu fuente", need))
        f1 = [1.5, 7.5, 13.5, 28.5, 41.5, 55.5, 71.5, 239.5]
        out.append(row("Siguiente tiempo F1 disponible", next((f"{c} ciclos" for c in f1 if c >= need), "ninguno alcanza: bajá f_ADC o poné un buffer")))
    return out


@calc("Microcontroladores", "I²C: resistencias pull-up", "Rp(mín) = (Vdd − V_OL)/I_OL; Rp(máx) = t_r/(0.8473·C_b).",
      [N_("vdd", "Vdd", "3.3", "V"), N_("cb", "Capacidad del bus", "100p", "F"), C_("m", "Modo", ["Estándar 100 kHz (tr 1000 ns)", "Rápido 400 kHz (tr 300 ns)", "Rápido+ 1 MHz (tr 120 ns)"]),
       N_("iol", "I_OL", "3m", "A"), N_("vol", "V_OL máxima", "0.4", "V")])
def _i2c(v):
    tr = 1000e-9 if v["m"].startswith("Est") else 120e-9 if "+" in v["m"] else 300e-9
    lo, hi = (v["vdd"] - v["vol"]) / v["iol"], tr / (0.8473 * v["cb"])
    out = [row("Rp mínima", lo, "Ω"), row("Rp máxima", hi, "Ω")]
    if lo >= hi:
        return out + [row("Resultado", "no hay valor posible: bajá la capacidad del bus, la velocidad o subí I_OL")]
    g = nearest(math.sqrt(lo * hi), "E24")
    return out + [row("Recomendada (E24, media geométrica)", g, "Ω"), row("Corriente con el bus en bajo", v["vdd"] / g, "A"), row("Tiempo de subida real", 0.8473 * g * v["cb"], "s")]


@calc("Redes", "Subredes IPv4 (CIDR / VLSM)", "Dirección con prefijo (192.168.1.37/24). Con un prefijo mayor en el segundo campo, lista las subredes resultantes.",
      [T_("ip", "Dirección/prefijo", "192.168.1.37/24"), O_("p2", "Dividir en subredes de prefijo", "26", "")])
def _cidr(v):
    import ipaddress
    it = ipaddress.ip_interface(v["ip"].strip())
    net = it.network
    hosts = max(net.num_addresses - 2, 0) if net.prefixlen < 31 else net.num_addresses
    first, last = (net.network_address + 1, net.broadcast_address - 1) if net.prefixlen < 31 else (net.network_address, net.broadcast_address)
    out = [row("Dirección", str(it.ip)), row("Red", f"{net.network_address}/{net.prefixlen}"), row("Máscara", str(net.netmask)), row("Wildcard", str(net.hostmask)),
           row("Broadcast", str(net.broadcast_address)), row("Primer / último host", f"{first} – {last}"), row("Hosts útiles", float(hosts)),
           row("Privada", "sí" if it.ip.is_private else "no")]
    if v["p2"] is not None:
        p2 = int(v["p2"])
        if not net.prefixlen < p2 <= 32:
            raise ValueError(f"El prefijo de las subredes debe estar entre /{net.prefixlen + 1} y /32.")
        subs = list(net.subnets(new_prefix=p2))
        out.append(row(f"Subredes /{p2}", f"{len(subs)} de {max(subs[0].num_addresses - 2, 0)} hosts útiles"))
        for i, s_ in enumerate(subs[:8], 1):
            out.append(row(f"  {i}) {s_}", f"{s_.network_address + (1 if p2 < 31 else 0)} – {s_.broadcast_address - (1 if p2 < 31 else 0)}"))
        if len(subs) > 8:
            out.append(row("  …", f"y {len(subs) - 8} más"))
    return out


@calc("Microcontroladores", "IEEE-754: float32 / float64 y bits", "Valor decimal (3.14159) o patrón hexadecimal (0x40490FDB) → signo, exponente, mantisa y valor realmente almacenado.",
      [T_("x", "Valor o 0x…", "3.14159"), C_("t", "Formato", ["float32", "float64"])])
def _ieee(v):
    import struct
    d32 = v["t"] == "float32"
    nb, eb = (32, 8) if d32 else (64, 11)
    s = v["x"].strip()
    if s.lower().startswith("0x"):
        bits = int(s, 16)
    else:
        val = float(sp.N(parse_expr(rkm_text(pre(s)), local_dict=make_env(True, {}, 0), transformations=TRANS)))
        bits = struct.unpack(">I" if d32 else ">Q", struct.pack(">f" if d32 else ">d", val))[0]
    got = struct.unpack(">f" if d32 else ">d", bits.to_bytes(nb // 8, "big"))[0]
    sign, ex, man = bits >> (nb - 1), (bits >> (nb - 1 - eb)) & (2 ** eb - 1), bits & (2 ** (nb - 1 - eb) - 1)
    bias = 2 ** (eb - 1) - 1
    tipo = "NaN" if ex == 2 ** eb - 1 and man else "infinito" if ex == 2 ** eb - 1 else "cero" if ex == 0 and man == 0 else "subnormal" if ex == 0 else "normal"
    mb = format(man, f"0{nb - 1 - eb}b")
    return [row("Patrón", f"0x{bits:0{nb // 4}X}"), row("Bits", f"{sign} {format(ex, f'0{eb}b')} {mb}"), row("Signo", "−" if sign else "+"),
            row("Exponente", f"{ex} (sesgado) → {ex - bias if ex else 1 - bias}"), row("Mantisa", f"{man} (0x{man:X})"), row("Tipo", tipo),
            row("Valor almacenado", repr(got)), row("Error respecto de lo escrito", "—" if s.lower().startswith("0x") else f"{abs(got - val):.3g}")]


@calc("Microcontroladores", "Entero: complemento a dos, hex y binario", "Muestra un entero como lo guarda un registro de N bits.",
      [T_("x", "Valor (decimal o 0x…)", "-100"), C_("n", "Bits", ["8", "16", "32", "64"])])
def _twos(v):
    n = int(v["n"])
    s = v["x"].strip()
    x = int(s, 16) if s.lower().startswith(("0x", "-0x")) else int(float(sp.N(parse_expr(pre(s), local_dict=make_env(True, {}, 0), transformations=TRANS))))
    if not -(2 ** (n - 1)) <= x < 2 ** n:
        raise ValueError(f"No entra en {n} bits.")
    u = x % 2 ** n
    sg = u - 2 ** n if u >= 2 ** (n - 1) else u
    b = format(u, f"0{n}b")
    return [row("Sin signo", str(u)), row("Con signo (complemento a dos)", str(sg)), row("Hexadecimal", f"0x{u:0{n // 4}X}"),
            row("Binario", " ".join(b[i:i + 4] for i in range(0, n, 4))), row("Complemento a uno", f"0x{(~u) % 2 ** n:0{n // 4}X}"),
            row("Rango con signo", f"{-(2 ** (n - 1))} … {2 ** (n - 1) - 1}")]


PLUGIN_ERRORS = []


def load_plugins():
    """Ejecuta los .py de <datos de Arithmos>/plugins con acceso a @calc, N_, O_, C_, T_, row, eng, nearest…"""
    d = os.path.join(cfg_dir(), "plugins")
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".py") and not n.startswith("_"))
    except Exception:
        return
    for n in names:
        try:
            with open(os.path.join(d, n), encoding="utf-8") as f:
                exec(compile(f.read(), os.path.join(d, n), "exec"), globals())
        except Exception as ex:
            PLUGIN_ERRORS.append(f"{n}: {type(ex).__name__}: {ex}")




# ---- Fourier
def dft_fn(*vals):
    """dft(a, b, c, …): transformada discreta de Fourier X_k = Σ x_n·e^(−2πi·kn/N). Exacta con pocas muestras exactas."""
    xs = [sp.sympify(v) for v in vals]
    if len(xs) == 1 and isinstance(xs[0], (sp.Tuple, list, tuple)):
        xs = [sp.sympify(v) for v in xs[0]]
    n = len(xs)
    if n == 0:
        raise ValueError("faltan muestras")
    if n <= 8 and all(not x.has(sp.Float) for x in xs):
        out = []
        for k in range(n):
            s = sum(x * sp.exp(-2 * sp.pi * sp.I * k * j / n) for j, x in enumerate(xs))
            out.append(sp.simplify(sp.expand_complex(sp.expand(s))))
        return sp.Tuple(*out)
    X = np.fft.fft(np.array([complex(sp.N(x)) for x in xs]))
    tol = 1e-12 * max(1.0, float(np.max(np.abs(X))))
    return sp.Tuple(*[sp.Float(c.real if abs(c.real) > tol else 0.0, 15) + sp.I * sp.Float(c.imag if abs(c.imag) > tol else 0.0, 15) for c in X])


def idft_fn(*vals):
    """idft(X0, X1, …): transformada inversa (x_n = (1/N)·Σ X_k·e^(+2πi·kn/N))."""
    xs = [sp.sympify(v) for v in vals]
    if len(xs) == 1 and isinstance(xs[0], (sp.Tuple, list, tuple)):
        xs = [sp.sympify(v) for v in xs[0]]
    n = len(xs)
    if n == 0:
        raise ValueError("faltan muestras")
    if n <= 8 and all(not x.has(sp.Float) for x in xs):
        out = []
        for j in range(n):
            s = sum(x * sp.exp(2 * sp.pi * sp.I * k * j / n) for k, x in enumerate(xs)) / n
            out.append(sp.simplify(sp.expand_complex(sp.expand(s))))
        return sp.Tuple(*out)
    x = np.fft.ifft(np.array([complex(sp.N(v)) for v in xs]))
    tol = 1e-12 * max(1.0, float(np.max(np.abs(x))))
    return sp.Tuple(*[sp.Float(c.real if abs(c.real) > tol else 0.0, 15) + sp.I * sp.Float(c.imag if abs(c.imag) > tol else 0.0, 15) for c in x])


def dft_window(name, n):
    """Ventanas periódicas (las que corresponden al análisis con DFT)."""
    k = np.arange(n)
    c = lambda m: np.cos(2 * np.pi * m * k / n)
    if name.startswith("Hann"):
        return 0.5 - 0.5 * c(1)
    if name.startswith("Hamming"):
        return 0.54 - 0.46 * c(1)
    if name.startswith("Blackman"):
        return 0.42 - 0.5 * c(1) + 0.08 * c(2)
    if name.startswith("Flat"):
        return 0.21557895 - 0.41663158 * c(1) + 0.277263158 * c(2) - 0.083578947 * c(3) + 0.006947368 * c(4)
    return np.ones(n)


DFT_WINDOWS = ["Rectangular", "Hann", "Hamming", "Blackman", "Flat-top"]


def dft_analyze(x, fs, window="Hann", pad=1, remove_dc=False):
    """Espectro de una señal real. → dict(f, amp, peaks[(f, A)], dc, rms, bin, thd, floor, nfft)."""
    x = np.asarray(x, float)
    if remove_dc:
        x = x - x.mean()
    n = x.size
    w = dft_window(window, n)
    nfft = int(n * max(1, pad))
    X = np.fft.rfft(x * w, nfft)
    s = w.sum()
    amp = 2 * np.abs(X) / s
    amp[0] /= 2
    if nfft % 2 == 0:
        amp[-1] /= 2
    f = np.arange(amp.size) * fs / nfft
    med = float(np.median(amp[1:])) if amp.size > 2 else 0.0
    thr = max(amp.max() * 1e-3, 10 * med) if amp.max() > 0 else 0
    cand = [k for k in range(1, amp.size - 1) if amp[k] > amp[k - 1] and amp[k] >= amp[k + 1] and amp[k] > thr]
    cand.sort(key=lambda k: -amp[k])
    lobe = ({"Rect": 1, "Hann": 2, "Hamm": 2, "Blac": 3, "Flat": 5}.get(window[:4], 1) + 0.5) * max(1, pad)     # ancho del lóbulo principal en bins
    kept = []
    for k in cand:
        if any(abs(k - q) <= lobe for q in kept):                                    # un tono ancho cuenta una sola vez
            continue
        if any(amp[k] < (0.03 if abs(k - q) <= 6 * lobe else 0.005) * amp[q] for q in kept):    # lóbulo lateral de la ventana, no un tono
            continue
        kept.append(k)
    peaks = []
    for k in kept[:24]:
        a_, b_, c_ = np.log(amp[k - 1] + 1e-300), np.log(amp[k]), np.log(amp[k + 1] + 1e-300)
        den = a_ - 2 * b_ + c_
        d = 0.5 * (a_ - c_) / den if abs(den) > 1e-15 else 0.0
        d = max(-0.5, min(0.5, d))
        peaks.append(((k + d) * fs / nfft, float(min(np.exp(b_ - 0.25 * (a_ - c_) * d), amp[k] * 1.6))))
    peaks.sort(key=lambda p: -p[1])
    thd = None
    if peaks:
        f1, a1 = peaks[0]
        hs = []
        for m in range(2, 11):
            fh = m * f1
            if fh >= fs / 2:
                break
            k0 = int(round(fh * nfft / fs))
            lo, hi = max(1, k0 - 2), min(amp.size, k0 + 3)
            hs.append(float(amp[lo:hi].max()))
        if hs and a1 > 0:
            thd = float(np.sqrt(np.sum(np.square(hs))) / a1)
    mask = np.ones(amp.size, bool)
    for pf, _ in peaks[:12]:
        k0 = int(round(pf * nfft / fs))
        mask[max(0, k0 - 6):k0 + 7] = False
    floor = float(np.median(amp[mask])) if mask.sum() > 4 else None
    return dict(f=f, amp=amp, peaks=peaks[:10], dc=float(x.mean()), rms=float(np.sqrt(np.mean(x ** 2))), bin=fs / nfft, thd=thd, floor=floor, nfft=nfft, n=n)


# ---- v9: series E y Fourier
@calc("Normas y conversiones", "Valor en todas las series E (E3 … E192)", "El valor normalizado más cercano en cada serie IEC 60063 y su error; sirve para elegir qué serie hace falta.",
      [N_("x", "Valor", "4.8k")])
def _alle(v):
    x = v["x"]
    out = []
    for s_ in ("E3", "E6", "E12", "E24", "E48", "E96", "E192"):
        n = nearest(x, s_)
        out.append(row(f"{s_}  ·  {TOL_SERIES[s_]}", f"{eng(n)}   error {(n - x) / x * 100:+.3f} %"))
    return out


@calc("Matemática", "DFT de una lista de muestras", "Transformada discreta de Fourier: para cada bin k la frecuencia, el módulo, la fase y la amplitud pico de la senoide equivalente.",
      [T_("x", "Muestras (separadas por coma o espacio)", "1, 0, -1, 0, 1, 0, -1, 0"), O_("fs", "Frecuencia de muestreo (opcional)", "8", "Hz"),
       C_("w", "Ventana", DFT_WINDOWS, "Rectangular")])
def _dftc(v):
    xs = nums(v["x"])
    n = len(xs)
    if n < 2:
        raise ValueError("Poné al menos 2 muestras.")
    w = dft_window(v["w"], n)
    X = np.fft.fft(np.array(xs) * w)
    fs = v["fs"]
    out = [row("Muestras N", float(n)), row("Resolución en frecuencia", (fs / n) if fs else 1.0 / n, "Hz" if fs else "ciclos/muestra"), row("Media (DC)", sum(xs) / n)]
    big = float(np.max(np.abs(X))) or 1.0
    for k in range(n // 2 + 1):
        mag = float(abs(X[k]))
        amp = mag * (1 if k == 0 or (n % 2 == 0 and k == n // 2) else 2) / float(w.sum())
        ph = math.degrees(float(np.angle(X[k]))) if mag > 1e-9 * big else 0.0
        fk = f"{eng(k * fs / n, 'Hz')}" if fs else f"{k / n:.5g} ciclos/muestra"
        out.append(row(f"k = {k:<3} {fk}", f"|X| = {mag:.6g}   fase = {ph:.2f}°   amplitud = {amp:.6g}"))
        if len(out) > 44:
            out.append(row("…", f"{n // 2 + 1 - k - 1} bins más"))
            break
    return out


CALC_CATS = []
for _c in CALCS:
    if _c["cat"] not in CALC_CATS:
        CALC_CATS.append(_c["cat"])


def run_calc(c, texts, deg=True, mem=None, ans=0):
    """texts: dict clave -> texto. Devuelve lista de filas (etiqueta, valor, unidad)."""
    vals = {}
    for k, label, d, u, kind in c["fields"]:
        t = (texts.get(k, d) or "").strip()
        if kind == "n":
            if not t:
                raise ValueError(f"Falta «{label}».")
            vals[k] = to_float(t, deg, mem, ans)
        elif kind == "o":
            vals[k] = to_float(t, deg, mem, ans) if t else None
        else:
            vals[k] = t
    return c["fn"](vals)




# ------------------------------------------------------------ tipografías ---
FONTS = {"Serif": ["Times New Roman", "DejaVu Serif", "Georgia", "Liberation Serif", "Times"],
         "Sans": ["Segoe UI", "Helvetica Neue", "DejaVu Sans", "Liberation Sans", "Helvetica", "Arial"],
         "Mono": ["Consolas", "DejaVu Sans Mono", "Liberation Mono", "Courier New", "Courier"],
         "Redondeada": ["Comic Sans MS", "Comic Neue", "Chalkboard SE", "Arial Rounded MT Bold", "Quicksand", "Verdana"],
         "Manuscrita": ["Segoe Script", "Brush Script MT", "Lucida Handwriting", "URW Chancery L", "Z003"],
         "Pixel": None}


class Pix:
    """Texto pixelado: rasteriza con FreeType (sin suavizado) y dibuja cuadraditos."""

    def __init__(self):
        self.cache, self.ok = {}, False
        try:
            from matplotlib import font_manager as fm
            from matplotlib.ft2font import FT2Font
            self.FT = FT2Font
            self.path = fm.findfont(fm.FontProperties(family="DejaVu Sans", weight="bold"))
            self.ok = self.raster("Ag1", 9) is not None
        except Exception:
            self.ok = False

    def raster(self, t, b):
        key = (t, b)
        if key in self.cache:
            return self.cache[key]
        res = None
        try:
            if not t.strip():
                res = ([], max(2, int(b * 0.4)), b, int(b * 0.8))
            else:
                f = self.FT(self.path)
                f.set_size(b, 72)
                f.set_text(t, 0.0)
                f.draw_glyphs_to_bitmap(antialiased=False)
                im = f.get_image()
                h, w = im.shape
                runs = []
                for r in range(h):
                    row, c, rr = im[r] > 100, 0, []
                    while c < w:
                        if row[c]:
                            c0 = c
                            while c < w and row[c]:
                                c += 1
                            rr.append((c0, c))
                        else:
                            c += 1
                    runs.append(rr)
                res = (runs, w, h, h - int(round(f.get_descent() / 64)))
        except Exception:
            res = None
        self.cache[key] = res
        return res

    def get(self, t, px, maxw=None):
        if px < 15:
            b, k = max(8, int(px * 0.9)), 1
        else:
            b, k = 10, max(1, int(round(px / 10)))
        r = self.raster(t, b)
        if r is None:
            return None
        while maxw and k > 1 and (r[1] + 1) * k > maxw:
            k -= 1
        while maxw and k == 1 and (r[1] + 1) > maxw and b > 7:
            b -= 1
            r = self.raster(t, b) or r
        runs, w, h, base = r
        return runs, (w + 1) * k, h * k, base * k, k

    def width(self, t, px):
        r = self.get(t, px)
        return r[1] if r else 0

    def draw(self, cv, x, y, t, px, fill, anchor="sw", tag=None, maxw=None):
        r = self.get(t, px, maxw)
        if not r:
            return
        runs, w, h, base, k = r
        x0, y0 = (x, y - base) if anchor == "sw" else (x - w / 2, y - h / 2)
        for ri, row in enumerate(runs):
            for c0, c1 in row:
                cv.create_rectangle(x0 + c0 * k, y0 + ri * k, x0 + c1 * k, y0 + (ri + 1) * k,
                                    fill=fill, width=0, tags=tag)


PIX = Pix()


# ------------------------------------------------------ dibujo del editor ---
OPD = {"-": "−", "*": "×"}
OPCH = "+-*×÷−=→"
DISP = {"asin": "sin⁻¹", "acos": "cos⁻¹", "atan": "tan⁻¹", "asinh": "sinh⁻¹", "acosh": "cosh⁻¹",
        "atanh": "tanh⁻¹", "log10": "log₁₀", "log2": "log₂"}


class View:
    def __init__(self, cv, ed, app):
        self.cv, self.ed, self.app = cv, ed, app
        self.fonts, self.cache, self.pos, self.th = {}, {}, {}, None
        self.plist, self.off = [], 0

    def font(self, px, it=False):
        k = (max(6, int(round(px))), bool(it))
        if k not in self.fonts:
            self.fonts[k] = tkfont.Font(family=self.app.dfam or "Times New Roman", size=-k[0],
                                        slant="italic" if it else "roman")
        return self.fonts[k]

    def tw(self, t, px, it=False):
        return PIX.width(t, px) if self.app.dpix else self.font(px, it).measure(t)

    def txt(self, x, y, t, px, it, anchor):
        fill = self.th["fg"]
        if self.app.dpix:
            PIX.draw(self.cv, x, y, t, px, fill, anchor)
            return
        f = self.font(px, it)
        if anchor == "sw":
            self.cv.create_text(x, y + f.metrics("descent"), text=t, anchor="sw", font=f, fill=fill)
        else:
            self.cv.create_text(x, y, text=t, anchor="center", font=f, fill=fill)

    def lay(self, row, px):
        key = (id(row), int(round(px)))
        if key in self.cache:
            return self.cache[key]
        if not row.items:
            res = (0.55 * px if row.parent else 0, 0.78 * px, 0.25 * px, [])
        else:
            x, a, d, pl, pa = 0.0, 0.78 * px, 0.25 * px, [], 0.78 * px
            for it in row.items:
                if isinstance(it, str):
                    w = self.tw(OPD.get(it, it), px, it.isalpha()) + (0.34 * px if it in OPCH else 0)
                    ia, idd, g = 0.78 * px, 0.25 * px, None
                else:
                    w, ia, idd, g = self.node(it, px, pa)
                pl.append((x, w, ia, idd, g))
                x += w
                a, d, pa = max(a, ia), max(d, idd), ia
            res = (x, a, d, pl)
        self.cache[key] = res
        return res

    def node(self, n, px, pa):
        L = lambda r, p: self.lay(r, p)[:3]
        k, P, K = n.kind, [], []
        R = n.rows
        if k == "atom":
            _, base, sub, *_ = CINFO[n.d["key"]]
            bw = self.tw(base, px, len(base) == 1 and base.isalpha())
            sp_ = max(px * 0.62, 8)
            P.append(("t", 0, 0, base, px, len(base) == 1 and base.isalpha()))
            sw = 0
            if sub:
                sw = self.tw(sub, sp_)
                P.append(("t", bw + 1, 0.2 * px, sub, sp_, False))
            return bw + sw + 0.08 * px, 0.78 * px, 0.25 * px + (0.2 * px if sub else 0), dict(p=P, k=K)
        if k == "frac":
            fp = max(px * 0.9, 10)
            wn, an, dn = L(R[0], fp)
            wd, ad, dd = L(R[1], fp)
            pad, ax, gap = 0.2 * px, 0.3 * px, 0.12 * px
            w = max(wn, wd) + 2 * pad
            P.append(("l", [(0.05 * px, -ax), (w - 0.05 * px, -ax)], False, 1.5))
            K += [(R[0], (w - wn) / 2, -(ax + gap + dn), fp), (R[1], (w - wd) / 2, -ax + gap + ad, fp)]
            return w, ax + gap + dn + an, max(ad + dd + gap - ax, 0.25 * px), dict(p=P, k=K)
        if k == "pow":
            es = max(px * 0.7, 10)
            we, ae, de = L(R[0], es)
            sh = max(0.45 * px, pa * 0.62)
            K.append((R[0], 0.02 * px, -sh, es))
            return we + 0.05 * px, sh + ae, max(0, de - sh), dict(p=P, k=K)
        if k in ("sqrt", "root"):
            rad = R[-1]
            wr, ar, dr = L(rad, px)
            off, top, bot = 0, -ar - 0.15 * px, dr
            if k == "root":
                ip = max(px * 0.55, 9)
                wi, ai, di = L(R[0], ip)
                off = max(wi - 0.25 * px, 0)
                K.append((R[0], 0, top * 0.35 - di, ip))
            P.append(("l", [(off + 0.02 * px, -0.3 * px), (off + 0.2 * px, bot), (off + 0.5 * px, top),
                            (off + 0.55 * px + wr + 0.15 * px, top)], False, 1.5))
            K.append((rad, off + 0.55 * px, 0, px))
            return off + 0.55 * px + wr + 0.15 * px, ar + 0.2 * px, dr, dict(p=P, k=K)
        if k in ("func", "paren", "abs"):
            name = DISP.get(n.d.get("name", ""), n.d.get("name", "")) if k == "func" else ""
            nw = self.tw(name, px) if name else 0
            wr, ar, dr = L(R[0], px)
            x0 = nw + (0.08 * px if name else 0)
            pw, pad = 0.2 * px, 0.05 * px
            xr = x0 + pw + pad + wr + pad
            if name:
                P.append(("t", 0, 0, name, px, False))
            if k == "abs":
                P.append(("l", [(x0 + pw / 2, -ar), (x0 + pw / 2, dr)], False, 1.5))
                P.append(("l", [(xr + pw / 2, -ar), (xr + pw / 2, dr)], False, 1.5))
            else:
                P.append(("l", [(x0 + pw, -ar), (x0, (dr - ar) / 2), (x0 + pw, dr)], True, 1.6))
                P.append(("l", [(xr, -ar), (xr + pw, (dr - ar) / 2), (xr, dr)], True, 1.6))
            K.append((R[0], x0 + pw + pad, 0, px))
            return xr + pw, ar, dr, dict(p=P, k=K)
        if k == "int":
            wf, af, df = L(R[0], px)
            wv, av, dv = L(R[1], px)
            a_, d_ = max(af, 0.78 * px), max(df, dv, 0.25 * px)
            sw, top, bot = 0.55 * px, -a_, d_
            P.append(("l", [(0.1 * sw, bot - 0.12 * px), (0.3 * sw, bot + 0.02 * px), (0.5 * sw, bot - 0.1 * px),
                            (0.55 * sw, (top + bot) / 2), (0.65 * sw, top + 0.1 * px), (0.85 * sw, top - 0.02 * px),
                            (sw, top + 0.12 * px)], True, 1.8))
            x0 = sw + 0.12 * px
            if len(R) == 4:
                lp = max(px * 0.6, 9)
                wl, al, dl = L(R[2], lp)
                wh, ah, dh = L(R[3], lp)
                ylo, yhi = bot - 0.2 * px + al, top + 0.2 * px - dh
                K += [(R[2], sw * 0.3, ylo, lp), (R[3], sw * 0.9, yhi, lp)]
                a_, d_ = max(a_, -(yhi - ah)), max(d_, ylo + dl)
                x0 = sw * 0.9 + max(wl, wh) + 0.12 * px
            dx = x0 + wf + 0.15 * px
            dw = self.tw("d", px, True)
            P.append(("t", dx, 0, "d", px, True))
            K += [(R[0], x0, 0, px), (R[1], dx + dw, 0, px)]
            return dx + dw + wv + 0.05 * px, a_, d_, dict(p=P, k=K)
        if k == "diff":
            fp = max(px * 0.9, 10)
            wv, av, dv = L(R[1], fp)
            wf, af, df = L(R[0], px)
            two = n.d["n"] == 2
            dw = self.tw("d", fp, True)
            sup = self.tw("2", fp * 0.7) if two else 0
            tw_, bw_ = dw + sup, dw + wv + sup
            fw = max(tw_, bw_) + 0.2 * px
            ax, gap = 0.3 * px, 0.1 * px
            yt, yb = -(ax + gap + 0.02 * px), -ax + gap + 0.78 * fp
            xt, xb = (fw - tw_) / 2, (fw - bw_) / 2
            P += [("l", [(0, -ax), (fw, -ax)], False, 1.5), ("t", xt, yt, "d", fp, True), ("t", xb, yb, "d", fp, True)]
            K.append((R[1], xb + dw, yb, fp))
            if two:
                P += [("t", xt + dw, yt - 0.4 * fp, "2", fp * 0.7, False), ("t", xb + dw + wv, yb - 0.4 * fp, "2", fp * 0.7, False)]
            a_, d_ = max(af, ax + gap + 0.78 * fp + 0.1 * px), max(df, yb + max(dv, 0.2 * fp))
            x0, pw, pad = fw + 0.12 * px, 0.2 * px, 0.05 * px
            xr = x0 + pw + pad + wf + pad
            P += [("l", [(x0 + pw, -a_), (x0, (d_ - a_) / 2), (x0 + pw, d_)], True, 1.6),
                  ("l", [(xr, -a_), (xr + pw, (d_ - a_) / 2), (xr, d_)], True, 1.6)]
            K.append((R[0], x0 + pw + pad, 0, px))
            return xr + pw, a_, d_, dict(p=P, k=K)
        if k == "sum":
            wf, af, df = L(R[0], px)
            lp = max(px * 0.65, 9)
            wv, av, dv = L(R[1], lp)
            wl, al, dl = L(R[2], lp)
            wh, ah, dh = L(R[3], lp)
            eqw = self.tw("=", lp) + 0.12 * px
            bw_ = wv + eqw + wl
            W = max(px * 0.95, bw_, wh)
            yh = -0.7 * px - 0.06 * px - dh
            ylo = 0.4 * px + 0.06 * px + max(av, al)
            P += [("c", W / 2, -0.16 * px, n.d["s"], px * 1.5), ("t", (W - bw_) / 2 + wv + 0.04 * px, ylo, "=", lp, False)]
            K += [(R[3], (W - wh) / 2, yh, lp), (R[1], (W - bw_) / 2, ylo, lp), (R[2], (W - bw_) / 2 + wv + eqw, ylo, lp)]
            x0 = W + 0.15 * px
            K.append((R[0], x0, 0, px))
            return x0 + wf, max(af, -(yh - ah)), max(df, ylo + max(dv, dl)), dict(p=P, k=K)
        if k == "lim":
            wf, af, df = L(R[0], px)
            lp = max(px * 0.65, 9)
            wv, av, dv = L(R[1], lp)
            wt, at, dt = L(R[2], lp)
            lw = self.tw("lim", px)
            arw = self.tw("→", lp) + 0.1 * px
            bw_ = wv + arw + wt
            W = max(lw, bw_)
            yb = 0.2 * px + max(av, at)
            P += [("t", (W - lw) / 2, 0, "lim", px, False), ("t", (W - bw_) / 2 + wv + 0.04 * px, yb, "→", lp, False)]
            K += [(R[1], (W - bw_) / 2, yb, lp), (R[2], (W - bw_) / 2 + wv + arw, yb, lp), (R[0], W + 0.15 * px, 0, px)]
            return W + 0.15 * px + wf, af, max(df, yb + max(dv, dt)), dict(p=P, k=K)
        return 0, 0, 0, dict(p=[], k=[])

    def drw(self, row, x, y, px):
        w, a, d, pl = self.lay(row, px)
        cv, th = self.cv, self.th
        if not row.items:
            self.pos[(id(row), 0)] = (x + 3, y, a, d)
            self.plist.append((row, 0, x + 3, y, a, d))
            if row.parent is not None:
                cv.create_rectangle(x + 3, y - 0.62 * px, x + 0.5 * px, y + 0.04 * px, outline=th["mute"], dash=(2, 2))
            return
        for i, it in enumerate(row.items):
            ox, iw, ia, idd, g = pl[i]
            self.pos[(id(row), i)] = (x + ox, y, a, d)
            self.plist.append((row, i, x + ox, y, a, d))
            if isinstance(it, str):
                self.txt(x + ox + (0.17 * px if it in OPCH else 0), y, OPD.get(it, it), px, it.isalpha(), "sw")
            else:
                self.dnode(g, x + ox, y)
        self.pos[(id(row), len(row.items))] = (x + w, y, a, d)
        self.plist.append((row, len(row.items), x + w, y, a, d))

    def dnode(self, g, x, y):
        cv, fg = self.cv, self.th["fg"]
        for p in g["p"]:
            if p[0] == "t":
                _, dx, dy, t, fpx, it = p
                self.txt(x + dx, y + dy, t, fpx, it, "sw")
            elif p[0] == "c":
                _, dx, dy, t, fpx = p
                self.txt(x + dx, y + dy, t, fpx, False, "c")
            else:
                _, pts, sm, wd = p
                flat = []
                for qx, qy in pts:
                    flat += [x + qx, y + qy]
                cv.create_line(*flat, smooth=sm, width=wd, fill=fg, capstyle="round")
        for r, dx, dy, cp in g["k"]:
            self.drw(r, x + dx, y + dy, cp)

    def render(self, th, W, H):
        self.cv.delete("all")
        self.th, self.cache, self.pos, self.plist, self.off = th, {}, {}, [], 0
        self.app.display_deco(W)
        sc = self.app.set["disp_scale"] / 100.0
        for px in [s * sc for s in (38, 32, 27, 23, 19)]:
            w, a, d, _ = self.lay(self.ed.root, px)
            if a + d <= H - 14:
                break
        y = (H - (a + d)) / 2 + a
        self.drw(self.ed.root, 14, y, px)
        p = self.pos.get((id(self.ed.row), self.ed.i))
        if p:
            x, yy, aa, dd = p
            self.cv.create_line(x, yy - aa, x, yy + dd, width=self.app.set["cursor_w"], fill=th["fg"], tags="cur")
            if x > W - 30:
                self.off = W - 30 - x
                self.cv.move("all", self.off, 0)


# ------------------------------------------------------------- teclado ---
def K(l, s="", a=None, sa=None, st="fn", span=1):
    return (l, s, a, sa, st, span)


ROWS = [
    [K("SHIFT", a="SHIFT", st="sp"), K("DEG", "FMT", "DEG", "FMT", "sp"), K("GRAPH", "SOLVE", "GRAPH", "F:solve", "sp"),
     K("CONST", "CALC", "CONST", "CALCS", "sp"), K("HIST", "CLR", "HIST", "HISTCLR", "sp"), K("TEMA", "CONF", "THEME", "SETTINGS", "sp"), K("S⇔D", "VAR", "SD", "VARS", "sp")],
    [K("◄", a="L", st="sp"), K("▲", a="U", st="sp"), K("▼", a="D", st="sp"), K("►", a="R", st="sp"),
     K("DEL", a="DEL", st="op"), K("AC", a="AC", st="op"), K("STO", "INFO", "T:→", "INFO", "sp")],
    [K("a/b", "x⁻¹", "FR", "P:-1"), K("√", "∛", "F:sqrt", "F:cbrt"), K("x²", "x³", "P:2", "P:3"),
     K("xʸ", "ʸ√x", "PE", "F:root"), K("log", "10ˣ", "F:log10", "TP:10"), K("ln", "eˣ", "F:ln", "TP:e"), K("|x|", "sign", "F:abs", "F:sign")],
    [K("∫", "∫ab", "F:int", "F:dint"), K("d/dx", "d²/dx²", "F:diff", "F:diff2"), K("Σ", "Π", "F:sum", "F:prod"),
     K("lim", "taylor", "F:lim", "F:taylor"), K("nCr", "nPr", "F:nCr", "F:nPr"), K("mod", "gcd", "F:mod", "F:gcd"), K("n!", "Ran#", "T:!", "F:rand")],
    [K("sin", "sin⁻¹", "F:sin", "F:asin"), K("cos", "cos⁻¹", "F:cos", "F:acos"), K("tan", "tan⁻¹", "F:tan", "F:atan"),
     K("sinh", "sinh⁻¹", "F:sinh", "F:asinh"), K("cosh", "cosh⁻¹", "F:cosh", "F:acosh"), K("tanh", "tanh⁻¹", "F:tanh", "F:atanh"), K("pol", "rec", "F:pol", "F:rec")],
    [K("A", a="T:A"), K("B", a="T:B"), K("C", a="T:C"), K("D", a="T:D"), K("M", a="T:M"), K("M+", "M−", "M+", "M-", "sp"),
     K("Ans", a="T:Ans", st="sp")],
    [K("π", "φ", "A:pi", "A:phi"), K("e", "γ", "T:e", "A:gam"), K("i", "∞", "A:i", "A:inf"), K("c", "h", "A:c", "A:h"), K("g", "G", "A:gn", "A:G"),
     K("qₑ", "mₑ", "A:qe", "A:me"), K("k_B", "N_A", "A:kB", "A:NA")],
    [K("7", a="T:7", st="num"), K("8", a="T:8", st="num"), K("9", a="T:9", st="num"), K("(", "[", "T:(", "T:[", "fn"),
     K(")", "]", "T:)", "T:]", "fn"), K("÷", a="T:÷", st="op"), K("×", a="T:×", st="op")],
    [K("4", a="T:4", st="num"), K("5", a="T:5", st="num"), K("6", a="T:6", st="num"), K(",", "=", "T:,", "T:=", "fn"),
     K("x", "y", "T:x", "T:y", "fn"), K("+", a="T:+", st="op"), K("−", a="T:-", st="op")],
    [K("1", a="T:1", st="num"), K("2", a="T:2", st="num"), K("3", a="T:3", st="num"), K("(−)", a="T:-", st="fn"),
     K("×10ˣ", a="TP:×10", st="fn"), K("%", a="T:%", st="fn"), K("!", a="T:!", st="fn")],
    [K("0", a="T:0", st="num"), K(".", a="T:.", st="num"), K("raíces", "ƒ(x)", "F:raices", "FUNCS", "fn"), K("Ans", a="T:Ans", st="sp"),
     K("=", a="EQ", st="eq", span=3)],
]
OPSTART = "+-*×÷^/%!"


# --------------------------------------------------------- distribución ---
KEYS_SCI = [k for row in ROWS[:7] for k in row]
NUM_POS = []
for _r, _row in enumerate(ROWS[7:]):
    _c = 0
    for _k in _row:
        NUM_POS.append((_k, _r, _c, _k[5]))
        _c += _k[5]
CANDS = [("top", 7), ("left", 7), ("left", 9), ("left", 11), ("left", 14)]


def compute_cells(W, H, pos, cols):
    """Devuelve ([(tecla, x, y, w, h)], [(ancho_celda, alto_celda) por bloque])."""
    rs = -(-len(KEYS_SCI) // cols)
    cells = []
    if pos == "top":
        ch, cw, nw = H / (rs + 4), W / cols, W / 7
        for j, k in enumerate(KEYS_SCI):
            r, c = divmod(j, cols)
            cells.append((k, c * cw, r * ch, cw, ch))
        for k, r, c, sp_ in NUM_POS:
            cells.append((k, c * nw, (rs + r) * ch, nw * sp_, ch))
        info = [(cw, ch), (nw, ch)]
    else:
        gap = 10
        sw = (W - gap) * cols / (cols + 7)
        ncw = (W - gap - sw) / 7
        ch, cw, nh = H / rs, sw / cols, H / 4
        for j, k in enumerate(KEYS_SCI):
            r, c = divmod(j, cols)
            cells.append((k, c * cw, r * ch, cw, ch))
        for k, r, c, sp_ in NUM_POS:
            cells.append((k, sw + gap + c * ncw, r * nh, ncw * sp_, nh))
        info = [(cw, ch), (ncw, nh)]
    return cells, info


def layout_score(info):
    s = 0.0
    for cw, ch in info:
        s = max(s, abs(math.log(max(cw, 1) / max(ch, 1) / 1.3)))
        small = min(cw / 46.0, ch / 38.0)
        if small < 1:
            s += (1 - small) * 3
    return s


# ------------------------------------------------- teclas suavizadas (PIL) ---
def hexrgb(c, a=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def key_geom(w, h, gap, deco):
    g = max(2.0, min(w, h) * gap / 100.0)
    bx, by, bw, bh, m = g, g, w - 2 * g, h - 2 * g, 0.0
    if deco != "Ninguna":
        m = bh * {"Gato": 0.2, "Conejo": 0.42, "Osito": 0.26}[deco]
        by, bh = by + m, bh - m
    return bx, by, bw, bh, m


def _ears_pil(d, deco, bx, by, bw, eh, col, ear, out, S, ew=None):
    ew = ew or (min(bw * 0.2, eh * 0.9) if deco == "Conejo" else min(bw * 0.28, eh * 1.3))
    for side in (0, 1):
        x0 = bx + bw * 0.10 if side == 0 else bx + bw * 0.90 - ew
        if deco == "Gato":
            ax = x0 + ew * (0.12 if side == 0 else 0.88)
            pts = [(x0, by + 3 * S), (x0 + ew, by + 3 * S), (ax, by - eh)]
            d.polygon(pts, fill=col)
            d.line(pts + [pts[0]], fill=out, width=S, joint="curve")
            ix = x0 + ew * 0.25
            d.polygon([(ix, by + S), (ix + ew * 0.5, by + S), (ax + (ew * 0.08 if side == 0 else -ew * 0.08), by - eh * 0.55)], fill=ear)
        elif deco == "Conejo":
            d.ellipse((x0, by - eh, x0 + ew, by + 6 * S), fill=col, outline=out, width=S)
            d.ellipse((x0 + ew * 0.28, by - eh * 0.8, x0 + ew * 0.72, by + 2 * S), fill=ear)
        else:
            dd = eh * 1.05
            d.ellipse((x0, by - eh * 0.85, x0 + dd, by - eh * 0.85 + dd), fill=col, outline=out, width=S)
            d.ellipse((x0 + dd * 0.25, by - eh * 0.85 + dd * 0.25, x0 + dd * 0.75, by - eh * 0.85 + dd * 0.75), fill=ear)


def _png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return tk.PhotoImage(data=base64.b64encode(buf.getvalue()))


def key_art(w, h, style, deco, base, col, ear, state, acc, disp, gap, rad, face):
    """Dibuja el cuerpo de una tecla con suavizado (supermuestreo 4x). Devuelve PhotoImage."""
    W, H = max(4, int(round(w))), max(4, int(round(h)))
    S = 1 if style == "Pixel" else 4
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    bx, by, bw, bh, m = [v * S for v in key_geom(W, H, gap, deco)]
    out, dn = hexrgb(shade(col, 0.65)), (1 if state == 2 else 0)
    fillc = hexrgb(col)
    if deco != "Ninguna":
        if style == "Neón":
            _ears_pil(d, deco, bx, by, bw, m, hexrgb(disp), hexrgb(ear), hexrgb(acc), S)
        else:
            _ears_pil(d, deco, bx, by, bw, m, fillc, hexrgb(ear), out, S)
    r = min(bw, bh) * rad / 100.0
    if style in ("Redondeado", "Píldora"):
        d.rounded_rectangle((bx, by, bx + bw, by + bh), bh / 2 if style == "Píldora" else r, fill=fillc, outline=out, width=S)
    elif style == "Plano":
        d.rectangle((bx, by, bx + bw, by + bh), fill=fillc)
    elif style == "Biselado":
        d.rectangle((bx, by, bx + bw, by + bh), fill=fillc)
        lt, dk = hexrgb(shade(col, 1.45)), hexrgb(shade(col, 0.5))
        if dn:
            lt, dk = dk, lt
        d.line([(bx, by + bh), (bx, by), (bx + bw, by)], fill=lt, width=2 * S)
        d.line([(bx, by + bh), (bx + bw, by + bh), (bx + bw, by)], fill=dk, width=2 * S)
    elif style == "Elevado":
        off = (1 if dn else 3) * S
        d.rounded_rectangle((bx, by + off, bx + bw, by + bh), r * 0.8, fill=hexrgb(shade(base, 0.5)))
        d.rounded_rectangle((bx, by + 2 * S * dn, bx + bw, by + bh - off + 2 * S * dn), r * 0.8, fill=fillc)
    elif style == "Pixel":
        c, s = max(2, int(min(bw, bh) * 0.14) // 2 * 2), (3 if not dn else 1)

        def cut(x1, y1, x2, y2):
            return [(x1 + c, y1), (x2 - c, y1), (x2 - c, y1 + c), (x2, y1 + c), (x2, y2 - c), (x2 - c, y2 - c), (x2 - c, y2),
                    (x1 + c, y2), (x1 + c, y2 - c), (x1, y2 - c), (x1, y1 + c), (x1 + c, y1 + c)]
        d.polygon(cut(bx + s, by + s, bx + bw, by + bh), fill=hexrgb(shade(base, 0.45)))
        o = s if dn else 0
        pts = cut(bx + o, by + o, bx + bw - s + o, by + bh - s + o)
        d.polygon(pts, fill=fillc)
        d.line(pts + [pts[0]], fill=hexrgb(shade(col, 0.5)), width=2)
    else:  # Neón
        rr = r * 0.9
        d.rounded_rectangle((bx, by, bx + bw, by + bh), rr, outline=hexrgb(shade(acc, 0.45)), width=4 * S)
        d.rounded_rectangle((bx + S, by + S, bx + bw - S, by + bh - S), rr,
                            fill=hexrgb(shade(acc, 0.35) if dn else shade(disp, 1.25 if state else 1.0)), outline=hexrgb(acc), width=2 * S)
    if face:
        dark, cx = hexrgb(shade(col, 0.3)), bx + bw / 2
        er = max(2.0 * S, min(bw, bh) * 0.07)
        for ex in (0.3, 0.7):
            d.ellipse((bx + bw * ex - er, by + bh * 0.27 - er, bx + bw * ex + er, by + bh * 0.27 + er), fill=dark)
        d.polygon([(cx - er, by + bh * 0.38), (cx + er, by + bh * 0.38), (cx, by + bh * 0.47)], fill=hexrgb(ear))
        for j in range(3):
            for sg in (-1, 1):
                d.line([(cx + sg * bw * 0.36, by + bh * (0.50 + 0.1 * j)), (cx + sg * bw * 0.47, by + bh * (0.40 + 0.2 * j))], fill=dark, width=max(1, int(1.3 * S)))
    if S > 1:
        im = im.resize((W, H), getattr(getattr(Image, "Resampling", Image), "LANCZOS"))
    return _png(im)


def deco_art(deco, col, ear, out, w=170, h=44):
    S = 4
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _ears_pil(d, deco, 10 * S, (h - 3) * S, (w - 20) * S, (h - 6) * S, hexrgb(col), hexrgb(ear), hexrgb(out), S, ew=(26 * S if deco == "Conejo" else 40 * S))
    return _png(im.resize((w, h), getattr(getattr(Image, "Resampling", Image), "LANCZOS")))


# ------------------------------------------------ información del resultado ---
INFO_SECS = [("procedimiento", "Procedimiento del cálculo"), ("formas", "Formas de escribirlo (decimal, científica, técnica…)"), ("tipo", "Clasificación: conjuntos numéricos y propiedades"),
             ("periodico", "Parte decimal: finita, periódica o irracional"), ("primos", "Factorización y primos cercanos"),
             ("bases", "Otras bases, romano y en palabras"), ("digitos", "Dígitos"), ("funciones", "Operaciones con el número"),
             ("fraccion", "Fracción continua y aproximaciones"), ("reconocer", "Reconocimiento (constantes y forma cerrada)"),
             ("complejo", "Número complejo"), ("lista", "Listas y matrices"), ("simbolica", "Expresión con variables"), ("grafico", "Gráfico")]
UN_ES = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez", "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete",
         "dieciocho", "diecinueve", "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro", "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve"]
DEC_ES = ["", "", "", "treinta", "cuarenta", "cincuenta", "sesenta", "setenta", "ochenta", "noventa"]
CEN_ES = ["", "ciento", "doscientos", "trescientos", "cuatrocientos", "quinientos", "seiscientos", "setecientos", "ochocientos", "novecientos"]


def palabras(n):
    """Entero → palabras en español (hasta 10^18)."""
    if n < 0:
        return "menos " + palabras(-n)
    if n >= 10 ** 18:
        return "(demasiado grande)"

    def apoc(s):
        return re.sub(r"uno$", "un", re.sub(r"veintiuno$", "veintiún", s))

    def w(n):
        if n < 30:
            return UN_ES[n]
        if n < 100:
            d, u = divmod(n, 10)
            return DEC_ES[d] + (" y " + UN_ES[u] if u else "")
        if n == 100:
            return "cien"
        if n < 1000:
            c, r = divmod(n, 100)
            return CEN_ES[c] + (" " + w(r) if r else "")
        for esc, uno, plu in ((10 ** 12, "un billón", "billones"), (10 ** 6, "un millón", "millones"), (1000, "mil", "mil")):
            if n >= esc:
                m, r = divmod(n, esc)
                s = uno if m == 1 else apoc(w(m)) + " " + plu
                return s + (" " + w(r) if r else "")
    return w(n)


def romano(n):
    if not 1 <= n <= 3999:
        return None
    out = ""
    for v, s in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out += s
            n -= v
    return out


def pp(v):
    """Embellece textos de SymPy para mostrarlos: Interval.open(-oo, 0) → (-∞, 0), x**2 → x^2, EmptySet → ∅."""
    if not isinstance(v, str):
        return v
    v = re.sub(r"Interval\.open\(([^,()]+), ([^,()]+)\)", r"(\1, \2)", v)
    v = re.sub(r"Interval\.Lopen\(([^,()]+), ([^,()]+)\)", r"(\1, \2]", v)
    v = re.sub(r"Interval\.Ropen\(([^,()]+), ([^,()]+)\)", r"[\1, \2)", v)
    v = re.sub(r"Interval\(([^,()]+), ([^,()]+)\)", r"[\1, \2]", v)
    v = v.replace("EmptySet", "∅ (ninguno)").replace("Union(", "unión de (").replace("Reals", "ℝ").replace("FiniteSet(", "{").replace("**", "^")
    v = re.sub(r"\bzoo\b", "no definido (∞ complejo)", v)
    return re.sub(r"\boo\b", "∞", v)


def tmo(fn, secs=3.0, default=None):
    """Ejecuta fn con tiempo máximo (si tarda demasiado devuelve default; el cálculo sigue en segundo plano)."""
    box = {}

    def run():
        try:
            box["v"] = fn()
        except Exception:
            pass
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(secs)
    return box.get("v", default)


class _Kill(SystemExit):
    """Se inyecta en un hilo de cálculo para detenerlo (SystemExit: los hilos la ignoran en silencio y SymPy no la atrapa)."""


def _kill_thread(th):
    try:
        import ctypes
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(th.ident), ctypes.py_object(_Kill))
    except Exception:
        pass


def tmo(fn, secs=3.0, default=None):
    """Ejecuta fn con tiempo máximo; si se pasa, DETIENE el hilo (antes seguía gastando CPU y memoria) y devuelve default."""
    box = {}

    def run():
        try:
            box["v"] = fn()
        except BaseException:
            pass
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(secs)
    if th.is_alive():
        _kill_thread(th)
        return default
    return box.get("v", default)


BIG_OPS = 80          # expresiones con más operaciones que esto reciben un análisis reducido


def _sym_info_big(r, fs, secs, add, title, en):
    """Análisis liviano para expresiones enormes (típico de integrales indefinidas complicadas)."""
    s = str(r).replace("**", "^")
    L = [("Aviso", f"Expresión grande ({sp.count_ops(r)} operaciones): análisis reducido para que la calculadora no se trabe."),
         ("Variables", ", ".join(map(str, fs))), ("Expresión", s if len(s) < 600 else s[:600] + "…")]
    x = fs[0]
    for lab, pt in (("Valor en x = 0", 0), ("Valor en x = 1", 1)):
        v = tmo(lambda pt=pt: sp.N(r.subs(x, pt), 8), 1.5)
        if v is not None and v.is_finite:
            L.append((lab, str(v)))
    d1 = tmo(lambda: sp.diff(r, x), 2.0)
    if d1 is not None and sp.count_ops(d1) < 400:
        L.append(("Derivada", str(d1).replace("**", "^")[:500]))
    add("simbolica", title["simbolica"], L)
    if len(fs) == 1:
        plot = ("1d", r, fs[0])
        add("grafico", title["grafico"], [("Gráfico", f"y = f({fs[0]})  (se dibuja arriba si es posible)")])
    else:
        plot = ("none", "expresión grande con varias variables")
    return dict(sections=secs, plot=plot if en("grafico") else None)


def _trim_f(d):
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def dec_formats(val, digits=15):
    """val real (sympy) → dict con 'normal', 'sci', 'tech', 'si' con `digits` cifras significativas."""
    from decimal import Decimal, getcontext
    getcontext().prec = digits + 12
    d = Decimal(str(sp.N(val, digits + 8)))
    if d == 0:
        return dict(normal="0", sci="0", tech="0", si="0")
    d = Decimal(format(d, f".{digits - 1}e"))
    e = d.adjusted()
    sci = f"{_trim_f(d.scaleb(-e))}×10^{e}" if e else _trim_f(d)
    e3 = 3 * (e // 3)
    mant = _trim_f(d.scaleb(-e3))
    tech = f"{mant}×10^{e3}" if e3 else mant
    p = SI_PREF.get(e3)
    si = (mant + (" " + p if p else "")) if p is not None else tech
    normal = _trim_f(d) if -9 <= e <= digits + 6 else sci
    return dict(normal=normal, sci=sci, tech=tech, si=si)


def decimal_period(p, q):
    """Fracción p/q positiva irreducible → (parte entera, no periódica, periódica, largo_pre, largo_periodo)."""
    ip, r = divmod(p, q)
    a = b = 0
    qq = q
    while qq % 2 == 0:
        qq //= 2
        a += 1
    while qq % 5 == 0:
        qq //= 5
        b += 1
    pre = max(a, b)
    per = 0 if qq == 1 else (tmo(lambda: int(sp.n_order(10, qq)), 3.0) or 0)
    total = pre + per
    digs, rem = [], r
    for _ in range(min(total, 300)):
        rem *= 10
        digs.append(str(rem // q))
        rem %= q
    s = "".join(digs)
    return ip, s[:pre], s[pre:pre + per], pre, per


def cont_frac(x, n=14):
    """x real → (términos, convergentes [(p, q)])."""
    import mpmath
    mpmath.mp.dps = 80
    v = mpmath.mpf(str(sp.N(x, 80)))
    terms, conv = [], []
    p0, q0, p1, q1 = 0, 1, 1, 0
    for _ in range(n):
        a = int(mpmath.floor(v))
        terms.append(a)
        p0, q0, p1, q1 = p1, q1, a * p1 + p0, a * q1 + q0
        conv.append((p1, q1))
        fr = v - a
        if fr < mpmath.mpf(10) ** -50:
            break
        v = 1 / fr
    return terms, conv


CONST_F = {}
for _k, _i in CINFO.items():
    try:
        _f = float(sp.N(cval(_i[4])))
        if _f and math.isfinite(_f) and _k not in ("i",):
            CONST_F[_k] = _f
    except Exception:
        pass
MATH_K = ("pi", "e", "phi", "s2", "s3", "ln2", "ln10", "gam")


def _is_sq(n):
    return n >= 0 and math.isqrt(n) ** 2 == n


def int_info(n):
    """Propiedades de un entero (puede ser negativo). Devuelve dict de listas por sección."""
    out = {"tipo": [], "primos": [], "bases": [], "digitos": []}
    a = abs(n)
    out["tipo"].append(("Signo", "positivo" if n > 0 else "negativo" if n < 0 else "cero"))
    out["tipo"].append(("Paridad", "par" if n % 2 == 0 else "impar"))
    if a >= 2:
        fac = tmo(lambda: sp.factorint(a), 4.0)
        pr = tmo(lambda: bool(sp.isprime(a)), 3.0)
        out["tipo"].append(("Primo / compuesto", "primo" if pr else ("compuesto" if pr is not None else "no se pudo determinar")))
        if fac:
            out["tipo"].append(("Libre de cuadrados", "sí" if all(e == 1 for e in fac.values()) else "no"))
            sig = int(sp.divisor_sigma(a))
            s_prop = sig - a
            out["tipo"].append(("Perfecto / abundante / deficiente", "perfecto" if s_prop == a else ("abundante" if s_prop > a else "deficiente") + f" (suma de divisores propios = {s_prop})"))
            ds = sorted(sp.divisors(a)) if a < 10 ** 9 and sp.divisor_count(a) <= 200 else None
            fx = " · ".join(f"{p}" + (f"^{e}" if e > 1 else "") for p, e in sorted(fac.items()))
            out["primos"] += [("Factorización en primos", f"{n} = " + ("-1 · " if n < 0 else "") + fx),
                              ("Primos distintos ω(n)", str(len(fac))), ("Primos con multiplicidad Ω(n)", str(sum(fac.values()))),
                              ("Cantidad de divisores", str(sp.divisor_count(a))), ("Suma de divisores σ(n)", str(sig)),
                              ("φ de Euler (coprimos ≤ n)", str(sp.totient(a))), ("Möbius μ(n)", str(sp.mobius(a))),
                              ("Radical (producto de primos distintos)", str(math.prod(fac)))]
            if ds:
                out["primos"].append(("Divisores", ", ".join(map(str, ds))))
        else:
            out["primos"].append(("Factorización", "demasiado grande para factorizar rápido"))
        pp = sp.perfect_power(a) if a > 3 else False
        out["tipo"].append(("Potencia perfecta", f"{pp[0]}^{pp[1]}" if pp else "no"))
    else:
        out["tipo"].append(("Primo / compuesto", "ni primo ni compuesto"))
    out["tipo"].append(("Cuadrado perfecto", f"sí ({math.isqrt(a)}²)" if _is_sq(a) else "no"))
    if a < 10 ** 15:
        cr = round(a ** (1 / 3))
        out["tipo"].append(("Cubo perfecto", f"sí ({cr}³)" if cr ** 3 == a else "no"))
    out["tipo"].append(("Potencia de 2", "sí" if a and a & (a - 1) == 0 else "no"))
    out["tipo"].append(("Triangular", "sí" if _is_sq(8 * a + 1) else "no"))
    out["tipo"].append(("Fibonacci", "sí" if _is_sq(5 * a * a + 4) or _is_sq(5 * a * a - 4) else "no"))
    f_, k = 1, 1
    while f_ < a and k < 40:
        k += 1
        f_ *= k
    out["tipo"].append(("Factorial", f"sí ({k}!)" if f_ == a and a > 1 else "no"))
    s = str(a)
    out["tipo"].append(("Palíndromo", "sí" if s == s[::-1] else "no"))
    ds_ = sum(map(int, s))
    out["tipo"].append(("Harshad (divisible por la suma de sus dígitos)", "sí" if a and a % ds_ == 0 else "no"))
    out["tipo"].append(("Narcisista (Armstrong)", "sí" if sum(int(c) ** len(s) for c in s) == a else "no"))
    seen, h = set(), a
    while h != 1 and h not in seen and len(seen) < 200:
        seen.add(h)
        h = sum(int(c) ** 2 for c in str(h))
    out["tipo"].append(("Feliz", "sí" if h == 1 else "no"))
    if 1 < a < 10 ** 15:
        steps, c = 0, a
        while c != 1 and steps < 5000:
            c = c // 2 if c % 2 == 0 else 3 * c + 1
            steps += 1
        out["tipo"].append(("Pasos de Collatz hasta 1", str(steps)))
    if 2 <= a < 10 ** 30:
        near = tmo(lambda: ([sp.prevprime(a)] if a > 2 else []), 3.0, [])
        for _ in range(3):
            if near and near[-1] > 2:
                near.append(sp.prevprime(near[-1]))
        nxt = tmo(lambda: [sp.nextprime(a)], 3.0, [])
        for _ in range(2):
            if nxt:
                nxt.append(sp.nextprime(nxt[-1]))
        if near or nxt:
            out["primos"] += [("Primos anteriores (el más cercano primero)", ", ".join(str(p) for p in near) or "—"),
                              ("Primos siguientes", ", ".join(str(p) for p in nxt) or "—")]
            if near and nxt:
                out["primos"].append(("Distancia al primo anterior / siguiente", f"−{a - near[0]} / +{nxt[0] - a}"))
        isp = tmo(lambda: bool(sp.isprime(a)), 2.0)
        out["primos"] += [("¿Primo de Mersenne (2^p − 1)?", "sí" if (a + 1) & a == 0 and isp else "no"),
                          ("¿Primo gemelo?", "sí" if isp and tmo(lambda: bool(sp.isprime(a - 2) or sp.isprime(a + 2)), 2.0) else "no")]
    b36 = "".join("0123456789abcdefghijklmnopqrstuvwxyz"[d] for d in sp.ntheory.digits(a, 36)[1:]) or "0"
    out["bases"] += [("Binario", format(n, "b")), ("Octal", format(n, "o")), ("Hexadecimal", format(n, "X")), ("Base 36", b36)]
    rm = romano(a)
    if rm and n > 0:
        out["bases"].append(("Romano", rm))
    out["bases"].append(("En palabras (español)", palabras(n)))
    out["digitos"] += [("Cantidad de dígitos", str(len(s))), ("Suma de dígitos", str(ds_)), ("Producto de dígitos", str(math.prod(map(int, s)))),
                       ("Raíz digital", str(1 + (a - 1) % 9) if a else "0"), ("Invertido", s[::-1]),
                       ("Ceros finales", str(len(s) - len(s.rstrip("0")))), ("Frecuencia de cada dígito", "  ".join(f"{d}:{s.count(d)}" for d in "0123456789" if s.count(d)))]
    return out


def analyze(r, deg=True, enabled=None, digits=50, ctx=None):
    """Todo lo que se pueda saber de un resultado. → dict(sections=[(clave, título, [(etiqueta, valor)])], plot=spec|None)."""
    en = lambda k: (enabled or {}).get(k, True)
    secs, plot = [], None

    def add(key, title, lines):
        lines = [(l[0], pp(l[1])) for l in lines if l and l[1] not in (None, "")]
        if lines and en(key):
            secs.append((key, title, lines))
    title = dict(INFO_SECS)
    if ctx:
        add("procedimiento", title["procedimiento"], tmo(lambda: proc_steps(ctx, deg, r), 6.0, []))
    if isinstance(r, str):
        add("formas", title["formas"], [("Texto", r)])
        return dict(sections=secs, plot=None)
    if isinstance(r, sp.MatrixBase):
        L = [("Tamaño", f"{r.rows} × {r.cols}")]
        if r.rows == r.cols:
            d = tmo(lambda: r.det(), 3.0)
            L += [("Determinante", str(d)), ("Traza", str(r.trace())), ("Invertible", "sí" if d not in (None, 0) else "no")]
            if d not in (None, 0):
                L.append(("Inversa", str(tmo(lambda: r.inv(), 3.0))))
            L += [("Simétrica", "sí" if r == r.T else "no"), ("Autovalores", str(tmo(lambda: r.eigenvals(), 4.0)))]
        L += [("Rango", str(tmo(lambda: r.rank(), 3.0))), ("Transpuesta", str(r.T.tolist()))]
        add("lista", title["lista"], L)
        return dict(sections=secs, plot=None)
    if isinstance(r, (list, tuple, sp.Tuple, set)):
        items = list(r)
        L = [("Cantidad de elementos", str(len(items)))]
        nums_ = [sp.sympify(x) for x in items]
        vals = []
        for x in nums_:
            try:
                vals.append(complex(sp.N(x)))
            except Exception:
                pass
        if vals and len(vals) == len(items):
            reales = [v.real for v in vals if abs(v.imag) < 1e-12]
            L += [("Reales / complejos", f"{len(reales)} / {len(vals) - len(reales)}"), ("Suma", str(sp.N(sp.Add(*nums_), 12))), ("Producto", str(sp.N(sp.Mul(*nums_), 12)))]
            if reales:
                L += [("Máximo / mínimo (reales)", f"{max(reales):.10g} / {min(reales):.10g}"), ("Media (reales)", f"{sum(reales) / len(reales):.10g}")]
            L.append(("Distintos", str(len(set(nums_)))))
        L.append(("Contenido", ", ".join(str(x) for x in items[:30])))
        add("lista", title["lista"], L)
        return dict(sections=secs, plot=None)
    r = sp.sympify(r)
    fs = sorted(r.free_symbols, key=lambda s: (s.name != "x", s.name))
    if fs:
        return (_sym_info_big if sp.count_ops(r) > BIG_OPS else _sym_info)(r, fs, secs, add, title, en)
    m_ = mag10(r) if r.is_number else 0.0
    if r.is_number and (m_ is None or abs(m_) > 1000):
        L = [("Aviso", "Número enorme: no se listan dígitos ni propiedades (no entraría en memoria)."),
             ("Expresión exacta", compact(str(r)).replace("**", "^"))]
        if m_ is not None and math.isfinite(m_):
            L.append(("Orden de magnitud", f"≈ 10^{m_:.10g}"))
            if m_ > 0:
                L.append(("Cantidad de cifras (aprox.)", f"{m_ + 1:.6g}"))
            if abs(m_) < 1e5 and r.is_real:
                try:
                    L.append(("Notación científica", dec_formats(r, 15)["sci"]))
                except Exception:
                    pass
        add("formas", title["formas"], L)
        return dict(sections=secs, plot=None)
    # ------------------------- número
    try:
        val = sp.N(r, digits + 10)
    except Exception:
        val = r
    re_, im_ = sp.re(val), sp.im(val)
    is_cplx = bool(im_ != 0 and abs(im_) > sp.Float(10) ** -(digits - 2))
    if is_cplx:
        z = complex(val)
        mod, arg = abs(z), math.atan2(z.imag, z.real)
        add("complejo", title["complejo"], [("Parte real", str(sp.N(re_, 15))), ("Parte imaginaria", str(sp.N(im_, 15))), ("Módulo |z|", str(sp.N(sp.Abs(r), 15))),
                                          ("Argumento", f"{math.degrees(arg):.10g}°  =  {arg:.10g} rad"), ("Forma polar", f"{mod:.10g} ∠ {math.degrees(arg):.8g}°"),
                                          ("Forma exponencial", f"{mod:.10g}·e^({arg:.8g}·i)"), ("Conjugado", str(sp.N(sp.conjugate(r), 12))),
                                          ("z²", str(sp.N(r ** 2, 12))), ("√z", str(sp.N(sp.sqrt(r), 12))), ("1/z", str(sp.N(1 / r, 12))),
                                          ("Imaginario puro", "sí" if abs(re_) < sp.Float(10) ** -(digits - 2) else "no")])
        add("tipo", title["tipo"], [("Conjunto", "ℂ (complejo, no real)"), ("Algebraico", {True: "sí", False: "no (trascendente)", None: "se desconoce"}[r.is_algebraic])])
        add("formas", title["formas"], [("Exacto", str(r)), ("Rectangular (decimal)", str(sp.N(r, 15)))])
        return dict(sections=secs, plot=None)
    x = val if val.is_real else sp.re(val)
    xf = float(x) if abs(x) < 1e300 else None
    is_float = isinstance(r, sp.Float)
    rat = r if r.is_Rational else None
    note = ""
    if rat is None and is_float:
        rat = tmo(lambda: sp.nsimplify(r, rational=True, tolerance=sp.Float(10) ** -13 * max(1, abs(r))), 2.0)
        if rat is not None and rat.q > 10 ** 6:
            rat = None
        note = "  (cercana: el valor viene de coma flotante)"
    fm = dec_formats(x, 15)
    fm_long = dec_formats(x, digits)
    L = [("Exacto", str(r) + ("  (tal cual lo calculó)" if is_float else "")), ("Decimal (15 cifras)", fm["normal"]), (f"Decimal ({digits} cifras)", fm_long["normal"]),
         ("Notación científica", fm["sci"]), ("Notación técnica (ingeniería)", fm["tech"]), ("Con prefijo SI", fm["si"])]
    if rat is not None and rat.q != 1:
        L.append(("Fracción irreducible", f"{rat.p}/{rat.q}" + note))
        if abs(rat.p) > rat.q:
            w_, rem = divmod(abs(rat.p), rat.q)
            L.append(("Número mixto", f"{'-' if rat.p < 0 else ''}{w_} {rem}/{rat.q}"))
    L.append(("Porcentaje", f"{dec_formats(x * 100, 12)['normal']} %"))
    if xf is not None:
        L.append(("Redondeos", f"piso {math.floor(xf)} · techo {math.ceil(xf)} · entero {round(xf)} · truncado {int(xf)}"))
        L.append(("A 1 / 2 / 3 decimales", f"{xf:.1f} / {xf:.2f} / {xf:.3f}"))
    add("formas", title["formas"], L)
    isint = bool(r.is_integer) or (is_float and r == sp.floor(r) and abs(r) < 10 ** 15)
    nint = int(sp.floor(x)) if isint else None
    if isint:
        sets = ["ℕ (naturales, con el 0)" if nint >= 0 else None, "ℕ⁺ (naturales sin el 0)" if nint > 0 else None, "ℤ (enteros)", "ℚ (racionales)", "ℝ (reales)", "ℂ (complejos)"]
    elif is_float:
        sets = ["ℝ (reales)", "ℂ (complejos)"]
    elif rat is not None:
        sets = ["ℚ (racionales)", "ℝ (reales)", "ℂ (complejos)"]
    elif r.is_irrational:
        sets = ["𝕀 (irracionales)", "ℝ (reales)", "ℂ (complejos)"]
    else:
        sets = ["ℝ (reales)", "ℂ (complejos)", "(no se pudo decidir si es racional)"]
    T_ = [("Pertenece a", "  ·  ".join(s for s in sets if s))]
    if is_float and not isint:
        T_.append(("Racional o irracional", "no se puede asegurar: es un valor aproximado de coma flotante (mirá «Reconocimiento»)"))
    elif rat is None:
        T_.append(("Algebraico o trascendente", {True: "algebraico (raíz de un polinomio con coeficientes enteros)", False: "trascendente", None: "no se sabe"}[r.is_algebraic]))
        T_.append(("Irracional", {True: "sí", False: "no", None: "se supone que sí (infinitos decimales sin patrón)"}[r.is_irrational]))
    T_.append(("Real", "sí"))
    if not isint:
        T_.append(("Signo", "positivo" if x > 0 else "negativo" if x < 0 else "cero"))
    I = {}
    if isint and abs(nint) < 10 ** 40:
        I = int_info(nint)
        T_ += I["tipo"]
    add("tipo", title["tipo"], T_)
    P = []
    if is_float and not isint:
        P += [("Decimal", "aproximado (coma flotante): no se puede saber si es finito, periódico o irracional"), (f"Cifras mostradas ({digits})", fm_long["normal"])]
        if rat is not None:
            P.append(("Si fuera exacto sería", f"{rat.p}/{rat.q}"))
    elif rat is not None and rat.q != 1:
        ip, nr, rp, pre, per = decimal_period(abs(rat.p), rat.q)
        sgn = "-" if rat.p < 0 else ""
        if per == 0:
            P += [("Decimal", f"finito: {sgn}{ip}.{nr}"), ("Cifras decimales", str(pre))]
        else:
            P += [("Decimal periódico", f"{sgn}{ip}.{nr}({rp}{'…' if per > len(rp) else ''})"), ("Parte no periódica", f"{pre} cifra(s): {nr or '—'}"),
                  ("Período (se repite)", f"{per} cifra(s): {rp}{'…' if per > len(rp) else ''}"), ("Tipo", "periódico puro" if pre == 0 else "periódico mixto")]
        P.append(("Fracción generatriz", f"{rat.p}/{rat.q}"))
    elif isint:
        P.append(("Decimal", "entero: sin parte decimal"))
    else:
        P += [("Decimal", "irracional: infinitos decimales, NO periódicos"), (f"Primeros {digits} decimales", fm_long["normal"])]
    add("periodico", title["periodico"], P)
    digs_line = lambda s: [("Primeros dígitos", s[:digits]), ("Frecuencia en esos dígitos", "  ".join(f"{d}:{s[:digits].count(d)}" for d in "0123456789"))]
    if isint and I:
        add("primos", title["primos"], I["primos"])
        add("bases", title["bases"], I["bases"])
        add("digitos", title["digitos"], I["digitos"])
    elif rat is not None and rat.q != 1 and not is_float:
        a_, b_ = abs(rat.p), rat.q
        Lp = []
        for nm, v in (("Numerador", a_), ("Denominador", b_)):
            f_ = tmo(lambda v=v: sp.factorint(v), 3.0)
            Lp.append((f"{nm} {v}", " · ".join(f"{p}" + (f"^{e}" if e > 1 else "") for p, e in sorted(f_.items())) if f_ else ("1" if v == 1 else "no se pudo factorizar")))
        fb = tmo(lambda: sp.factorint(b_), 3.0) or {}
        Lp.append(("¿Denominador con otros primos que 2 y 5?", "sí → decimal periódico" if any(p not in (2, 5) for p in fb) else "no → decimal finito"))
        add("primos", title["primos"], Lp)
        add("digitos", title["digitos"], digs_line(fm_long["normal"].replace("-", "").replace(".", "")))
    else:
        add("digitos", title["digitos"], digs_line(fm_long["normal"].replace("-", "").replace(".", "")))
    F = []
    try:
        F.append(("Cuadrado / cubo", f"{sp.N(r ** 2, 15)} / {sp.N(r ** 3, 15)}"))
        if x != 0:
            F.append(("Recíproco 1/x", str(1 / r if r.is_Rational else sp.N(1 / r, 15))))
        if x >= 0:
            F.append(("Raíz cuadrada", f"{sp.sqrt(r)}  ≈ {sp.N(sp.sqrt(r), 15)}"))
        F.append(("Raíz cúbica", f"{sp.cbrt(r)}  ≈ {sp.N(sp.cbrt(r), 15)}"))
        if x > 0:
            F += [("ln", str(sp.N(sp.log(r), 15))), ("log₁₀", str(sp.N(sp.log(r, 10), 15))), ("log₂", str(sp.N(sp.log(r, 2), 15)))]
        if abs(x) < 700:
            F.append(("e^x", str(sp.N(sp.exp(r), 15))))
        ang = r * sp.pi / 180 if deg else r
        F.append((f"sen / cos / tan ({'grados' if deg else 'rad'})", f"{sp.N(sp.sin(ang), 10)} / {sp.N(sp.cos(ang), 10)} / {sp.N(sp.tan(ang), 10)}"))
        if abs(x) <= 1:
            F.append(("arcsen / arccos", f"{sp.N(sp.asin(r) * (180 / sp.pi if deg else 1), 10)} / {sp.N(sp.acos(r) * (180 / sp.pi if deg else 1), 10)}"))
        F.append(("arctan", str(sp.N(sp.atan(r) * (180 / sp.pi if deg else 1), 10))))
        if abs(x) < 50:
            F.append(("sinh / cosh / tanh", f"{sp.N(sp.sinh(r), 8)} / {sp.N(sp.cosh(r), 8)} / {sp.N(sp.tanh(r), 8)}"))
        if isint and 0 <= nint <= 170:
            F.append(("Factorial n!", str(sp.factorial(nint))))
        elif -1 < x < 170:
            F.append(("Γ(x+1)", str(sp.N(sp.gamma(r + 1), 15))))
        if isint and 0 <= nint <= 5000:
            F.append(("Fibonacci F(n)", str(sp.fibonacci(nint)) if nint < 400 else dec_formats(sp.fibonacci(nint), 12)["sci"]))
            F.append(("Combinaciones C(n,2)", str(sp.binomial(nint, 2))))
    except Exception:
        pass
    add("funciones", title["funciones"], F)
    C = []
    if xf is not None and abs(x) < 1e15:
        terms, conv = cont_frac(abs(x))
        sg = "−" if x < 0 else ""
        C.append(("Fracción continua [a0; a1, a2…]", f"{sg}[{terms[0]}; {', '.join(map(str, terms[1:12]))}{'…' if len(terms) > 12 else ''}]" if len(terms) > 1 else f"{sg}[{terms[0]}]"))
        for p, q in conv[1:9]:
            err = sp.N(abs(sp.Rational(p, q) - abs(x)), 3)
            C.append((f"Aproximación {p}/{q}", f"{sg}{p / q:.12g}   (error {err})"))
        if rat is None or rat.q != 1:
            C.append(("Mejor aproximación con denominador ≤ 1000", next((f"{sg}{p}/{q}" for p, q in reversed(conv) if q <= 1000), "—")))
    add("fraccion", title["fraccion"], C)
    Rc = []
    if xf and (is_float or not r.is_Rational):
        near = []
        for k, c in CONST_F.items():
            if k in MATH_K:
                for num in range(1, 13):
                    for den in range(1, 13):
                        if math.gcd(num, den) == 1 and abs(xf - num / den * c) <= 1e-9 * abs(xf):
                            near.append(("" if num == den == 1 else (str(num) if den == 1 else f"{num}/{den}") + "·") + f"{CINFO[k][1]} ({CINFO[k][3]})")
            elif abs(xf - c) <= 1e-9 * abs(xf):
                near.append(f"{CINFO[k][1]}{('_' + CINFO[k][2]) if CINFO[k][2] else ''} ({CINFO[k][3]}) = {c:g} {CINFO[k][5]}")
        if near:
            Rc.append(("Coincide con", "; ".join(near[:6])))
        if is_float:
            cf = tmo(lambda: sp.nsimplify(float(r), [sp.pi, sp.E], tolerance=1e-10), 3.0)
            if cf is not None and str(cf) != str(r):
                Rc.append(("Forma cerrada posible", f"{cf}   (adivinada por aproximación)"))
    add("reconocer", title["reconocer"], Rc)
    return dict(sections=secs, plot=None)


def _sym_info(r, fs, secs, add, title, en):
    L = [("Variables", ", ".join(map(str, fs))), ("Expresión", str(r))]
    x = fs[0]
    L.append(("Tipo", "polinomio" if r.is_polynomial(*fs) else ("función racional" if r.is_rational_function(*fs) else ("trigonométrica" if r.has(sp.sin, sp.cos, sp.tan) else
              ("exponencial / logarítmica" if r.has(sp.exp, sp.log) else "otra")))))
    for nm, f_ in (("Simplificada", lambda: sp.simplify(r)), ("Expandida", lambda: sp.expand(r)), ("Factorizada", lambda: sp.factor(r)),
                   ("Fracciones parciales", lambda: sp.apart(r, x) if len(fs) == 1 and r.is_rational_function(x) else None),
                   ("Agrupada", lambda: sp.collect(sp.expand(r), x) if len(fs) == 1 else None)):
        v = tmo(f_, 3.0)
        if v is not None and (nm == "Simplificada" or str(v) != str(r)):
            L.append((nm, str(v)))
    if len(fs) == 1:
        if r.is_polynomial(x):
            p = sp.Poly(r, x)
            L += [("Grado", str(p.degree())), ("Coeficiente principal", str(p.LC())), ("Término independiente", str(p.eval(0)))]
            if 1 <= p.degree() <= 60:
                rts = tmo(lambda: poly_roots((r,), False), 6.0)
                if rts:
                    L.append(("Raíces", "  ".join(str(sp.N(z, 10)) if sp.count_ops(z) > 8 else str(z) for z in rts[:12])))
        else:
            z = tmo(lambda: sp.solveset(r, x, sp.S.Reals), 4.0)
            if z is not None:
                L.append(("Ceros reales", str(z)))
        L.append(("Valor en x = 0 / 1", f"{tmo(lambda: sp.N(r.subs(x, 0), 8), 2.0)} / {tmo(lambda: sp.N(r.subs(x, 1), 8), 2.0)}"))
        ev = tmo(lambda: sp.simplify(r.subs(x, -x) - r) == 0, 3.0)
        od = tmo(lambda: sp.simplify(r.subs(x, -x) + r) == 0, 3.0)
        L.append(("Paridad", "par: f(−x) = f(x)" if ev else ("impar: f(−x) = −f(x)" if od else "ni par ni impar")))
        per = tmo(lambda: sp.periodicity(r, x), 3.0)
        if per is not None:
            L.append(("Período", str(per)))
        d1 = tmo(lambda: sp.diff(r, x), 3.0)
        if d1 is not None:
            L.append(("Derivada", str(d1)))
            L.append(("Segunda derivada", str(tmo(lambda: sp.diff(d1, x), 3.0))))
            cp = tmo(lambda: sp.solveset(d1, x, sp.S.Reals), 4.0)
            if cp is not None:
                L.append(("Puntos críticos (f′ = 0)", str(cp)))
        pr = tmo(lambda: sp.integrate(r, x), 4.0)
        if pr is not None and not pr.has(sp.Integral):
            L.append(("Primitiva (sin +C)", str(pr)))
        dm = tmo(lambda: sp.calculus.util.continuous_domain(r, x, sp.S.Reals), 4.0)
        if dm is not None:
            L.append(("Dominio de continuidad", str(dm)))
        for nm, pt in (("Límite x → +∞", sp.oo), ("Límite x → −∞", -sp.oo)):
            lim = tmo(lambda pt=pt: sp.limit(r, x, pt), 4.0)
            if lim is not None:
                L.append((nm, str(lim)))
        sing = tmo(lambda: sp.singularities(r, x), 3.0)
        if sing:
            L.append(("Singularidades (asíntotas verticales)", str(sing)))
    elif len(fs) == 2:
        y = fs[1]
        for v in fs:
            dv = tmo(lambda v=v: sp.diff(r, v), 3.0)
            if dv is not None:
                L.append((f"∂/∂{v}", str(dv)))
        L.append(("Simétrica f(x,y) = f(y,x)", "sí" if tmo(lambda: sp.simplify(r - r.subs({x: y, y: x}, simultaneous=True)) == 0, 3.0) else "no"))
        lp = tmo(lambda: sp.simplify(sum(sp.diff(r, v, 2) for v in fs)), 3.0)
        if lp is not None:
            L.append(("Laplaciano ∇²f", str(lp)))
    else:
        L.append(("Derivadas parciales", ", ".join(f"∂/∂{v}: {tmo(lambda v=v: sp.diff(r, v), 2.0)}" for v in fs)))
    add("simbolica", title["simbolica"], L)
    if len(fs) == 1:
        plot = ("1d", r, fs[0])
        add("grafico", title["grafico"], [("Gráfico", f"y = f({fs[0]})  (se dibuja arriba)")])
    elif len(fs) == 2:
        plot = ("2d", r, (fs[0], fs[1]))
        add("grafico", title["grafico"], [("Gráfico", f"z = f({fs[0]}, {fs[1]})  (contorno o superficie 3D arriba)")])
    else:
        plot = ("none", "tres o más variables: asigná valores a algunas (→A) para graficar")
        add("grafico", title["grafico"], [("Gráfico", plot[1])])
    return dict(sections=secs, plot=plot if en("grafico") else None)


# ------------------------------------------------------------- ajustes ---
STYLES = ["Redondeado", "Píldora", "Plano", "Biselado", "Elevado", "Pixel", "Neón"]
DECOS = ["Ninguna", "Gato", "Conejo", "Osito"]
SUG = ("style", "deco", "kfont", "dfont")
KONAMI = ["up", "up", "down", "down", "left", "right", "left", "right", "b", "a"]


# ------------------------------------------------ v8: Arithmos ---
def arithmos_root():
    """(carpeta base de configuración del sistema, carpeta de Arithmos)."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return base, os.path.join(base, "Arithmos")


class CalcCancel(Exception):
    pass


class _Kill(BaseException):
    """Se inyecta en el hilo de cálculo: hereda de BaseException para que SymPy no la atrape."""


def _kill_thread(th):
    try:
        import ctypes
        ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(th.ident), ctypes.py_object(_Kill))
    except Exception:
        pass


def run_cancelable(fn, secs=180.0, tick=None):
    """Como run_limited, pero tick(segundos) puede devolver True para cancelar; el hilo se detiene de verdad."""
    import time
    box = {}

    def w():
        try:
            box["v"] = fn()
        except BaseException as e:
            box["e"] = e
    th = threading.Thread(target=w, daemon=True)
    th.start()
    t0 = time.time()
    while th.is_alive():
        th.join(0.03)
        dt = time.time() - t0
        if tick and tick(dt):
            _kill_thread(th)
            th.join(0.3)
            raise CalcCancel("cancelado")
        if dt > secs:
            _kill_thread(th)
            th.join(0.3)
            raise TimeoutError("timeout")
    if "e" in box:
        if isinstance(box["e"], _Kill):
            raise CalcCancel("cancelado")
        raise box["e"]
    return box["v"]


def _tex(s):
    m = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
         "~": r"\textasciitilde{}", "^": r"\^{}"}
    return "".join(m.get(c, c) for c in s)


def cfg_dir():
    if os.name == "nt":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    root = os.path.join(base, "Arithmos")
    old = os.path.join(base, "CalculadoraCW")
    p = root
    try:
        with open(os.path.join(root, "ubicacion.txt"), encoding="utf-8") as f:
            alt = f.read().strip()
        if alt and os.path.isdir(alt):
            p = alt
    except Exception:
        pass
    try:
        os.makedirs(p, exist_ok=True)
        for src_dir in (root, old):
            for n in ("config.json", "data.json"):
                if src_dir != p and not os.path.exists(os.path.join(p, n)) and os.path.exists(os.path.join(src_dir, n)):
                    shutil.copy2(os.path.join(src_dir, n), os.path.join(p, n))
    except Exception:
        pass
    return p


CFG_FILE = os.path.join(cfg_dir(), "config.json")
DATA_FILE = os.path.join(cfg_dir(), "data.json")
OLD_FILE = os.path.join(os.path.expanduser("~"), ".calculadora_cw.json")
DEFAULTS = dict(theme="Oscuro", style="Redondeado", deco="Ninguna", kfont="Sans", dfont="Serif", auto=True, cols=7, pos="top",
                konami=False, ovx=[], geometry="", res_digits=10, res_mode="Exacto", out_fmt="Auto", thou="Ninguno", calc_fmt="Prefijo SI", show_status=True, doom_dir="", info_sections=None, info_collapsed=[], info_mode="Lateral", info_digits=50, info_auto=False, info_range=10, info_open=False, decsep=".", res_size=100,
                res_align="Derecha", disp_scale=100, disp_h=0, cursor_blink=True, cursor_ms=530, cursor_w=2, key_gap=5,
                key_radius=26, key_font=100, opacity=100, topmost=False, deg=True, auto_exit_pow=False, confirm=True,
                show_shift=True, hover=True, hist_max=200, last_calc="", paren_mode="Libre", paren_auto=True, argsep=",")
load_plugins()

def load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def load_settings():
    s = dict(DEFAULTS)
    old = load_json(CFG_FILE) or (load_json(OLD_FILE) if not os.path.exists(CFG_FILE) else None) or {}
    s.update({k: v for k, v in old.items() if k in DEFAULTS})
    s["info_sections"] = {**{k: True for k, _ in INFO_SECS}, **(s.get("info_sections") or {})}
    s["info_collapsed"] = list(s.get("info_collapsed") or [])
    return s


# ---------------------------------------------------------------- ayuda ---
FUNCDOC = """sin cos tan | seno, coseno y tangente (en grados o radianes según DEG/RAD)
asin acos atan | inversas trigonométricas (devuelven grados o radianes según el modo)
sinh cosh tanh asinh acosh atanh | hiperbólicas y sus inversas
cot sec csc | cotangente, secante y cosecante
atan2(y,x) | arcotangente de dos argumentos (ángulo del punto x,y)
ln log log10 log2 | logaritmo natural; log(x) natural o log(x,base); base 10; base 2
exp(x) | e elevado a x
sqrt cbrt root | raíz cuadrada, cúbica y n-ésima (root(x,n) o la tecla ʸ√x)
abs | valor absoluto / módulo (también se escribe con |x|)
nCr(n,r) nPr(n,r) fact(n) | combinaciones, permutaciones y factorial (también n!)
gcd lcm mod | máximo común divisor, mínimo común múltiplo y resto
floor ceil sign rnd(x,n) | piso, techo, signo y redondeo a n decimales
isprime(n) factorint(n) nextprime(n) | primalidad, factorización en primos y primo siguiente
re im conj arg | parte real, imaginaria, conjugado y argumento de un complejo (i está en Constantes)
gamma(x) erf(x) | función gamma y función error
mean median stdev variance | estadística de una lista de argumentos: mean(1,2,3)
expand factor simplify apart trigsimp | manipulación algebraica
solve(ecuación,x) nsolve(f,x,x0) | resuelve (con = adentro de solve) o por método numérico
raices(polinomio) raicesn(polinomio) | todas las raíces de un polinomio de cualquier grado (exactas si son cortas; raicesn siempre numéricas). También raices(a,b,c,...) con coeficientes de mayor a menor grado
taylor(f,x,a,n) | polinomio de Taylor de grado n alrededor de a
Matrix det inv transpose dot cross norm | matrices y vectores: Matrix([[1,2],[3,4]])
par(a,b,...) | resistencias en paralelo
db dbp undb | 20·log10, 10·log10 y la inversa de dB de tensión
e12(x) e24(x) e48(x) e96(x) e192(x) | valor más cercano de las series E12, E24, E48, E96 y E192
dft(a,b,…) idft(a,b,…) fft | transformada discreta de Fourier de una lista de muestras (y su inversa): dft(1,0,-1,0) da (0, 2, 0, 2)
bin hex oct | conversión de un entero a binario, hexadecimal u octal (texto)
bitand bitor bitxor shl shr | operaciones lógicas y desplazamientos de bits
rand() randint(a,b) | número aleatorio y entero aleatorio
pol(x,y) rec(r,θ) | de rectangulares a polares y viceversa
deg(x) rad(x) | radianes → grados y grados → radianes
int( dint( | integral indefinida y definida (∫ y ∫ab); la indefinida devuelve + C
diff( diff2( | primera y segunda derivada (d/dx); devuelve la función derivada
sum( prod( | sumatoria Σ y productoria Π con índice y límites
lim( | límite; en el campo «→» podés poner ∞ (se escribe oo, inf o SHIFT+i)"""


FDOC = {}
for _l in FUNCDOC.splitlines():
    _n, _d = _l.split(" | ", 1)
    for _t in _n.split():
        FDOC[re.sub(r"\(.*$", "", _t)] = _d
ACTDESC = {"SHIFT": "activa las funciones en color (también tocando la tecla Shift)", "DEG": "alterna grados / radianes", "FMT": "cambia el formato de salida: Auto, Normal, Científica, Técnica, Prefijo SI",
           "GRAPH": "abre los gráficos", "CONST": "constantes por materia", "CALCS": "calculadoras (electrónica, física, química…)", "HIST": "historial de cálculos",
           "HISTCLR": "borra el historial", "THEME": "cambia de tema", "SETTINGS": "configuración", "SD": "alterna exacto ⇔ decimal", "VARS": "panel de variables",
           "FUNCS": "funciones personalizadas", "L": "cursor a la izquierda", "R": "cursor a la derecha", "U": "cursor arriba / cálculo anterior del historial",
           "D": "cursor abajo / cálculo siguiente del historial", "DEL": "borra hacia atrás", "AC": "borra todo", "EQ": "calcula", "FR": "fracción (numerador arriba)",
           "PE": "exponente", "M+": "suma el último resultado a la memoria M", "M-": "resta el último resultado de la memoria M",
           "T:→": "abre el menú de variables (A–F, M, r1…) y escribe →nombre; con = se guarda", "INFO": "panel de información del resultado: tipo de número, factorización, decimales, gráfico…", "T:Ans": "último resultado", "T:!": "factorial", "T:%": "porcentaje (÷100)"}
HINT0 = "Pasá el mouse por una tecla para ver qué hace  ·  F1 ayuda  ·  clic derecho: copiar / pegar"


def cursor_path(ed):
    path, r = [], ed.row
    while r.parent is not None:
        n = r.parent
        path.append((n.row.items.index(n), n.rows.index(r)))
        r = n.row
    return [list(p) for p in reversed(path)], ed.i


def help_tabs():
    t = []
    rows = []
    rows.append("Cada tecla muestra arriba (en color) su función SHIFT. SHIFT se activa con la tecla SHIFT de la pantalla,\n"
                "tocando una vez la tecla física Shift (sin combinarla), o manteniendo Shift mientras hacés clic en una tecla.\n")
    for i, row_ in enumerate(ROWS):
        rows.append(f"Fila {i + 1}:")
        for k in row_:
            rows.append(f"   {k[0]:<8}" + (f" SHIFT → {k[1]}" if k[1] else ""))
    t.append(("Teclado", "\n".join(rows) + """

NOTAS DE ALGUNAS TECLAS
  SHIFT+GRAPH = SOLVE · CONST abre las constantes (SHIFT: calculadoras) · HIST abre el historial (SHIFT: borrarlo)
  TEMA cambia de tema (SHIFT: configuración) · S⇔D alterna exacto/decimal (SHIFT: panel de variables)
  STO inserta → ; escribí 5→A para guardar en A (A, B, C, D, E, F o M) · M+ / M− suman o restan Ans a M
  a/b crea una fracción · xʸ crea un exponente · raíces calcula las raíces de un polinomio
  ∫ ∫ab = integral indefinida / definida · d/dx d²/dx² = derivadas · Σ Π = sumatoria y productoria
  lim = límite · DEG/RAD cambia el modo angular (se ve arriba a la derecha de la pantalla)
  SHIFT+DEG = FMT: cambia el formato de salida (Auto, Normal, Científica, Técnica, Prefijo SI)
"""))
    t.append(("Escritura y atajos", """ESCRITURA (se puede usar todo con el teclado)
  / crea una fracción; el término anterior pasa a numerador y el cursor queda en el denominador
  ^ crea el exponente pegado al número de la izquierda (en teclados con tecla muerta también funciona)
  Escribí el nombre y ( : sin( cos( ln( sqrt( abs( int( dint( diff( sum( prod( lim( root( cbrt( solve( raices( ...
     y se convierte solo en la estructura correspondiente (raíz, integral, Σ, etc.)
  Dentro de ∫, d/dx, Σ, Π y lim, la coma , pasa al campo siguiente (variable, límites)
  ) o Tab o → salen del grupo actual · | abre o cierra un valor absoluto
  pi se convierte en π · oo o inf se convierten en ∞ (infinito): sirven en límites, sumatorias, integrales y cuentas (también SHIFT+i o Ctrl+K)
  Ans es el último resultado · % divide por 100 · ! factorial
  xy se entiende como x·y (letras sueltas se multiplican) · 2x, 3sin(x), (a)(b) son multiplicaciones implícitas

CÓDIGOS RKM Y PREFIJOS (se leen al instante)
  4k7 = 4700 · 4k23 = 4230 · 2M2 = 2200000 · 1u5 = 0,0000015 · 4R7 = 4,7 · 10k = 10000 · 2.2n = 2,2·10⁻⁹
  Prefijos: p n u µ m k M G T. La M suelta no se convierte (es la memoria M).
  La letra que es índice o variable de ∫, d/dx, Σ o lim no se toma como prefijo: Σ(2k, k, 1, 3) es 12.

CURSOR
  Flechas ← → ↑ ↓ mueven el cursor (↑ ↓ saltan entre numerador/denominador, límites, etc.)
  Clic con el mouse sobre la expresión coloca el cursor ahí · Inicio / Fin van al principio / final
  Retroceso borra · Esc o Supr = AC · Enter o = calcula · = dentro de solve( escribe el signo igual

HISTORIAL RÁPIDO
  ↑ (cuando no hay nada a donde subir en la expresión) muestra el cálculo anterior con su resultado; ↓ avanza
  Con ◄ ► se edita ese cálculo y Enter lo recalcula como uno nuevo
  El historial se guarda en el sistema; HIST (Ctrl+H) lo lista y permite borrarlo (SHIFT+HIST también)

ATAJOS DE TECLADO
  Ctrl+K constantes · Ctrl+E calculadoras · Ctrl+G gráficos · Ctrl+H historial · Ctrl+M variables
  Ctrl+F funciones personalizadas · Ctrl+T cambiar tema · Ctrl+R DEG/RAD · Ctrl+D exacto/decimal
  Ctrl+, configuración · F1 ayuda · Ctrl+S y después una letra (A–F o M) guarda el último resultado en esa variable
  Ctrl+P paleta de comandos (busca calculadoras, funciones, constantes, acciones y temas) · Ctrl+B Bode / Laplace · Ctrl+L espectro DFT / FFT · Ctrl+Retroceso / Ctrl+Supr borran por términos · Ctrl+← / Ctrl+→ saltan de a términos · Ctrl+S guarda el resultado en una variable (r1, c4…)
  Tecla Shift sola = SHIFT de la calculadora

VARIABLES
  A B C D E F y M guardan valores (se conservan al cerrar). 5→A o Ctrl+S+A. El panel Variables (Ctrl+M) los muestra y edita.
  Variables con nombre: 4k7→R1 o 1/(2*pi*R*C)→fc (mínimo 2 caracteres, letras y números). Después se usan como cualquier valor: R1/2, fc*2.
  Se guardan solas; en Ctrl+M podés editarlas o quitarlas. No uses nombres de funciones ni de constantes.
  x, y, k... sin valor son variables algebraicas: sirven para derivadas, integrales, solve y gráficos.

FUNCIONES PERSONALIZADAS (Ctrl+F)
  Definí, por ejemplo, hip(a,b) = sqrt(a^2+b^2) y después escribí hip( en la calculadora.
  También sirven en los gráficos y dentro de otras funciones. Se guardan en el sistema.

GRÁFICOS (Ctrl+G)
  Hasta 8 funciones: y = f(x), z = f(x,y) (mapa de colores o superficie 3D con la casilla 3D) e implícitas como x^2+y^2=4.
  Se grafica mientras escribís. Las letras sueltas (a, b, k…) se vuelven parámetros con deslizador.
  Rueda = zoom en el cursor (Shift: solo x · Ctrl: solo y) · arrastrar = mover · clic derecho + arrastrar = zoom caja (Esc cancela) · doble clic = vista inicial
  clic central = ajustar Y · botones Mover / Zoom caja / ＋ / － / Guardar imagen · con el gráfico seleccionado: + − flechas 0 F · al mover se vuelve a muestrear.
  ✕ borra el texto de la función; si ya está vacía quita la fila (Shift+clic la quita siempre). «+ función» agrega otra.
  Cursor: elegí la función, escribí x y «→ y» (o y y «→ x», con ◀ ▶ para las demás soluciones). La herramienta «Cursor» lo pone con un clic sobre la curva; ← → lo mueven de a un píxel.
  Raíces, extremos e intersecciones se marcan y se listan abajo; f′, f″ y ∫f de la función elegida; escala log, 1:1, grados/radianes.
  El botón Ejemplos carga casos listos. El botón «↗ Gráficos» del panel de información abre el resultado actual acá.
  Al cerrar la ventana se guarda lo último que graficaste (funciones, rangos, opciones y parámetros) y vuelve igual al reabrir; Bode y Espectro también.
"""))
    t.append(("Formatos y comodidades", """FORMATOS DE SALIDA  (SHIFT+DEG, Ctrl+N o menú Resultado)
  Auto        lo que decida el formato general (4700, 1.5e-07 → 1.5×10^-7)
  Normal      decimal siempre, sin exponentes: 0.00000015
  Científica  una cifra entera y potencia de 10: 4.7×10^3 (de 1 a 9,99…)
  Técnica     ingeniería, exponente múltiplo de 3: 47×10^3, 220×10^-6
  Prefijo SI  con prefijo en vez de potencia: 4.7 k, 220 µ, 3.3 m
  Se aplica al resultado decimal (S⇔D) y a los números con coma. Con «Científica», «Técnica» o «Prefijo SI» los enteros también se muestran así.
  Las calculadoras tienen su propio formato (por defecto Prefijo SI con unidad: 4.7 kΩ) y un selector abajo.

EDICIÓN
  Ctrl+Z / Ctrl+Y deshacer y rehacer (Ctrl+Shift+Z también rehace)
  Ctrl+C copia el resultado (1.5e-7 queda como 1.5e-7) · Ctrl+Shift+C copia el LaTeX · doble clic sobre el resultado también copia
  Ctrl+V pega números o expresiones (acepta 1,5 y 1.234,5 y la notación 1.5e-7)
  Clic derecho sobre la pantalla: menú con copiar, pegar, deshacer e historial
  Rueda del mouse sobre la pantalla: recorre el historial · Ctrl+Enter calcula y muestra el decimal

INFORMACIÓN DEL RESULTADO  (botón «ⓘ Info» abajo a la derecha, SHIFT+STO, Ctrl+I o menú Herramientas)
  Un panel dentro de la propia calculadora (a la derecha, o en lugar del teclado) con todo lo que se sabe del resultado:
  · formas: decimal, científica, técnica, prefijo SI, fracción, número mixto, porcentaje y redondeos
  · clasificación: a qué conjuntos pertenece (ℕ ℤ ℚ 𝕀 ℝ ℂ), algebraico o trascendente, par, primo, perfecto, cuadrado, triangular,
    Fibonacci, palíndromo, feliz, Harshad, Armstrong…
  · decimales: finito, periódico (con la parte que se repite) o irracional, y la fracción generatriz
  · factorización en primos, divisores, φ de Euler, Möbius, primos cercanos (anteriores y siguientes), gemelos, Mersenne
  · binario, octal, hexadecimal, base 36, número romano y el número escrito en palabras
  · fracción continua y mejores aproximaciones racionales (22/7, 355/113…), y reconocimiento de constantes (≈ 2π)
  · complejos: módulo, argumento, polar; listas y matrices: determinante, autovalores, etc.
  · si el resultado tiene x (o una variable): lo grafica; con dos variables, contorno o superficie 3D (botón 2D / 3D);
    más simplificada, factorizada, raíces, derivada, primitiva, paridad, dominio y límites
  Cada sección se puede mostrar u ocultar en Configuración → Información (o con ⚙ del panel); tocá el título de una sección para plegarla.

COMODIDADES
  Barra de estado: al pasar el mouse por una tecla dice qué hace (y su función SHIFT); a la derecha muestra el formato y DEG/RAD
  Lo que estabas escribiendo se restaura al abrir la calculadora
  Las calculadoras recuerdan los valores de cada una · Esc cierra cualquier ventana
  Errores con motivo: «Syntax ERROR», «división por cero»…
  Historial: filtrar por texto y exportar a .txt o .csv
"""))
    funcs = ["Escribí el nombre y «(» para insertarlas. Lo que figura entre paréntesis son los argumentos.\n"]
    for line in FUNCDOC.splitlines():
        n, d = line.split(" | ", 1)
        funcs.append(f"  {n:<36} {d}")
    t.append(("Funciones", "\n".join(funcs)))
    c = ["Se insertan como símbolos (m_e, k_B, c...) y valen su valor al calcular. Ctrl+K abre el buscador por pestañas desplegables.\n"]
    for sec, lst in CONSTS:
        c.append(f"\n{sec.upper()}")
        for k in lst:
            c.append(f"  {k[1]}{('_' + k[2]) if k[2] else '':<8} {k[3]:<48} {k[4] if len(k[4]) < 26 else '(expresión)'} {k[5]}")
    t.append(("Constantes", "\n".join(c)))
    cl = ["Se abren con Ctrl+E (o SHIFT+CONST). Cada campo acepta números, 4k7, 10u, 2*pi, pi/3, A (una variable) o cualquier expresión.",
          "Doble clic sobre un resultado lo inserta en la calculadora.\n"]
    cur = None
    for c_ in CALCS:
        if c_["cat"] != cur:
            cur = c_["cat"]
            cl.append(f"\n{cur.upper()}")
        cl.append(f"  {c_['name']}\n      {c_['desc']}")
    t.append(("Calculadoras", "\n".join(cl)))
    t.append(("Personalización", """MENÚS
  Tema: 14 temas (y uno secreto). Cada tema puede traer su estilo, orejitas o fuente; al cambiar de tema volvés a lo tuyo.
  Teclas: estilo (Redondeado, Píldora, Plano, Biselado, Elevado, Pixel, Neón), decoración (orejitas de gato, conejo u osito),
          fuente de las teclas (Serif, Sans, Mono, Redondeada, Manuscrita, Pixel si está disponible)
  Fuente de la pantalla: la tipografía de la expresión grande (incluye Pixel)
  Distribución: automática según el tamaño de la ventana, o manual (5 a 14 columnas de funciones, teclado numérico abajo o a la derecha)
  Configuración: ver abajo · Constantes: las tablas por materia

CONFIGURACIÓN (Ctrl+,)
  Resultado: cifras significativas, exacto o decimal primero, formato de salida (Auto, Normal, Científica, Técnica, Prefijo SI), coma o punto decimal,
             separador de miles, tamaño y alineación, y el formato que usan las calculadoras
  Entrada y cursor: tamaño de la expresión, cursor titilante, velocidad y grosor, salir del exponente al escribir un operador
  Teclado: separación, redondeo de las esquinas, tamaño de letra, etiquetas SHIFT, efecto al pasar el mouse
  Ventana: altura de la pantalla, barra de estado, transparencia, siempre visible, modo angular al iniciar
  Datos: borrar historial, variables o funciones; formatear todo (borra todo lo guardado, incluido lo desbloqueado)

DÓNDE SE GUARDA TODO
  Windows: %APPDATA%\\Arithmos · macOS: ~/Library/Application Support/Arithmos · Linux: ~/.config/Arithmos (se cambia en Configuración → Datos)
  config.json (apariencia y ajustes) y data.json (historial, variables y funciones). Se guardan solos.

PLUGINS
  Cualquier archivo .py que pongas en la carpeta plugins de Arithmos (junto a la carpeta de datos) se carga al iniciar.
  Puede agregar calculadoras con @calc, N_, O_, C_, T_ y row (mirá plugin_ejemplo.py). Si uno falla, Arithmos avisa y sigue.

MODO ANGULAR
  DEG (grados) o RAD (radianes) afecta sin, cos, tan, sus inversas, pol, rec, atan2 y los gráficos.

RESULTADOS
  Exacto: fracciones, raíces, π... S⇔D alterna al decimal. Las integrales indefinidas muestran + C.
  Una raíz de polinomio larga se muestra numérica; raices(...) usa fórmulas exactas cuando son razonables.
"""))
    return t

# --------------------------------------------------- huevo de pascua: Doom ---
DOOM_APPID = "2280"          # The Ultimate Doom (1993) en Steam
DOOM_PORTS = [("gzdoom", "GZDoom"), ("chocolate-doom", "Chocolate Doom"), ("crispy-doom", "Crispy Doom"), ("dsda-doom", "DSDA-Doom"),
              ("prboom-plus", "PrBoom+"), ("lzdoom", "LZDoom")]


def steam_libraries(extra_roots=None):
    """Carpetas de Steam y de todas sus bibliotecas (también en otros discos). → (lista de bibliotecas, ¿hay Steam?)"""
    roots = list(extra_roots or [])
    if not extra_roots:
        if os.name == "nt":
            try:
                import winreg
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                    roots.append(winreg.QueryValueEx(k, "SteamPath")[0])
            except Exception:
                pass
            for env in ("ProgramFiles(x86)", "ProgramFiles"):
                if os.environ.get(env):
                    roots.append(os.path.join(os.environ[env], "Steam"))
        elif sys.platform == "darwin":
            roots.append(os.path.expanduser("~/Library/Application Support/Steam"))
        else:
            roots += [os.path.expanduser(p) for p in ("~/.steam/steam", "~/.local/share/Steam", "~/.var/app/com.valvesoftware.Steam/.local/share/Steam")]
    libs, have = [], False
    for d in roots:
        d = os.path.normpath(d)
        if not os.path.isdir(d):
            continue
        if os.path.isdir(os.path.join(d, "steamapps")) or any(os.path.isfile(os.path.join(d, x)) for x in ("steam.exe", "steam.sh", "Steam.AppBundle")):
            have = True
        if os.path.isdir(os.path.join(d, "steamapps")):
            libs.append(d)
        try:
            with open(os.path.join(d, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="ignore") as f:
                txt = f.read()
        except Exception:
            continue
        for p in re.findall(r'"path"\s+"([^"]+)"', txt):
            p = os.path.normpath(p.replace("\\\\", "\\"))
            if os.path.isdir(os.path.join(p, "steamapps")):
                libs.append(p)
    seen, out = set(), []
    for l in libs:
        if os.path.normcase(l) not in seen:
            seen.add(os.path.normcase(l))
            out.append(l)
    return out, have


def find_wad(folder, depth=3):
    """Busca DOOM.WAD (el de 1993, no DOOM2.WAD) dentro de una carpeta; prefiere la carpeta «base»."""
    found = []
    base_depth = folder.rstrip(os.sep).count(os.sep)
    for dp, dns, fns in os.walk(folder):
        if dp.count(os.sep) - base_depth >= depth:
            dns[:] = []
        for fn in fns:
            if fn.lower() == "doom.wad":
                found.append(os.path.join(dp, fn))
    found.sort(key=lambda p: (0 if os.sep + "base" + os.sep in p.lower() else 1, len(p)))
    return found[0] if found else None


def find_doom(custom_dir="", steam_roots=None):
    """→ dict(wad, dir, steam_client, installed_steam)"""
    libs, have = steam_libraries(steam_roots)
    info = dict(wad=None, dir=None, steam_client=have, installed_steam=False)
    if custom_dir and os.path.isdir(custom_dir):
        w = find_wad(custom_dir)
        if w:
            info.update(wad=w, dir=custom_dir)
            return info
    for lib in libs:
        sa = os.path.join(lib, "steamapps")
        dirs = []
        try:
            with open(os.path.join(sa, f"appmanifest_{DOOM_APPID}.acf"), encoding="utf-8", errors="ignore") as f:
                m = re.search(r'"installdir"\s+"([^"]+)"', f.read())
            if m:
                dirs.append(os.path.join(sa, "common", m.group(1)))
                info["installed_steam"] = True
        except Exception:
            pass
        common = os.path.join(sa, "common")
        if os.path.isdir(common):
            for n in os.listdir(common):
                if n.lower() in ("ultimate doom", "the ultimate doom", "doom", "doom 1993", "doom + doom ii", "doom and doom ii"):
                    dirs.append(os.path.join(common, n))
        for d in dirs:
            if os.path.isdir(d):
                w = find_wad(d)
                info.update(dir=d, wad=w or info["wad"], installed_steam=True)
                if w:
                    return info
    return info


def find_port():
    """Un source port de Doom (GZDoom, Chocolate Doom...) en el PATH o en las carpetas habituales de Windows."""
    for exe, nice in DOOM_PORTS:
        p = shutil.which(exe)
        if p:
            return p, nice
    if os.name == "nt":
        bases = [os.environ.get(v) for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        for b in filter(None, bases):
            for sub in ("", "Programs"):
                for exe, nice in DOOM_PORTS:
                    for dname in {nice, nice.replace(" ", ""), exe}:
                        p = os.path.join(b, sub, dname, exe + ".exe")
                        if os.path.isfile(p):
                            return p, nice
    return None, None


def open_url(url):
    if os.name == "nt":
        os.startfile(url)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", url])
    else:
        subprocess.Popen(["xdg-open", url])


def launch_doom(custom_dir="", steam_roots=None, opener=None):
    """Busca Doom (1993) y lo ejecuta. → (estado, mensaje); estado: 'ok' o 'missing' o 'noport'."""
    info = find_doom(custom_dir, steam_roots)
    port, nice = find_port()
    if info["wad"] and port:
        subprocess.Popen([port, "-iwad", info["wad"], "-warp", "1", "1", "-skill", "3"], cwd=os.path.dirname(info["wad"]))
        return "ok", f"Abriendo Doom (1993), nivel 1: E1M1 «Hangar», con {nice}."
    if info["installed_steam"]:
        (opener or open_url)(f"steam://rungameid/{DOOM_APPID}")
        return "ok", "Abriendo The Ultimate Doom desde Steam. Elegí New Game → Knee-Deep in the Dead → el primer nivel es E1M1: Hangar."
    if info["wad"]:
        return "noport", f"Encontré DOOM.WAD en {os.path.dirname(info['wad'])}, pero no hay Steam ni un source port (GZDoom, Chocolate Doom…) para ejecutarlo."
    if info["steam_client"]:
        return "missing", "Encontré Steam, pero Doom (1993) no está instalado en ninguna de tus bibliotecas."
    return "missing", "No encontré Doom (1993) instalado en esta PC."


# ------------------------------------------------------------- aplicación ---
# ------------------------------------------------------------- gráficos ---
GY = sp.Symbol("y")
GCOL = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#17becf", "#e377c2", "#bcbd22"]
# (nombre, funciones, x mín, x máx, grados, escala 1:1)
GEJ = [("Seno y coseno", ["sin(x)", "cos(x)"], "-7", "7", False, False),
       ("Cúbica: raíces y extremos", ["x^3-3x"], "-3", "3", False, False),
       ("Asíntotas: tan(x) y 1/x", ["tan(x)", "1/x"], "-7", "7", False, False),
       ("Con parámetros: a·sin(b·x)", ["a*sin(b*x)"], "-7", "7", False, False),
       ("Campana de Gauss", ["exp(-x^2/2)", "exp(-x^2/8)/2"], "-6", "6", False, False),
       ("Superficie: sin(x)·cos(y)", ["sin(x)*cos(y)"], "-6", "6", False, False),
       ("Paraboloide: x²+y²", ["x^2+y^2"], "-3", "3", False, False),
       ("Implícitas: círculo y elipse", ["x^2+y^2=4", "x^2/9+y^2/4=1"], "-4", "4", False, True),
       ("Curva sobre un mapa de alturas", ["x^2+y^2", "y=x"], "-3", "3", False, True)]


def g_rm(a):
    try:
        a.remove()
    except Exception:
        try:
            for c in a.collections:
                c.remove()
        except Exception:
            pass


class GFn:
    """Versión rápida (numpy) y, de reserva, una lenta con mpmath para funciones que numpy no tiene (gamma, zeta…)."""

    def __init__(self, fast, slow):
        self.fast, self.slow = fast, slow

    def __call__(self, *a):
        return self.fast(*a)


def g_eval(f, arrs, pars=()):
    """Evalúa una función lambdificada sobre arreglos → floats (NaN donde no es real o no existe)."""
    arrs = [np.asarray(a, dtype=float) for a in arrs]
    shape = np.broadcast(*arrs).shape
    y = None
    with np.errstate(all="ignore"):
        for conv in (complex, float):
            try:
                y = np.asarray(f(*[a.astype(conv) for a in arrs], *pars), dtype=complex)
                break
            except Exception:
                y = None
        if y is None:
            if int(np.prod(shape)) > 6000:
                return np.full(shape, np.nan)
            slow = getattr(f, "slow", f)

            def un(*a):
                try:
                    return complex(slow(*a, *pars))
                except Exception:
                    return complex("nan")
            y = np.vectorize(un, otypes=[complex])(*arrs)
        y = np.broadcast_to(y, shape)
        out = np.where(np.abs(y.imag) <= 1e-9 * (1.0 + np.abs(y.real)), y.real, np.nan).astype(float)
    out[~np.isfinite(out)] = np.nan
    out[np.abs(out) > 1e12] = np.nan
    return out


def g_break(y, ylim):
    """Corta la línea en las asíntotas verticales (saltos enormes con cambio de signo)."""
    y = y.copy()
    fin = np.isfinite(y)
    if fin.sum() < 3:
        return y
    span = abs(ylim[1] - ylim[0]) if ylim and ylim[1] != ylim[0] else float(np.ptp(y[fin]))
    with np.errstate(all="ignore"):
        bad = (np.abs(np.diff(y)) > 1.5 * span) & (np.sign(y[:-1]) != np.sign(y[1:]))
    y[1:][bad] = np.nan
    return y


def g_fit(arrs, log=False):
    """Límites verticales razonables para un conjunto de curvas."""
    v = np.concatenate([a[np.isfinite(a)] for a in arrs]) if arrs else np.array([])
    if log:
        v = v[v > 0]
    if v.size == 0:
        return (0.1, 10.0) if log else (-10.0, 10.0)
    lo, hi = np.percentile(v, [1, 99])
    if log:
        lo, hi = np.log10(lo), np.log10(hi)
        pad = (hi - lo) * 0.15 or 1.0
        return 10 ** (lo - pad), 10 ** (hi + pad)
    pad = (hi - lo) * 0.15 or max(1.0, abs(hi) * 0.1)
    return float(lo - pad), float(hi + pad)


def g_roots(f, xs, y, lim=30):
    """Ceros de f en la grilla xs (cambios de signo refinados por bisección; descarta asíntotas)."""
    fin = np.isfinite(y)
    if not fin.any():
        return []
    s = np.sign(y)
    out = [xs[i] for i in np.where(fin & (y == 0))[0][:lim]]
    idx = np.where(fin[:-1] & fin[1:] & (s[:-1] * s[1:] < 0))[0]
    scale = 1.0 + float(np.nanmedian(np.abs(y[fin])))
    for i in idx[:lim]:
        a, b, fa = xs[i], xs[i + 1], y[i]
        for _ in range(60):
            m = 0.5 * (a + b)
            fm = f(np.array([m]))[0]
            if not np.isfinite(fm):
                break
            if fa * fm <= 0:
                b = m
            else:
                a, fa = m, fm
        r = 0.5 * (a + b)
        fr = f(np.array([r]))[0]
        if np.isfinite(fr) and abs(fr) <= 1e-6 * scale:
            out.append(r)
    return sorted(set(round(float(v), 12) + 0.0 for v in out))


def g_extrema(f, xs, y, lim=30):
    """Máximos y mínimos locales → [(x, y, 'máx'|'mín')]."""
    d = np.diff(y)
    ok = np.isfinite(d)
    out, gr = [], 0.6180339887498949
    for i in (np.where(ok[:-1] & ok[1:] & (d[:-1] * d[1:] < 0))[0] + 1)[:lim]:
        a, b, mx = xs[i - 1], xs[i + 1], d[i - 1] > 0
        for _ in range(60):
            c, e = b - gr * (b - a), a + gr * (b - a)
            fc, fe = f(np.array([c]))[0], f(np.array([e]))[0]
            if not (np.isfinite(fc) and np.isfinite(fe)):
                break
            if (fc > fe) == mx:
                b = e
            else:
                a = c
        xm = 0.5 * (a + b)
        ym = f(np.array([xm]))[0]
        if np.isfinite(ym) and abs(ym - 0.5 * (y[i - 1] + y[i + 1])) > 1e-9 * (1 + abs(ym)):
            out.append((float(xm), float(ym), "máx" if mx else "mín"))
    return out


def g_parse(txt, evalf):
    """Texto → dict(kind='fx'|'surf'|'imp', expr). Acepta y=…, z=…, f(x)=… e implícitas F(x,y)=G(x,y)."""
    t, lhs = txt.strip(), None
    if t.count("=") == 1 and not re.search(r"[<>!=]=|=[=<>]", t):
        l, r = (s.strip() for s in t.split("="))
        if re.fullmatch(r"(y|z|f\d*\(\s*[xy]?\s*(,\s*y)?\s*\))", l):
            lhs, t = l, r
        else:
            e = evalf(l) - evalf(r)
            if not isinstance(e, sp.Expr):
                raise ValueError("no es una ecuación")
            return dict(kind="imp", expr=e)
    e = evalf(t)
    if not isinstance(e, sp.Expr):
        raise ValueError("no es una función de x")
    ys = GY in e.free_symbols
    if lhs == "y" and ys:
        return dict(kind="imp", expr=GY - e)
    return dict(kind="surf" if ys else "fx", expr=e)


def g_prepare(it):
    ex = it["expr"]
    it["syms"] = sorted(ex.free_symbols - {X, GY}, key=str)
    vs = (X, GY) if it["kind"] in ("surf", "imp") else (X,)
    args = vs + tuple(it["syms"])
    it["fn"] = GFn(sp.lambdify(args, ex, "numpy"), sp.lambdify(args, ex, "mpmath"))
    return it




def load_val(s):
    try:
        return sp.sympify(s) if s is not None else sp.Integer(0)
    except Exception:
        return sp.Integer(0)


class Calc:
    def __init__(self, root):
        self.root = root
        root.title("Arithmos")
        self.set = load_settings()
        data = load_json(DATA_FILE) or {}
        self.funcs = data.get("funcs", {})
        CUSTOM.clear()
        for n, d in self.funcs.items():
            CUSTOM[n] = (d["p"], d["e"])
        refresh_names()
        self.hist = data.get("hist", [])[-self.set["hist_max"]:]
        self.mem = {v: load_val(data.get("mem", {}).get(v)) for v in VARS}
        for k_, v_ in data.get("mem", {}).items():
            if k_ not in VARS and valid_uvar(k_):
                self.mem[k_] = load_val(v_)
                UVARS.add(k_)
        self.ans = load_val(data.get("ans"))
        self.calc_state = data.get("calc_state", {})
        self.ui = data.get("ui") or {}
        self.undo, self.redo, self.err_msg = [], [], ""
        root.geometry(self.set["geometry"] or "660x860")
        root.minsize(460, 420)
        root.attributes("-alpha", self.set["opacity"] / 100.0)
        root.attributes("-topmost", bool(self.set["topmost"]))
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        if self.set["theme"] not in self.themes():
            self.set["theme"] = "Oscuro"
        self.ed = Editor()
        self.ed.auto_exit_pow = self.set["auto_exit_pow"]
        self.shift = self.fresh = self.err = self.dec = self.cplus = self.sto_wait = False
        self.sdown = self.sused = self.dead = False
        self.deg = bool(self.set["deg"])
        self.last, self.cur_on, self.nosave = None, True, False
        self.hpos = self.hent = self.draft = None
        self.skins, self.seq, self.cells, self.art, self.kfc = [], [], [], {}, {}
        self.down = self.hover = self._after = self._pend = None
        self.th = self.themes()[self.set["theme"]]
        self.style = ttk.Style()
        self.resolve_fonts()
        if data.get("draft") and data["draft"].get("r"):
            self.load_snap(data["draft"])
        self.v = {k: tk.StringVar() for k in ("theme", "style", "deco", "kfont", "dfont", "auto", "cols", "pos", "out_fmt", "decsep", "thou", "res_digits", "res_mode")}
        self.sync_vars()
        self.build_menus()

        self.disp = tk.Frame(root)
        self.disp.pack(fill="x", padx=10, pady=(10, 4))
        self.cv = tk.Canvas(self.disp, height=150, highlightthickness=0)
        self.cv.pack(fill="x")
        self.view = View(self.cv, self.ed, self)
        self.rfig = Figure(figsize=(5.6, 0.9), dpi=100)
        self.rcv = FigureCanvasTkAgg(self.rfig, master=self.disp)
        self.rcv.get_tk_widget().pack(fill="x")
        self.sbar = tk.Frame(root)
        self.hint = tk.Label(self.sbar, anchor="w", font=("Helvetica", 9), text=HINT0)
        self.hint.pack(side="left", fill="x", expand=True, padx=10)
        self.modelbl = tk.Label(self.sbar, anchor="e", font=("Helvetica", 9, "bold"))
        self.modelbl.pack(side="right", padx=10)
        self.info_btn = tk.Label(self.sbar, text="ⓘ Info", cursor="hand2", font=("Helvetica", 9, "bold"))
        self.info_btn.pack(side="right", padx=4)
        self.info_btn.bind("<Button-1>", lambda e: self.toggle_info())
        self.sbar.pack(side="bottom", fill="x")
        self.kp = tk.Canvas(root, highlightthickness=0)
        self.kp.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self.build_info()
        self.kp.bind("<Configure>", self.on_kp_conf)
        self.kp.bind("<ButtonPress-1>", self.on_down)
        self.kp.bind("<ButtonRelease-1>", self.on_up)
        self.kp.bind("<Motion>", self.on_move)
        self.kp.bind("<Leave>", lambda e: self.set_hover(None))
        self.cv.bind("<Configure>", lambda e: self.draw())
        self.cv.bind("<Button-1>", self.on_cv_click)
        self.ctx = tk.Menu(root, tearoff=0)
        for item in (("Copiar resultado", lambda: self.copy_result("plain")), ("Copiar como LaTeX", lambda: self.copy_result("latex")),
                         ("Copiar como literal C", lambda: self.copy_as("c")), ("Copiar para Excel (coma)", lambda: self.copy_as("excel")),
                         ("Copiar expresión", self.copy_expr), ("Pegar", self.paste), None, ("Deshacer", self.do_undo), ("Rehacer", self.do_redo),
                         ("Borrar todo (AC)", lambda: (self.run("AC"), self.draw())), None, ("Historial", self.open_hist), ("Calculadoras", self.open_calcs)):
            if item is None:
                self.ctx.add_separator()
            else:
                self.ctx.add_command(label=item[0], command=item[1])
        for wdg in (self.cv, self.rcv.get_tk_widget()):
            wdg.bind("<Button-3>", self.popup)
            wdg.bind("<Control-Button-1>", self.popup)
            wdg.bind("<MouseWheel>", self.on_wheel)
            wdg.bind("<Button-4>", lambda e: self.on_wheel(e, 1))
            wdg.bind("<Button-5>", lambda e: self.on_wheel(e, -1))
        self.rcv.get_tk_widget().bind("<Double-Button-1>", lambda e: self.copy_result("plain"))
        root.bind("<Key>", self.on_key)
        root.bind("<KeyRelease>", self.on_key_up)
        self.apply_theme(self.set["theme"])
        if self.set["info_open"]:
            self.set["info_open"] = False
            root.after(500, self.toggle_info)
        root.focus_force()
        if PLUGIN_ERRORS:
            root.after(900, lambda: self.toast("Plugin con error: " + PLUGIN_ERRORS[0][:70]))
        self.blink()

    # ------------------------------------------------------------ ajustes
    def themes(self):
        t = dict(THEMES)
        if self.set.get("konami"):
            t.update(SECRET)
        return t

    def eff(self, k):
        """Valor efectivo: lo que sugiere el tema activo (si no lo cambiaste vos) o tu propia elección."""
        if k in SUG and k in self.th and k not in self.set["ovx"]:
            return self.th[k]
        return self.set[k]

    def save(self):
        if self.nosave:
            return
        try:
            with open(CFG_FILE, "w", encoding="utf-8") as f:
                json.dump(self.set, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    def save_data(self):
        if self.nosave:
            return
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump({"hist": self.hist[-self.set["hist_max"]:], "funcs": self.funcs, "ans": str(self.ans), "calc_state": self.calc_state,
                           "draft": self.snap(), "ui": getattr(self, "ui", {}),
                           "mem": {k: str(v) for k, v in self.mem.items()}}, f, ensure_ascii=False)
        except Exception:
            pass

    def sync_vars(self):
        for k in ("theme", "auto", "cols", "pos", "out_fmt", "decsep", "thou", "res_digits", "res_mode"):
            self.v[k].set(str(self.set[k]))
        for k in SUG:
            self.v[k].set(str(self.eff(k)))

    def fonts_available(self):
        fams = {f.lower(): f for f in tkfont.families()}
        out = {}
        for name, cands in FONTS.items():
            if name == "Pixel":
                if PIX.ok:
                    out[name] = "PIXEL"
                continue
            for c in cands:
                if c.lower() in fams:
                    out[name] = fams[c.lower()]
                    break
        return out

    def resolve_fonts(self):
        av = self.fonts_available()
        kf, df = av.get(self.eff("kfont")), av.get(self.eff("dfont"))
        self.kpix, self.dpix = kf == "PIXEL", df == "PIXEL"
        self.kfam = None if self.kpix else kf
        self.dfam = None if self.dpix else df
        self.kfc.clear()
        if hasattr(self, "view"):
            self.view.fonts.clear()

    def build_menus(self):
        root = self.root
        menu = tk.Menu(root)
        hm = tk.Menu(menu, tearoff=0)
        for lab, cmd in (("Información del resultado (Ctrl+I)", self.toggle_info), ("Calculadoras (Ctrl+E)", self.open_calcs), ("Constantes (Ctrl+K)", self.open_consts), ("Variables (Ctrl+M)", self.open_vars),
                         ("Funciones personalizadas (Ctrl+F)", self.open_funcs), ("Historial (Ctrl+H)", self.open_hist), ("Gráficos (Ctrl+G)", self.open_graph),
                         ("Bode / Laplace (Ctrl+B)", self.open_bode), ("Espectro DFT / FFT (Ctrl+L)", self.open_dft), ("Paleta de comandos (Ctrl+P)", self.open_palette)):
            hm.add_command(label=lab, command=cmd)
        menu.add_cascade(label="Herramientas", menu=hm)
        tm = tk.Menu(menu, tearoff=0)
        for n in self.themes():
            tm.add_radiobutton(label=n, variable=self.v["theme"], value=n, command=lambda n=n: self.apply_theme(n, True))
        menu.add_cascade(label="Tema", menu=tm)
        km = tk.Menu(menu, tearoff=0)
        sm = tk.Menu(km, tearoff=0)
        for n in STYLES:
            sm.add_radiobutton(label=n, variable=self.v["style"], value=n, command=lambda n=n: self.opt("style", n))
        km.add_cascade(label="Estilo de botones", menu=sm)
        dm = tk.Menu(km, tearoff=0)
        for n in DECOS:
            dm.add_radiobutton(label=n if n == "Ninguna" else f"Orejitas de {n.lower()}", variable=self.v["deco"], value=n, command=lambda n=n: self.opt("deco", n))
        km.add_cascade(label="Decoración", menu=dm)
        fm = tk.Menu(km, tearoff=0)
        for n in self.fonts_available():
            fm.add_radiobutton(label=n, variable=self.v["kfont"], value=n, command=lambda n=n: self.opt("kfont", n))
        km.add_cascade(label="Fuente de las teclas", menu=fm)
        menu.add_cascade(label="Teclas", menu=km)
        pm = tk.Menu(menu, tearoff=0)
        for n in self.fonts_available():
            pm.add_radiobutton(label=n, variable=self.v["dfont"], value=n, command=lambda n=n: self.opt("dfont", n))
        menu.add_cascade(label="Fuente de la pantalla", menu=pm)
        lm = tk.Menu(menu, tearoff=0)
        lm.add_radiobutton(label="Automática (según la ventana)", variable=self.v["auto"], value="True", command=lambda: self.layout_opt(auto=True))
        cm_ = tk.Menu(lm, tearoff=0)
        for n in (5, 6, 7, 8, 9, 10, 11, 12, 14):
            cm_.add_radiobutton(label=f"{n} columnas de funciones", variable=self.v["cols"], value=str(n), command=lambda n=n: self.layout_opt(auto=False, cols=n))
        lm.add_cascade(label="Manual: columnas", menu=cm_)
        nm = tk.Menu(lm, tearoff=0)
        nm.add_radiobutton(label="Teclado numérico abajo", variable=self.v["pos"], value="top", command=lambda: self.layout_opt(auto=False, pos="top"))
        nm.add_radiobutton(label="Teclado numérico a la derecha", variable=self.v["pos"], value="left", command=lambda: self.layout_opt(auto=False, pos="left"))
        lm.add_cascade(label="Manual: teclado numérico", menu=nm)
        menu.add_cascade(label="Distribución", menu=lm)
        em = tk.Menu(menu, tearoff=0)
        for item in (("Deshacer  (Ctrl+Z)", self.do_undo), ("Rehacer  (Ctrl+Y)", self.do_redo), None,
                         ("Copiar resultado  (Ctrl+C)", lambda: self.copy_result("plain")), ("Copiar como LaTeX  (Ctrl+Shift+C)", lambda: self.copy_result("latex")),
                         ("Copiar como literal C (double)", lambda: self.copy_as("c")), ("Copiar como literal C (float)", lambda: self.copy_as("cf")),
                         ("Copiar para Python", lambda: self.copy_as("py")), ("Copiar para Excel (coma decimal)", lambda: self.copy_as("excel")),
                         ("Copiar expresión", self.copy_expr), ("Pegar  (Ctrl+V)", self.paste), None, ("Borrar todo  (Esc)", lambda: (self.run("AC"), self.draw()))):
            if item is None:
                em.add_separator()
            else:
                em.add_command(label=item[0], command=item[1])
        menu.add_cascade(label="Edición", menu=em)
        rm = tk.Menu(menu, tearoff=0)
        for title_, key_, opts_ in (("Formato de salida  (Ctrl+N)", "out_fmt", OUT_FMTS), ("Mostrar primero", "res_mode", ["Exacto", "Decimal"]),
                                    ("Separador decimal", "decsep", [".", ","]), ("Separador de miles", "thou", ["Ninguno", "Espacio"]),
                                    ("Cifras significativas", "res_digits", [4, 6, 8, 10, 12, 15])):
            sub = tk.Menu(rm, tearoff=0)
            for o in opts_:
                sub.add_radiobutton(label=str(o), variable=self.v[key_], value=str(o),
                                    command=lambda k=key_, o=o: (self.cfg(k, o), self.sync_vars()))
            rm.add_cascade(label=title_, menu=sub)
        menu.add_cascade(label="Resultado", menu=rm)
        om = tk.Menu(menu, tearoff=0)
        om.add_command(label="Configuración… (Ctrl+,)", command=self.open_settings)
        om.add_command(label="Guardar ahora", command=lambda: (self.save(), self.save_data(), self.toast("Guardado")))
        om.add_separator()
        om.add_command(label="Formatear configuración…", command=self.format_all)
        menu.add_cascade(label="Configuración", menu=om)
        cm = tk.Menu(menu, tearoff=0)
        for sec, lst in CONSTS:
            sub = tk.Menu(cm, tearoff=0)
            for k in lst:
                lab = f"{k[1]}{('_' + k[2]) if k[2] else ''}   {k[3]}" + (f"  [{k[5]}]" if k[5] else "")
                sub.add_command(label=lab, command=lambda key=k[0]: self.insert_const(key))
            cm.add_cascade(label=sec, menu=sub)
        menu.add_cascade(label="Constantes", menu=cm)
        menu.add_command(label="Ayuda (F1)", command=self.show_help)
        root.config(menu=menu)

    def opt(self, key, val):
        self.set[key] = val
        if key in SUG and key in self.th and key not in self.set["ovx"]:
            self.set["ovx"] = self.set["ovx"] + [key]      # tu elección le gana al tema mientras esté activo
        self.after_change(key)

    def after_change(self, key=None):
        if key in SUG:
            self.resolve_fonts()
        self.sync_vars()
        self.art.clear()
        self.redraw_keys()
        self.draw()
        self.save()

    def layout_opt(self, auto=None, cols=None, pos=None):
        if auto is not None:
            self.set["auto"] = auto
        if cols:
            self.set["cols"] = cols
        if pos:
            self.set["pos"] = pos
        self.sync_vars()
        self.relayout()
        self.save()

    def cfg(self, key, val):
        """Cambio desde la ventana de Configuración (con retardo para no redibujar a cada paso)."""
        self.set[key] = val
        if key == "opacity":
            self.root.attributes("-alpha", val / 100.0)
        elif key == "topmost":
            self.root.attributes("-topmost", bool(val))
        elif key == "auto_exit_pow":
            self.ed.auto_exit_pow = bool(val)
        elif key == "deg":
            self.deg = bool(val)
        if self._pend:
            self.root.after_cancel(self._pend)
        self._pend = self.root.after(120, self._apply_cfg)

    def _apply_cfg(self):
        self._pend = None
        self.sync_vars()
        if self.info_on and self.set["info_mode"] != self._info_mode_shown:
            self.reopen_info()
        self.refresh_info(force=True)
        self.art.clear()
        self.kfc.clear()
        self.view.fonts.clear()
        self.relayout()
        self.draw()
        self.save()

    # ------------------------------------------------------ tema y ventanas
    def apply_theme(self, name, explicit=False):
        if explicit:
            self.set["ovx"] = []                      # al elegir un tema vuelven sus sugerencias
        th = self.themes()[name]
        self.th, self.set["theme"] = th, name
        self.resolve_fonts()
        self.sync_vars()
        self.art.clear()
        for w, c in ((self.root, th["bg"]), (self.disp, th["disp"]), (self.cv, th["disp"]), (self.kp, th["bg"])):
            w.configure(bg=c)
        self.sbar.configure(bg=th["bg"])
        self.hint.configure(bg=th["bg"], fg=th["mute"])
        self.modelbl.configure(bg=th["bg"], fg=th["shift"])
        self.info_theme()
        self.style_ttk()
        self.redraw_keys()
        self.draw()
        for w, extra in list(self.wins()):
            self.recolor(w)
            if extra:
                extra()
        self.save()

    def wins(self):
        self.skins = [(w, e) for w, e in self.skins if w.winfo_exists()]
        return self.skins

    def style_ttk(self):
        t, s = self.th, self.style
        s.theme_use("clam")
        s.configure(".", background=t["bg"], foreground=t["fg"])
        s.configure("Treeview", background=t["disp"], fieldbackground=t["disp"], foreground=t["fg"], bordercolor=t["mute"], rowheight=24)
        s.configure("Treeview.Heading", background=t["fn"], foreground=t["kfg"], relief="flat")
        s.map("Treeview", background=[("selected", t["op"])], foreground=[("selected", t["opfg"])])
        s.map("Treeview.Heading", background=[("active", t["num"])])
        s.configure("TNotebook", background=t["bg"], borderwidth=0)
        s.configure("TNotebook.Tab", background=t["fn"], foreground=t["kfg"], padding=(10, 4))
        s.map("TNotebook.Tab", background=[("selected", t["op"])], foreground=[("selected", t["opfg"])])
        s.configure("TCombobox", fieldbackground=t["disp"], background=t["fn"], foreground=t["fg"], arrowcolor=t["fg"], bordercolor=t["mute"])
        s.map("TCombobox", fieldbackground=[("readonly", t["disp"])], foreground=[("readonly", t["fg"])],
              selectbackground=[("readonly", t["disp"])], selectforeground=[("readonly", t["fg"])])
        s.configure("TScrollbar", background=t["fn"], troughcolor=t["disp"], bordercolor=t["bg"], arrowcolor=t["fg"])
        s.configure("TPanedwindow", background=t["bg"])
        for k, v in (("background", t["disp"]), ("foreground", t["fg"]), ("selectBackground", t["op"]), ("selectForeground", t["opfg"])):
            self.root.option_add(f"*TCombobox*Listbox.{k}", v)

    def recolor(self, w):
        t = self.th

        def walk(x, keep):
            keep = keep or getattr(x, "_keep", False)
            if not keep:
                cls = x.winfo_class()
                try:
                    if cls in ("Frame", "Toplevel", "Labelframe"):
                        x.configure(bg=t["bg"])
                    elif cls == "Label":
                        x.configure(bg=t["bg"] if not getattr(x, "_disp", False) else t["disp"], fg=t["fg"])
                    elif cls in ("Entry", "Spinbox"):
                        x.configure(bg=t["disp"], fg=t["fg"], insertbackground=t["fg"], relief="flat", highlightthickness=1,
                                    highlightbackground=t["mute"], highlightcolor=t["op"])
                    elif cls in ("Text", "Listbox"):
                        x.configure(bg=t["disp"], fg=t["fg"], relief="flat", highlightthickness=0)
                        if cls == "Listbox":
                            x.configure(selectbackground=t["op"], selectforeground=t["opfg"])
                    elif cls in ("Checkbutton", "Radiobutton"):
                        x.configure(bg=t["bg"], fg=t["fg"], activebackground=t["bg"], activeforeground=t["fg"], selectcolor=t["disp"], highlightthickness=0)
                    elif cls == "Button":
                        x.configure(bg=t["eq"], fg=t["opfg"], activebackground=shade(t["eq"], 0.85), activeforeground=t["opfg"], relief="flat", bd=0, padx=12, pady=3)
                    elif cls == "Scale":
                        x.configure(bg=t["bg"], fg=t["fg"], troughcolor=t["disp"], highlightthickness=0, activebackground=t["op"])
                except tk.TclError:
                    pass
            for c in x.winfo_children():
                walk(c, keep)
        walk(w, False)

    def win(self, title, geom, extra=None):
        w = tk.Toplevel(self.root)
        w.title(title)
        w.geometry(geom)
        w.bind("<Escape>", lambda e: w.destroy())
        w.bind("<Destroy>", lambda e: e.widget is w and self.root.after(60, self.root.focus_force), add="+")
        self.skins.append((w, extra))
        return w

    def finish(self, w):
        self.recolor(w)

    # ----------------------------------------------------------- pantalla
    def display_deco(self, W):
        d = self.eff("deco")
        if d == "Ninguna" or not HAVE_PIL:
            return
        th = self.th
        key = ("deco", d, th["fn"], th["ear"], th["mute"])
        if key not in self.art:
            self.art[key] = deco_art(d, th["fn"] if th["fn"] != th["disp"] else th["num"], th["ear"], th["mute"])
        self.cv.create_image(W - 12, 0, image=self.art[key], anchor="ne", tags="deco")

    def blink(self):
        if self.set["cursor_blink"]:
            self.cur_on = not self.cur_on
        else:
            self.cur_on = True
        self.cv.itemconfigure("cur", state="normal" if self.cur_on else "hidden")
        self.root.after(max(150, int(self.set["cursor_ms"])), self.blink)

    def toast(self, text):
        def show():                      # con retardo: draw() hace delete("all") justo después
            self.cv.delete("toast")
            self.cv.create_text(self.cv.winfo_width() / 2, 22, text=text, fill=self.th["shift"], tags="toast", font=("Helvetica", 12, "bold"))
            self.root.after(2800, lambda: self.cv.delete("toast"))
        self.root.after(30, show)

    def draw(self):
        DEC["comma"] = self.set.get("decsep", ".") == ","
        DEC["sep"] = self.set.get("argsep", ",")
        PCFG["free"] = self.set.get("paren_mode", "Libre") == "Libre"
        PCFG["auto"] = bool(self.set.get("paren_auto", True))
        if not getattr(self, "_qol", False):
            self._qol = True
            install_entry_qol(self.root)
        W, H = max(self.cv.winfo_width(), 300), int(self.cv.cget("height"))
        self.view.render(self.th, W, H)
        self.cur_on = True
        self.draw_result()
        self.update_status()
        self.refresh_info()
        for i, c in enumerate(self.cells):
            if c[0][2] in ("SHIFT", "DEG"):
                self.draw_key(i)

    def sep(self, l):
        return re.sub(r"(?<=\d)\.(?=\d)", "{,}", l) if self.set["decsep"] == "," else l

    def fl(self, v, d):
        return fmt_value(v, self.set["out_fmt"], d, "", self.set["decsep"], self.set["thou"] == "Espacio")

    def big_fmt(self, r, d, m):
        """Números fuera del rango de float o gigantes."""
        if m is not None and math.isfinite(m) and abs(m) < 1e5 and r.is_real:
            try:
                s = dec_formats(r, d)["sci"]
                mm = re.fullmatch(r"(-?[\d.]+)×10\^(-?\d+)", s)
                if mm:
                    self.big_msg = f"Número muy {'grande' if m > 0 else 'pequeño'} (≈ 10^{m:.0f}): notación científica"
                    return self.sep(f"{mm.group(1)}\\cdot 10^{{{mm.group(2)}}}"), s
            except Exception:
                pass
        if m is not None and math.isfinite(m):
            self.big_msg = f"Número enorme (≈ 10^{m:.3g}): se muestra la expresión exacta"
        else:
            self.big_msg = "Número demasiado grande para calcularlo: se muestra la expresión exacta"
        return compact(self.sep(ltx(r)), True), compact(str(r)).replace("**", "^")

    def fmt(self, r, dec, cplus=False):
        """(latex, texto plano) del resultado según la configuración."""
        self.big_msg = ""
        d, of = int(self.set["res_digits"]), self.set["out_fmt"]
        if isinstance(r, str):
            return None, r
        if not isinstance(r, sp.Basic):
            return self.sep(ltx(r)), str(r)
        if not r.free_symbols and r.is_number:
            m = mag10(r)
            if m is None or abs(m) > BIG_DIGITS:
                return self.big_fmt(r, d, m)
        if not r.free_symbols and (dec or self.set["res_mode"] == "Decimal" or r.has(sp.Float)
                                   or (r.is_Integer and of in ("Científica", "Técnica", "Prefijo SI"))):
            x = sp.N(r, d + 5)
            if x.is_real:
                return self.fl(float(x), d)
            n = sp.N(r, d)
            return self.sep(ltx(n)), str(n)
        if r.is_Integer and self.set["thou"] == "Espacio" and abs(r) >= 1000:
            g = f"{int(r):,}".replace(",", " ")
            return g.replace(" ", "\\,"), g
        plain = sp.pretty(r) if isinstance(r, sp.MatrixBase) else str(r)
        return self.sep(ltx(r) + (" + C" if cplus else "")), plain

    def cur_result(self):
        if self.err:
            return None
        if self.hent:
            e = self.hent
            if e.get("v"):
                try:
                    return self.fmt(sp.sympify(e["v"]), self.dec, e.get("cp", False))
                except Exception:
                    pass
            return (e["ld"] if self.dec and e.get("ld") else e["l"]), e["p"]
        if self.last is not None and self.fresh:
            return self.fmt(self.last, self.dec, self.cplus)
        return None

    def draw_result(self):
        t, f, st = self.th, self.rfig, self.set
        self.big_msg = ""
        f.clear()
        f.patch.set_facecolor(t["disp"])
        tags = ("SHIFT  " if self.shift else "") + ("STO→  " if self.sto_wait else "") + ("DEG" if self.deg else "RAD") + ("  S⇔D" if self.dec else "")
        left = st["res_align"] == "Izquierda"
        x, ha = (0.01, "left") if left else (0.99, "right")
        f.text(0.99, 0.88, tags, fontsize=9, color=t["shift"], ha="right", va="center", weight="bold")
        if self.err:
            msg = self.err_msg or "Math ERROR"
            f.text(x, 0.4, msg, fontsize=(20 if len(msg) < 14 else 13) * st["res_size"] / 100, color=t["err"], ha=ha, va="center", weight="bold")
        else:
            r = self.cur_result()
            if r:
                l, plain = r
                n = len(l or plain)
                size = (26 if n < 30 else 20 if n < 60 else 14) * st["res_size"] / 100
                if l and len(l) < 700 and valid_math(l):
                    f.text(x, 0.4, f"${l}$", fontsize=size, color=t["fg"], ha=ha, va="center")
                else:
                    f.text(x, 0.4, plain, fontsize=max(8, size * 0.5), color=t["fg"], ha=ha, va="center", family="monospace")
        if self.big_msg and not self.err:
            f.text(x, 0.08, self.big_msg, fontsize=8, color=t["shift"], ha=ha, va="center")
        self.rcv.draw_idle()

    def on_cv_click(self, e):
        x, best = e.x - self.view.off, None
        for row_, i, px_, py, a, d in self.view.plist:
            dy = 0 if py - a <= e.y <= py + d else min(abs(e.y - (py - a)), abs(e.y - (py + d)))
            dist = abs(x - px_) + 2 * dy
            if best is None or dist < best[0]:
                best = (dist, row_, i)
        if best:
            self.ed.row, self.ed.i = best[1], best[2]
            self.fresh = False
            self.draw()

    # -------------------------------------------------------------- teclado
    def on_kp_conf(self, e):
        if self._after:
            self.root.after_cancel(self._after)
        self._after = self.root.after(50, self.relayout)

    def pick_layout(self, W, H):
        return min(CANDS, key=lambda s: layout_score(compute_cells(W, H, *s)[1]))

    def relayout(self):
        self._after = None
        W, H = self.kp.winfo_width(), self.kp.winfo_height()
        if W < 60 or H < 60:
            return
        dh = self.set["disp_h"] or max(100, min(190, int(self.root.winfo_height() * 0.19)))
        if abs(dh - int(self.cv.cget("height"))) > 3:
            self.cv.configure(height=dh)
            self.root.after(20, self.draw)
        if self.set["auto"]:
            spec = self.pick_layout(W, H)
            self.set["pos"], self.set["cols"] = spec
            self.sync_vars()
        else:
            spec = (self.set["pos"], self.set["cols"])
        self.cells = compute_cells(W, H, *spec)[0]
        self.redraw_keys()

    def redraw_keys(self):
        self.kp.delete("all")
        self.kp.configure(bg=self.th["bg"])
        if len(self.art) > 500:
            self.art.clear()
        for i in range(len(self.cells)):
            self.draw_key(i, 0)

    def kfontobj(self, px):
        key = (self.kfam, px)
        if key not in self.kfc:
            self.kfc[key] = tkfont.Font(family=self.kfam or "Helvetica", size=-px, weight="bold")
        return self.kfc[key]

    def ktext(self, t, cx, cy, px, fill, tag, maxw):
        if self.kpix:
            PIX.draw(self.kp, cx, cy, t, px, fill, "c", tag, maxw)
            return
        px = int(px)
        f = self.kfontobj(px)
        while px > 7 and f.measure(t) > maxw:
            px -= 1
            f = self.kfontobj(px)
        self.kp.create_text(cx, cy, text=t, font=f, fill=fill, tags=tag)

    def draw_key(self, i, state=None):
        cv, st_ = self.kp, self.set
        k, x, y, w, h = self.cells[i]
        tag = f"k{i}"
        cv.delete(tag)
        th, st, style, deco = self.th, k[4], self.eff("style"), self.eff("deco")
        if state is None:
            state = 2 if self.down == i else (1 if (self.hover == i and st_["hover"]) else 0)
        act = k[2]
        on = act == "SHIFT" and self.shift
        base = th["shift"] if on else th[st]
        col = shade(base, 1.15) if state == 1 else shade(base, 0.78) if state == 2 else base
        tx = th["opfg"] if (st in ("op", "eq") or on) else th["kfg"]
        sh_col = tx if st in ("op", "eq") else th["shift"]
        acc = th["shift"] if on else {"num": th["fg"], "fn": th["mute"], "op": th["op"], "sp": th["shift"], "eq": th["eq"]}[st]
        if style == "Neón":
            tx = acc
            sh_col = th["fg"] if st == "sp" else acc
        face = deco == "Gato" and act == "EQ"
        bx, by, bw, bh, m = key_geom(w, h, st_["key_gap"], deco)
        if HAVE_PIL:
            ck = ("k", round(w), round(h), style, deco, base, col, th["ear"], state, acc, th["disp"], st_["key_gap"], st_["key_radius"], face)
            if ck not in self.art:
                self.art[ck] = key_art(w, h, style, deco, base, col, th["ear"], state, acc, th["disp"], st_["key_gap"], st_["key_radius"], face)
            cv.create_image(x, y, image=self.art[ck], anchor="nw", tags=tag)
        else:
            cv.create_rectangle(x + bx, y + by, x + bx + bw, y + by + bh, fill=col, outline="", tags=tag)
        lab = ("DEG" if self.deg else "RAD") if act == "DEG" else k[0]
        cx, maxw = x + bx + bw / 2, bw * 0.88
        oy = y + by + (1 if (state == 2 and style in ("Elevado", "Pixel", "Biselado")) else 0)
        mpx = max(9, min(bh * 0.40, bw * 0.34)) * st_["key_font"] / 100.0
        if k[1] and st_["show_shift"]:
            self.ktext(k[1], cx, oy + bh * 0.25, max(8, bh * 0.17 * st_["key_font"] / 100.0), sh_col, tag, maxw)
            self.ktext(lab, cx, oy + bh * 0.64, mpx, tx, tag, maxw)
        else:
            self.ktext(lab, cx, oy + bh * (0.66 if face else 0.52), mpx, tx, tag, maxw)

    def hit(self, px, py):
        for i, (k, x, y, w, h) in enumerate(self.cells):
            if x <= px < x + w and y <= py < y + h:
                return i
        return None

    def set_hover(self, i):
        if i != self.hover:
            old, self.hover = self.hover, i
            for j in (old, i):
                if j is not None and j < len(self.cells):
                    self.draw_key(j)
            self.hint.configure(text=self.key_hint(self.cells[i][0]) if i is not None and i < len(self.cells) else HINT0)

    def on_move(self, e):
        self.set_hover(self.hit(e.x, e.y))

    def on_down(self, e):
        i = self.hit(e.x, e.y)
        if i is None:
            return
        self.down = i
        if e.state & 1:                       # Shift físico + clic = función SHIFT de la tecla
            self.shift = True
        self.draw_key(i)
        self.press(self.cells[i][0])

    def on_up(self, e):
        i, self.down = self.down, None
        if i is not None and i < len(self.cells):
            self.draw_key(i)

    # ------------------------------------------------------------- acciones
    def begin(self, first=""):
        self.push_undo()
        if self.fresh:
            self.ed.clear()
            self.fresh = False
            if first and first in OPSTART:
                for ch in "Ans":
                    self.ed.put(ch)
        self.err, self.hent, self.hpos = False, None, None

    def insert_const(self, key):
        self.begin()
        self.ed.atom(key)
        self.draw()
        self.root.focus_force()

    def insert_number(self, x):
        self.begin()
        s = f"{x:.10g}"
        if "e" in s:
            m, e = s.split("e")
            for ch in m:
                self.ed.type(ch)
            self.ed.put("×")
            for ch in "10":
                self.ed.put(ch)
            self.ed.pow_(str(int(e)))
        else:
            for ch in s:
                self.ed.type(ch)
        self.draw()
        self.root.focus_force()

    def classify(self, ex):
        n = type(ex).__name__
        if isinstance(ex, CalcCancel):
            return "Cancelado"
        if isinstance(ex, TimeoutError):
            return "Time ERROR: cálculo demasiado pesado"
        if isinstance(ex, MemoryError):
            return "Memory ERROR: número demasiado grande"
        if isinstance(ex, ZeroDivisionError):
            return "Math ERROR: división por cero / indefinido"
        if isinstance(ex, (SyntaxError,)) or n in ("TokenError", "SympifyError") or (isinstance(ex, TypeError) and "not callable" in str(ex)):
            return "Syntax ERROR: revisá paréntesis y operadores"
        if isinstance(ex, OverflowError):
            return "Math ERROR: desborde"
        if isinstance(ex, ValueError) and str(ex) == "variable":
            return "Variable ERROR: usá A, B, C, D, E, F o M"
        return "Math ERROR"

    def equals(self):
        if not self.ed.root.items:
            return
        try:
            s = pre(row_str(self.ed.root))
            self.last_src, self.last_ans = s, self.ans
            res, var = self.compute(lambda: evaluate(s, self.deg, self.mem, self.ans))
            if isinstance(res, sp.Basic) and res.has(sp.zoo, sp.nan):
                raise ZeroDivisionError("indefinido")
            if var:
                self.mem[var] = res
                if var not in VARS:
                    UVARS.add(var)
            it = self.ed.root.items
            self.cplus = (len(it) == 1 and isinstance(it[0], Node) and it[0].kind == "int" and len(it[0].rows) == 2
                          and bool(getattr(res, "free_symbols", None)))
            self.last, self.fresh, self.dec, self.err = res, True, False, False
            self.hent = self.hpos = self.draft = None
            self.ed.end()                       # cursor al final: ↑ ↓ recorren el historial
            if isinstance(res, sp.Basic):
                self.ans = res
            l, p = self.fmt(res, False, self.cplus)
            ld = None
            if isinstance(res, sp.Basic) and not res.free_symbols:
                try:
                    ld = self.fmt(res, True)[0]
                except Exception:
                    ld = None
            v = str(res) if isinstance(res, sp.Basic) and len(str(res)) < 2000 else None
            self.hist.append({"root": ser(self.ed.root), "s": row_str(self.ed.root), "l": l, "ld": ld, "p": p, "v": v, "cp": self.cplus})
            self.hist = self.hist[-self.set["hist_max"]:]
            self.save_data()
            if self.set["info_auto"] and not self.info_on:
                self.toggle_info()
        except Exception as ex:
            self.err, self.fresh, self.err_msg = True, False, self.classify(ex)

    def hist_nav(self, d):
        n = len(self.hist)
        if n == 0:
            return
        if self.hpos is None:
            if self.fresh:
                self.hpos, self.draft = n - 1, None
            elif d > 0:
                return
            else:
                self.hpos, self.draft = n, ser(self.ed.root)
        new = self.hpos + d
        if new < 0:
            return
        if new >= n:
            if self.draft is not None:
                self.ed.root = deser(self.draft)
                self.ed.end()
                self.hpos = self.hent = self.draft = None
                self.fresh = False
                return
            new = n - 1
        e = self.hist[new]
        self.hpos, self.hent = new, e
        self.ed.root = deser(e["root"])
        self.ed.end()
        self.fresh = self.err = False

    def clear_hist(self):
        if self.set["confirm"] and not messagebox.askyesno("Borrar historial", "¿Borrar todo el historial?", parent=self.root):
            return
        self.hist, self.hpos, self.hent, self.draft = [], None, None, None
        self.save_data()
        self.toast("Historial borrado")

    def press(self, k):
        if getattr(self, "busy", False):
            return
        self.ac_hide()
        a = k[3] if (self.shift and k[3]) else k[2]
        if a != "SHIFT":
            self.shift = False
        if a == "T:→":
            self.sto_menu()                    # tecla STO: menú de variables
            self.draw()
            return
        if a == "T:," and DEC["comma"]:
            a = "T:;"                          # con coma decimal, la tecla "," del teclado separa argumentos
        self.run(a)
        self.draw()

    def run(self, a):
        ed = self.ed
        if a == "SHIFT":
            self.shift = not self.shift
        elif a == "DEG":
            self.deg = not self.deg
        elif a in ("L", "R"):
            self.fresh = False
            (ed.left if a == "L" else ed.right)()
        elif a in ("U", "D"):
            if not ed.vert("u" if a == "U" else "d"):
                self.hist_nav(-1 if a == "U" else 1)
        elif a == "DEL":
            self.push_undo()
            self.fresh = self.err = False
            self.hent = self.hpos = None
            ed.back()
        elif a == "AC":
            self.push_undo()
            ed.clear()
            self.fresh = self.err = False
            self.hent = self.hpos = self.draft = None
        elif a == "EQ":
            self.equals()
        elif a == "SD":
            if self.last is not None or self.hent:
                self.dec = not self.dec
        elif a == "INFO":
            self.toggle_info()
        elif a == "FMT":
            i = OUT_FMTS.index(self.set["out_fmt"]) if self.set["out_fmt"] in OUT_FMTS else 0
            self.set["out_fmt"] = OUT_FMTS[(i + 1) % len(OUT_FMTS)]
            self.sync_vars()
            self.save()
            self.toast("Formato de salida: " + self.set["out_fmt"])
        elif a == "THEME":
            names = list(self.themes())
            self.apply_theme(names[(names.index(self.set["theme"]) + 1) % len(names)], True)
        elif a == "GRAPH":
            self.open_graph()
        elif a == "HIST":
            self.open_hist()
        elif a == "HISTCLR":
            self.clear_hist()
        elif a == "CONST":
            self.open_consts()
        elif a == "CALCS":
            self.open_calcs()
        elif a == "SETTINGS":
            self.open_settings()
        elif a == "VARS":
            self.open_vars()
        elif a == "FUNCS":
            self.open_funcs()
        elif a == "PALETA":
            self.open_palette()
        elif a == "BODE":
            self.open_bode()
        elif a == "DFT":
            self.open_dft()
        elif a in ("M+", "M-"):
            self.mem["M"] = sp.simplify(self.mem["M"] + (self.ans if a == "M+" else -self.ans))
            self.save_data()
        elif a == "FR":
            self.begin("/")
            ed.frac()
        elif a == "PE":
            self.begin("^")
            ed.pow_()
        elif a.startswith("P:"):
            self.begin("^")
            ed.pow_(a[2:])
        elif a.startswith("TP:"):
            self.begin(a[3])
            for ch in a[3:]:
                ed.put(ch)
            ed.pow_()
        elif a.startswith("F:"):
            self.begin()
            ed.named(a[2:])
        elif a.startswith("A:"):
            self.begin()
            ed.atom(a[2:])
        elif a.startswith("T:"):
            self.begin(a[2])
            if a[2:] == "Ans":
                for ch in "Ans":
                    ed.put(ch)
            else:
                for ch in a[2:]:
                    ed.type(ch)

    # ------------------------------------------------ edición y comodidades
    def snap(self):
        return {"r": ser(self.ed.root), "c": cursor_path(self.ed)}

    def load_snap(self, sn):
        self.ed.root = deser(sn["r"])
        self.ed.row, self.ed.i = self.ed.root, len(self.ed.root.items)
        path, i = sn["c"]
        r = self.ed.root
        try:
            for ni, ri in path:
                r = r.items[ni].rows[ri]
            self.ed.row, self.ed.i = r, min(i, len(r.items))
        except Exception:
            self.ed.end()
        self.fresh = self.err = False
        self.hent = self.hpos = None

    def push_undo(self):
        sn = self.snap()
        if not self.undo or self.undo[-1] != sn:
            self.undo.append(sn)
            del self.undo[:-200]
        self.redo.clear()

    def do_undo(self):
        if self.undo:
            self.redo.append(self.snap())
            self.load_snap(self.undo.pop())
            self.draw()

    def do_redo(self):
        if self.redo:
            self.undo.append(self.snap())
            self.load_snap(self.redo.pop())
            self.draw()

    def copy_text(self, s, what="Copiado"):
        self.root.clipboard_clear()
        self.root.clipboard_append(s)
        self.toast(f"{what}: {s[:44]}")

    def copy_result(self, kind="plain"):
        if self.info_on and self.info_text.tag_ranges("sel"):
            self.copy_text(self.info_text.get("sel.first", "sel.last"), "Copiado")
            return
        r = self.cur_result()
        if not r:
            self.toast("No hay resultado para copiar")
            return
        l, p = r
        if kind == "latex":
            self.copy_text(l or p, "LaTeX copiado")
        else:
            self.copy_text(re.sub(r"×10\^(-?\d+)", r"e\1", p))

    def copy_expr(self):
        s = row_str(self.ed.root).replace("**", "^")
        self.copy_text(re.sub(r"K_(\w+)", lambda m: CINFO[m.group(1)][1] if m.group(1) in CINFO else m.group(0), s), "Expresión copiada")

    def paste(self):
        try:
            t = self.root.clipboard_get()
        except tk.TclError:
            return
        t = t.strip().replace("\u00a0", " ")
        if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+(\.\d+)?", t):
            t = t.replace(",", "")
        elif re.fullmatch(r"[-+]?\d+,\d+([eE][-+]?\d+)?", t):
            t = t.replace(",", ".")
        t = re.sub(r"(\d)[eE]([-+]?\d+)", r"\1×10^\2", "".join(t.split()))
        if not t:
            return
        self.begin(t[0])
        for ch in t:
            self.ed.type(ch)
        self.draw()

    def popup(self, e):
        try:
            self.ctx.tk_popup(e.x_root, e.y_root)
        finally:
            self.ctx.grab_release()

    def on_wheel(self, e, d=None):
        d = d if d is not None else (1 if e.delta > 0 else -1)
        self.hist_nav(-1 if d > 0 else 1)
        self.draw()

    def describe(self, a):
        if not a:
            return ""
        if a in ACTDESC:
            return ACTDESC[a]
        if a.startswith("F:"):
            return FDOC.get(a[2:], a[2:])
        if a.startswith("A:"):
            k = CINFO.get(a[2:])
            return f"constante: {k[3]}" if k else a
        if a.startswith("P:"):
            return "exponente " + a[2:]
        if a.startswith("TP:"):
            return f"escribe {a[3:]} y abre un exponente"
        if a.startswith("T:"):
            return f"escribe «{a[2:]}»"
        return a

    def key_hint(self, k):
        s = f"{k[0]} — {self.describe(k[2])}"
        if k[1] and k[3]:
            s += f"     ·     SHIFT: {k[1]} — {self.describe(k[3])}"
        return s

    def update_status(self):
        if self.set["show_status"]:
            if not self.sbar.winfo_ismapped():
                self.sbar.pack(side="bottom", fill="x", before=self.kp)
            self.modelbl.configure(text=f"{self.set['out_fmt']}  ·  {'DEG' if self.deg else 'RAD'}")
        elif self.sbar.winfo_ismapped():
            self.sbar.pack_forget()

    # ------------------------------------------------ panel de información
    INFO_W = 420

    def build_info(self):
        self.info = tk.Frame(self.root)
        self.info_top = tk.Frame(self.info)
        self.info_top.pack(fill="x")
        self.info_title = tk.Label(self.info_top, text="Información del resultado", font=("Helvetica", 11, "bold"), anchor="w")
        self.info_title.pack(side="left", padx=8, pady=6)
        self.info_btns = []
        for txt, cmd in (("✕", lambda: self.toggle_info()), ("⚙", lambda: self.open_settings("Información")), ("2D / 3D", lambda: self.toggle_3d()),
                         ("↗ Gráficos", lambda: self.open_graph(self.info_expr()))):
            b = tk.Label(self.info_top, text=txt, cursor="hand2", padx=7, pady=2, font=("Helvetica", 10, "bold"))
            b.pack(side="right", padx=2)
            b.bind("<Button-1>", lambda e, c=cmd: c())
            self.info_btns.append(b)
        self.info_plot = tk.Frame(self.info, height=260)
        self.info_plot.pack_propagate(False)
        self.info_mid = tk.Frame(self.info)
        self.info_mid.pack(fill="both", expand=True)
        self.info_text = tk.Text(self.info_mid, wrap="word", state="disabled", font=("Courier", 10), padx=10, pady=6, borderwidth=0,
                                 highlightthickness=0, cursor="arrow", width=40)
        sb = ttk.Scrollbar(self.info_mid, command=self.info_text.yview)
        self.info_text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.info_text.pack(side="left", fill="both", expand=True)
        self.info_on, self._info_key, self.info_job, self._info_res, self._info_plot = False, None, 0, None, None
        self.info_3d, self._grow, self._info_mode_shown = False, 0, "Lateral"
        self.info_q = queue.Queue()

    def info_theme(self):
        th = self.th
        for w in (self.info, self.info_top, self.info_mid):
            w.configure(bg=th["bg"])
        self.info_plot.configure(bg=th["disp"])
        self.info_title.configure(bg=th["bg"], fg=th["fg"])
        for b in self.info_btns:
            b.configure(bg=th["fn"], fg=th["kfg"])
        self.info_text.configure(bg=th["disp"], fg=th["fg"], insertbackground=th["fg"])
        self.info_btn.configure(bg=th["bg"], fg=th["shift"])
        if self.info_on:
            self.render_info(self._info_res)
            self.render_plot(self._info_plot)

    def toggle_info(self):
        self.info_on = not self.info_on
        self.set["info_open"] = self.info_on
        if self.info_on:
            self._info_mode_shown = self.set["info_mode"]
            if self.set["info_mode"] == "Lateral":
                self.info.configure(width=self.INFO_W)
                self.info.pack_propagate(False)
                self.info.pack(side="right", fill="y", before=self.disp)
                w, h = self.root.winfo_width(), self.root.winfo_height()
                self._grow = 0
                if w + self.INFO_W <= self.root.winfo_screenwidth():
                    self.root.geometry(f"{w + self.INFO_W}x{h}")
                    self._grow = self.INFO_W
            else:
                self.kp.pack_forget()
                self.info.pack_propagate(True)
                self.info.pack(fill="both", expand=True, padx=8, pady=(0, 4))
            self.info_theme()
            self.refresh_info(force=True)
        else:
            self.info.pack_forget()
            if self._info_mode_shown != "Lateral":
                self.kp.pack(fill="both", expand=True, padx=8, pady=(0, 4))
            elif self._grow:
                self.root.geometry(f"{max(460, self.root.winfo_width() - self._grow)}x{self.root.winfo_height()}")
                self._grow = 0
        self.save()

    def reopen_info(self):
        if self.info_on:
            self.toggle_info()
            self.toggle_info()

    def info_value(self):
        if self.err:
            return None
        if self.hent and self.hent.get("v"):
            try:
                return sp.sympify(self.hent["v"])
            except Exception:
                return None
        if self.last is not None and self.fresh:
            return self.last
        return None

    def refresh_info(self, force=False):
        if not self.info_on:
            return
        v = self.info_value()
        key = (str(v) if v is not None else None, self.deg, json.dumps(self.set["info_sections"], sort_keys=True), self.set["info_digits"], self.set["info_range"], (self.info_src() or {}).get("src"))
        if key == self._info_key and not force:
            return
        self._info_key = key
        self.info_job += 1
        job = self.info_job
        if v is None:
            self._info_res = None
            self.render_info(None)
            self.render_plot(None)
            return
        self.render_info("calc")
        ctx = self.info_src()

        def work():
            try:
                res = analyze(v, self.deg, dict(self.set["info_sections"]), int(self.set["info_digits"]), ctx)
            except Exception as ex:
                res = {"sections": [("err", "Error", [("No se pudo analizar", str(ex))])], "plot": None}
            self.info_q.put((job, res))
        old_th = getattr(self, "_info_th", None)
        if old_th is not None and old_th.is_alive():
            _kill_thread(old_th)
        self._info_th = threading.Thread(target=work, daemon=True)
        self._info_th.start()
        self.root.after(60, self.poll_info)

    def poll_info(self):
        try:
            while True:
                job, res = self.info_q.get_nowait()
                if job == self.info_job:
                    self._info_res = res
                    self.render_info(res)
                    self.render_plot(res.get("plot"))
                    return
        except queue.Empty:
            pass
        if self.info_on:
            self.root.after(80, self.poll_info)

    def toggle_section(self, k):
        col = list(self.set["info_collapsed"])
        if k in col:
            col.remove(k)
        else:
            col.append(k)
        self.set["info_collapsed"] = col
        y = self.info_text.yview()[0]
        self.render_info(self._info_res)
        self.info_text.yview_moveto(y)
        self.save()

    def info_toggle_sec(self, k, v):
        self.set["info_sections"][k] = bool(v)
        self.refresh_info(force=True)
        self.save()

    def render_info(self, res):
        t, th = self.info_text, self.th
        t.configure(state="normal")
        t.delete("1.0", "end")
        for tag in list(t.tag_names()):
            if tag.startswith(("b_", "h_")):
                t.tag_delete(tag)
        t.tag_configure("hdr", foreground=th["shift"], font=("Courier", 11, "bold"), spacing1=8)
        t.tag_configure("lab", foreground=th["mute"])
        if res is None:
            t.insert("end", "Calculá algo (=) y acá aparece todo sobre el resultado:\n\n"
                            "• forma decimal, científica, técnica y con prefijo SI\n• a qué conjuntos pertenece; si es primo, perfecto, etc.\n"
                            "• periodicidad, fracción, factorización y primos cercanos\n• otras bases, romano y en palabras\n"
                            "• si tiene variables: el gráfico y el análisis de la función\n\n"
                            "Qué secciones se muestran se elige en ⚙ (arriba) o en Configuración → Información.")
        elif res == "calc":
            t.insert("end", "Calculando…")
        else:
            closed_list = self.set["info_collapsed"]
            for key, title, lines in res["sections"]:
                hid, bid, closed = f"h_{key}", f"b_{key}", key in closed_list
                t.insert("end", ("▸ " if closed else "▾ ") + title + "\n", ("hdr", hid))
                t.tag_bind(hid, "<Button-1>", lambda e, k=key: self.toggle_section(k))
                t.tag_bind(hid, "<Enter>", lambda e: t.configure(cursor="hand2"))
                t.tag_bind(hid, "<Leave>", lambda e: t.configure(cursor="arrow"))
                for lab, val in lines:
                    v = str(val)
                    t.insert("end", f"{lab}: ", ("lab", bid))
                    t.insert("end", (v if len(v) < 700 else v[:700] + "…") + "\n", (bid,))
                t.insert("end", "\n", (bid,))
                t.tag_configure(bid, elide=closed)
        t.configure(state="disabled")

    def toggle_3d(self):
        self.info_3d = not self.info_3d
        self.render_plot(self._info_plot)

    def render_plot(self, spec):
        self._info_plot = spec
        for ch in self.info_plot.winfo_children():
            ch.destroy()
        if not spec or spec[0] == "none":
            self.info_plot.pack_forget()
            return
        th = self.th
        fig = Figure(figsize=(4.1, 2.6), dpi=100)
        fig.patch.set_facecolor(th["disp"])

        def style(ax):
            ax.set_facecolor(th["disp"])
            ax.tick_params(colors=th["fg"], labelcolor=th["fg"], labelsize=7)
            for s_ in ax.spines.values():
                s_.set_color(th["mute"])
        try:
            R = float(self.set["info_range"])
            f = spec[1]
            if sp.count_ops(f) > 250 or f.has(sp.RootSum, sp.CRootOf, sp.Integral, sp.Sum):
                raise ValueError("expresión demasiado grande o no graficable acá; probá ↗ Gráficos")
            if spec[0] == "1d":
                s = spec[2]
                ax = fig.add_subplot(111)
                style(ax)
                xs = np.linspace(-R, R, 1500)
                y = np.asarray(sp.lambdify(s, f, "numpy")(xs), dtype=complex)
                y = np.broadcast_to(np.where(np.abs(y.imag) < 1e-9, y.real, np.nan), xs.shape).copy()
                y[np.abs(y) > 1e6] = np.nan
                ax.grid(True, color=th["mute"], alpha=0.3)
                ax.axhline(0, color=th["fg"], lw=0.6)
                ax.axvline(0, color=th["fg"], lw=0.6)
                ax.plot(xs, y, lw=1.8, color=th["op"])
                fy = y[np.isfinite(y)]
                if fy.size:
                    lo, hi = np.percentile(fy, [1, 99])
                    pad = (hi - lo) * 0.15 or 1
                    ax.set_ylim(lo - pad, hi + pad)
                ax.set_xlim(-R, R)
                tt = f"y = {ltx(f)}"
                if valid_math(tt) and len(tt) < 80:
                    ax.set_title(f"${tt}$", color=th["fg"], fontsize=9)
            else:
                sx, sy = spec[2]
                g = np.linspace(-R, R, 70)
                X_, Y_ = np.meshgrid(g, g)
                Z = np.asarray(sp.lambdify((sx, sy), f, "numpy")(X_, Y_), dtype=complex)
                Z = np.broadcast_to(np.where(np.abs(Z.imag) < 1e-9, Z.real, np.nan), X_.shape).copy()
                Z[np.abs(Z) > 1e6] = np.nan
                if self.info_3d:
                    ax = fig.add_subplot(111, projection="3d")
                    ax.plot_surface(X_, Y_, Z, cmap="viridis", linewidth=0, antialiased=True)
                    ax.set_xlabel(str(sx), color=th["fg"], fontsize=8)
                    ax.set_ylabel(str(sy), color=th["fg"], fontsize=8)
                    ax.tick_params(colors=th["fg"], labelsize=6)
                    ax.set_facecolor(th["disp"])
                else:
                    ax = fig.add_subplot(111)
                    style(ax)
                    cs = ax.contourf(X_, Y_, Z, levels=24, cmap="viridis")
                    cb = fig.colorbar(cs, ax=ax)
                    cb.ax.tick_params(colors=th["fg"], labelsize=7)
                    ax.set_xlabel(str(sx), color=th["fg"], fontsize=8)
                    ax.set_ylabel(str(sy), color=th["fg"], fontsize=8)
                fig.subplots_adjust(left=0.1, right=0.97, bottom=0.12, top=0.95)
        except Exception as ex:
            fig.text(0.5, 0.5, f"No se pudo graficar:\n{str(ex)[:80]}", color=th["err"], ha="center", va="center", fontsize=9)
        cv = FigureCanvasTkAgg(fig, master=self.info_plot)
        cv.get_tk_widget().pack(fill="both", expand=True)
        self.info_plot.pack(fill="x", before=self.info_mid)

    def unlock(self):
        self.set["konami"] = True
        self.build_menus()
        self.apply_theme("CS 1.6", True)
        self.root.bell()
        self.toast("¡Código Konami! Tema CS 1.6 desbloqueado")

    def on_key(self, e):
        ks, ch, ctrl = e.keysym, e.char, bool(e.state & 4)
        ed = self.ed
        if ks in ("Shift_L", "Shift_R"):
            self.sdown, self.sused = True, False
            return
        if self.sdown:
            self.sused = True
        if ks in ("Control_L", "Control_R", "Alt_L", "Alt_R", "Caps_Lock", "Num_Lock", "Meta_L", "Meta_R", "Super_L", "Super_R", "ISO_Level3_Shift"):
            return
        if self.busy_key(ks) or self.ac_key(ks):
            return
        self.seq = (self.seq + [ks.lower()])[-10:]
        if self.seq == KONAMI:
            self.seq = []
            ed.back()                        # saca la "b" que se escribió
            self.unlock()
            self.draw()
            return
        if ctrl:
            k = ks.lower()
            if k == "s":
                self.sto_prompt()
            elif k == "z":
                (self.do_redo if e.state & 1 else self.do_undo)()
            elif k == "y":
                self.do_redo()
            elif k == "c":
                self.copy_result("latex" if e.state & 1 else "plain")
            elif k == "v":
                self.paste()
            elif ks == "BackSpace":
                self.term_del(-1)
            elif ks == "Delete":
                self.term_del(1)
            elif ks == "Left":
                self.term_move(-1)
            elif ks == "Right":
                self.term_move(1)
            elif k == "n":
                self.run("FMT")
            elif ks in ("Return", "KP_Enter"):
                self.equals()
                if self.last is not None and not self.err:
                    self.dec = True
            else:
                act = {"k": "CONST", "g": "GRAPH", "h": "HIST", "t": "THEME", "d": "SD", "r": "DEG", "e": "CALCS", "i": "INFO", "m": "VARS",
                       "f": "FUNCS", "comma": "SETTINGS", "p": "PALETA", "b": "BODE", "l": "DFT"}.get(k)
                if act:
                    self.run(act)
            self.draw()
            return
        if self.sto_wait:
            self.sto_wait = False
            c = (ch or "").upper()
            if c in VARS:
                self.mem[c] = self.ans
                self.save_data()
                self.toast(f"{c} = {sp.N(self.ans, 8) if isinstance(self.ans, sp.Basic) and not self.ans.free_symbols else self.ans}")
            self.draw()
            return
        # tecla ^ (en teclados con tecla muerta llega como dead_circumflex)
        if ks in ("dead_circumflex", "asciicircum") or ch.startswith("^"):
            if ch == "^" and self.dead:
                self.dead = False
                return
            self.dead = ks == "dead_circumflex"
            self.begin("^")
            ed.pow_()
            rest = ch[1:] if ch.startswith("^") else ""
            for c in rest:
                ed.type(c)
            self.draw()
            return
        if self.dead:
            self.dead = False
            if ch and ch in "âêîôû":
                ch = "aeiou"["âêîôû".index(ch)]
        if ks in ("Return", "KP_Enter"):
            self.equals()
        elif ks == "BackSpace":
            self.run("DEL")
        elif ks in ("Escape", "Delete"):
            self.run("AC")
        elif ks in ("Left", "Right", "Up", "Down"):
            self.run({"Left": "L", "Right": "R", "Up": "U", "Down": "D"}[ks])
        elif ks == "Tab":
            self.fresh = False
            ed.leave(1)
        elif ks == "Home":
            ed.home()
        elif ks == "End":
            ed.end()
        elif ks == "F1":
            self.show_help()
        elif ch == "=" and not ed.in_solve():
            self.equals()
        elif ch and ch.isprintable() and ch != " ":
            self.begin(ch)
            ed.type(ch)
        else:
            return
        self.draw()
        self.ac_update()

    def on_key_up(self, e):
        if e.keysym in ("Shift_L", "Shift_R"):
            self.sdown = False
            if not self.sused:               # un toque de Shift sola = SHIFT de la calculadora
                self.shift = not self.shift
                self.draw()

    def on_close(self):
        self.set["geometry"] = self.root.winfo_geometry()
        self.save()
        self.save_data()
        self.root.destroy()

    def format_all(self):
        if not messagebox.askyesno("Formatear configuración",
                                   "Se borra TODO lo guardado: ajustes, tema, historial, variables, funciones personalizadas "
                                   "y lo desbloqueado (incluido el código Konami).\n\n¿Continuar?", parent=self.root):
            return
        for p in (CFG_FILE, DATA_FILE, OLD_FILE):
            try:
                os.remove(p)
            except Exception:
                pass
        if self.info_on:
            self.toggle_info()
        self.nosave = True
        self.set = dict(DEFAULTS)
        self.set["info_sections"] = {k: True for k, _ in INFO_SECS}
        self.set["info_collapsed"] = []
        self.hist, self.funcs, self.hpos, self.hent, self.draft = [], {}, None, None, None
        CUSTOM.clear()
        refresh_names()
        self.mem = {v: sp.Integer(0) for v in VARS}
        UVARS.clear()
        self.ans, self.last, self.fresh, self.err, self.shift = sp.Integer(0), None, False, False, False
        self.deg = True
        self.ed.clear()
        self.undo, self.redo, self.calc_state, self.err_msg = [], [], {}, ""
        self.ui = {}
        self.ed.auto_exit_pow = False
        self.root.attributes("-alpha", 1.0)
        self.root.attributes("-topmost", False)
        self.build_menus()
        self.apply_theme("Oscuro", True)
        self.relayout()
        self.nosave = False
        self.toast("Configuración formateada")

    # ---------------------------------------------------------- diálogos
    def open_consts(self):
        w = self.win("Constantes", "780x520")
        top = tk.Frame(w)
        top.pack(fill="x", padx=8, pady=6)
        tk.Label(top, text="Buscar:").pack(side="left")
        ent = tk.Entry(top, font=("Helvetica", 12))
        ent.pack(side="left", fill="x", expand=True, padx=6)
        fr = tk.Frame(w)
        fr.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        tree = ttk.Treeview(fr, columns=("name", "val", "unit"), show="tree headings", selectmode="browse")
        for c, txt, wd in (("#0", "Materia / símbolo", 270), ("name", "Nombre", 290), ("val", "Valor", 150), ("unit", "Unidad", 80)):
            tree.heading(c, text=txt)
            tree.column(c, width=wd)
        sb = ttk.Scrollbar(fr, command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        items = {}

        def vshow(v):
            if re.fullmatch(r"[-+]?\d[\d.]*([eE][-+]?\d+)?", v):
                return v
            try:
                return str(sp.N(cval(v), 12))
            except Exception:
                return "(expresión)"

        def fill(_=None):
            q = ent.get().lower().strip()
            tree.delete(*tree.get_children())
            items.clear()
            for si, (sec, lst) in enumerate(CONSTS):
                kids = [k for k in lst if q in f"{k[1]}{k[2]} {k[3]} {sec}".lower()]
                if q and not kids:
                    continue
                p = tree.insert("", "end", text=f"{sec}  ({len(kids)})", open=bool(q) or si == 0)
                for k in kids:
                    iid = tree.insert(p, "end", text=f"{k[1]}{('_' + k[2]) if k[2] else ''}",
                                      values=(k[3], vshow(k[4]), k[5]))
                    items[iid] = k[0]

        def pick(_=None):
            s = tree.selection()
            if not s:
                return
            if s[0] in items:
                w.destroy()
                self.insert_const(items[s[0]])
            else:
                tree.item(s[0], open=not tree.item(s[0], "open"))

        def to_tree(_):
            kids = tree.get_children()
            if kids:
                tree.focus_set()
                tree.selection_set(kids[0])
                tree.focus(kids[0])
            return "break"

        def typed(e):
            if e.char and e.char.isprintable() and e.keysym not in ("Return", "space"):
                ent.focus_set()
                ent.insert("end", e.char)
                fill()
        ent.bind("<KeyRelease>", fill)
        ent.bind("<Down>", to_tree)
        ent.bind("<Return>", lambda e: (to_tree(e), pick()) if len(items) == 1 else to_tree(e))
        tree.bind("<Return>", pick)
        tree.bind("<Double-Button-1>", pick)
        tree.bind("<Key>", typed)
        w.bind("<Escape>", lambda e: w.destroy())
        fill()
        self.finish(w)
        ent.focus_set()

    def open_hist(self):
        w = self.win("Historial", "780x480")
        top = tk.Frame(w)
        top.pack(fill="x", padx=8, pady=(8, 0))
        tk.Label(top, text="Filtrar:").pack(side="left")
        q = tk.Entry(top, font=("Helvetica", 11))
        q.pack(side="left", fill="x", expand=True, padx=6)
        lb = tk.Listbox(w, font=("Courier", 11), activestyle="none")
        lb.pack(fill="both", expand=True, padx=8, pady=8)
        bar = tk.Frame(w)
        bar.pack(fill="x", padx=8, pady=(0, 8))
        data = []

        def fill(_=None):
            f = q.get().lower()
            data[:] = [e for e in reversed(self.hist) if f in (e["s"] + " " + e["p"]).lower()]
            lb.delete(0, "end")
            for e in data:
                lb.insert("end", f"{e['s'].replace('**', '^')}   =   {e['p'].splitlines()[0] if e['p'] else ''}")

        def pick(_=None):
            i = lb.curselection()
            if i:
                e = data[i[0]]
                self.push_undo()
                self.ed.root = deser(e["root"])
                self.ed.end()
                self.fresh, self.hent, self.hpos = False, e, None
                self.draw()
                w.destroy()

        def clear():
            self.clear_hist()
            fill()

        def export():
            path = filedialog.asksaveasfilename(parent=w, defaultextension=".txt", filetypes=[("Texto", "*.txt"), ("CSV", "*.csv"), ("Markdown con LaTeX", "*.md"), ("LaTeX", "*.tex")], title="Exportar historial")
            if not path:
                return
            ext = path.lower().rsplit(".", 1)[-1]
            with open(path, "w", encoding="utf-8") as f:
                if ext == "tex":
                    f.write("\\documentclass{article}\n\\usepackage[utf8]{inputenc}\n\\usepackage{amsmath}\n\\begin{document}\n\\section*{Sesión de Arithmos}\n\\begin{itemize}\n")
                elif ext == "md":
                    f.write("# Sesión de Arithmos\n\n")
                elif ext == "csv":
                    f.write("expresion;resultado\n")
                for e in self.hist:
                    s_, r_, l_ = e["s"].replace("**", "^"), (e["p"].splitlines() or [""])[0], e.get("l") or ""
                    if ext == "csv":
                        f.write(f"{e['s']};{r_}\n")
                    elif ext == "md":
                        f.write(f"- `{s_}` = " + (f"${l_}$" if l_ else r_) + "\n")
                    elif ext == "tex":
                        f.write(f"\\item \\texttt{{{_tex(s_)}}} $\\Rightarrow$ " + (f"${l_}$" if l_ else _tex(r_)) + "\n")
                    else:
                        f.write(f"{s_} = {r_}\n")
                if ext == "tex":
                    f.write("\\end{itemize}\n\\end{document}\n")
            self.toast("Historial exportado")
        tk.Button(bar, text="Cargar", command=pick).pack(side="left")
        tk.Button(bar, text="Exportar…", command=export).pack(side="left", padx=6)
        tk.Button(bar, text="Borrar historial", command=clear).pack(side="left")
        tk.Label(bar, text="Doble clic para cargar. En la calculadora: ↑ ↓ o la rueda del mouse lo recorren.").pack(side="left", padx=10)
        q.bind("<KeyRelease>", fill)
        lb.bind("<Double-Button-1>", pick)
        lb.bind("<Return>", pick)
        fill()
        self.finish(w)
        q.focus_set()

    def show_help(self):
        w = self.win("Ayuda", "900x700")
        banner = tk.Label(w, text="", anchor="w", font=("Helvetica", 10, "bold"))
        banner.pack(side="bottom", fill="x", padx=10, pady=(0, 6))
        bar = tk.Frame(w)
        bar.pack(side="top", fill="x", padx=8, pady=(8, 0))
        tk.Label(bar, text="Buscar:").pack(side="left")
        qv = tk.StringVar()
        ent = tk.Entry(bar, textvariable=qv, font=("Helvetica", 12))
        ent.pack(side="left", fill="x", expand=True, padx=6)
        cnt = tk.Label(bar, text="", anchor="w", width=30)
        nb = ttk.Notebook(w)
        pages, hits, st = [], [], {"i": -1}

        def show(i):
            pi, a, b = hits[i]
            tx = pages[pi][1]
            for p_ in pages:
                p_[1].tag_remove("cur", "1.0", "end")
            nb.select(pi)
            w.update_idletasks()
            tx.tag_add("cur", f"1.0+{a}c", f"1.0+{b}c")
            tx.tag_raise("cur")
            tx.see(f"1.0+{a}c")
            cnt.configure(text=f"{i + 1} de {len(hits)}  ·  {pages[pi][0]}")

        def go(d):
            if hits:
                st["i"] = (st["i"] + d) % len(hits)
                show(st["i"])

        def search(*_):
            q = fold(qv.get().strip())
            hits.clear()
            st["i"] = -1
            for pi, (title, tx, body, fb) in enumerate(pages):
                tx.tag_remove("hit", "1.0", "end")
                tx.tag_remove("cur", "1.0", "end")
                n, j = 0, 0
                while len(q) >= 2:
                    j = fb.find(q, j)
                    if j < 0:
                        break
                    hits.append((pi, j, j + len(q)))
                    tx.tag_add("hit", f"1.0+{j}c", f"1.0+{j + len(q)}c")
                    n += 1
                    j += len(q)
                nb.tab(pi, text=f"{title} ({n})" if n else title)
            if len(q) < 2:
                cnt.configure(text="Escribí 2 letras o más" if q else "")
            elif not hits:
                cnt.configure(text="Sin resultados")
            else:
                here = nb.index(nb.select())
                st["i"] = next((k for k, h in enumerate(hits) if h[0] == here), 0)
                show(st["i"])

        def esc(e):
            if qv.get():
                qv.set("")
                return "break"

        for txt, d in (("▲", -1), ("▼", 1)):
            tk.Button(bar, text=txt, width=3, command=lambda d=d: go(d)).pack(side="left", padx=1)
        cnt.pack(side="left", padx=6)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        for title, body in help_tabs():
            body = body.replace("𝕀", "I")      # Tk 8.6 cuenta los caracteres fuera del BMP como 2 y desfasa los índices
            f = tk.Frame(nb)
            nb.add(f, text=title)
            tx = tk.Text(f, font=("Courier", 10), wrap="word", padx=10, pady=8)
            sb = ttk.Scrollbar(f, command=tx.yview)
            tx.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            tx.pack(fill="both", expand=True)
            tx.insert("1.0", body)
            tx.configure(state="disabled")
            pages.append((title, tx, body, fold(body)))
        self.finish(w)
        for _t, tx, _b, _f in pages:
            tx.tag_configure("hit", background=self.th["op"], foreground=self.th["opfg"])
            tx.tag_configure("cur", background=self.th["shift"], foreground=self.th["bg"])
        banner.configure(fg=self.th["shift"])
        qv.trace_add("write", search)
        ent.bind("<Return>", lambda e: go(1) or "break")
        ent.bind("<Shift-Return>", lambda e: go(-1) or "break")
        ent.bind("<Escape>", esc)
        w.bind("<Control-f>", lambda e: (ent.focus_set(), ent.select_range(0, "end"), "break")[-1])
        seq = []

        def on_k(e):
            if e.keysym in ("Shift_L", "Shift_R"):
                return
            seq.append(e.keysym.lower())
            del seq[:-10]
            if seq == KONAMI:
                seq.clear()
                self.start_doom(w, banner)
        w.bind("<Key>", on_k)
        w._konami = on_k
        ent.focus_set()

    def start_doom(self, w, banner):
        """Konami dentro de la ayuda: busca Doom (1993) instalado y lo ejecuta."""
        banner.configure(text="Código Konami detectado… buscando Doom (1993) en tu PC")
        w.update_idletasks()
        status, msg = launch_doom(self.set["doom_dir"])
        if status == "missing" or status == "noport":
            if messagebox.askyesno("Doom (1993)", msg + "\n\n¿Querés indicar la carpeta donde lo tenés instalado (la que tiene DOOM.WAD)?", parent=w):
                d = filedialog.askdirectory(parent=w, title="Carpeta de instalación de Doom (donde está DOOM.WAD)")
                if d:
                    self.set["doom_dir"] = d
                    self.save()
                    status, msg = launch_doom(d)
        banner.configure(text=msg)
        if status == "ok":
            self.root.bell()

    def open_vars(self):
        w = self.win("Variables", "560x420")
        tree = ttk.Treeview(w, columns=("exact", "dec"), show="tree headings", selectmode="browse")
        tree.heading("#0", text="Variable")
        tree.heading("exact", text="Valor")
        tree.heading("dec", text="Decimal")
        tree.column("#0", width=110)
        tree.column("exact", width=250)
        tree.column("dec", width=150)
        tree.pack(fill="both", expand=True, padx=8, pady=8)
        bar = tk.Frame(w)
        bar.pack(fill="x", padx=8, pady=(0, 8))

        def dec(v):
            try:
                return str(sp.N(v, 10)) if isinstance(v, sp.Basic) and not v.free_symbols else ""
            except Exception:
                return ""

        def refresh():
            if not w.winfo_exists():
                return
            sel = tree.selection()
            tree.delete(*tree.get_children())
            tree.insert("", "end", iid="Ans", text="Ans", values=(str(self.ans), dec(self.ans)))
            for v in list(self.mem):
                tree.insert("", "end", iid=v, text=v, values=(str(self.mem[v]), dec(self.mem[v])))
            if sel and tree.exists(sel[0]):
                tree.selection_set(sel[0])
            w.after(900, refresh)

        def edit(_=None):
            s = tree.selection()
            if not s or s[0] == "Ans":
                return
            txt = simpledialog.askstring(f"Variable {s[0]}", "Nuevo valor (acepta expresiones, 4k7, pi/3, otras variables...):", parent=w)
            if txt:
                try:
                    res, _v = evaluate(pre(rkm_text(txt)), self.deg, self.mem, self.ans)
                    self.mem[s[0]] = res
                    self.save_data()
                except Exception:
                    messagebox.showerror("Variable", "No se pudo interpretar el valor.", parent=w)

        def zero():
            if messagebox.askyesno("Variables", "¿Poner todas las variables en 0?", parent=w):
                self.mem = {k: sp.Integer(0) for k in self.mem}
                self.save_data()

        def store_ans():
            s = tree.selection()
            if s and s[0] != "Ans":
                self.mem[s[0]] = self.ans
                self.save_data()
        def remove():
            s = tree.selection()
            if s and s[0] in self.mem and s[0] not in VARS:
                del self.mem[s[0]]
                UVARS.discard(s[0])
                self.save_data()
        tk.Button(bar, text="Editar…", command=edit).pack(side="left")
        tk.Button(bar, text="Quitar variable", command=remove).pack(side="left", padx=(6, 0))
        tk.Button(bar, text="Guardar Ans aquí", command=store_ans).pack(side="left", padx=6)
        tk.Button(bar, text="Todas a cero", command=zero).pack(side="left")
        tk.Label(bar, text="Atajo: Ctrl+S y una letra guarda el último resultado.").pack(side="left", padx=10)
        tree.bind("<Double-Button-1>", edit)
        self.finish(w)
        refresh()

    def open_funcs(self):
        w = self.win("Funciones personalizadas", "720x470")
        left = tk.Frame(w)
        left.pack(side="left", fill="y", padx=8, pady=8)
        lb = tk.Listbox(left, width=28, activestyle="none")
        lb.pack(fill="y", expand=True)
        right = tk.Frame(w)
        right.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        vname, vpar, vexp = tk.StringVar(), tk.StringVar(), tk.StringVar()
        for r_, (lab, var) in enumerate((("Nombre (letras y números)", vname), ("Parámetros, separados por coma", vpar), ("Expresión", vexp))):
            tk.Label(right, text=lab, anchor="w").grid(row=r_ * 2, column=0, sticky="w")
            tk.Entry(right, textvariable=var, width=46, font=("Courier", 11)).grid(row=r_ * 2 + 1, column=0, sticky="we", pady=(0, 8))
        msg = tk.Label(right, anchor="w", justify="left", wraplength=380)
        msg.grid(row=8, column=0, sticky="we", pady=6)
        tk.Label(right, anchor="w", justify="left", wraplength=380,
                 text="Ejemplos:  hip(a,b) = sqrt(a^2+b^2)   ·   rc(R,C) = 1/(2*pi*R*C)   ·   q(x) = x^2 - 4\n"
                      "Después escribí el nombre y «(» en la calculadora. Sirven también en gráficos y en otras funciones.").grid(row=9, column=0, sticky="we")

        def fill():
            lb.delete(0, "end")
            for n, d in sorted(self.funcs.items()):
                lb.insert("end", f"{n}({', '.join(d['p'])}) = {d['e']}")

        def sel(_=None):
            i = lb.curselection()
            if i:
                n = sorted(self.funcs)[i[0]]
                vname.set(n)
                vpar.set(", ".join(self.funcs[n]["p"]))
                vexp.set(self.funcs[n]["e"])

        def save_f():
            n, ps = vname.get().strip(), [p.strip() for p in vpar.get().split(",") if p.strip()]
            e = vexp.get().strip()
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", n) or n in FUNCS or n in NODEDEF or n in ("Abs", "Ans", "pi", "sqrt", "cbrt", "root", "exp"):
                msg.configure(text="Nombre no válido o ya usado por una función de la calculadora.")
                return
            if not e or not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", p) for p in ps):
                msg.configure(text="Revisá los parámetros y la expresión.")
                return
            old = CUSTOM.get(n)
            CUSTOM[n] = (ps, e)
            try:
                env = make_env(self.deg, self.mem, self.ans)
                env[n](*[sp.Symbol(p) for p in ps])
            except Exception as ex:
                if old:
                    CUSTOM[n] = old
                else:
                    CUSTOM.pop(n, None)
                msg.configure(text=f"La expresión no se pudo interpretar: {ex}")
                return
            self.funcs[n] = {"p": ps, "e": e}
            refresh_names()
            self.save_data()
            fill()
            msg.configure(text=f"Guardada: {n}({', '.join(ps)}) = {e}")

        def delete_f():
            n = vname.get().strip()
            if n in self.funcs:
                del self.funcs[n]
                CUSTOM.pop(n, None)
                refresh_names()
                self.save_data()
                fill()
                msg.configure(text=f"Se borró {n}.")

        def from_editor():
            try:
                vexp.set(row_str(self.ed.root).replace("**", "^"))
                msg.configure(text="Se copió la expresión de la calculadora (usá x o los parámetros que definas).")
            except Exception:
                pass

        def insert_f():
            n = vname.get().strip()
            if n in self.funcs:
                self.begin()
                self.ed.named(n)
                self.draw()
                self.root.focus_force()
        bar = tk.Frame(right)
        bar.grid(row=7, column=0, sticky="w")
        for lab, cmd in (("Guardar", save_f), ("Borrar", delete_f), ("Usar expresión actual", from_editor), ("Insertar", insert_f)):
            tk.Button(bar, text=lab, command=cmd).pack(side="left", padx=(0, 6))
        lb.bind("<<ListboxSelect>>", sel)
        fill()
        self.finish(w)

    def fmt_calc(self, val, unit):
        mode, sep, th_ = self.set["calc_fmt"], self.set["decsep"], self.set["thou"] == "Espacio"
        if isinstance(val, Plain):
            return fmt_value(val, "Auto" if mode == "Prefijo SI" else mode, 8, "", sep, th_)[1]
        if mode == "Prefijo SI":
            s = eng(val, unit, 5)
            return s.replace(".", ",") if sep == "," else s
        return fmt_value(val, mode, 7, unit, sep, th_)[1]

    def open_calcs(self, name=None):
        w = self.win("Calculadoras", "1020x680")
        paned = ttk.PanedWindow(w, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=6, pady=6)
        left, right = tk.Frame(paned), tk.Frame(paned)
        paned.add(left, weight=1)
        paned.add(right, weight=3)
        w.after(150, lambda: paned.sashpos(0, 340))
        q = tk.Entry(left, font=("Helvetica", 11))
        q.pack(fill="x", padx=2, pady=(0, 4))
        tree = ttk.Treeview(left, show="tree", selectmode="browse")
        tree.column("#0", width=330)
        tree.pack(fill="both", expand=True)
        title = tk.Label(right, font=("Helvetica", 15, "bold"), anchor="w")
        title.pack(fill="x", padx=10, pady=(6, 0))
        desc = tk.Label(right, wraplength=620, justify="left", anchor="w")
        desc.pack(fill="x", padx=10, pady=(0, 6))
        form = tk.Frame(right)
        form.pack(fill="x", padx=10)
        res = tk.Text(right, height=14, font=("Courier", 11), wrap="word", state="disabled", padx=8, pady=6)
        res.pack(fill="both", expand=True, padx=10, pady=8)
        res.tag_configure("err", foreground=self.th["err"])
        bar = tk.Frame(right)
        bar.pack(fill="x", padx=10, pady=(0, 8))
        st = {"c": None, "vars": {}, "vals": {}}

        def populate(_=None):
            f = q.get().lower().strip()
            tree.delete(*tree.get_children())
            for cat in CALC_CATS:
                kids = [(i, c) for i, c in enumerate(CALCS) if c["cat"] == cat and (f in c["name"].lower() or f in c["desc"].lower() or f in cat.lower())]
                if not kids:
                    continue
                p = tree.insert("", "end", text=cat, open=True)
                for i, c in kids:
                    tree.insert(p, "end", iid=f"c{i}", text=c["name"])

        def compute(*_):
            c = st["c"]
            if not c:
                return
            res.configure(state="normal")
            res.delete("1.0", "end")
            st["vals"] = {}
            texts = {k: v.get() for k, v in st["vars"].items()}
            self.calc_state[c["name"]] = texts
            try:
                for lab, val, unit in run_calc(c, texts, self.deg, self.mem, self.ans):
                    ln = int(float(res.index("end-1c").split(".")[0]))
                    if isinstance(val, Swatches):
                        self.swatch_row(res, lab, val)
                    elif isinstance(val, str):
                        res.insert("end", f"{lab:<42}{val}\n")
                    else:
                        raw = ""
                        if self.set["calc_fmt"] == "Prefijo SI" and unit and not isinstance(val, Plain) and eng(val, unit) != f"{val:.4g} {unit}".strip():
                            raw = f"   ({val:.8g})"
                        res.insert("end", f"{lab:<42}{self.fmt_calc(val, unit)}{raw}\n")
                        st["vals"][ln] = val
            except Exception as ex:
                res.insert("end", f"⚠ {ex}", "err")
            res.configure(state="disabled")

        def select(_=None):
            s_ = tree.selection()
            if not s_ or not s_[0].startswith("c"):
                return
            c = CALCS[int(s_[0][1:])]
            st["c"], st["vars"] = None, {}
            self.set["last_calc"] = c["name"]
            title.configure(text=c["name"])
            desc.configure(text=c["desc"])
            for ch in form.winfo_children():
                ch.destroy()
            form.columnconfigure(1, weight=1)
            saved = self.calc_state.get(c["name"], {})
            for r_, (k, label, d, unit, kind) in enumerate(c["fields"]):
                tk.Label(form, text=label, anchor="w").grid(row=r_, column=0, sticky="w", pady=3)
                var = tk.StringVar(value=saved.get(k, d))
                if kind.startswith("c:"):
                    wd = ttk.Combobox(form, textvariable=var, values=kind[2:].split("|"), state="readonly", width=34)
                else:
                    wd = tk.Entry(form, textvariable=var, width=38, font=("Courier", 11))
                wd.grid(row=r_, column=1, sticky="we", padx=8, pady=3)
                tk.Label(form, text=unit, anchor="w", width=8).grid(row=r_, column=2, sticky="w")
                var.trace_add("write", compute)
                st["vars"][k] = var
            self.recolor(form)
            st["c"] = c
            compute()

        def reset():
            c = st["c"]
            if c:
                self.calc_state.pop(c["name"], None)
                for k, label, d, unit, kind in c["fields"]:
                    st["vars"][k].set(d)

        def dbl(e):
            ln = int(float(res.index(f"@{e.x},{e.y}").split(".")[0]))
            if ln in st["vals"]:
                self.insert_number(st["vals"][ln])
                self.toast("Valor insertado en la calculadora")

        def copy():
            w.clipboard_clear()
            w.clipboard_append(res.get("1.0", "end").strip())

        def set_fmt(_=None):
            self.set["calc_fmt"] = fv.get()
            self.save()
            compute()
        fv = tk.StringVar(value=self.set["calc_fmt"])
        tk.Button(bar, text="Copiar resultados", command=copy).pack(side="left")
        tk.Button(bar, text="Restablecer valores", command=reset).pack(side="left", padx=6)
        tk.Label(bar, text="Formato:").pack(side="left", padx=(12, 4))
        cb = ttk.Combobox(bar, textvariable=fv, values=OUT_FMTS, state="readonly", width=12)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", set_fmt)
        tk.Label(right, text="Doble clic en un resultado numérico: lo inserta en la calculadora.", anchor="w").pack(fill="x", padx=10, before=bar)
        q.bind("<KeyRelease>", populate)
        tree.bind("<<TreeviewSelect>>", select)
        res.bind("<Double-Button-1>", dbl)
        w.bind("<Destroy>", lambda e: e.widget is w and self.save_data(), add="+")
        populate()
        self.finish(w)
        target = next((i for i, c in enumerate(CALCS) if c["name"] == (name or self.set.get("last_calc"))), 0)
        tree.selection_set(f"c{target}")
        tree.see(f"c{target}")
        select()

    def swatch_row(self, res, lab, sw):
        t = self.th
        res.insert("end", f"{lab:<42}")
        res.insert("end", str(sw) + "\n", ("swhid",))
        res.tag_configure("swhid", elide=True)
        res.insert("end", "  ")
        for nm in sw:
            fr = tk.Frame(res, bg=t["disp"])
            fr._keep = True
            tk.Label(fr, text=nm, font=("Helvetica", 8), bg=t["disp"], fg=t["fg"]).pack()
            hx = BAND_HEX.get(nm)
            box = tk.Frame(fr, width=48, height=24, bg=hx or t["disp"], highlightthickness=1, highlightbackground=t["fg"] if hx else t["mute"])
            box.pack_propagate(False)
            box.pack(pady=(2, 4))
            if not hx:
                tk.Label(box, text="sin banda", font=("Helvetica", 7), bg=t["disp"], fg=t["mute"]).pack(expand=True)
            res.window_create("end", window=fr, padx=4)
        res.insert("end", "\n")

    def info_src(self):
        if self.err:
            return None
        s = None
        if self.hent:
            s = pre(self.hent.get("s", ""))
        elif self.last is not None and self.fresh:
            s = getattr(self, "last_src", None)
        if not s:
            return None
        return dict(src=s, mem=dict(self.mem), ans=getattr(self, "last_ans", self.ans))

    def open_palette(self):
        w = self.win("Paleta de comandos", "660x430")
        t = self.th
        items = [(c["name"], "Calculadora", lambda n=c["name"]: self.open_calcs(n)) for c in CALCS]
        for line in FUNCDOC.splitlines():
            names, desc = line.split(" | ", 1)
            for nm in names.split():
                key = re.sub(r"\(.*$", "", nm)
                if key in NAMES or key in NODEDEF or key in FUNCS:
                    items.append((f"{key}  —  {desc}", "Función", lambda k=key: (self.begin(), self.ed.named(k), self.draw(), self.root.focus_force())))
        for sec, lst in CONSTS:
            for k in lst:
                items.append((f"{k[1]}{('_' + k[2]) if k[2] else ''}  {k[3]}", "Constante", lambda key=k[0]: self.insert_const(key)))
        for lab, a in (("Cambiar de tema", "THEME"), ("Alternar grados / radianes", "DEG"), ("Alternar exacto / decimal", "SD"), ("Siguiente formato de salida", "FMT"),
                       ("Historial", "HIST"), ("Gráficos", "GRAPH"), ("Información del resultado", "INFO"), ("Variables", "VARS"), ("Funciones personalizadas", "FUNCS"),
                       ("Configuración", "SETTINGS"), ("Bode / Laplace", "BODE"), ("Espectro DFT / FFT", "DFT"), ("Constantes", "CONST"), ("Calculadoras", "CALCS"), ("Borrar todo", "AC"), ("Ayuda", "HELP")):
            items.append((lab, "Acción", lambda a=a: ((self.show_help() if a == "HELP" else self.run(a)), self.draw())))
        for n in self.themes():
            items.append((n, "Tema", lambda n=n: self.apply_theme(n, True)))
        for n in list(self.mem):
            items.append((f"{n} = {str(self.mem[n])[:30]}", "Variable", lambda n=n: (self.begin(), [self.ed.type(c) for c in n], self.draw())))
        keyed = [(fold(f"{txt} {cat}"), txt, cat, act) for txt, cat, act in items]
        ent = tk.Entry(w, font=("Helvetica", 14))
        ent.pack(fill="x", padx=10, pady=(10, 4))
        lb = tk.Listbox(w, font=("Courier", 11), activestyle="none")
        lb.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        shown = []

        def fill(*_):
            q = fold(ent.get()).split()
            hits = []
            for k, txt, cat, act in keyed:
                if all(tok in k for tok in q):
                    hits.append((min([k.find(tok) for tok in q] or [0]), len(txt), txt, cat, act))
            hits.sort(key=lambda h: h[:2])
            shown[:] = hits[:40]
            lb.delete(0, "end")
            for h in shown:
                lb.insert("end", f"{h[3]:<12} {h[2][:90]}")
            if shown:
                lb.selection_set(0)

        def go(_=None):
            sel = lb.curselection()
            if not sel:
                return
            act = shown[sel[0]][4]
            w.destroy()
            self.root.after(90, act)

        def mv(d):
            sel = lb.curselection()
            i = max(0, min(len(shown) - 1, (sel[0] if sel else 0) + d))
            lb.selection_clear(0, "end")
            lb.selection_set(i)
            lb.see(i)
            return "break"
        ent.bind("<KeyRelease>", fill)
        ent.bind("<Return>", go)
        ent.bind("<Down>", lambda e: mv(1))
        ent.bind("<Up>", lambda e: mv(-1))
        lb.bind("<Double-Button-1>", go)
        lb.bind("<Return>", go)
        fill()
        self.finish(w)
        ent.focus_set()

    def open_bode(self):
        w = self.win("Bode / Laplace", "1100x800")
        w.columnconfigure(0, weight=1)
        w.rowconfigure(2, weight=1)
        S = sp.Symbol("s")
        ST = dict(pe={}, job=None, expr=None, fn=None, params=[])
        saved = (getattr(self, "ui", None) or {}).get("bode") or {}
        vH, vf1, vf2, vstep = (tk.StringVar(value=saved.get("h", "1/(1+s*R*C)")), tk.StringVar(value=saved.get("f1", "10")),
                               tk.StringVar(value=saved.get("f2", "1M")), tk.BooleanVar(value=bool(saved.get("step", True))))
        top = tk.Frame(w)
        top.grid(row=0, column=0, sticky="we", padx=8, pady=(8, 2))
        top.columnconfigure(1, weight=1)
        tk.Label(top, text="H(s) =").grid(row=0, column=0)
        eH = tk.Entry(top, textvariable=vH, font=("Courier", 13))
        eH.grid(row=0, column=1, sticky="we", padx=4)
        opt = tk.Frame(w)
        opt.grid(row=1, column=0, sticky="we", padx=8, pady=2)
        pf = tk.Frame(opt)
        fig = Figure(figsize=(9, 5.5), dpi=100)
        cv = FigureCanvasTkAgg(fig, master=w)
        cv.get_tk_widget().grid(row=2, column=0, sticky="nsew", padx=8)
        tb = NavigationToolbar2Tk(cv, w, pack_toolbar=False)
        tb._keep = True
        tb.grid(row=3, column=0, sticky="we", padx=8)
        notes = tk.Text(w, height=7, font=("Courier", 10), wrap="word", state="disabled")
        notes.grid(row=4, column=0, sticky="we", padx=8, pady=(2, 8))

        def num(txt, d=0.0):
            try:
                t_ = rkm_text(_pre_in(txt.strip()))
                return float(sp.N(parse_expr(t_ + ")" * max(0, t_.count("(") - t_.count(")")), local_dict=make_env(False, {}, 0), transformations=TRANS)))
            except Exception:
                return d

        def say(lines, err=False):
            notes.configure(state="normal", fg=self.th["err"] if err else self.th["fg"])
            notes.delete("1.0", "end")
            notes.insert("end", "\n".join(lines))
            notes.configure(state="disabled")

        def parse():
            t_ = rkm_text(_pre_in(vH.get()))
            t_ += ")" * max(0, t_.count("(") - t_.count(")"))
            e = parse_expr(t_, local_dict=make_env(False, {}, 0), transformations=TRANS)
            if not isinstance(e, sp.Expr):
                raise ValueError("no es una función de s")
            return e

        def sync_params(names):
            if names == ST["params"]:
                return
            ST["params"] = names
            for c in pf.winfo_children():
                c.destroy()
            pdef = {"R": "1k", "C": "100n", "L": "10m", "w0": "6283", "Q": "0.707", "K": "1", "p": "100"}
            ST["pe"] = {n: ST["pe"].get(n) or tk.StringVar(value=(saved.get("params") or {}).get(n) or pdef.get(n, "1")) for n in names}
            for n in names:
                tk.Label(pf, text=f"{n} =").pack(side="left", padx=(8, 2))
                e = tk.Entry(pf, textvariable=ST["pe"][n], width=9)
                e.pack(side="left")
                e.bind("<Return>", lambda ev: plot())
                ST["pe"][n].trace_add("write", lambda *_: later())
            self.recolor(pf)

        def later():
            if ST["job"]:
                w.after_cancel(ST["job"])
            ST["job"] = w.after(500, plot)

        def plot(*_):
            ST["job"] = None
            if not w.winfo_exists():
                return
            t = self.th
            try:
                e = parse()
            except Exception as ex:
                say([f"No pude interpretar H(s): {str(ex)[:80]}"], True)
                return
            names = sorted(str(x) for x in e.free_symbols if x != S)
            sync_params(names)
            pv = {sp.Symbol(n): num(ST["pe"][n].get(), 1.0) for n in names}
            ev = e.subs(pv)
            f1, f2 = max(num(vf1.get(), 1.0), 1e-9), max(num(vf2.get(), 1e5), 1e-9)
            if not f2 > f1:
                f1, f2 = 1.0, 1e5
            f = np.logspace(np.log10(f1), np.log10(f2), 1500)
            fn = sp.lambdify(S, ev, "numpy")
            with np.errstate(all="ignore"):
                H = np.asarray(fn(1j * 2 * np.pi * f) * np.ones_like(f), dtype=complex)
            mag = 20 * np.log10(np.maximum(np.abs(H), 1e-30))
            ph = np.unwrap(np.angle(H)) * 180 / np.pi
            fig.clear()
            fig.patch.set_facecolor(t["bg"])
            step = vstep.get()
            gs = fig.add_gridspec(2, 2 if step else 1, wspace=0.28, hspace=0.12)
            a1 = fig.add_subplot(gs[0, 0])
            a2 = fig.add_subplot(gs[1, 0], sharex=a1)
            axes = [a1, a2]
            for ax in axes:
                ax.set_facecolor(t["disp"])
                ax.tick_params(colors=t["fg"], labelcolor=t["fg"], labelsize=9)
                for s_ in ax.spines.values():
                    s_.set_color(t["mute"])
                ax.grid(True, which="both", color=t["mute"], alpha=0.3)
                ax.set_xscale("log")
            a1.plot(f, mag, color="#4cc9f0", lw=2)
            a2.plot(f, ph, color="#ff9f0a", lw=2)
            a1.set_ylabel("|H| (dB)", color=t["fg"])
            a2.set_ylabel("fase (°)", color=t["fg"])
            a2.set_xlabel("frecuencia (Hz)", color=t["fg"])
            a1.tick_params(labelbottom=False)
            lines = []
            ok = np.isfinite(mag)
            if ok.any():
                ref = np.nanmax(mag)
                for lvl, col, nm in ((ref - 3, "#ff453a", f"−3 dB (a {ref - 3:.2f} dB)"), (0.0, "#7ae582", "0 dB")):
                    idx = np.where(ok[:-1] & ok[1:] & ((mag[:-1] - lvl) * (mag[1:] - lvl) < 0))[0]
                    xs = []
                    for i in idx[:4]:
                        lf = np.log10(f[i]) + (lvl - mag[i]) / (mag[i + 1] - mag[i]) * (np.log10(f[i + 1]) - np.log10(f[i]))
                        xs.append(10 ** lf)
                        a1.axvline(10 ** lf, color=col, ls="--", lw=1)
                        a2.axvline(10 ** lf, color=col, ls="--", lw=1)
                    if xs:
                        lines.append(f"Cruces por {nm}: " + ", ".join(eng(x, "Hz") for x in xs))
                        if nm == "0 dB":
                            pm = [180 + float(np.interp(np.log10(x), np.log10(f), ph)) for x in xs]
                            lines.append("Margen de fase en esos cruces (si H es ganancia de lazo abierto): " + ", ".join(f"{p:.1f}°" for p in pm))
                lines.insert(0, f"Ganancia: {mag[0]:.2f} dB en {eng(f[0], 'Hz')}  ·  máxima {ref:.2f} dB  ·  {mag[-1]:.2f} dB en {eng(f[-1], 'Hz')}")
            try:
                n_, d_ = sp.fraction(sp.together(ev))
                pn = [float(c) for c in sp.Poly(sp.expand(n_), S).all_coeffs()]
                pd = [float(c) for c in sp.Poly(sp.expand(d_), S).all_coeffs()]
                zs, ps = (np.roots(pn) if len(pn) > 1 else np.array([])), (np.roots(pd) if len(pd) > 1 else np.array([]))

                def fmt(z):
                    z = complex(z)
                    s_ = f"{z.real:.5g}" + (f" {'+' if z.imag >= 0 else '−'} j{abs(z.imag):.5g}" if abs(z.imag) > 1e-9 * (1 + abs(z.real)) else "")
                    w0 = abs(z)
                    return s_ + f"   (f = {eng(w0 / (2 * np.pi), 'Hz')}" + (f", ζ = {-z.real / w0:.3g}" if w0 > 0 and abs(z.imag) > 1e-9 else "") + ")"
                lines.append("Polos: " + ("   ·   ".join(fmt(p) for p in ps) if len(ps) else "ninguno"))
                lines.append("Ceros: " + ("   ·   ".join(fmt(z) for z in zs) if len(zs) else "ninguno"))
                if len(ps):
                    lines.append("Estabilidad: " + ("estable (todos los polos con parte real < 0)" if np.all(ps.real < -1e-12) else "NO estable o al límite (hay polos con parte real ≥ 0)"))
                if step:
                    a3 = fig.add_subplot(gs[:, 1])
                    a3.set_facecolor(t["disp"])
                    a3.tick_params(colors=t["fg"], labelcolor=t["fg"], labelsize=9)
                    for s_ in a3.spines.values():
                        s_.set_color(t["mute"])
                    a3.grid(True, color=t["mute"], alpha=0.3)
                    r = tf_step(pn, pd)
                    if r is not None:
                        a3.plot(r[0], r[1], color="#bd93f9", lw=2)
                        a3.axhline(r[1][-1], color=t["mute"], ls=":", lw=1)
                        if len(ps) and not np.all(ps.real < -1e-12):
                            lines.append("Escalón: no converge (hay un integrador o el sistema es inestable); se muestra una ventana de tiempo orientativa")
                        else:
                            lines.append(f"Escalón: valor final ≈ {r[1][-1]:.5g}, máximo {np.nanmax(r[1]):.5g}" + (f" (sobrepico {(np.nanmax(r[1]) / r[1][-1] - 1) * 100:.1f} %)" if abs(r[1][-1]) > 1e-12 and np.nanmax(r[1]) > r[1][-1] * 1.001 else ""))
                    a3.set_title("respuesta al escalón", color=t["fg"], fontsize=10)
                    a3.set_xlabel("tiempo (s)", color=t["fg"])
            except Exception as ex:
                lines.append(f"(polos y ceros no disponibles: {str(ex)[:60]})")
            say(lines)
            self.ui["bode"] = dict(h=vH.get(), f1=vf1.get(), f2=vf2.get(), step=bool(vstep.get()), params={n: v.get() for n, v in ST["pe"].items()})
            cv.draw_idle()

        def close():
            self.save_data()
            w.destroy()

        def preset(txt):
            vH.set(txt)
            plot()

        def popup():
            t = self.th
            m = tk.Menu(w, tearoff=0, bg=t["disp"], fg=t["fg"], activebackground=t["op"], activeforeground=t["opfg"])
            for nm, h in (("RC pasa-bajos", "1/(1+s*R*C)"), ("RC pasa-altos", "s*R*C/(1+s*R*C)"), ("RLC serie, salida en C", "1/(1+s*R*C+s^2*L*C)"),
                          ("Sallen-Key 2º orden", "1/(1+1.414*s/w0+(s/w0)^2)"), ("Integrador", "1/(s*R*C)"), ("Lazo con integrador y un polo", "K/(s*(1+s/p))"),
                          ("Pasa-banda", "s*R*C/(1+s*R*C+s^2*L*C)"), ("Notch (rechaza-banda)", "(1+s^2/w0^2)/(1+s/(Q*w0)+s^2/w0^2)")):
                m.add_command(label=f"{nm}:  {h}", command=lambda h=h: preset(h))
            m.tk_popup(bex.winfo_rootx(), bex.winfo_rooty() + bex.winfo_height())
        tk.Label(opt, text="f mín:").pack(side="left", padx=(2, 2))
        for v in (vf1,):
            e = tk.Entry(opt, textvariable=v, width=8)
            e.pack(side="left")
            e.bind("<Return>", plot)
        tk.Label(opt, text="f máx:").pack(side="left", padx=(8, 2))
        e = tk.Entry(opt, textvariable=vf2, width=8)
        e.pack(side="left")
        e.bind("<Return>", plot)
        tk.Label(opt, text="Hz").pack(side="left", padx=(2, 8))
        tk.Checkbutton(opt, text="Escalón", variable=vstep, command=plot).pack(side="left")
        tk.Button(opt, text="Graficar", command=plot).pack(side="left", padx=6)
        bex = tk.Button(opt, text="Ejemplos ▾", command=popup)
        bex.pack(side="left", padx=2)
        pf.pack(side="left", padx=8)
        eH.bind("<Return>", plot)
        vH.trace_add("write", lambda *_: later())
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        self.finish(w)
        self.skins[-1] = (w, plot)
        plot()

    def busy_key(self, ks):
        if getattr(self, "busy", False):
            if ks == "Escape":
                self._cancel = True
            return True
        return False

    def compute(self, fn, secs=8.0):
        """Calcula sin congelar la ventana: Esc cancela de verdad y pasados `secs` se corta solo."""
        self.busy, self._cancel = True, False
        shown = [False]

        def tick(dt):
            if dt > 0.35 and not shown[0]:
                shown[0] = True
                self.hint.configure(text="Calculando… (Esc cancela)")
            try:
                self.root.update()
            except Exception:
                pass
            return self._cancel
        try:
            return run_cancelable(fn, secs, tick)
        finally:
            self.busy = False
            if shown[0]:
                self.hint.configure(text=HINT0)

    # ------------------------------------------------------------ autocompletado
    def ac_hide(self):
        a = getattr(self, "_ac", None)
        if a is not None:
            try:
                a["top"].destroy()
            except Exception:
                pass
        self._ac = None

    def ac_prefix(self):
        r, i = self.ed.row, self.ed.i
        k = i
        while k > 0 and isinstance(r.items[k - 1], str) and r.items[k - 1].isalpha():
            k -= 1
        return k, "".join(r.items[k:i])

    def ac_update(self):
        if getattr(self, "busy", False) or self.err or self.fresh:
            return self.ac_hide()
        k, pre_ = self.ac_prefix()
        if len(pre_) < 2:
            return self.ac_hide()
        uv = globals().get("UVARS", set())
        names = sorted({n for n in list(NAMES) + sorted(uv) if n.lower().startswith(pre_.lower()) and n != pre_ and n != "Abs"}, key=lambda n: (len(n), n))[:7]
        pos = self.view.pos.get((id(self.ed.row), self.ed.i))
        if not names or not pos:
            return self.ac_hide()
        t = self.th
        a = getattr(self, "_ac", None)
        if a is None:
            top = tk.Toplevel(self.root)
            top.overrideredirect(True)
            try:
                top.attributes("-topmost", True)
            except Exception:
                pass
            lb = tk.Listbox(top, font=("Courier", 11), activestyle="none", bg=t["disp"], fg=t["fg"], selectbackground=t["op"], selectforeground=t["opfg"],
                            highlightthickness=1, highlightbackground=t["mute"], relief="flat", exportselection=False)
            lb.pack()
            lb.bind("<ButtonRelease-1>", lambda e: (self.ac_set(lb.nearest(e.y)), self.ac_accept()))
            a = self._ac = dict(top=top, lb=lb, names=[], sel=0)
            self.root.after(1, self.root.focus_force)
        a["names"], a["sel"] = names, 0
        lb = a["lb"]
        lb.delete(0, "end")
        for n in names:
            d = FDOC.get(n, "") if n in FDOC else ("variable" if n in uv else "")
            lb.insert("end", f"{n:<10} {d[:46]}")
        lb.configure(height=len(names), width=max(len(lb.get(i)) for i in range(len(names))))
        lb.selection_clear(0, "end")
        lb.selection_set(0)
        x = self.cv.winfo_rootx() + pos[0] + self.view.off
        y = self.cv.winfo_rooty() + pos[1] + pos[3] + 6
        a["top"].geometry(f"+{int(x)}+{int(y)}")

    def ac_set(self, i):
        a = getattr(self, "_ac", None)
        if a:
            a["sel"] = max(0, min(len(a["names"]) - 1, i))
            a["lb"].selection_clear(0, "end")
            a["lb"].selection_set(a["sel"])
            a["lb"].see(a["sel"])

    def ac_key(self, ks):
        a = getattr(self, "_ac", None)
        if not a:
            return False
        if ks in ("Up", "Down"):
            self.ac_set(a["sel"] + (1 if ks == "Down" else -1))
            return True
        if ks == "Tab":
            self.ac_accept()
            return True
        if ks == "Escape":
            self.ac_hide()
            return True
        return False

    def ac_accept(self):
        a = getattr(self, "_ac", None)
        if not a:
            return
        name = a["names"][a["sel"]]
        k, _ = self.ac_prefix()
        ed = self.ed
        self.push_undo()
        del ed.row.items[k:ed.i]
        ed.i = k
        if name in globals().get("UVARS", set()):
            for ch in name:
                ed.put(ch)
        else:
            ed.named(name)
        self.ac_hide()
        self.draw()
        self.root.focus_force()

    # ------------------------------------------------------------ copiar en más formatos
    def copy_as(self, kind):
        v = self.info_value()
        try:
            x = float(sp.N(v)) if v is not None else None
        except Exception:
            x = None
        if x is None or not math.isfinite(x):
            self.toast("No hay un resultado numérico para copiar")
            return
        s = f"{x:.15g}"
        lit = lambda t: t if any(c in t for c in ".eE") else t + ".0"
        out = {"py": repr(x), "c": lit(s), "cf": lit(f"{x:.9g}") + "f", "excel": s.replace(".", ",")}[kind]
        self.copy_text(out, "Copiado")

    def change_data_dir(self):
        from tkinter import filedialog, messagebox
        d = filedialog.askdirectory(parent=self.root, title="Carpeta para los datos de Arithmos (historial, variables, ajustes)")
        if not d:
            return
        try:
            for n in ("config.json", "data.json"):
                src = os.path.join(os.path.dirname(CFG_FILE), n)
                if os.path.exists(src) and not os.path.exists(os.path.join(d, n)):
                    shutil.copy2(src, os.path.join(d, n))
            root = arithmos_root()[1]
            os.makedirs(root, exist_ok=True)
            with open(os.path.join(root, "ubicacion.txt"), "w", encoding="utf-8") as f:
                f.write(d)
            messagebox.showinfo("Arithmos", f"Listo. Se usará la carpeta:\n{d}\n\nCerrá y volvé a abrir Arithmos para que tome el cambio.", parent=self.root)
        except Exception as ex:
            messagebox.showerror("Arithmos", f"No pude cambiar la carpeta: {ex}", parent=self.root)

    def open_dft(self):
        w = self.win("Espectro DFT / FFT", "1120x840")
        w.columnconfigure(0, weight=1)
        w.rowconfigure(3, weight=1)
        saved = (getattr(self, "ui", None) or {}).get("dft") or {}
        vexpr = tk.StringVar(value=saved.get("expr", "sin(2*pi*50*t)+0.5*sin(2*pi*120.5*t)+0.1*sin(2*pi*150*t)"))
        vfs, vn = tk.StringVar(value=saved.get("fs", "1k")), tk.StringVar(value=saved.get("n", "1000"))
        vwin, vpad = tk.StringVar(value=saved.get("win", "Hann")), tk.StringVar(value=str(saved.get("pad", "4")))
        vdc, vdb = tk.BooleanVar(value=bool(saved.get("dc", False))), tk.BooleanVar(value=bool(saved.get("db", False)))
        vmode = tk.StringVar(value=saved.get("mode", "Expresión"))
        ST = dict(job=None)
        top = tk.Frame(w)
        top.grid(row=0, column=0, sticky="we", padx=8, pady=(8, 2))
        top.columnconfigure(1, weight=1)
        tk.Label(top, text="x(t) =").grid(row=0, column=0)
        eE = tk.Entry(top, textvariable=vexpr, font=("Courier", 12))
        eE.grid(row=0, column=1, sticky="we", padx=4)
        tk.Label(top, text="datos:").grid(row=1, column=0, sticky="n")
        tdat = tk.Text(top, height=2, font=("Courier", 10))
        tdat.grid(row=1, column=1, sticky="we", padx=4, pady=(2, 0))
        tdat.insert("1.0", saved.get("data", ""))
        opt = tk.Frame(w)
        opt.grid(row=1, column=0, sticky="we", padx=8, pady=2)
        fig = Figure(figsize=(9, 5.6), dpi=100)
        cv = FigureCanvasTkAgg(fig, master=w)
        cv.get_tk_widget().grid(row=3, column=0, sticky="nsew", padx=8)
        tb = NavigationToolbar2Tk(cv, w, pack_toolbar=False)
        tb._keep = True
        tb.grid(row=4, column=0, sticky="we", padx=8)
        notes = tk.Text(w, height=8, font=("Courier", 10), wrap="word", state="disabled")
        notes.grid(row=5, column=0, sticky="we", padx=8, pady=(2, 8))
        tk.Label(w, text="Con «datos» (muestras separadas por coma o espacio) se ignora la expresión. t y n son el tiempo y el índice de muestra; ruido(t) agrega ruido blanco; para tramos usá Heaviside(t-0.5).",
                 anchor="w", font=("Helvetica", 9)).grid(row=2, column=0, sticky="we", padx=10)

        def num(txt, d):
            try:
                t_ = rkm_text(_pre_in(txt.strip()))
                return float(sp.N(parse_expr(t_ + ")" * max(0, t_.count("(") - t_.count(")")), local_dict=make_env(False, {}, 0), transformations=TRANS)))
            except Exception:
                return d

        def say(lines, err=False):
            notes.configure(state="normal", fg=self.th["err"] if err else self.th["fg"])
            notes.delete("1.0", "end")
            notes.insert("end", "\n".join(lines))
            notes.configure(state="disabled")

        def remember():
            self.ui["dft"] = dict(expr=vexpr.get(), fs=vfs.get(), n=vn.get(), win=vwin.get(), pad=vpad.get(), dc=bool(vdc.get()), db=bool(vdb.get()),
                                  mode=vmode.get(), data=tdat.get("1.0", "end").strip())

        def signal():
            fs = max(num(vfs.get(), 1000.0), 1e-9)
            data = tdat.get("1.0", "end").strip()
            if data:
                xs = np.array([float(sp.N(parse_expr(rkm_text(_pre_in(p)), local_dict=make_env(False, {}, 0), transformations=TRANS))) for p in re.split(r"[;\s]+" if DEC["comma"] else r"[;,\s]+", data) if p])
                if xs.size < 4:
                    raise ValueError("Hacen falta al menos 4 muestras.")
                return xs, fs, "datos"
            n = int(max(8, min(num(vn.get(), 1000), 131072)))
            t_ = rkm_text(_pre_in(vexpr.get()))
            t_ += ")" * max(0, t_.count("(") - t_.count(")"))
            env = make_env(False, self.mem, self.ans)
            env["fs"] = fs
            env["ruido"] = sp.Function("ruido")
            e = parse_expr(t_, local_dict=env, transformations=TRANS)
            T_, N_ = sp.Symbol("t"), sp.Symbol("n")
            extra = sorted(str(s_) for s_ in e.free_symbols if s_ not in (T_, N_))
            if extra:
                raise ValueError("hay símbolos sin valor: " + ", ".join(extra) + " (usá t, n o fs)")
            rng = np.random.default_rng(7)
            fn = sp.lambdify((T_, N_), e, modules=[{"ruido": lambda a: rng.standard_normal(np.shape(a))}, "numpy"])
            idx = np.arange(n, dtype=float)
            with np.errstate(all="ignore"):
                y = np.broadcast_to(np.asarray(fn(idx / fs, idx), dtype=complex), (n,))
            xs = np.where(np.abs(y.imag) < 1e-9 * (1 + np.abs(y.real)), y.real, np.nan).astype(float)
            if not np.isfinite(xs).all():
                raise ValueError("la señal tiene valores no reales o infinitos")
            return xs, fs, "expresión"

        def plot(*_):
            ST["job"] = None
            if not w.winfo_exists():
                return
            t = self.th
            try:
                xs, fs, origen = signal()
                r = dft_analyze(xs, fs, vwin.get(), int(num(vpad.get(), 4)), vdc.get())
            except Exception as ex:
                say([f"No pude calcular: {str(ex)[:90]}"], True)
                return
            remember()
            fig.clear()
            fig.patch.set_facecolor(t["bg"])
            gs = fig.add_gridspec(2, 1, hspace=0.35)
            a1, a2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
            for ax in (a1, a2):
                ax.set_facecolor(t["disp"])
                ax.tick_params(colors=t["fg"], labelcolor=t["fg"], labelsize=9)
                for s_ in ax.spines.values():
                    s_.set_color(t["mute"])
                ax.grid(True, color=t["mute"], alpha=0.3)
            m = min(xs.size, max(40, int(fs * 8 / max(1.0, (r["peaks"][0][0] if r["peaks"] else fs / 20)))))
            tt = np.arange(m) / fs
            a1.plot(tt, xs[:m], color="#4cc9f0", lw=1.6)
            a1.set_xlabel("tiempo (s)", color=t["fg"])
            a1.set_ylabel("x", color=t["fg"])
            amp = r["amp"]
            yv = 20 * np.log10(np.maximum(amp, 1e-9)) if vdb.get() else amp
            a2.plot(r["f"], yv, color="#ff9f0a", lw=1.4)
            for pf, pa in r["peaks"][:8]:
                py = 20 * math.log10(max(pa, 1e-9)) if vdb.get() else pa
                a2.plot([pf], [py], "o", ms=5, mfc="#ff453a", mec=t["fg"], zorder=5)
                a2.annotate(f"{pf:.4g} Hz", (pf, py), textcoords="offset points", xytext=(4, 6), fontsize=8, color=t["fg"])
            a2.set_xlabel("frecuencia (Hz)", color=t["fg"])
            a2.set_ylabel("amplitud (dB)" if vdb.get() else "amplitud pico", color=t["fg"])
            if vdb.get():
                a2.set_ylim(max(-140, float(np.min(yv)) if np.isfinite(yv).all() else -140), (float(np.max(yv)) + 6))
            lines = [f"N = {r['n']} muestras ({origen}) · fs = {eng(fs, 'Hz')} · ventana {vwin.get()} · zero-padding ×{int(num(vpad.get(), 4))} · "
                     f"resolución real fs/N = {eng(fs / r['n'], 'Hz')} (el zero-padding interpola, no mejora la resolución)",
                     f"DC = {r['dc']:.5g} · valor RMS = {r['rms']:.5g}"]
            for pf, pa in r["peaks"][:8]:
                lines.append(f"Pico: {pf:.5g} Hz   amplitud {pa:.5g}   ({20 * math.log10(max(pa, 1e-12)):.1f} dB)")
            if r["thd"] is not None and r["peaks"]:
                lines.append(f"THD (armónicos 2 a 10 de {r['peaks'][0][0]:.5g} Hz) = {r['thd'] * 100:.2f} %  ({20 * math.log10(max(r['thd'], 1e-12)):.1f} dB)")
            if r["floor"] is not None and r["peaks"]:
                if r["floor"] < 1e-7 * r["peaks"][0][1]:
                    lines.append("Piso de ruido: prácticamente nulo (señal sintética sin ruido)")
                else:
                    lines.append(f"Piso de ruido (mediana) ≈ {20 * math.log10(r['floor']):.1f} dB · relación pico/piso ≈ {20 * math.log10(r['peaks'][0][1] / r['floor']):.1f} dB")
            if vwin.get().startswith("Rect") and len(r["peaks"]) > 2 and r["peaks"][2][1] > 0.05 * r["peaks"][0][1]:
                lines.append("Ventana rectangular: si una frecuencia no cae justo en un bin aparece fuga espectral (picos falsos al costado). Probá Hann o Flat-top.")
            if vwin.get().startswith("Flat"):
                lines.append("Flat-top: la amplitud sale exacta, pero la frecuencia se estima con menos precisión (el pico es chato). Para frecuencias usá Hann.")
            say(lines)
            cv.draw_idle()

        def later(*_):
            if ST["job"]:
                w.after_cancel(ST["job"])
            ST["job"] = w.after(500, plot)

        def example(ex):
            e_, fs_, n_, win_ = ex
            vexpr.set(e_)
            vfs.set(fs_)
            vn.set(n_)
            vwin.set(win_)
            tdat.delete("1.0", "end")
            plot()

        def popup():
            t = self.th
            m = tk.Menu(w, tearoff=0, bg=t["disp"], fg=t["fg"], activebackground=t["op"], activeforeground=t["opfg"])
            for nm, ex in (("Seno de 50 Hz", ("sin(2*pi*50*t)", "1k", "1000", "Hann")),
                           ("Tres tonos con THD", ("sin(2*pi*50*t)+0.5*sin(2*pi*120.5*t)+0.1*sin(2*pi*150*t)", "1k", "1000", "Hann")),
                           ("Cuadrada de 50 Hz (armónicos impares)", ("sign(sin(2*pi*50*t+0.1))", "2k", "2000", "Hann")),
                           ("Diente de sierra de 50 Hz", ("2*(50*t-floor(50*t+0.5))", "2k", "2000", "Hann")),
                           ("Fuga espectral: 50,5 Hz sin ventana", ("sin(2*pi*50.5*t)", "1k", "1000", "Rectangular")),
                           ("Seno con ruido", ("sin(2*pi*100*t)+0.05*ruido(t)", "1k", "2000", "Hann")),
                           ("AM: portadora de 200 Hz modulada a 20 Hz", ("(1+0.5*sin(2*pi*20*t))*sin(2*pi*200*t)", "2k", "4000", "Hann")),
                           ("Audio: La4 (440 Hz) con armónicos", ("sin(2*pi*440*t)+0.5*sin(2*pi*880*t)+0.25*sin(2*pi*1320*t)", "8k", "4096", "Hann"))):
                m.add_command(label=nm, command=lambda ex=ex: example(ex))
            m.tk_popup(bex.winfo_rootx(), bex.winfo_rooty() + bex.winfo_height())

        def close():
            remember()
            self.save_data()
            w.destroy()
        tk.Label(opt, text="fs:").pack(side="left", padx=(2, 2))
        for v, wd in ((vfs, 8),):
            e = tk.Entry(opt, textvariable=v, width=wd)
            e.pack(side="left")
            e.bind("<Return>", plot)
        tk.Label(opt, text="Hz   N:").pack(side="left", padx=(2, 2))
        e = tk.Entry(opt, textvariable=vn, width=7)
        e.pack(side="left")
        e.bind("<Return>", plot)
        tk.Label(opt, text="  Ventana:").pack(side="left")
        cb = ttk.Combobox(opt, textvariable=vwin, values=DFT_WINDOWS, state="readonly", width=11)
        cb.pack(side="left", padx=3)
        cb.bind("<<ComboboxSelected>>", plot)
        tk.Label(opt, text="  Zero-padding ×").pack(side="left")
        cb2 = ttk.Combobox(opt, textvariable=vpad, values=["1", "2", "4", "8", "16"], state="readonly", width=3)
        cb2.pack(side="left", padx=3)
        cb2.bind("<<ComboboxSelected>>", plot)
        tk.Checkbutton(opt, text="Quitar DC", variable=vdc, command=plot).pack(side="left", padx=4)
        tk.Checkbutton(opt, text="dB", variable=vdb, command=plot).pack(side="left", padx=4)
        tk.Button(opt, text="Calcular", command=plot).pack(side="left", padx=6)
        bex = tk.Button(opt, text="Ejemplos ▾", command=popup)
        bex.pack(side="left", padx=2)
        eE.bind("<Return>", plot)
        vexpr.trace_add("write", later)
        tdat.bind("<KeyRelease>", later)
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", lambda e: close())
        self.finish(w)
        self.skins[-1] = (w, plot)
        plot()

    def term_del(self, d):
        if getattr(self, "busy", False):
            return
        if self.err or self.fresh:
            if d < 0:
                self.run("DEL")
            return
        try:
            self.push_undo()
        except TypeError:
            pass
        self.ed.del_term(d)

    def sto_menu(self):
        """Tecla STO: menú con las variables (A–F, M y las tuyas, como r1) y «Nueva variable…»."""
        t = self.th
        m = tk.Menu(self.root, tearoff=0, bg=t["disp"], fg=t["fg"], activebackground=t["op"], activeforeground=t["opfg"], font=("Courier", 11))

        def show(v):
            try:
                return str(sp.N(v, 6)) if isinstance(v, sp.Basic) and not v.free_symbols else str(v)
            except Exception:
                return "?"
        for n in list(VARS) + sorted(UVARS):
            m.add_command(label=f"{n:<8} = {show(self.mem.get(n, 0))}"[:44], command=lambda n=n: self.sto_to(n))
        m.add_separator()
        m.add_command(label="Nueva variable…", command=self.sto_new)
        try:
            m.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            m.grab_release()

    def sto_to(self, name):
        if not self.ed.root.items:
            self.run("T:Ans")
        self.run("T:→")
        for ch in name:
            self.run("T:" + ch)
        self.draw()

    def sto_new(self):
        from tkinter import simpledialog
        n = simpledialog.askstring("Nueva variable", "Nombre (letras y números, mínimo 2 caracteres; ej: r1, vout):", parent=self.root)
        n = (n or "").strip()
        if not n:
            return
        if n in VARS or valid_uvar(n):
            self.sto_to(n)
        else:
            self.toast("Nombre no válido (mínimo 2 letras/números; no puede ser pi, Ans…)")

    def sto_prompt(self):
        """Ctrl+S: guarda el resultado en la variable que escribas (A–F, M o cualquier nombre: r1, c4, vout…)."""
        if getattr(self, "busy", False):
            return
        if self.ed.root.items and not self.fresh and not self.err:
            self.equals()                              # si hay algo escrito sin calcular, primero se calcula
        if self.err or self.last is None:
            self.toast("No hay nada para guardar: calculá algo primero")
            return
        val = self.ans
        t = self.th
        try:
            vtxt = str(sp.N(val, 8)) if isinstance(val, sp.Basic) and not val.free_symbols else str(val)
        except Exception:
            vtxt = str(val)
        w = self.win("Guardar en variable", "380x300")
        w.columnconfigure(0, weight=1)
        w.rowconfigure(2, weight=1)
        tk.Label(w, text=f"Guardar  {vtxt[:40]}  en:", anchor="w", font=("Helvetica", 11, "bold")).grid(row=0, column=0, sticky="we", padx=10, pady=(10, 2))
        vn = tk.StringVar()
        e = tk.Entry(w, textvariable=vn, font=("Courier", 14))
        e.grid(row=1, column=0, sticky="we", padx=10)
        lb = tk.Listbox(w, font=("Courier", 11), activestyle="none", exportselection=False, bg=t["disp"], fg=t["fg"], selectbackground=t["op"],
                        selectforeground=t["opfg"], highlightthickness=1, highlightbackground=t["mute"], relief="flat")
        lb.grid(row=2, column=0, sticky="nsew", padx=10, pady=6)
        msg = tk.Label(w, text="Enter guarda · Esc cancela · ↑ ↓ elige · Tab completa", anchor="w", font=("Helvetica", 9))
        msg.grid(row=3, column=0, sticky="we", padx=10, pady=(0, 8))
        ST = dict(names=[])

        def show(v):
            try:
                return str(sp.N(v, 6)) if isinstance(v, sp.Basic) and not v.free_symbols else str(v)
            except Exception:
                return "?"

        def fill(*_):
            q = vn.get().strip().lower()
            ST["names"] = [n for n in list(VARS) + sorted(UVARS) if n.lower().startswith(q)]
            lb.delete(0, "end")
            for n in ST["names"]:
                lb.insert("end", f"{n:<8} = {show(self.mem.get(n, 0))}"[:44])
            if not ST["names"]:
                lb.insert("end", "(variable nueva)")
            else:
                lb.selection_set(0)
            msg.configure(text="Enter guarda · Esc cancela · ↑ ↓ elige · Tab completa", fg=t["fg"])

        def move(d):
            if not ST["names"]:
                return "break"
            cur = (lb.curselection() or (0,))[0]
            nxt = max(0, min(len(ST["names"]) - 1, cur + d))
            lb.selection_clear(0, "end")
            lb.selection_set(nxt)
            lb.see(nxt)
            return "break"

        def complete(_=None):
            sel = lb.curselection()
            if ST["names"] and sel:
                vn.set(ST["names"][sel[0]])
                e.icursor("end")
                fill()
            return "break"

        def accept(_=None):
            n = vn.get().strip()
            if not n:
                sel = lb.curselection()
                n = ST["names"][sel[0]] if ST["names"] and sel else ""
            if len(n) == 1 and n.upper() in VARS:
                n = n.upper()
            if n not in VARS and not valid_uvar(n):
                msg.configure(text="Nombre no válido: letras y números, mínimo 2 caracteres (r1, c4, vout)", fg=t["err"])
                return "break"
            self.mem[n] = val
            if n not in VARS:
                UVARS.add(n)
            self.save_data()
            w.destroy()
            self.toast(f"{n} = {vtxt[:30]}")
            self.draw()
            return "break"
        vn.trace_add("write", fill)
        e.bind("<Down>", lambda ev: move(1))
        e.bind("<Up>", lambda ev: move(-1))
        e.bind("<Tab>", complete)
        e.bind("<Return>", accept)
        e.bind("<KP_Enter>", accept)
        lb.bind("<Double-Button-1>", lambda ev: (complete(), accept()))
        w.bind("<Escape>", lambda ev: w.destroy())
        fill()
        self.finish(w)
        e.focus_force()

    def term_move(self, d):
        if getattr(self, "busy", False) or self.err:
            return
        self.fresh = False
        self.ed.jump_term(d)

    def open_settings(self, tab=None):
        w = self.win("Configuración", "600x560")
        nb = ttk.Notebook(w)
        nb.pack(fill="both", expand=True, padx=8, pady=8)

        def tab(title):
            f = tk.Frame(nb)
            nb.add(f, text=title)
            f.columnconfigure(1, weight=1)
            f._r = 0
            return f

        def add(f, key, label, kind, opts=None, lo=0, hi=0):
            r_ = f._r
            f._r += 1
            tk.Label(f, text=label, anchor="w").grid(row=r_, column=0, sticky="w", padx=10, pady=6)
            cur = self.set[key]
            if kind == "bool":
                v = tk.BooleanVar(value=cur)
                tk.Checkbutton(f, variable=v, command=lambda: self.cfg(key, v.get())).grid(row=r_, column=1, sticky="w")
            elif kind == "choice":
                v = tk.StringVar(value=str(cur))
                cb = ttk.Combobox(f, textvariable=v, values=opts, state="readonly", width=18)
                cb.grid(row=r_, column=1, sticky="w")
                cb.bind("<<ComboboxSelected>>", lambda e: self.cfg(key, v.get()))
            else:
                v = tk.IntVar(value=cur)
                tk.Scale(f, from_=lo, to=hi, orient="horizontal", variable=v, length=260,
                         command=lambda s: self.cfg(key, int(float(s)))).grid(row=r_, column=1, sticky="w")
        f = tab("Resultado")
        add(f, "res_digits", "Cifras significativas", "num", lo=4, hi=15)
        add(f, "res_mode", "Mostrar primero", "choice", ["Exacto", "Decimal"])
        add(f, "out_fmt", "Formato de salida", "choice", OUT_FMTS)
        add(f, "thou", "Separador de miles", "choice", ["Ninguno", "Espacio"])
        add(f, "calc_fmt", "Formato en las calculadoras", "choice", OUT_FMTS)
        add(f, "decsep", "Separador decimal (entrada y resultado)", "choice", [".", ","])
        add(f, "argsep", "Separador de argumentos (con coma decimal siempre es «;»)", "choice", [",", ";"])
        add(f, "res_size", "Tamaño del resultado (%)", "num", lo=60, hi=170)
        add(f, "res_align", "Alineación", "choice", ["Derecha", "Izquierda"])
        f = tab("Entrada y cursor")
        add(f, "disp_scale", "Tamaño de la expresión (%)", "num", lo=60, hi=170)
        add(f, "cursor_blink", "Cursor titilante", "bool")
        add(f, "cursor_ms", "Velocidad del titileo (ms)", "num", lo=200, hi=1500)
        add(f, "cursor_w", "Grosor del cursor", "num", lo=1, hi=6)
        add(f, "auto_exit_pow", "Salir del exponente al escribir + − × ÷", "bool")
        add(f, "paren_mode", "Paréntesis", "choice", ["Libre", "Estructurado"])
        add(f, "paren_auto", "Cerrar paréntesis automáticamente (modo Libre)", "bool")
        f = tab("Teclado")
        add(f, "key_gap", "Separación entre teclas (%)", "num", lo=0, hi=15)
        add(f, "key_radius", "Redondeo de las esquinas (%)", "num", lo=0, hi=50)
        add(f, "key_font", "Tamaño de letra de las teclas (%)", "num", lo=70, hi=150)
        add(f, "show_shift", "Mostrar la función SHIFT en las teclas", "bool")
        add(f, "hover", "Resaltar la tecla bajo el mouse", "bool")
        f = tab("Ventana")
        add(f, "disp_h", "Altura de la pantalla (0 = automática)", "num", lo=0, hi=320)
        add(f, "opacity", "Opacidad de la ventana (%)", "num", lo=40, hi=100)
        add(f, "topmost", "Siempre visible", "bool")
        add(f, "show_status", "Mostrar la barra de estado", "bool")
        add(f, "deg", "Modo angular actual en grados (DEG)", "bool")
        f = tab("Información")
        add(f, "info_mode", "Dónde se muestra el panel", "choice", ["Lateral", "Reemplaza el teclado"])
        add(f, "info_auto", "Abrir el panel solo al calcular", "bool")
        add(f, "info_digits", "Cifras decimales a mostrar", "num", lo=15, hi=200)
        add(f, "info_range", "Gráfico: rango de las variables (±)", "num", lo=2, hi=100)
        tk.Label(f, text="Secciones visibles:", anchor="w", font=("Helvetica", 10, "bold")).grid(row=f._r, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 2))
        f._r += 1
        for k_, t_ in INFO_SECS:
            v_ = tk.BooleanVar(value=self.set["info_sections"].get(k_, True))
            tk.Checkbutton(f, text=t_, variable=v_, command=lambda k_=k_, v_=v_: self.info_toggle_sec(k_, v_.get())).grid(row=f._r, column=0, columnspan=2, sticky="w", padx=22)
            f._r += 1
        f = tab("Datos")
        tk.Label(f, text=f"Carpeta de datos:\n{os.path.dirname(CFG_FILE)}", justify="left", anchor="w").grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=10)
        for r_, (lab, cmd) in enumerate((("Borrar historial", self.clear_hist),
                                        ("Poner variables a cero", lambda: (self.mem.update({v: sp.Integer(0) for v in VARS}), self.save_data())),
                                        ("Cambiar carpeta de datos…", self.change_data_dir),
                                        ("Formatear TODO (borra lo guardado)", self.format_all)), start=1):
            tk.Button(f, text=lab, command=cmd).grid(row=r_, column=0, sticky="w", padx=10, pady=6)
        self.finish(w)
        if tab:
            for i_ in range(nb.index("end")):
                if nb.tab(i_, "text") == tab:
                    nb.select(i_)

    def info_expr(self):
        v = self.info_value()
        return str(v) if isinstance(v, sp.Basic) and v.free_symbols else None

    def graph_seed(self):
        s = self.info_expr()
        if s:
            return s
        try:
            t = row_str(self.ed.root)
            return t if "x" in t else "x^2"
        except Exception:
            return "x^2"

    def open_graph(self, expr=None):
        g = getattr(self, "_gw", None)
        if g and g["w"].winfo_exists():
            g["w"].deiconify()
            g["w"].lift()
            if expr:
                g["set"](expr)
            return
        import matplotlib.colors as mcolors
        from matplotlib.lines import Line2D
        w = self.win("Gráficos", "1120x820")
        w.columnconfigure(0, weight=1)
        w.rowconfigure(4, weight=1)
        ST = dict(items=[], pv={}, psl={}, ax=None, cax=None, art=[], job=None, pjob=None, quiet=False, yauto=True, is3d=False,
                  surf=False, dcache={}, err=[], pan=None, ys=[], lastlim=None, home=("-10", "10"), was_surf=False, wz=None, wjob=None, box=None)
        self._gw = dict(w=w)
        saved = (getattr(self, "ui", None) or {}).get("graph") or {}
        vxa, vxb, vya, vyb = (tk.StringVar(value=v) for v in ("-10", "10", "", ""))
        vdeg, vbase, vpr = tk.BooleanVar(value=bool(self.deg)), tk.StringVar(value="f1"), tk.StringVar(value="10")
        O = {k: tk.BooleanVar(value=d) for k, d in (("grid", True), ("equal", False), ("logy", False), ("roots", True), ("ext", False),
                                                    ("inter", False), ("d3", False), ("d1", False), ("d2", False), ("int", False))}
        rows, rwid = [], []
        rows_fr = tk.Frame(w)
        rows_fr.grid(row=0, column=0, sticky="we", padx=8, pady=(8, 2))
        rows_fr.columnconfigure(3, weight=1)
        opt1, opt2, pfr = tk.Frame(w), tk.Frame(w), tk.Frame(w)
        opt1.grid(row=1, column=0, sticky="we", padx=8, pady=2)
        opt2.grid(row=2, column=0, sticky="we", padx=8, pady=2)
        pfr.grid(row=3, column=0, sticky="we", padx=8, pady=2)
        pfr.grid_remove()
        fig = Figure(figsize=(8, 5), dpi=100)
        cv = FigureCanvasTkAgg(fig, master=w)
        tw = cv.get_tk_widget()
        tw.grid(row=4, column=0, sticky="nsew", padx=8)

        class _NoTB:
            mode = ""

            def update(self):
                pass
        tb = _NoTB()
        vtool = tk.StringVar(value="pan")
        tbar_outer = tk.Frame(w)
        tbar_outer.grid(row=5, column=0, sticky="we", padx=8)
        tbar, cbar, cbar2 = tk.Frame(tbar_outer), tk.Frame(tbar_outer), tk.Frame(tbar_outer)
        tbar.pack(fill="x")
        cbar.pack(fill="x", pady=(3, 0))
        cbar2.pack(fill="x")
        bot = tk.Frame(w)
        bot.grid(row=6, column=0, sticky="we", padx=8, pady=(2, 8))
        bot.columnconfigure(0, weight=1)
        lbl_cur = tk.Label(bot, anchor="w", text="Rueda: zoom · Shift+rueda: solo x · Ctrl+rueda: solo y · arrastrar: mover · clic derecho+arrastrar: zoom caja · doble clic: inicio",
                           font=("Courier", 9))
        lbl_cur.grid(row=0, column=0, sticky="we")
        lbl_err = tk.Label(bot, anchor="w", text="", font=("Helvetica", 9, "bold"))
        lbl_err.grid(row=1, column=0, sticky="we")
        notes = tk.Text(bot, height=5, font=("Courier", 10), wrap="word", state="disabled")
        notes.grid(row=2, column=0, sticky="we")

        def num(txt, default):
            try:
                v = float(sp.N(evalf(txt)))
                return v if math.isfinite(v) else default
            except Exception:
                return default

        def evalf(txt):
            t = _pre_in(txt)
            t += ")" * max(0, t.count("(") - t.count(")"))
            return parse_expr(t, local_dict=make_env(vdeg.get(), self.mem, self.ans), transformations=TRANS)

        def vals(it):
            return [ST["pv"][str(p)].get() for p in it["syms"]]

        def callf(it):
            return lambda a: g_eval(it["fn"], (a,), vals(it))

        def set_notes(lines):
            notes.configure(state="normal")
            notes.delete("1.0", "end")
            notes.insert("end", "\n".join(lines) if lines else "Puntos notables: activá Raíces, Extremos o Intersecciones para verlos acá.")
            notes.configure(state="disabled")

        def sync_entries():
            ax = ST["ax"]
            if ax is None or ST["is3d"]:
                return
            xa, xb = ax.get_xlim()
            vxa.set(f"{xa:.6g}")
            vxb.set(f"{xb:.6g}")
            if ST["yauto"]:
                vya.set("")
                vyb.set("")
            else:
                ya, yb = ax.get_ylim()
                vya.set(f"{ya:.6g}")
                vyb.set(f"{yb:.6g}")

        # ------------------------------------------------------------ dibujo
        def style(ax, t):
            ax.set_facecolor(t["disp"])
            ax.tick_params(colors=t["fg"], labelcolor=t["fg"], labelsize=9)
            for s_ in ax.spines.values():
                s_.set_color(t["mute"])
            ax.grid(O["grid"].get(), color=t["mute"], alpha=0.3)

        def fit_y():
            ax = ST["ax"]
            if ax is None or ST["is3d"] or not ST["ys"]:
                return
            lo, hi = g_fit(ST["ys"], O["logy"].get())
            ST["quiet"] = True
            ax.set_ylim(lo, hi)
            ST["quiet"] = False

        def paint():
            ST["pjob"] = None
            ax = ST["ax"]
            if ax is None or ST["is3d"] or not w.winfo_exists():
                return
            for a in ST["art"]:
                g_rm(a)
            ST["art"] = []
            t = self.th
            xa, xb = ax.get_xlim()
            ya, yb = ax.get_ylim()
            ST["lastlim"] = (xa, xb, ya, yb)
            fxs = [i for i in ST["items"] if i["kind"] == "fx"]
            surfs = [i for i in ST["items"] if i["kind"] == "surf"]
            imps = [i for i in ST["items"] if i["kind"] == "imp"]
            handles, ys, lines = [], [], []
            cax = ST["cax"]
            if cax is not None:
                cax.clear()
                cax.set_visible(False)
            if surfs or imps:
                n = 240
                XX, YY = np.meshgrid(np.linspace(xa, xb, n), np.linspace(ya, yb, n))
                for k, it in enumerate(surfs):
                    Z = g_eval(it["fn"], (XX, YY), vals(it))
                    if not np.isfinite(Z).any() or np.nanmin(Z) == np.nanmax(Z):
                        continue
                    if k == 0:
                        cs = ax.contourf(XX, YY, Z, levels=24, cmap="viridis", zorder=0)
                        if cax is not None:
                            cax.set_visible(True)
                            cb = fig.colorbar(cs, cax=cax)
                            cb.ax.tick_params(colors=t["fg"], labelsize=8)
                            cb.outline.set_edgecolor(t["mute"])
                    else:
                        cs = ax.contour(XX, YY, Z, levels=12, colors=[it["color"]], linewidths=1.0, zorder=1)
                        handles.append((Line2D([], [], color=it["color"]), it))
                    ST["art"].append(cs)
                for it in imps:
                    Z = g_eval(it["fn"], (XX, YY), vals(it))
                    if np.isfinite(Z).any() and np.nanmin(Z) <= 0 <= np.nanmax(Z):
                        ST["art"].append(ax.contour(XX, YY, Z, levels=[0], colors=[it["color"]], linewidths=2.2, zorder=3))
                        handles.append((Line2D([], [], color=it["color"], lw=2.2), it))
            xs = np.linspace(xa, xb, 3000)
            for it in fxs:
                y = g_break(g_eval(it["fn"], (xs,), vals(it)), (ya, yb))
                it["y"] = y
                ys.append(y)
                ln, = ax.plot(xs, y, color=it["color"], lw=1.9, ls=it["ls"], zorder=4)
                ST["art"].append(ln)
                handles.append((ln, it))
            sm = dict(ms=6.5, mec=t["fg"], mew=1.0, zorder=6, ls="none")
            if O["roots"].get():
                for it in fxs:
                    rs = g_roots(callf(it), xs, it["y"])
                    if rs:
                        ST["art"] += ax.plot(rs, [0] * len(rs), "o", mfc=it["color"], **sm)
                        lines.append(f"{it['name']} · raíces: x = " + ", ".join(f"{r:.6g}" for r in rs[:12]) + (" …" if len(rs) > 12 else ""))
            if O["ext"].get():
                for it in fxs:
                    ex = g_extrema(callf(it), xs, it["y"])
                    if ex:
                        ST["art"] += ax.plot([e[0] for e in ex], [e[1] for e in ex], "D", mfc=it["color"], **sm)
                        lines.append(f"{it['name']} · " + "  ".join(f"{e[2]} ({e[0]:.5g}; {e[1]:.5g})" for e in ex[:8]) + (" …" if len(ex) > 8 else ""))
            if O["inter"].get():
                for i in range(len(fxs)):
                    for j in range(i + 1, len(fxs)):
                        a_, b_ = fxs[i], fxs[j]
                        fa, fb = callf(a_), callf(b_)
                        pts = [(r, float(fa(np.array([r]))[0])) for r in g_roots(lambda a: fa(a) - fb(a), xs, a_["y"] - b_["y"], lim=15)]
                        if pts:
                            ST["art"] += ax.plot([p[0] for p in pts], [p[1] for p in pts], "s", mfc=t["fg"], **sm)
                            lines.append(f"{a_['name']} ∩ {b_['name']} · " + "  ".join(f"({p[0]:.5g}; {p[1]:.5g})" for p in pts[:8]))
            ST["ys"] = ys
            if handles:
                leg = ax.legend([h for h, _ in handles], [f"{i['name']} = {i['text'][:30]}" for _, i in handles], loc="upper right",
                                fontsize=8, facecolor=t["disp"], edgecolor=t["mute"], framealpha=0.85)
                for tx_ in leg.get_texts():
                    tx_.set_color(t["fg"])
            elif ax.get_legend():
                ax.get_legend().remove()
            set_notes(lines if (O["roots"].get() or O["ext"].get() or O["inter"].get()) else [])
            cv.draw_idle()

        def draw3d(ax, t):
            surfs = [i for i in ST["items"] if i["kind"] == "surf"]
            xa, xb = num(vxa.get(), -10), num(vxb.get(), 10)
            ya, yb = (num(vya.get(), xa), num(vyb.get(), xb)) if vya.get().strip() and vyb.get().strip() else (xa, xb)
            XX, YY = np.meshgrid(np.linspace(xa, xb, 80), np.linspace(ya, yb, 80))
            Zs = [g_eval(i["fn"], (XX, YY), vals(i)) for i in surfs]
            lo, hi = g_fit(Zs)
            for k, (it, Z) in enumerate(zip(surfs, Zs)):
                Z = np.where((Z >= lo) & (Z <= hi), Z, np.nan)
                if k == 0:
                    ax.plot_surface(XX, YY, Z, cmap="viridis", linewidth=0, antialiased=True, alpha=0.95)
                else:
                    ax.plot_surface(XX, YY, Z, color=it["color"], linewidth=0, antialiased=True, alpha=0.7)
            ax.set_zlim(lo, hi)
            ax.set_facecolor(t["disp"])
            for a_, nm in ((ax.xaxis, "x"), (ax.yaxis, "y"), (ax.zaxis, "z")):
                a_.set_pane_color(mcolors.to_rgba(t["disp"], 1.0))
                a_.label.set_color(t["fg"])
            ax.set_xlabel("x")
            ax.set_ylabel("y")
            ax.set_zlabel("z")
            ax.tick_params(colors=t["fg"], labelsize=8)
            cv.draw_idle()

        def redraw(keep=False):
            if not w.winfo_exists():
                return
            t = self.th
            old = (ST["ax"].get_xlim(), ST["ax"].get_ylim()) if (keep and ST["ax"] is not None and not ST["is3d"]) else None
            use3d = ST["surf"] and O["d3"].get()
            ST["is3d"] = use3d
            ST["quiet"] = True
            fig.clear()
            fig.patch.set_facecolor(t["bg"])
            cv.get_tk_widget().configure(bg=t["bg"])
            if use3d:
                ST["ax"], ST["cax"] = fig.add_subplot(111, projection="3d"), None
                draw3d(ST["ax"], t)
            else:
                if ST["surf"]:
                    gs = fig.add_gridspec(1, 2, width_ratios=[40, 1], wspace=0.05)
                    ST["ax"], ST["cax"] = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
                else:
                    ST["ax"], ST["cax"] = fig.add_subplot(111), None
                ax = ST["ax"]
                style(ax, t)
                if O["logy"].get():
                    ax.set_yscale("log")
                if not O["logy"].get():
                    ax.axhline(0, color=t["fg"], lw=0.8, alpha=0.7)
                ax.axvline(0, color=t["fg"], lw=0.8, alpha=0.7)
                if old:
                    xa, xb, ya, yb = old[0][0], old[0][1], old[1][0], old[1][1]
                else:
                    xa, xb = num(vxa.get(), -10), num(vxb.get(), 10)
                    if not xb > xa:
                        xa, xb = -10.0, 10.0
                    if vya.get().strip() and vyb.get().strip():
                        ya, yb = num(vya.get(), -10), num(vyb.get(), 10)
                        ST["yauto"] = not (yb > ya)
                    else:
                        ST["yauto"] = True
                        ya, yb = (xa, xb) if ST["surf"] else (-10.0, 10.0)
                    if not yb > ya:
                        ya, yb = -10.0, 10.0
                if O["logy"].get() and ya <= 0:
                    ya = 1e-3
                ax.set_xlim(xa, xb)
                ax.set_ylim(ya, yb)
                if O["equal"].get():
                    ax.set_aspect("equal", adjustable="box")
                first = next((i for i in ST["items"] if i["kind"] == "fx"), None)
                if first and len(ST["items"]) == 1:
                    tt = f"y = {ltx(first['expr'])}"
                    if len(tt) < 90 and valid_math(tt):
                        ax.set_title(f"${tt}$", color=t["fg"], fontsize=11)
                ax.callbacks.connect("xlim_changed", on_lim)
                ax.callbacks.connect("ylim_changed", on_lim)
                ST["quiet"] = False
                paint()
                if ST["yauto"] and ST["ys"]:
                    fit_y()
                    paint()
                sync_entries()
            ST["quiet"] = False
            try:
                tb.update()
            except Exception:
                pass
            lbl_err.configure(text="   ".join(ST["err"]) + ("   (3D: solo se dibujan superficies z = f(x,y))" if use3d and ST["items"] and
                                                           any(i["kind"] != "surf" for i in ST["items"]) else ""), fg=t["err"])

        def on_lim(_ax=None):
            if ST["quiet"] or ST["is3d"] or ST["pjob"]:
                return
            ST["pjob"] = w.after(35, lim_changed)

        def lim_changed():
            ST["pjob"] = None
            ax = ST["ax"]
            if ST["quiet"] or ax is None or not w.winfo_exists():
                return
            xa, xb = ax.get_xlim()
            ya, yb = ax.get_ylim()
            last = ST["lastlim"]
            if last and (abs(ya - last[2]) > 1e-12 * (1 + abs(ya)) or abs(yb - last[3]) > 1e-12 * (1 + abs(yb))):
                ST["yauto"] = False
            paint()
            if ST["yauto"] and ST["ys"]:
                fit_y()
                paint()
            sync_entries()
            remember()

        # -------------------------------------------------------- construcción
        def sync_params(names):
            for n in [n for n in ST["psl"] if n not in names]:
                ST["psl"].pop(n).destroy()
                ST["pv"].pop(n, None)
            R = abs(num(vpr.get(), 10)) or 10.0
            for n in names:
                if n in ST["psl"]:
                    continue
                val0 = float(ST.get("pp", {}).get(n, 1.0))
                ST["pv"][n] = tk.DoubleVar(value=val0)
                Rn = max(R, abs(val0) * 1.2)
                fr = tk.Frame(pfr)
                fr.pack(side="left", padx=(0, 10))
                tk.Label(fr, text=f"{n} =").pack(side="left")
                tk.Scale(fr, from_=-Rn, to=Rn, resolution=0.01, orient="horizontal", length=170, variable=ST["pv"][n],
                         command=lambda _v: paint_soon()).pack(side="left")
                ST["psl"][n] = fr
            if names:
                if not getattr(pfr, "_hasr", False):
                    tk.Label(pfr, text="rango ±").pack(side="right")
                    e = tk.Entry(pfr, textvariable=vpr, width=5)
                    e.pack(side="right", padx=4)
                    e.bind("<Return>", lambda ev: range_params())
                    pfr._hasr = True
                pfr.grid()
                self.recolor(pfr)
            else:
                pfr.grid_remove()

        def range_params():
            R = abs(num(vpr.get(), 10)) or 10.0
            for fr in ST["psl"].values():
                for c in fr.winfo_children():
                    if isinstance(c, tk.Scale):
                        c.configure(from_=-R, to=R)

        def remember():
            """Deja el estado actual en self.ui['graph'] (se guarda en data.json) para reabrir donde quedaste."""
            try:
                self.ui["graph"] = dict(rows=[[vt.get(), bool(ven.get())] for ven, vt, e, sw in rows], x=[vxa.get(), vxb.get()], y=[vya.get(), vyb.get()],
                                        opts={k: bool(v.get()) for k, v in O.items()}, base=vbase.get(), deg=bool(vdeg.get()), home=list(ST["home"]),
                                        params={n: float(v.get()) for n, v in ST["pv"].items()}, pr=vpr.get(),
                                        size=f"{w.winfo_width()}x{w.winfo_height()}", probe=probe_state())
                import time as _t
                if _t.time() - ST.get("ts", 0) > 5:
                    ST["ts"] = _t.time()
                    self.save_data()
            except Exception:
                pass

        def paint_soon():
            remember()
            if not ST["pjob"] and not ST["is3d"]:
                ST["pjob"] = w.after(15, paint)
            elif ST["is3d"] and not ST["pjob"]:
                ST["pjob"] = w.after(120, lambda: (ST.__setitem__("pjob", None), redraw(True)))

        def rebuild():
            ST["job"] = None
            if not w.winfo_exists():
                return
            items, errs = [], []
            for i, (ven, vt, e, sw) in enumerate(rows):
                t_ = vt.get().strip()
                if not t_ or not ven.get():
                    continue
                try:
                    it = g_parse(t_, evalf)
                    it.update(name=f"f{i + 1}", color=GCOL[i % len(GCOL)], ls="-", text=t_)
                    items.append(it)
                except Exception as ex:
                    errs.append(f"f{i + 1}: {'sintaxis' if isinstance(ex, (SyntaxError, TypeError)) else str(ex)[:50]}")
            for it in [i for i in items if i["name"] == vbase.get() and i["kind"] == "fx"]:
                for key, ls, mark, fn_ in (("d1", "--", "′", lambda ex: sp.diff(ex, X)), ("d2", ":", "″", lambda ex: sp.diff(ex, X, 2)),
                                           ("int", "-.", "∫", lambda ex: sp.integrate(ex, X))):
                    if not O[key].get():
                        continue
                    ck = (str(it["expr"]), key)
                    if ck not in ST["dcache"]:
                        ST["dcache"][ck] = tmo(lambda: fn_(it["expr"]), 4.0)
                    r = ST["dcache"][ck]
                    if r is None or r.has(sp.Integral):
                        errs.append(f"{it['name']}: no pude calcular {'la integral' if key == 'int' else 'la derivada'}")
                        continue
                    nm = f"∫{it['name']}" if key == "int" else it["name"] + mark
                    items.append(dict(kind="fx", expr=r, name=nm, color=it["color"], ls=ls, text=str(r).replace("**", "^")))
            good = []
            for it in items:
                try:
                    good.append(g_prepare(it))
                except Exception as ex:
                    errs.append(f"{it['name']}: {str(ex)[:50]}")
            items = good
            ST["items"], ST["err"] = items, errs
            surf = any(i["kind"] == "surf" for i in items)
            sync_params(sorted({str(s) for i in items for s in i["syms"]}))
            changed_mode = surf != ST["surf"]
            ST["surf"] = surf
            redraw(keep=not changed_mode and ST["ax"] is not None)
            remember()

        def changed(delay=0.45):
            if ST["job"]:
                w.after_cancel(ST["job"])
            ST["job"] = w.after(int(delay * 1000), rebuild)

        def add_row(text="", on=True):
            i = len(rows)
            if i >= 8:
                return
            ven, vt = tk.BooleanVar(value=on), tk.StringVar(value=text)
            sw = tk.Label(rows_fr, width=2, bg=GCOL[i % len(GCOL)])
            sw._keep = True
            sw.grid(row=i, column=0, padx=(0, 4), pady=1)
            cb_ = tk.Checkbutton(rows_fr, variable=ven, command=lambda: changed(0))
            cb_.grid(row=i, column=1)
            lab = tk.Label(rows_fr, text=f"f{i + 1}:", width=3, anchor="e")
            lab.grid(row=i, column=2)
            e = tk.Entry(rows_fr, textvariable=vt, font=("Courier", 12))
            e.grid(row=i, column=3, sticky="we", padx=4)
            e.bind("<Return>", lambda ev: changed(0))
            vt.trace_add("write", lambda *_: changed())
            x_ = tk.Label(rows_fr, text="✕", cursor="hand2", padx=4)
            x_.grid(row=i, column=4)
            x_.bind("<Button-1>", lambda ev, v=vt: on_x(ev, v))
            rows.append((ven, vt, e, sw))
            rwid.append([sw, cb_, lab, e, x_])
            self.recolor(rows_fr)

        def on_x(ev, v):
            """✕: si la fila tiene texto lo borra; si ya está vacía (o con Shift) quita la fila entera."""
            idx = next((j for j, r in enumerate(rows) if r[1] is v), None)
            if idx is None:
                return
            if v.get().strip() == "" or (ev.state & 1):
                del_row(idx)
            else:
                v.set("")

        def del_row(idx):
            if not 0 <= idx < len(rows):
                return
            if len(rows) <= 1:
                rows[0][1].set("")
                return
            for wd in rwid[idx]:
                wd.destroy()
            del rows[idx], rwid[idx]
            for j in range(idx, len(rows)):
                sw, cb_, lab, e, x_ = rwid[j]
                for wd in rwid[j]:
                    wd.grid_configure(row=j)
                sw.configure(bg=GCOL[j % len(GCOL)])
                lab.configure(text=f"f{j + 1}:")
            changed(0)

        def set_expr(s):
            rows[0][1].set(s)
            rows[0][0].set(True)
            changed(0)

        def reset_all():
            vxa.set(ST["home"][0])
            vxb.set(ST["home"][1])
            vya.set("")
            vyb.set("")
            ST["yauto"] = True
            redraw(False)

        def apply_range():
            redraw(False)

        def fit_button():
            ST["yauto"] = True
            vya.set("")
            vyb.set("")
            if ST["is3d"]:
                return
            fit_y()
            paint()
            sync_entries()

        def example(ex):
            nm, fs, xa, xb, dg, eq = ex
            for i in range(len(rows)):
                rows[i][1].set("")
            while len(rows) < len(fs):
                add_row()
            for i, f in enumerate(fs):
                rows[i][1].set(f)
                rows[i][0].set(True)
            vxa.set(xa)
            vxb.set(xb)
            ST["home"] = (xa, xb)
            vya.set("")
            vyb.set("")
            vdeg.set(dg)
            O["equal"].set(eq)
            for k in ("d1", "d2", "int", "d3"):
                O[k].set(False)
            for v in ST["pv"].values():
                v.set(1.0)
            ST["yauto"] = True
            if ST["job"]:
                w.after_cancel(ST["job"])
            rebuild()
            redraw(False)

        def popup_examples():
            t = self.th
            m = tk.Menu(w, tearoff=0, bg=t["disp"], fg=t["fg"], activebackground=t["op"], activeforeground=t["opfg"])
            for ex in GEJ:
                m.add_command(label=ex[0], command=lambda ex=ex: example(ex))
            m.tk_popup(btn_ex.winfo_rootx(), btn_ex.winfo_rooty() + btn_ex.winfo_height())

        # --------------------------------------------------------- controles
        for lab, va in (("x:", (vxa, vxb)), ("y:", (vya, vyb))):
            tk.Label(opt1, text=lab).pack(side="left", padx=(6, 2))
            for v in va:
                e = tk.Entry(opt1, textvariable=v, width=8)
                e.pack(side="left", padx=1)
                e.bind("<Return>", lambda ev: apply_range())
        tk.Label(opt1, text="(y vacío = automático)").pack(side="left", padx=4)
        for txt, cmd in (("Graficar", lambda: (changed(0), apply_range())), ("Ajustar Y", fit_button), ("Vista inicial", reset_all),
                         ("+ función", add_row)):
            tk.Button(opt1, text=txt, command=cmd).pack(side="left", padx=3)
        btn_ex = tk.Button(opt1, text="Ejemplos ▾", command=popup_examples)
        btn_ex.pack(side="left", padx=3)
        vis = lambda: redraw(True)
        for txt, key, cmd in (("Cuadrícula", "grid", vis), ("1:1", "equal", vis), ("Log Y", "logy", lambda: (fit_button(), redraw(False))),
                              ("Raíces", "roots", vis), ("Extremos", "ext", vis), ("Intersecciones", "inter", vis),
                              ("3D", "d3", lambda: redraw(True))):
            tk.Checkbutton(opt2, text=txt, variable=O[key], command=cmd).pack(side="left", padx=3)
        tk.Checkbutton(opt2, text="Grados", variable=vdeg, command=lambda: changed(0)).pack(side="left", padx=3)
        tk.Label(opt2, text="  Derivar / integrar:").pack(side="left")
        cb = ttk.Combobox(opt2, textvariable=vbase, values=[f"f{i}" for i in range(1, 9)], state="readonly", width=4)
        cb.pack(side="left", padx=3)
        cb.bind("<<ComboboxSelected>>", lambda e: changed(0))
        for txt, key in (("f′", "d1"), ("f″", "d2"), ("∫f", "int")):
            tk.Checkbutton(opt2, text=txt, variable=O[key], command=lambda: changed(0)).pack(side="left", padx=2)

        # --------------------------------------------------------- interacción
        def on_move(ev):
            ax = ST["ax"]
            if ax is None or ST["is3d"] or ev.inaxes is not ax or ev.xdata is None:
                return
            x, y = ev.xdata, ev.ydata
            parts = [f"x = {x:.5g}", f"y = {y:.5g}"]
            for it in ST["items"][:5]:
                if it["kind"] == "fx":
                    v = g_eval(it["fn"], (np.array([x]),), vals(it))[0]
                    parts.append(f"{it['name']} = {v:.5g}" if np.isfinite(v) else f"{it['name']} = —")
                elif it["kind"] == "surf":
                    v = g_eval(it["fn"], (np.array([x]), np.array([y])), vals(it))[0]
                    parts.append(f"{it['name']}(x,y) = {v:.5g}" if np.isfinite(v) else f"{it['name']}(x,y) = —")
            lbl_cur.configure(text="   ".join(parts))

        def zoom_axis(lo, hi, u, f, log=False):
            """Escala el intervalo [lo, hi] por f dejando fijo el punto que está a la fracción u."""
            if log:
                lo, hi = math.log10(lo), math.log10(hi)
            span = hi - lo
            c = lo + u * span
            nlo = c - u * span * f
            nhi = nlo + span * f
            if not (math.isfinite(nlo) and math.isfinite(nhi)) or nhi - nlo < 1e-12 * max(1.0, abs(c)) or nhi - nlo > 1e14:
                return lo, hi
            return (10 ** nlo, 10 ** nhi) if log else (nlo, nhi)

        def zoom_to(fx, fy, ux, uy):
            ax = ST["ax"]
            if ax is None or ST["is3d"]:
                return
            if abs(fx - 1) > 1e-9:
                ax.set_xlim(*zoom_axis(*ax.get_xlim(), ux, fx))
            if abs(fy - 1) > 1e-9:
                lg = O["logy"].get()
                ya, yb = ax.get_ylim()
                if not lg or (ya > 0 and yb > 0):
                    ax.set_ylim(*zoom_axis(ya, yb, uy, fy, lg))

        def frac(x, y):
            """Posición mpl (x, y) en píxeles → fracciones (0–1) dentro de los ejes."""
            bb = ST["ax"].bbox
            return (min(1.0, max(0.0, (x - bb.x0) / max(bb.width, 1.0))), min(1.0, max(0.0, (y - bb.y0) / max(bb.height, 1.0))))

        def flush_zoom():
            ST["wjob"] = None
            p, ST["wz"] = ST["wz"], None
            if p and ST["ax"] is not None:
                ux, uy = frac(p[2], p[3])
                zoom_to(p[0], p[1], ux, uy)

        def mpl_xy(ev):
            """Evento de Tk (x_root, y_root) → coordenadas mpl dentro del canvas, o None si el puntero está fuera de él."""
            px, py = ev.x_root - tw.winfo_rootx(), ev.y_root - tw.winfo_rooty()
            if not (0 <= px < tw.winfo_width() and 0 <= py < tw.winfo_height()):
                return None
            return tw.canvasx(px), cv.get_width_height(physical=True)[1] - tw.canvasy(py)

        def on_wheel(ev):
            ax = ST["ax"]
            if ax is None or ST["is3d"]:
                return
            xy = mpl_xy(ev)
            if xy is None or not ax.bbox.contains(*xy):
                return
            num = getattr(ev, "num", None)
            steps = 1.0 if num == 4 else -1.0 if num == 5 else (ev.delta / (1.0 if sys.platform == "darwin" else 120.0))
            f = 1.2 ** (-steps)
            shift, ctrl = bool(ev.state & 0x1), bool(ev.state & 0x4)         # modificadores leídos del evento mismo: no dependen del foco
            p = ST["wz"] or [1.0, 1.0, 0, 0]
            if not ctrl:
                p[0] *= f
            if not shift:
                p[1] *= f
            p[2], p[3] = xy
            ST["wz"] = p                                                    # varias vueltas de rueda seguidas se juntan en un solo redibujado
            if not ST["wjob"]:
                ST["wjob"] = w.after(10, flush_zoom)

        def zoom_step(f):
            if ST["ax"] is not None and not ST["is3d"]:
                zoom_to(f, f, 0.5, 0.5)

        def on_move(ev):
            ax = ST["ax"]
            if ax is None or ST["is3d"] or ev.inaxes is not ax or ev.xdata is None:
                return
            x, y = ev.xdata, ev.ydata
            parts = [f"x = {x:.5g}", f"y = {y:.5g}"]
            for it in ST["items"][:5]:
                if it["kind"] == "fx":
                    v = g_eval(it["fn"], (np.array([x]),), vals(it))[0]
                    parts.append(f"{it['name']} = {v:.5g}" if np.isfinite(v) else f"{it['name']} = —")
                elif it["kind"] == "surf":
                    v = g_eval(it["fn"], (np.array([x]), np.array([y])), vals(it))[0]
                    parts.append(f"{it['name']}(x,y) = {v:.5g}" if np.isfinite(v) else f"{it['name']}(x,y) = —")
            lbl_cur.configure(text="   ".join(parts))

        def end_box(apply):
            bx, ST["box"] = ST["box"], None
            tw.delete("zbox")
            tw.configure(cursor="crosshair" if vtool.get() in ("box", "cur") else "")
            if not bx or not apply or ST["ax"] is None:
                return
            ax = ST["ax"]
            x0, y0, x1, y1 = bx["x0"], bx["y0"], bx["x"], bx["y"]
            if abs(x1 - x0) < 6 or abs(y1 - y0) < 6:
                return
            inv = ax.transData.inverted()
            (xa, ya), (xb, yb) = inv.transform((x0, y0)), inv.transform((x1, y1))
            ax.set_xlim(min(xa, xb), max(xa, xb))
            ax.set_ylim(min(ya, yb), max(ya, yb))

        def on_press(ev):
            ax = ST["ax"]
            if ax is None or ST["is3d"] or ev.inaxes is not ax:
                return
            if ev.dblclick:
                reset_all()
            elif ev.button == 2:
                fit_button()
            elif ev.button == 1 and vtool.get() == "cur":
                ST["probing"] = True
                if ev.xdata is not None:
                    probe_set_x(ev.xdata, silent=True)
            elif ev.button == 3 or (ev.button == 1 and vtool.get() == "box"):
                bb = ax.bbox
                ST["box"] = dict(x0=min(max(ev.x, bb.x0), bb.x1), y0=min(max(ev.y, bb.y0), bb.y1), x=ev.x, y=ev.y, g0=(tw.canvasx(ev.guiEvent.x), tw.canvasy(ev.guiEvent.y)))
            elif ev.button == 1:
                ST["pan"] = (ev.x, ev.y, ax.get_xlim(), ax.get_ylim())
                tw.configure(cursor="fleur")

        def on_drag(ev):
            ax, bx = ST["ax"], ST["box"]
            if ST.get("probing") and ax is not None and ev.xdata is not None:
                probe_set_x(ev.xdata, silent=True)
                return
            if bx and ax is not None and ev.x is not None:
                bb = ax.bbox
                bx["x"], bx["y"] = min(max(ev.x, bb.x0), bb.x1), min(max(ev.y, bb.y0), bb.y1)
                H = cv.get_width_height(physical=True)[1]
                gx0, gy0 = bx["g0"]
                gx1, gy1 = tw.canvasx(ev.guiEvent.x), tw.canvasy(ev.guiEvent.y)
                if bx.get("item") is None:
                    bx["item"] = tw.create_rectangle(gx0, gy0, gx1, gy1, outline="#ffd60a", width=2, dash=(5, 3), tags="zbox")
                tw.coords(bx["item"], gx0, gy0, gx1, gy1)
                return
            p = ST["pan"]
            if not p or ax is None or ev.x is None:
                return
            x0, y0, (xa, xb), (ya, yb) = p
            bb = ax.bbox
            dx = (ev.x - x0) / bb.width * (xb - xa)
            ax.set_xlim(xa - dx, xb - dx)
            if O["logy"].get():
                dy = (ev.y - y0) / bb.height * (math.log10(yb) - math.log10(ya))
                ax.set_ylim(10 ** (math.log10(ya) - dy), 10 ** (math.log10(yb) - dy))
            else:
                dy = (ev.y - y0) / bb.height * (yb - ya)
                ax.set_ylim(ya - dy, yb - dy)

        def on_release(ev):
            ST["probing"] = False
            if ST["box"]:
                end_box(True)
            if ST["pan"]:
                ST["pan"] = None
                tw.configure(cursor="crosshair" if vtool.get() in ("box", "cur") else "")

        def on_key(ev):
            ax = ST["ax"]
            if ax is None or ST["is3d"]:
                return
            k = ev.keysym
            if vtool.get() == "cur" and ST["cur"] and k in ("Left", "Right"):
                probe_step((-1 if k == "Left" else 1) * (10 if ev.state & 1 else 1))
                return "break"
            if k in ("plus", "equal", "KP_Add"):
                zoom_step(0.8)
            elif k in ("minus", "KP_Subtract", "underscore"):
                zoom_step(1.25)
            elif k in ("Left", "Right", "Up", "Down"):
                xa, xb = ax.get_xlim()
                ya, yb = ax.get_ylim()
                dx, dy = (xb - xa) * 0.1, (yb - ya) * 0.1
                if k in ("Left", "Right"):
                    s = -1 if k == "Left" else 1
                    ax.set_xlim(xa + s * dx, xb + s * dx)
                elif not O["logy"].get():
                    s = -1 if k == "Down" else 1
                    ax.set_ylim(ya + s * dy, yb + s * dy)
            elif k in ("Home", "0"):
                reset_all()
            elif k in ("f", "F"):
                fit_button()
            else:
                return
            return "break"

        def save_image(path=None):
            if not path:
                from tkinter import filedialog
                path = filedialog.asksaveasfilename(parent=w, defaultextension=".png", title="Guardar gráfico",
                                                    filetypes=[("PNG", "*.png"), ("SVG", "*.svg"), ("PDF", "*.pdf")])
            if path:
                try:
                    fig.savefig(path, dpi=200, facecolor=fig.get_facecolor())
                    lbl_err.configure(text=f"Guardado en {path}", fg=self.th["fg"])
                except Exception as ex:
                    lbl_err.configure(text=f"No pude guardar: {str(ex)[:80]}", fg=self.th["err"])

        cv.mpl_connect("motion_notify_event", lambda ev: (on_drag(ev), on_move(ev)))
        cv.mpl_connect("button_press_event", on_press)
        cv.mpl_connect("button_release_event", on_release)
        w.bind("<MouseWheel>", on_wheel, "+")
        w.bind("<Button-4>", on_wheel, "+")
        w.bind("<Button-5>", on_wheel, "+")
        tw.bind("<KeyPress>", on_key, "+")
        tw.bind("<Enter>", lambda ev: None if isinstance(w.focus_get(), (tk.Entry, tk.Text, ttk.Combobox)) else tw.focus_set(), "+")
        for txt, val in (("Mover", "pan"), ("Zoom caja", "box"), ("Cursor", "cur")):
            tk.Radiobutton(tbar, text=txt, variable=vtool, value=val, indicatoron=False, padx=8, command=lambda: tw.configure(cursor="crosshair" if vtool.get() in ("box", "cur") else "")).pack(side="left", padx=2)
        for txt, cmd in (("＋", lambda: zoom_step(0.8)), ("－", lambda: zoom_step(1.25)), ("Guardar imagen…", save_image)):
            tk.Button(tbar, text=txt, command=cmd, padx=8).pack(side="left", padx=2)
        tk.Label(tbar, text="  clic central: ajustar Y · con el gráfico seleccionado: + − flechas 0 F", font=("Helvetica", 9)).pack(side="left", padx=6)

        if saved.get("rows"):
            for txt_, on_ in saved["rows"]:
                add_row(txt_, bool(on_))
            if not rows:
                add_row()
            for k_, v_ in (saved.get("opts") or {}).items():
                if k_ in O:
                    O[k_].set(bool(v_))
            vbase.set(saved.get("base", "f1"))
            vdeg.set(bool(saved.get("deg", vdeg.get())))
            vpr.set(saved.get("pr", "10"))
            xs_, ys_ = saved.get("x") or ["-10", "10"], saved.get("y") or ["", ""]
            vxa.set(xs_[0])
            vxb.set(xs_[1])
            vya.set(ys_[0])
            vyb.set(ys_[1])
            ST["yauto"] = not (vya.get().strip() and vyb.get().strip())
            ST["home"] = tuple(saved.get("home") or ("-10", "10"))
            ST["pp"] = dict(saved.get("params") or {})
            if saved.get("size"):
                try:
                    w.geometry(saved["size"])
                except Exception:
                    pass
            if expr:
                rows[0][1].set(expr)
                rows[0][0].set(True)
        else:
            add_row(expr or self.graph_seed())
            add_row()
            add_row()
        set_notes([])
        # -------------------------------------------------------- cursor: poné x y te dice y, o poné y y te dice x
        saved_pr = saved.get("probe") or {}
        vpf, vpx, vpy = tk.StringVar(value=saved_pr.get("fn", "")), tk.StringVar(value=saved_pr.get("x", "")), tk.StringVar(value=saved_pr.get("y", ""))
        ST["cur"], ST["cur_art"], ST["cur_pend"] = None, [], saved_pr.get("mode") or None

        def ntxt(v, d=14):
            s = f"{float(v):.{d}g}"
            return s.replace(".", ",") if DEC["comma"] else s

        def ptxt(e):
            s = re.sub(r"\bpi\b", "π", str(e).replace("**", "^"))
            return s.replace(".", ",") if DEC["comma"] else s

        def probe_say(msg):
            lbl_probe.configure(text=msg)

        def probe_names():
            names = [i["name"] for i in ST["items"] if i["kind"] == "fx"]
            cbf.configure(values=names)
            if vpf.get() not in names:
                vpf.set(names[0] if names else "")

        def probe_item():
            return next((i for i in ST["items"] if i["kind"] == "fx" and i["name"] == vpf.get()), None)

        def probe_eval(it, xe):
            """(y numérico, y exacto o None) de la función it en x = xe (número de sympy)."""
            xv = float(sp.N(xe, 20))
            yv = float(g_eval(it["fn"], (np.array([xv]),), vals(it))[0])
            ex = None
            if not it["syms"]:
                ye = tmo(lambda: sp.simplify(it["expr"].subs(X, xe)), 2.0)
                if ye is not None and ye.is_real is not False and not ye.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
                    if not np.isfinite(yv):
                        yv = float(sp.N(ye, 20))
                    if not (ye.is_Float or ye.is_Integer):
                        ex = ye
            return yv, ex

        def probe_visible(x, y):
            ax = ST["ax"]
            if ax is None or ST["is3d"]:
                return
            xa, xb = ax.get_xlim()
            ya, yb = ax.get_ylim()
            if not (xa <= x <= xb):
                ax.set_xlim(x - (xb - xa) / 2, x + (xb - xa) / 2)
            if np.isfinite(y) and not (ya <= y <= yb):
                if O["logy"].get() and y > 0:
                    k = math.sqrt(yb / ya)
                    ax.set_ylim(y / k, y * k)
                elif not O["logy"].get():
                    ax.set_ylim(y - (yb - ya) / 2, y + (yb - ya) / 2)

        def probe_show():
            p = ST["cur"]
            if not p:
                probe_say("")
                bprev.configure(state="disabled")
                bnext.configure(state="disabled")
                lbl_n.configure(text="")
                return
            xs = ntxt(p["x"]) + (f"  = {ptxt(p['xe'])}" if p.get("xe") is not None else "")
            ys = ntxt(p["y"]) if np.isfinite(p["y"]) else "no definida"
            if p.get("ye") is not None:
                ys += f"  = {ptxt(p['ye'])}"
            if p["mode"] == "x":
                probe_say(f"{p['item']}:   x = {xs}   →   y = {ys}")
            else:
                n = len(p["sols"])
                probe_say(f"{p['item']}:   y = {ntxt(p['y'])}{('  = ' + ptxt(p['yt'])) if p.get('yt') is not None else ''}   →   x = {xs}")
                lbl_n.configure(text=f"{p['k'] + 1}/{n}")
            many = p["mode"] == "y" and len(p["sols"]) > 1
            bprev.configure(state="normal" if many else "disabled")
            bnext.configure(state="normal" if many else "disabled")
            if p["mode"] == "x":
                lbl_n.configure(text="")

        def probe_draw():
            for a in ST["cur_art"]:
                g_rm(a)
            ST["cur_art"] = []
            ax, p = ST["ax"], ST["cur"]
            if ax is None or ST["is3d"] or not p or not (np.isfinite(p["x"]) and np.isfinite(p["y"])):
                cv.draw_idle()
                return
            t, c = self.th, "#ffd60a"
            arts = [ax.axvline(p["x"], color=c, lw=1.1, ls="--", alpha=0.9, zorder=8), ax.axhline(p["y"], color=c, lw=1.1, ls="--", alpha=0.9, zorder=8),
                    ax.plot([p["x"]], [p["y"]], "o", ms=8, mfc=c, mec=t["fg"], zorder=9)[0],
                    ax.annotate(f"x = {ntxt(p['x'], 10)}\ny = {ntxt(p['y'], 10)}", (p["x"], p["y"]), textcoords="offset points", xytext=(10, 10), fontsize=9,
                                color=t["fg"], zorder=10, bbox=dict(boxstyle="round,pad=0.3", fc=t["disp"], ec=c, alpha=0.92))]
            ST["cur_art"] = arts
            cv.draw_idle()

        def probe_refresh():
            """Si cambian los parámetros (deslizadores) o la función, recalcula el punto del cursor."""
            p, it = ST["cur"], probe_item()
            if not p or it is None or p["item"] != it["name"]:
                return
            if p["mode"] == "x":
                y = float(g_eval(it["fn"], (np.array([p["x"]]),), vals(it))[0])
                if it["syms"] and (not np.isfinite(y) or abs(y - p["y"]) > 1e-12 * (1 + abs(y))):
                    p["y"], p["ye"] = y, None
                    vpy.set(ntxt(y) if np.isfinite(y) else "—")
                    probe_show()

        def probe_set_x(xv, xe=None, silent=False):
            it = probe_item()
            if it is None:
                probe_say("No hay una función y = f(x) para el cursor.")
                return
            if xe is None:
                xe = sp.Float(xv, 17)
            yv, ye = probe_eval(it, xe)
            ST["cur"] = dict(mode="x", item=it["name"], x=float(xv), y=yv, xe=None if (xe.is_Float or xe.is_Integer) else xe, ye=ye, sols=[], k=0)
            vpx.set(ntxt(xv))
            vpy.set(ntxt(yv) if np.isfinite(yv) else "—")
            if not silent:
                probe_visible(float(xv), yv)
            probe_show()
            probe_draw()

        def probe_solve(yt):
            it = probe_item()
            if it is None:
                probe_say("No hay una función y = f(x) para el cursor.")
                return
            ye = sp.sympify(evalf(yt))
            if ye.free_symbols:
                raise ValueError("y tiene que ser un número")
            yv = float(sp.N(ye, 20))
            ax = ST["ax"]
            xa, xb = ax.get_xlim()
            span = xb - xa
            f = callf(it)
            roots = []
            for mult, npts in ((1, 6001), (12, 24001)):          # primero la vista y el doble a cada lado; si no hay, un rango mucho más ancho
                xs = np.linspace(xa - mult * span, xb + mult * span, npts)
                roots = g_roots(lambda a: f(a) - yv, xs, f(xs) - yv)
                if roots:
                    break
            ex = []
            if not it["syms"]:
                sol = tmo(lambda: sp.solve(sp.Eq(it["expr"], ye), X), 2.5)
                for s_ in (sol or []):
                    try:
                        if s_.is_real is not False and not s_.has(sp.I) and not s_.has(sp.CRootOf, sp.RootOf):
                            ex.append(s_)
                    except Exception:
                        pass
            sols = []
            for r in roots:
                m = next((s_ for s_ in ex if abs(float(sp.N(s_, 20)) - r) < 1e-7 * (1 + abs(r))), None)
                sols.append((float(sp.N(m, 20)) if m is not None else r, None if (m is None or m.is_Float or m.is_Integer) else m))
            for s_ in ex:                                           # soluciones exactas que la búsqueda numérica no vio (fuera del rango)
                sv = float(sp.N(s_, 20))
                if all(abs(sv - q[0]) > 1e-7 * (1 + abs(sv)) for q in sols):
                    sols.append((sv, None if (s_.is_Float or s_.is_Integer) else s_))
            sols.sort(key=lambda q: q[0])
            if not sols:
                ST["cur"] = None
                probe_show()
                probe_draw()
                probe_say(f"{it['name']}: no encuentro x con y = {ntxt(yv)} cerca de la vista (probá ampliarla).")
                return
            ref = ST["cur"]["x"] if ST["cur"] else (xa + xb) / 2
            k = min(range(len(sols)), key=lambda j: abs(sols[j][0] - ref))
            ST["cur"] = dict(mode="y", item=it["name"], x=sols[k][0], y=yv, xe=sols[k][1], ye=None, yt=None if (ye.is_Float or ye.is_Integer) else ye, sols=sols, k=k)
            probe_apply_k()

        def probe_apply_k():
            p = ST["cur"]
            x, xe = p["sols"][p["k"]]
            p["x"], p["xe"] = x, xe
            vpx.set(ntxt(x))
            probe_visible(x, p["y"])
            probe_show()
            probe_draw()

        def probe_cycle(d):
            p = ST["cur"]
            if p and p["mode"] == "y" and len(p["sols"]) > 1:
                p["k"] = (p["k"] + d) % len(p["sols"])
                probe_apply_k()

        def probe_from(which, quiet=False):
            try:
                if which == "x":
                    xe = sp.sympify(evalf(vpx.get().strip()))
                    if xe.free_symbols or not xe.is_real:
                        raise ValueError("x tiene que ser un número real")
                    probe_set_x(float(sp.N(xe, 20)), xe, silent=quiet)
                else:
                    probe_solve(vpy.get().strip())
            except Exception as ex:
                probe_say(f"No pude calcular: {str(ex)[:70]}")

        def probe_clear():
            ST["cur"] = None
            vpx.set("")
            vpy.set("")
            probe_show()
            probe_draw()

        def probe_step(n):
            ax, p = ST["ax"], ST["cur"]
            if ax is not None and p:
                probe_set_x(p["x"] + n * (ax.get_xlim()[1] - ax.get_xlim()[0]) / max(ax.bbox.width, 1.0), silent=True)

        def probe_state():
            p = ST["cur"]
            return dict(fn=vpf.get(), x=vpx.get(), y=vpy.get(), mode=(p["mode"] if p else ""))

        tk.Label(cbar, text="Cursor:").pack(side="left", padx=(2, 4))
        cbf = ttk.Combobox(cbar, textvariable=vpf, values=[], state="readonly", width=6)
        cbf.pack(side="left")
        cbf.bind("<<ComboboxSelected>>", lambda e: probe_from("y" if (ST["cur"] and ST["cur"]["mode"] == "y") else "x") if ST["cur"] else None)
        tk.Label(cbar, text="  x =").pack(side="left")
        eX = tk.Entry(cbar, textvariable=vpx, width=15, font=("Courier", 11))
        eX.pack(side="left", padx=2)
        eX.bind("<Return>", lambda e: probe_from("x"))
        tk.Button(cbar, text="→ y", command=lambda: probe_from("x"), padx=5).pack(side="left", padx=(0, 6))
        tk.Label(cbar, text="y =").pack(side="left")
        eY = tk.Entry(cbar, textvariable=vpy, width=15, font=("Courier", 11))
        eY.pack(side="left", padx=2)
        eY.bind("<Return>", lambda e: probe_from("y"))
        tk.Button(cbar, text="→ x", command=lambda: probe_from("y"), padx=5).pack(side="left", padx=(0, 6))
        bprev = tk.Button(cbar, text="◀", command=lambda: probe_cycle(-1), padx=4, state="disabled")
        bprev.pack(side="left")
        lbl_n = tk.Label(cbar, text="", width=5)
        lbl_n.pack(side="left")
        bnext = tk.Button(cbar, text="▶", command=lambda: probe_cycle(1), padx=4, state="disabled")
        bnext.pack(side="left")
        tk.Button(cbar, text="Quitar", command=probe_clear, padx=5).pack(side="left", padx=6)
        lbl_probe = tk.Label(cbar2, anchor="w", text="", font=("Helvetica", 10, "bold"))
        lbl_probe.pack(side="left", fill="x", expand=True, padx=4)
        _paint0, _rebuild0 = paint, rebuild

        def paint():
            _paint0()
            probe_refresh()
            probe_draw()

        def rebuild():
            _rebuild0()
            probe_names()
            if ST["cur_pend"]:
                mode, ST["cur_pend"] = ST["cur_pend"], None
                probe_from(mode, quiet=True)
            elif ST["cur"]:
                probe_from("y" if ST["cur"]["mode"] == "y" else "x", quiet=True)
        self._gw["probe"] = dict(ex=eX, ey=eY, cb=cbf, label=lbl_probe, prev=bprev, next=bnext, count=lbl_n, clear=probe_clear, state=probe_state)

        self.finish(w)
        lbl_cur.configure(fg=self.th["mute"])
        self._gw.update(set=set_expr, st=ST, redraw=redraw, rebuild=rebuild, rows=rows, rwid=rwid, del_row=del_row, add_row=add_row, opts=O, fig=fig, example=example, paint=paint, tb=tb, tw=tw, cv=cv, save_image=save_image,
                        zoom_step=zoom_step, vtool=vtool, flush=flush_zoom)
        self.skins[-1] = (w, lambda: redraw(True))

        def close():
            remember()
            self.save_data()
            w.destroy()
        def on_escape(e):
            if ST["box"]:
                end_box(False)
            else:
                close()
        w.protocol("WM_DELETE_WINDOW", close)
        w.bind("<Escape>", on_escape)
        self._gw["close"] = close
        rebuild()

if __name__ == "__main__":
    if os.name == "nt" and not os.environ.get("ARITHMO_NODPI"):
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    r = tk.Tk()
    configurar_icono(r)
    Calc(r)
    r.mainloop()