"""Exporta el modelo adaptado a ONNX para la inferencia local en el teléfono.

1. Exporta modelos/adaptado.pt a ONNX (entrada fija 1x3xNxN, sin NMS integrada).
2. Copia el modelo y sus metadatos (clases, tamaño de entrada, umbrales) a
   app/modelo/, que es lo que descarga y ejecuta la app con ONNX Runtime Web.
3. Verifica la exportación replicando en Python exactamente el preprocesamiento
   (letterbox) y la decodificación + NMS que hace la app en JavaScript, y
   compara el resultado con las predicciones de Ultralytics.

Uso: python -m entrenamiento.exportar [--modelo modelos/adaptado.pt] [--imgsz 416]
"""

import argparse
import json
import shutil
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image
from ultralytics import YOLO

from deteccion.comun import DATOS, RAIZ, cargar_categorias

UMBRAL_CONF, UMBRAL_IOU = 0.4, 0.45


def letterbox(im: Image.Image, n: int):
    """Escala conservando proporción y rellena con gris (114) hasta n x n."""
    escala = min(n / im.width, n / im.height)
    w, h = round(im.width * escala), round(im.height * escala)
    lienzo = Image.new("RGB", (n, n), (114, 114, 114))
    dx, dy = (n - w) // 2, (n - h) // 2
    lienzo.paste(im.resize((w, h), Image.Resampling.BILINEAR), (dx, dy))
    x = np.asarray(lienzo, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
    return x, escala, dx, dy


def decodificar(salida, escala, dx, dy, conf=UMBRAL_CONF, iou=UMBRAL_IOU):
    """salida: [1, 4 + nc, N] con (cx, cy, w, h) en píxeles de la entrada."""
    p = salida[0]
    puntuaciones = p[4:]
    clase = puntuaciones.argmax(0)
    confianza = puntuaciones.max(0)
    keep = confianza >= conf
    cx, cy, w, h = p[0][keep], p[1][keep], p[2][keep], p[3][keep]
    cajas = np.stack([(cx - w / 2 - dx) / escala, (cy - h / 2 - dy) / escala,
                      (cx + w / 2 - dx) / escala, (cy + h / 2 - dy) / escala], 1)
    return nms(cajas, confianza[keep], clase[keep], iou)


def nms(cajas, conf, clase, umbral):
    """NMS por clase (misma lógica que app/js/detector.js)."""
    orden = np.argsort(-conf)
    elegidas = []
    for i in orden:
        ok = True
        for j in elegidas:
            if clase[i] != clase[j]:
                continue
            ix = max(0, min(cajas[i, 2], cajas[j, 2]) - max(cajas[i, 0], cajas[j, 0]))
            iy = max(0, min(cajas[i, 3], cajas[j, 3]) - max(cajas[i, 1], cajas[j, 1]))
            inter = ix * iy
            union = ((cajas[i, 2] - cajas[i, 0]) * (cajas[i, 3] - cajas[i, 1]) +
                     (cajas[j, 2] - cajas[j, 0]) * (cajas[j, 3] - cajas[j, 1]) - inter)
            if union and inter / union > umbral:
                ok = False
                break
        if ok:
            elegidas.append(i)
    return [(int(clase[i]), cajas[i].tolist(), float(conf[i])) for i in elegidas]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo", type=Path, default=RAIZ / "modelos" / "adaptado.pt")
    ap.add_argument("--datos", type=Path, default=DATOS)
    ap.add_argument("--imgsz", type=int, default=416)
    args = ap.parse_args()

    modelo = YOLO(str(args.modelo))
    ruta_onnx = Path(modelo.export(format="onnx", imgsz=args.imgsz, opset=17, simplify=True,
                                   dynamic=False, nms=False))
    destino = RAIZ / "app" / "modelo"
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ruta_onnx, destino / "detector.onnx")
    categorias = cargar_categorias()
    meta = {"clases": [{"clave": c["clave"], "nombre": c["nombre"]} for c in categorias],
            "imgsz": args.imgsz, "umbral_confianza": UMBRAL_CONF, "umbral_iou": UMBRAL_IOU,
            "formato_salida": "[1, 4 + nc, N]: cx, cy, w, h en píxeles de la entrada + puntuación por clase",
            "origen": args.modelo.name, "exportado": datetime.now().isoformat(timespec="seconds"),
            "tamano_mb": round((destino / "detector.onnx").stat().st_size / 1e6, 2)}
    (destino / "metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

    # Verificación: misma imagen con Ultralytics (PyTorch) y con ONNX + decodificación propia.
    sesion = ort.InferenceSession(str(destino / "detector.onnx"), providers=["CPUExecutionProvider"])
    entrada = sesion.get_inputs()[0]
    print(f"ONNX: entrada {entrada.name} {entrada.shape}, salida {sesion.get_outputs()[0].shape}")
    imagenes = sorted((args.datos / "dataset" / "images" / "test").glob("*.jpg"))[:15]
    coinciden, total, tiempos = 0, 0, []
    for ruta in imagenes:
        im = Image.open(ruta).convert("RGB")
        x, escala, dx, dy = letterbox(im, args.imgsz)
        t = time.perf_counter()
        salida = sesion.run(None, {entrada.name: x})[0]
        tiempos.append((time.perf_counter() - t) * 1000)
        propias = decodificar(salida, escala, dx, dy)
        ref = modelo.predict(str(ruta), imgsz=args.imgsz, conf=UMBRAL_CONF, iou=UMBRAL_IOU, verbose=False)[0]
        ref = [(int(c), b) for c, b in zip(ref.boxes.cls.tolist(), ref.boxes.xyxy.tolist())]
        for c, b in ref:
            total += 1
            coinciden += any(pc == c and max(abs(u - v) for u, v in zip(b, pb)) < 0.03 * max(im.size)
                             for pc, pb, _ in propias)
    print(f"Verificación: {coinciden}/{total} detecciones de Ultralytics reproducidas con ONNX + "
          f"decodificación propia en {len(imagenes)} imágenes.")
    print(f"Inferencia ONNX en la laptop (CPU): {np.median(tiempos):.1f} ms (mediana)")
    print(f"Modelo para la app: {destino / 'detector.onnx'} ({meta['tamano_mb']} MB)")


if __name__ == "__main__":
    main()
