"""Fine-tuning de YOLO11 (preentrenado en COCO) para las cinco categorías.

Parte de los pesos preentrenados: Ultralytics conserva el backbone y el cuello
(neck) y reinicializa solo la última capa de la cabeza de detección para
nc = 5 clases. Después se actualizan los parámetros de toda la red (o solo de
las capas no congeladas si se usa --congelar) con el conjunto de entrenamiento;
la validación se usa para seleccionar la mejor época. El conjunto de prueba no
interviene aquí.

Uso:
  python -m entrenamiento.entrenar --nombre adaptado
  python -m entrenamiento.entrenar --nombre solo_cabeza --congelar 10   # configuración base
"""

import argparse
import json
import platform
import shutil
import time
from pathlib import Path

import torch
import ultralytics
import yaml
from ultralytics import YOLO

from deteccion.comun import DATOS, RAIZ


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", type=Path, default=DATOS)
    ap.add_argument("--nombre", default="adaptado")
    ap.add_argument("--modelo", default="yolo11n.pt", help="pesos preentrenados de partida")
    ap.add_argument("--epocas", type=int, default=60)
    ap.add_argument("--imgsz", type=int, default=416)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--paciencia", type=int, default=20)
    ap.add_argument("--congelar", type=int, default=0, help="número de capas iniciales congeladas")
    ap.add_argument("--fraccion", type=float, default=1.0, help="fracción del entrenamiento (pruebas rápidas)")
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--reanudar", action="store_true",
                    help="continúa un entrenamiento interrumpido desde runs/<nombre>/weights/last.pt")
    args = ap.parse_args()

    dataset = args.datos / "dataset" / "dataset.yaml"
    salida = RAIZ / "resultados" / "entrenamiento" / args.nombre
    salida.mkdir(parents=True, exist_ok=True)

    modelo = YOLO(args.modelo)
    print(f"Modelo de partida: {args.modelo} ({len(modelo.names)} clases originales de COCO)")
    hiper = dict(
        data=str(dataset), epochs=args.epocas, imgsz=args.imgsz, batch=args.batch,
        patience=args.paciencia, freeze=args.congelar or None, fraction=args.fraccion,
        seed=args.semilla, deterministic=True, device="cpu", workers=4,
        optimizer="AdamW", lr0=0.002, cos_lr=True, warmup_epochs=3,
        # Aumento de datos (solo en memoria durante el entrenamiento; no agrega
        # imágenes al dataset ni cuenta para los mínimos).
        hsv_h=0.015, hsv_s=0.6, hsv_v=0.4, degrees=5.0, translate=0.1, scale=0.5,
        fliplr=0.5, mosaic=1.0, close_mosaic=10,
        project=str(RAIZ / "runs"), name=args.nombre, exist_ok=True, plots=True, verbose=False,
    )
    inicio = time.time()
    if args.reanudar:
        YOLO(str(RAIZ / "runs" / args.nombre / "weights" / "last.pt")).train(resume=True)
    else:
        modelo.train(**hiper)
    duracion = time.time() - inicio

    run = RAIZ / "runs" / args.nombre
    (RAIZ / "modelos").mkdir(exist_ok=True)
    shutil.copy2(run / "weights" / "best.pt", RAIZ / "modelos" / f"{args.nombre}.pt")
    for archivo in ("results.csv", "results.png", "args.yaml", "labels.jpg",
                    "confusion_matrix_normalized.png", "BoxPR_curve.png"):
        if (run / archivo).exists():
            shutil.copy2(run / archivo, salida / archivo)

    registro = {
        "nombre": args.nombre, "modelo_partida": args.modelo, "dataset": str(dataset),
        "hiperparametros": {k: v for k, v in hiper.items() if k not in ("project", "name", "exist_ok")},
        "duracion_min": round(duracion / 60, 1),
        "entorno": {"python": platform.python_version(), "torch": str(torch.__version__),
                    "ultralytics": ultralytics.__version__, "cpu": platform.processor() or platform.machine(),
                    "hilos": torch.get_num_threads()},
    }
    with open(salida / "registro.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(registro, f, allow_unicode=True, sort_keys=False)
    print(json.dumps({"pesos": f"modelos/{args.nombre}.pt", "duracion_min": registro["duracion_min"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
