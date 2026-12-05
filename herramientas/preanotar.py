"""Pre-anota las fotos importadas con el YOLO original preentrenado en COCO.

Propone cuadros para las cinco categorías (traduciendo los índices COCO a los
del proyecto). Las propuestas quedan con estado "preanotado" y DEBEN revisarse
en el anotador (herramientas/anotador.py) antes de usarse: la revisión humana
corrige cuadros mal ubicados, agrega instancias omitidas y elimina falsos
positivos. Las fotos ya anotadas o revisadas no se modifican.

Uso: python -m herramientas.preanotar [--datos datos] [--modelo yolo11s.pt] [--conf 0.25]
"""

import argparse
from pathlib import Path

from ultralytics import YOLO

from deteccion.comun import (DATOS, escribir_etiquetas, escribir_manifiesto, leer_manifiesto,
                             mapa_coco, ruta_etiqueta, ruta_imagen)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", type=Path, default=DATOS)
    ap.add_argument("--modelo", default="yolo11s.pt")
    ap.add_argument("--conf", type=float, default=0.25)
    args = ap.parse_args()

    filas = leer_manifiesto(args.datos)
    pendientes = [f for f in filas if f["estado"] == "sin_anotar"]
    if not pendientes:
        print("No hay fotos pendientes de pre-anotar.")
        return
    modelo = YOLO(args.modelo)
    coco_a_propia = mapa_coco()
    for i, f in enumerate(pendientes, 1):
        r = modelo.predict(str(ruta_imagen(args.datos, f)), conf=args.conf,
                           classes=list(coco_a_propia), verbose=False)[0]
        cajas = [(coco_a_propia[int(c)], *map(float, xywhn))
                 for c, xywhn in zip(r.boxes.cls.tolist(), r.boxes.xywhn.tolist())]
        escribir_etiquetas(ruta_etiqueta(args.datos, f), cajas)
        f["estado"] = "preanotado"
        f["notas"] = f"preanotado con {args.modelo} (conf ≥ {args.conf}): {len(cajas)} cuadros"
        if i % 25 == 0:
            print(f"  {i}/{len(pendientes)}")
    escribir_manifiesto(args.datos, filas)
    print(f"Pre-anotadas {len(pendientes)} fotos. Revísalas con: python -m herramientas.anotador")


if __name__ == "__main__":
    main()
