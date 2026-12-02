#!/usr/bin/env python3
"""Adelgaza la calculadora CW sin tocar su comportamiento y la parte en secciones.

Uso (en la carpeta del script se busca calculadora*.py si no pasás ruta):
  python optimizar_cw.py [archivo.py]            -> archivo_slim.py   (sin comentarios, docstrings ni líneas en blanco)
  python optimizar_cw.py [archivo.py] --partes   -> carpeta archivo_partes/ con una sección por archivo + _indice.txt
  python optimizar_cw.py [archivo.py] --todo     -> las dos cosas (primero adelgaza, después parte el resultado)
  python optimizar_cw.py carpeta_partes --unir   -> vuelve a armar el .py completo desde las partes

Garantías (se comprueban solas; si algo no cierra, no escribe nada):
  · el árbol de sintaxis (AST) del resultado es idéntico al original, salvo los docstrings quitados
  · mismas cantidad de funciones, clases y métodos
  · el texto de las cadenas multilínea (el texto de ayuda, por ejemplo) no se toca
  · partes + unir = exactamente el mismo archivo
Lo único que se pierde: comentarios, docstrings de funciones/clases y líneas en blanco.
La cabecera (docstring del módulo) y el shebang se conservan.
"""
import ast
import glob
import io
import os
import re
import sys
import tokenize
import unicodedata

SECT = re.compile(r"^(?:#§ (.+?)|# -{10,} (.+?) -+)\s*$")
DOCSTART = re.compile(r"""^\s*[rRuU]?("{3}|'{3}|"|')""")


def tokens_aprox(s):
    return int(len(s) / 3.3)


# --------------------------------------------------------------- adelgazar
def _docstrings(tree, lines, comments):
    """Docstrings de funciones/clases que ocupan sus líneas enteras (se pueden quitar sin riesgo)."""
    res = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or not node.body:
            continue
        d = node.body[0]
        if not (isinstance(d, ast.Expr) and isinstance(d.value, ast.Constant) and isinstance(d.value.value, str)):
            continue
        a, b = d.lineno, d.end_lineno
        la, lb = lines[a - 1], lines[b - 1]
        if not DOCSTART.match(la) or d.col_offset != len(la) - len(la.lstrip()):
            continue
        lb_code = lb[:comments[b]] if b in comments else lb
        if len(lb_code.rstrip().encode("utf-8")) != d.end_col_offset:
            continue
        res.append((node, d, a, b, len(node.body) == 1))
    return res


def slim(src):
    lines = src.split("\n")
    prot, comments = set(), {}
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == tokenize.COMMENT:
            comments[t.start[0]] = t.start[1]
        if t.start[0] != t.end[0]:
            prot.update(range(t.start[0] + 1, t.end[0] + 1))
    tree = ast.parse(src)
    drop, repl, removed_linenos = set(), {}, set()
    for node, d, a, b, solo in _docstrings(tree, lines, comments):
        removed_linenos.add(a)
        ind = lines[a - 1][:d.col_offset]
        if solo:
            repl[a] = ind + "pass"
            drop.update(range(a + 1, b + 1))
        else:
            drop.update(range(a, b + 1))
    out = []
    for i, line in enumerate(lines, 1):
        if i in drop:
            continue
        if i in repl:
            out.append(repl[i])
            continue
        if i == 1 and line.startswith("#!"):
            out.append(line)
            continue
        if i in comments:
            col = comments[i]
            head = line[:col]
            if not head.strip():
                m = SECT.match(line) if col == 0 else None
                if m:
                    out.append("#§ " + (m.group(1) or m.group(2)))
                continue
            line = head
        if i in prot:
            out.append(line)
            continue
        line = line.rstrip()
        if line:
            out.append(line)
    return "\n".join(out) + "\n", removed_linenos


def _strip_orig(tree, removed_linenos):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            d = node.body[0]
            if isinstance(d, ast.Expr) and d.lineno in removed_linenos and isinstance(d.value, ast.Constant):
                node.body = node.body[1:] or [ast.Pass()]
    return tree


def verificar(orig, nuevo, removed):
    t_old = _strip_orig(ast.parse(orig), removed)
    t_new = ast.parse(nuevo)
    if ast.dump(t_old) != ast.dump(t_new):
        raise SystemExit("ERROR: el árbol de sintaxis no coincide; no escribo nada.")
    cnt = lambda t: sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)) for n in ast.walk(t))
    n_old, n_new = cnt(ast.parse(orig)), cnt(t_new)
    if n_old != n_new:
        raise SystemExit(f"ERROR: cambió la cantidad de funciones/clases ({n_old} → {n_new}); no escribo nada.")
    compile(nuevo, "<slim>", "exec")
    return n_new


# ------------------------------------------------------------------ partes
def _slug(t):
    t = unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")[:40] or "seccion"


def partir(src, carpeta):
    lines = src.split("\n")
    cuts = [0] + [i for i, l in enumerate(lines) if i and SECT.match(l)] + [len(lines)]
    partes = []
    for k in range(len(cuts) - 1):
        a, b = cuts[k], cuts[k + 1]
        txt = "\n".join(lines[a:b]) + ("\n" if b < len(lines) else "")
        m = SECT.match(lines[a]) if a else None
        titulo = (m.group(1) or m.group(2)) if m else "cabecera e imports"
        partes.append((titulo, txt))
    assert "".join(t for _, t in partes) == src
    os.makedirs(carpeta, exist_ok=True)
    for f in glob.glob(os.path.join(carpeta, "*.py")) + glob.glob(os.path.join(carpeta, "_indice.txt")):
        os.remove(f)
    idx = []
    for n, (titulo, txt) in enumerate(partes, 1):
        nombre = f"{n:02d}_{_slug(titulo)}.py"
        with open(os.path.join(carpeta, nombre), "w", encoding="utf-8", newline="\n") as f:
            f.write(txt)
        idx.append(f"{nombre:<48}{len(txt):>8} B  ≈{tokens_aprox(txt):>6} tokens   {titulo}")
    with open(os.path.join(carpeta, "_indice.txt"), "w", encoding="utf-8") as f:
        f.write("Cada archivo es un tramo consecutivo del programa. Para armar el .py completo:\n"
                "  python optimizar_cw.py <esta carpeta> --unir\n\n" + "\n".join(idx) + "\n")
    return idx


def unir(carpeta):
    fs = sorted(f for f in glob.glob(os.path.join(carpeta, "*.py")))
    if not fs:
        raise SystemExit("No hay partes .py en esa carpeta.")
    return "".join(open(f, encoding="utf-8", newline="").read() for f in fs)


# -------------------------------------------------------------------- main
def buscar():
    aqui = os.path.dirname(os.path.abspath(__file__))
    for base in (aqui, os.getcwd()):
        for pat in ("calculadora_cw_v6.py", "calculadora*v6*.py", "calculadora_cw_v5.py", "calculadora*.py"):
            for c in sorted(glob.glob(os.path.join(base, pat))):
                if "_slim" not in c and "_unido" not in c:
                    return c
    raise SystemExit("No encontré calculadora*.py. Pasale la ruta como primer argumento.")


def main(argv):
    flags = [a for a in argv if a.startswith("--")]
    args = [a for a in argv if not a.startswith("--")]
    ruta = args[0] if args else buscar()
    base, _ = os.path.splitext(os.path.abspath(ruta))
    if "--unir" in flags:
        src = unir(ruta)
        compile(src, "<unido>", "exec")
        dst = os.path.abspath(ruta).rstrip("/\\") + "_unido.py"
        with open(dst, "w", encoding="utf-8", newline="\n") as f:
            f.write(src)
        print(f"Listo: {dst}  ({len(src):,} B)")
        return
    print("Origen:", ruta)
    with open(ruta, encoding="utf-8") as f:
        src = f.read()
    if "--partes" in flags and "--todo" not in flags:
        idx = partir(src, base + "_partes")
        print("\n".join(idx))
        print(f"\nPartes en {base}_partes")
        return
    nuevo, removed = slim(src)
    nfun = verificar(src, nuevo, removed)
    dst = base + "_slim.py"
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(nuevo)
    print(f"Adelgazado: {len(src):,} B → {len(nuevo):,} B  ({100 - 100 * len(nuevo) // len(src)} % menos)  "
          f"≈{tokens_aprox(src):,} → ≈{tokens_aprox(nuevo):,} tokens")
    print(f"Verificado: mismo AST, {nfun} funciones/clases/lambdas idénticas, {len(removed)} docstrings quitados.")
    print("Escrito:", dst)
    if "--todo" in flags:
        idx = partir(nuevo, base + "_slim_partes")
        print("\n".join(idx))
        print(f"\nPartes en {base}_slim_partes")


if __name__ == "__main__":
    main(sys.argv[1:])