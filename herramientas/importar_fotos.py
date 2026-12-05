"""Importa las fotos originales al dataset.

Para cada foto de datos/originales/<conjunto>/<sesión>/:
  * corrige la orientación según EXIF y elimina todos los metadatos (incluido GPS);
  * redimensiona el lado mayor a 1280 px y la guarda como JPEG;
  * calcula un hash perceptual (pHash) para detectar fotos casi idénticas.

Se descartan los casi duplicados dentro de una sesión y se reportan como error
las fotos de prueba casi idénticas a alguna de desarrollo (fuga de datos).

Uso: python -m herramientas.importar_fotos [--origen datos/originales] [--datos datos]
"""

import argparse
import sys
from pathlib import Path

import imagehash
from PIL import Image, ImageOps

from deteccion.comun import DATOS, EXTENSIONES, escribir_manifiesto, leer_manifiesto

LADO_MAXIMO = 1280
UMBRAL_DUPLICADO = 4   # distancia de Hamming entre pHash (64 bits) dentro de una sesión
UMBRAL_FUGA = 8        # distancia máxima permitida entre una foto de prueba y una de desarrollo


def procesar(origen: Path, destino: Path) -> tuple[int, int, str]:
    with Image.open(origen) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((LADO_MAXIMO, LADO_MAXIMO), Image.Resampling.LANCZOS)
        destino.parent.mkdir(parents=True, exist_ok=True)
        im.save(destino, "JPEG", quality=92, optimize=True)  # sin exif=: se descartan metadatos
        return im.width, im.height, str(imagehash.phash(im))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--origen", type=Path, default=DATOS / "originales")
    ap.add_argument("--datos", type=Path, default=DATOS)
    args = ap.parse_args()

    filas = {(f["conjunto"], f["sesion"], f["original"]): f for f in leer_manifiesto(args.datos)}
    nuevas = descartadas = 0
    for conjunto in ("desarrollo", "prueba"):
        for sesion_dir in sorted(p for p in (args.origen / conjunto).glob("*") if p.is_dir()):
            sesion = sesion_dir.name
            hashes_sesion = [imagehash.hex_to_hash(f["phash"]) for f in filas.values()
                             if f["sesion"] == sesion and f["conjunto"] == conjunto]
            fotos = sorted(p for p in sesion_dir.iterdir() if p.suffix.lower() in EXTENSIONES)
            for n, foto in enumerate(fotos, start=1):
                clave = (conjunto, sesion, foto.name)
                if clave in filas:
                    continue
                nombre = f"{sesion}_{n:03d}.jpg"
                destino = args.datos / "procesadas" / conjunto / sesion / nombre
                ancho, alto, ph = procesar(foto, destino)
                h = imagehash.hex_to_hash(ph)
                if any(h - otro <= UMBRAL_DUPLICADO for otro in hashes_sesion):
                    destino.unlink()
                    descartadas += 1
                    print(f"  casi duplicado descartado: {conjunto}/{sesion}/{foto.name}")
                    continue
                hashes_sesion.append(h)
                filas[clave] = {"imagen": nombre, "conjunto": conjunto, "sesion": sesion,
                                "fuente": "propia", "original": foto.name, "ancho": ancho,
                                "alto": alto, "phash": ph, "estado": "sin_anotar"}
                nuevas += 1

    # Fuga entre conjuntos: fotos de prueba demasiado parecidas a las de desarrollo.
    dev = [(f, imagehash.hex_to_hash(f["phash"])) for f in filas.values() if f["conjunto"] == "desarrollo"]
    fugas = []
    for f in filas.values():
        if f["conjunto"] != "prueba":
            continue
        h = imagehash.hex_to_hash(f["phash"])
        cercana = min(dev, key=lambda d: h - d[1], default=None)
        if cercana and h - cercana[1] <= UMBRAL_FUGA:
            fugas.append((f["imagen"], cercana[0]["imagen"], h - cercana[1]))

    escribir_manifiesto(args.datos, list(filas.values()))
    total = {c: sum(f["conjunto"] == c for f in filas.values()) for c in ("desarrollo", "prueba")}
    print(f"Importadas {nuevas} fotos nuevas, {descartadas} casi duplicadas descartadas.")
    print(f"Total: {total['desarrollo']} de desarrollo y {total['prueba']} de prueba.")
    if fugas:
        print("\nERROR: fotos de prueba casi idénticas a fotos de desarrollo:")
        for a, b, d in fugas:
            print(f"  {a} ~ {b} (distancia {d})")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
