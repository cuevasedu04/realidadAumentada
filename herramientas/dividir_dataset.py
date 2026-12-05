"""Genera el dataset en formato YOLO a partir del manifiesto.

* Las sesiones de "desarrollo" se reparten entre entrenamiento y validación por
  sesión completa (nunca foto por foto), para que fotos casi iguales de una
  misma sesión no queden en ambos conjuntos.
* Las sesiones de "prueba" forman el conjunto de prueba independiente.
* Verifica que todas las imágenes estén anotadas y revisadas, los mínimos del
  proyecto y la ausencia de fotos casi idénticas entre conjuntos (pHash).

Uso: python -m herramientas.dividir_dataset [--datos datos] [--validacion 0.2]
"""

import argparse
import json
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import imagehash
import yaml

from deteccion.comun import (DATOS, leer_etiquetas, leer_manifiesto, nombres_clases,
                             ruta_etiqueta, ruta_imagen)

MIN_DESARROLLO_POR_CLASE, MIN_DESARROLLO = 60, 300
MIN_PRUEBA_POR_CLASE, MIN_PRUEBA = 10, 50
UMBRAL_FUGA = 8


def repartir_sesiones(filas, proporcion, semilla):
    """Asigna sesiones completas a validación hasta alcanzar ~proporcion de las
    imágenes de desarrollo, procurando que todas las clases estén representadas."""
    sesiones = defaultdict(list)
    for f in filas:
        sesiones[f["sesion"]].append(f)
    nombres = sorted(sesiones)
    random.Random(semilla).shuffle(nombres)
    objetivo = proporcion * len(filas)
    validacion, n_val = set(), 0
    # Primero, una sesión por clase principal (si existe), después hasta la proporción.
    clase_principal = {s: Counter(c for f in sesiones[s] for c in f["clases"]).most_common(1)
                       for s in nombres}
    cubiertas = set()
    for s in nombres:
        principal = clase_principal[s][0][0] if clase_principal[s] else None
        if principal is not None and principal not in cubiertas:
            validacion.add(s)
            cubiertas.add(principal)
            n_val += len(sesiones[s])
    for s in nombres:
        if n_val >= objetivo:
            break
        if s not in validacion:
            validacion.add(s)
            n_val += len(sesiones[s])
    return validacion


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", type=Path, default=DATOS)
    ap.add_argument("--validacion", type=float, default=0.2)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--permitir-sin-revisar", action="store_true")
    args = ap.parse_args()

    clases = nombres_clases()
    filas = leer_manifiesto(args.datos)
    errores = []
    for f in filas:
        f["cajas"] = leer_etiquetas(ruta_etiqueta(args.datos, f))
        f["clases"] = [c for c, *_ in f["cajas"]]
        if f["estado"] != "revisado" and not args.permitir_sin_revisar:
            errores.append(f"sin revisar: {f['conjunto']}/{f['sesion']}/{f['imagen']} ({f['estado']})")
        if not f["cajas"]:
            errores.append(f"sin anotaciones: {f['conjunto']}/{f['sesion']}/{f['imagen']}")

    dev = [f for f in filas if f["conjunto"] == "desarrollo"]
    prueba = [f for f in filas if f["conjunto"] == "prueba"]
    val_sesiones = repartir_sesiones(dev, args.validacion, args.semilla)
    for f in dev:
        f["split"] = "val" if f["sesion"] in val_sesiones else "train"
    for f in prueba:
        f["split"] = "test"

    # Mínimos del proyecto (imágenes en las que aparece cada clase).
    def imagenes_por_clase(grupo):
        return {c: sum(i in f["clases"] for f in grupo) for i, c in enumerate(clases)}
    por_clase_dev, por_clase_prueba = imagenes_por_clase(dev), imagenes_por_clase(prueba)
    if len(dev) < MIN_DESARROLLO:
        errores.append(f"desarrollo: {len(dev)} imágenes (< {MIN_DESARROLLO})")
    if len(prueba) < MIN_PRUEBA:
        errores.append(f"prueba: {len(prueba)} imágenes (< {MIN_PRUEBA})")
    for c in clases:
        if por_clase_dev[c] < MIN_DESARROLLO_POR_CLASE:
            errores.append(f"desarrollo: '{c}' aparece en {por_clase_dev[c]} imágenes (< {MIN_DESARROLLO_POR_CLASE})")
        if por_clase_prueba[c] < MIN_PRUEBA_POR_CLASE:
            errores.append(f"prueba: '{c}' aparece en {por_clase_prueba[c]} imágenes (< {MIN_PRUEBA_POR_CLASE})")

    # Fugas: fotos casi idénticas en conjuntos distintos.
    hashes = [(f, imagehash.hex_to_hash(f["phash"])) for f in filas]
    for i, (a, ha) in enumerate(hashes):
        for b, hb in hashes[i + 1:]:
            if a["split"] != b["split"] and ha - hb <= UMBRAL_FUGA:
                errores.append(f"posible fuga {a['split']}/{b['split']}: {a['imagen']} ~ {b['imagen']} ({ha - hb})")

    salida = args.datos / "dataset"
    if salida.exists():
        shutil.rmtree(salida)
    for f in filas:
        for tipo, origen, ext in (("images", ruta_imagen(args.datos, f), ".jpg"),
                                  ("labels", ruta_etiqueta(args.datos, f), ".txt")):
            destino = salida / tipo / f["split"] / (Path(f["imagen"]).stem + ext)
            destino.parent.mkdir(parents=True, exist_ok=True)
            if origen.exists():
                shutil.copy2(origen, destino)

    (salida / "dataset.yaml").write_text(yaml.safe_dump({
        "path": str(salida.resolve()), "train": "images/train", "val": "images/val",
        "test": "images/test", "names": dict(enumerate(clases))}, allow_unicode=True, sort_keys=False))

    resumen = {}
    for split in ("train", "val", "test"):
        grupo = [f for f in filas if f["split"] == split]
        instancias = Counter(clases[c] for f in grupo for c in f["clases"])
        resumen[split] = {"imagenes": len(grupo), "sesiones": len({f["sesion"] for f in grupo}),
                          "instancias": {c: instancias.get(c, 0) for c in clases},
                          "imagenes_por_clase": imagenes_por_clase(grupo)}
    resumen["sesiones_validacion"] = sorted(val_sesiones)
    (salida / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2))

    print(f"{'conjunto':8} {'imágenes':>8} {'sesiones':>8}  instancias por clase")
    for split in ("train", "val", "test"):
        r = resumen[split]
        print(f"{split:8} {r['imagenes']:8} {r['sesiones']:8}  {r['instancias']}")
    print(f"\nDataset YOLO en {salida}")
    if errores:
        print(f"\nERRORES ({len(errores)}):")
        for e in errores[:30]:
            print("  -", e)
        return 1
    print("Sin errores: mínimos cumplidos, todo revisado y sin fugas entre conjuntos.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
