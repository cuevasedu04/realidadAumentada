"""Rutas del proyecto, categorías y manifiesto del dataset."""

import csv
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config"
DATOS = RAIZ / "datos"              # dataset real (fotos propias)
DATOS_EJEMPLO = RAIZ / "datos_ejemplo"  # imágenes de ejemplo de COCO para probar la cadena

EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp"}
CAMPOS_MANIFIESTO = ["imagen", "conjunto", "sesion", "fuente", "original", "ancho", "alto",
                     "phash", "estado", "revisado_en", "notas"]


def cargar_categorias() -> list[dict]:
    with open(CONFIG / "categorias.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["categorias"]


def nombres_clases() -> list[str]:
    return [c["clave"] for c in cargar_categorias()]


def mapa_coco() -> dict[int, int]:
    """Índice de clase COCO -> índice de clase propia (0-4)."""
    return {c["coco_id"]: i for i, c in enumerate(cargar_categorias())}


def ruta_imagen(datos: Path, fila: dict) -> Path:
    return datos / "procesadas" / fila["conjunto"] / fila["sesion"] / fila["imagen"]


def ruta_etiqueta(datos: Path, fila: dict) -> Path:
    return (datos / "anotaciones" / fila["conjunto"] / fila["sesion"] / fila["imagen"]).with_suffix(".txt")


def leer_manifiesto(datos: Path) -> list[dict]:
    ruta = datos / "manifiesto.csv"
    if not ruta.exists():
        return []
    with open(ruta, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def escribir_manifiesto(datos: Path, filas: list[dict]) -> None:
    datos.mkdir(parents=True, exist_ok=True)
    filas = sorted(filas, key=lambda r: (r["conjunto"], r["sesion"], r["imagen"]))
    with open(datos / "manifiesto.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CAMPOS_MANIFIESTO)
        w.writeheader()
        for fila in filas:
            w.writerow({k: fila.get(k, "") for k in CAMPOS_MANIFIESTO})


def leer_etiquetas(ruta: Path) -> list[tuple[int, float, float, float, float]]:
    """Lee un archivo YOLO: clase cx cy w h (normalizados)."""
    if not ruta.exists():
        return []
    cajas = []
    for linea in ruta.read_text().splitlines():
        partes = linea.split()
        if len(partes) == 5:
            cajas.append((int(partes[0]), *map(float, partes[1:])))
    return cajas


def escribir_etiquetas(ruta: Path, cajas) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("".join(f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in cajas))
