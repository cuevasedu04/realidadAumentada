"""Construye un dataset de EJEMPLO con imágenes de COCO val2017 para probar la
cadena completa (división, entrenamiento, evaluación, exportación y app) antes
de contar con las fotos propias. No forma parte del dataset entregable.

Selecciona, por categoría, imágenes cuya categoría asignada
es la más escasa entre las visibles (≥ 0.5 % de la imagen). Se anotan todas las instancias de las cinco
categorías presentes. Las imágenes se agrupan en pseudo-sesiones de 10 para
ejercitar la división por sesión.

Uso: python -m herramientas.ejemplo_coco [--desarrollo 70] [--prueba 12]
"""

import argparse
import json
import random
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import imagehash
from PIL import Image

from deteccion.comun import (DATOS_EJEMPLO, cargar_categorias, escribir_etiquetas,
                             escribir_manifiesto)

URL_IMAGENES = "http://images.cocodataset.org/val2017/"
AREA_MINIMA = 0.005
TAMANO_SESION = 10


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--desarrollo", type=int, default=70)
    ap.add_argument("--prueba", type=int, default=12)
    ap.add_argument("--semilla", type=int, default=42)
    args = ap.parse_args()

    coco = json.loads((DATOS_EJEMPLO.parent / "datos" / "cache" / "annotations" /
                       "instances_val2017.json").read_text())
    categorias = cargar_categorias()
    por_nombre = {c["name"]: c["id"] for c in coco["categories"]}
    clase_de = {por_nombre[c["coco_nombre"]]: i for i, c in enumerate(categorias)}
    imagenes = {im["id"]: im for im in coco["images"]}
    licencias = {l["id"]: l["name"] for l in coco["licenses"]}

    anotaciones = defaultdict(list)
    for a in coco["annotations"]:
        if a["category_id"] in clase_de:
            anotaciones[a["image_id"]].append(a)

    # Cada imagen se asigna a la categoría MÁS ESCASA que contiene con un tamaño
    # visible (≥ AREA_MINIMA de la imagen); así las clases poco frecuentes como
    # el ratón, que casi nunca es el objeto más grande, reúnen suficientes imágenes.
    # Se descartan imágenes con anotaciones "crowd" (sin cajas individuales).
    def visibles(img_id):
        im = imagenes[img_id]
        return {clase_de[a["category_id"]] for a in anotaciones[img_id]
                if a["area"] / (im["width"] * im["height"]) >= AREA_MINIMA}
    validas = [i for i, anns in anotaciones.items() if not any(a["iscrowd"] for a in anns) and visibles(i)]
    frecuencia = defaultdict(int)
    for i in validas:
        for c in visibles(i):
            frecuencia[c] += 1
    candidatas = defaultdict(list)
    for i in validas:
        candidatas[min(visibles(i), key=lambda c: frecuencia[c])].append(i)

    rng = random.Random(args.semilla)
    seleccion = []  # (img_id, clase, conjunto)
    for clase, ids in sorted(candidatas.items()):
        ids = sorted(ids)
        rng.shuffle(ids)
        n_prueba = min(args.prueba, len(ids) // 5)
        n_dev = min(args.desarrollo, len(ids) - n_prueba)
        seleccion += [(i, clase, "desarrollo") for i in ids[:n_dev]]
        seleccion += [(i, clase, "prueba") for i in ids[n_dev:n_dev + n_prueba]]
        print(f"{categorias[clase]['clave']:8} candidatas {len(ids):4} → "
              f"{n_dev} desarrollo + {n_prueba} prueba")

    def descargar(item):
        img_id, clase, conjunto = item
        im = imagenes[img_id]
        destino = DATOS_EJEMPLO / "cache" / im["file_name"]
        if not destino.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(URL_IMAGENES + im["file_name"], destino)
        return destino

    with ThreadPoolExecutor(max_workers=8) as ex:
        rutas = list(ex.map(descargar, seleccion))

    filas = []
    contador = defaultdict(int)
    for (img_id, clase, conjunto), ruta in zip(seleccion, rutas):
        im = imagenes[img_id]
        clave = categorias[clase]["clave"]
        k = contador[(conjunto, clase)]
        contador[(conjunto, clase)] += 1
        sesion = f"coco_{'d' if conjunto == 'desarrollo' else 'p'}_{clave}_{k // TAMANO_SESION:02d}"
        nombre = f"coco_{img_id:012d}.jpg"
        destino = DATOS_EJEMPLO / "procesadas" / conjunto / sesion / nombre
        destino.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(ruta) as pil:
            pil = pil.convert("RGB")
            pil.save(destino, "JPEG", quality=95)
            ph = str(imagehash.phash(pil))
        W, H = im["width"], im["height"]
        cajas = [(clase_de[a["category_id"]], (a["bbox"][0] + a["bbox"][2] / 2) / W,
                  (a["bbox"][1] + a["bbox"][3] / 2) / H, a["bbox"][2] / W, a["bbox"][3] / H)
                 for a in anotaciones[img_id]]
        escribir_etiquetas((DATOS_EJEMPLO / "anotaciones" / conjunto / sesion / nombre).with_suffix(".txt"), cajas)
        filas.append({"imagen": nombre, "conjunto": conjunto, "sesion": sesion, "fuente": "coco_val2017",
                      "original": im["file_name"], "ancho": W, "alto": H, "phash": ph,
                      "estado": "revisado", "revisado_en": "anotación original de COCO",
                      "notas": f"licencia: {licencias[im['license']]}; {im.get('coco_url', '')}"})

    escribir_manifiesto(DATOS_EJEMPLO, filas)
    print(f"\nDataset de ejemplo: {len(filas)} imágenes en {DATOS_EJEMPLO}")


if __name__ == "__main__":
    main()
