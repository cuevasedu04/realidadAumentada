"""Evalúa el modelo adaptado y lo compara con el modelo original (COCO) en el
conjunto de prueba independiente.

* Métricas de Ultralytics (precision, recall, mAP@0.5 y mAP@0.5:0.95), globales y
  por categoría, para ambos modelos.
* El modelo original predice 80 clases de COCO: se restringe a las cinco
  equivalentes y las etiquetas de prueba se traducen a sus índices COCO, de modo
  que ambos modelos se evalúan sobre exactamente las mismas imágenes y cuadros.
* Análisis de errores del modelo adaptado con el umbral de operación de la app:
  cada error se clasifica como no detectado, falso positivo, clase incorrecta o
  mala localización. Se dibujan ejemplos de aciertos y errores.

Uso: python -m entrenamiento.evaluar [--datos datos] [--conf 0.4]
"""

import argparse
import csv
import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO

from deteccion.comun import DATOS, RAIZ, cargar_categorias, leer_etiquetas

COLORES = ["#e5533d", "#2a78d6", "#1baf7a", "#eda100", "#b05cd6"]
AZUL, NARANJA = "#2a78d6", "#eb6834"


def metricas_por_clase(res, indices, nombres):
    """Extrae P, R, AP50 y AP50-95 por clase de un objeto de métricas de Ultralytics."""
    box = res.box
    pos = {int(c): i for i, c in enumerate(res.ap_class_index)}
    filas = {}
    for idx, nombre in zip(indices, nombres):
        i = pos.get(idx)
        filas[nombre] = None if i is None else {
            "precision": float(box.p[i]), "recall": float(box.r[i]),
            "map50": float(box.ap50[i]), "map50_95": float(box.ap[i])}
    return filas


def globales(res):
    return {"precision": float(res.box.mp), "recall": float(res.box.mr),
            "map50": float(res.box.map50), "map50_95": float(res.box.map)}


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def a_xyxy(cx, cy, w, h, W, H):
    return [(cx - w / 2) * W, (cy - h / 2) * H, (cx + w / 2) * W, (cy + h / 2) * H]


def analizar_errores(modelo, imagenes, etiquetas_dir, conf, nombres):
    """Empareja predicciones y anotaciones (IoU >= 0.5, mismo tipo de clase) y
    clasifica cada discrepancia."""
    registros, por_imagen = [], {}
    for ruta in imagenes:
        r = modelo.predict(str(ruta), conf=conf, verbose=False)[0]
        W, H = r.orig_shape[1], r.orig_shape[0]
        gt = [(c, a_xyxy(cx, cy, w, h, W, H)) for c, cx, cy, w, h in
              leer_etiquetas(etiquetas_dir / (ruta.stem + ".txt"))]
        pred = [(int(c), b, float(p)) for c, b, p in
                zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist(), r.boxes.conf.tolist())]
        usados_gt, errores = set(), []
        for pc, pb, pp in sorted(pred, key=lambda x: -x[2]):
            mejor, j_mejor = 0.0, None
            for j, (gc, gb) in enumerate(gt):
                if j not in usados_gt and gc == pc and iou(pb, gb) > mejor:
                    mejor, j_mejor = iou(pb, gb), j
            if mejor >= 0.5:
                usados_gt.add(j_mejor)
                continue
            # No coincide con ningún objeto de su clase: ¿solapa otro objeto?
            otro = max(((iou(pb, gb), gc, j) for j, (gc, gb) in enumerate(gt)), default=(0, None, None))
            if otro[0] >= 0.5 and otro[1] != pc:
                tipo, real = "clase_incorrecta", nombres[otro[1]]
                usados_gt.add(otro[2])
            elif mejor >= 0.1:
                tipo, real = "mala_localizacion", nombres[pc]
                usados_gt.add(j_mejor)
            else:
                tipo, real = "falso_positivo", ""
            errores.append({"imagen": ruta.name, "tipo": tipo, "predicha": nombres[pc], "real": real,
                            "confianza": round(pp, 3), "iou": round(max(mejor, otro[0]), 3)})
        for j, (gc, gb) in enumerate(gt):
            if j not in usados_gt:
                area = (gb[2] - gb[0]) * (gb[3] - gb[1]) / (W * H)
                errores.append({"imagen": ruta.name, "tipo": "no_detectado", "predicha": "",
                                "real": nombres[gc], "confianza": "", "iou": "",
                                "area_relativa": round(area, 4)})
        registros += errores
        por_imagen[ruta] = (r, gt, pred, errores)
    return registros, por_imagen


def dibujar(ruta, gt, pred, nombres, destino, titulo):
    im = Image.open(ruta).convert("RGB")
    d = ImageDraw.Draw(im)
    grosor = max(2, im.width // 250)
    try:
        fuente = ImageFont.truetype("DejaVuSans-Bold.ttf", max(14, im.width // 40))
    except OSError:
        fuente = ImageFont.load_default()
    for c, b in gt:
        d.rectangle(b, outline="white", width=grosor)
    for c, b, p in pred:
        d.rectangle(b, outline=COLORES[c], width=grosor + 1)
        texto = f"{nombres[c]} {p:.2f}"
        d.rectangle([b[0], b[1] - fuente.size - 4, b[0] + d.textlength(texto, font=fuente) + 6, b[1]], fill=COLORES[c])
        d.text((b[0] + 3, b[1] - fuente.size - 3), texto, fill="white", font=fuente)
    d.text((8, 8), titulo, fill="white", font=fuente, stroke_width=2, stroke_fill="black")
    im.thumbnail((900, 900))
    im.save(destino, quality=88)


def grafica_comparacion(por_clase, nombres, destino):
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    y = np.arange(len(nombres))[::-1]
    for k, (modelo, color, etiqueta) in enumerate([("original", AZUL, "YOLO11n original (COCO)"),
                                                   ("adaptado", NARANJA, "YOLO11n adaptado")]):
        valores = [(por_clase[modelo][n] or {}).get("map50", np.nan) for n in nombres]
        desp = 0.13 if k == 0 else -0.13
        ax.scatter(valores, y + desp, s=46, color=color, label=etiqueta, zorder=3)
        for v, yy in zip(valores, y):
            if not np.isnan(v):
                ax.text(v, yy + desp + (0.18 if k == 0 else -0.36), f"{v:.2f}", fontsize=6.5,
                        color="#5f5e58", ha="center")
    ax.set_yticks(y, [cargar_categorias()[i]["nombre"] for i in range(len(nombres))])
    ax.set_xlim(0, 1.02)
    ax.set_xlabel("mAP@0.5 en el conjunto de prueba")
    ax.xaxis.grid(True, color="#e4e3de", linewidth=0.6)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.45, 1.0), ncols=2, fontsize=8)
    fig.savefig(destino, dpi=200, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", type=Path, default=DATOS)
    ap.add_argument("--modelo", type=Path, default=RAIZ / "modelos" / "adaptado.pt")
    ap.add_argument("--original", default="yolo11n.pt")
    ap.add_argument("--imgsz", type=int, default=416)
    ap.add_argument("--conf", type=float, default=0.4, help="umbral de operación de la app")
    args = ap.parse_args()

    categorias = cargar_categorias()
    nombres = [c["clave"] for c in categorias]
    dataset = args.datos / "dataset"
    salida = RAIZ / "resultados" / "evaluacion"
    if salida.exists():
        shutil.rmtree(salida)
    (salida / "ejemplos").mkdir(parents=True)

    # 1) Modelo adaptado.
    adaptado = YOLO(str(args.modelo))
    res_a = adaptado.val(data=str(dataset / "dataset.yaml"), split="test", imgsz=args.imgsz,
                         device="cpu", plots=True, project=str(salida), name="adaptado",
                         exist_ok=True, verbose=False)

    # 2) Modelo original: etiquetas de prueba traducidas a índices COCO.
    tmp = salida / "_prueba_coco"
    (tmp / "labels" / "test").mkdir(parents=True)
    # Copia (no enlace simbólico): Ultralytics resuelve los enlaces y buscaría las
    # etiquetas originales de 5 clases en lugar de las traducidas a índices COCO.
    shutil.copytree(dataset / "images" / "test", tmp / "images" / "test")
    for lbl in (dataset / "labels" / "test").glob("*.txt"):
        cajas = leer_etiquetas(lbl)
        (tmp / "labels" / "test" / lbl.name).write_text(
            "".join(f"{categorias[c]['coco_id']} {x} {y} {w} {h}\n" for c, x, y, w, h in cajas))
    original = YOLO(args.original)
    (tmp / "coco.yaml").write_text(yaml.safe_dump({"path": str(tmp.resolve()), "train": "images/test",
                                                   "val": "images/test", "test": "images/test",
                                                   "names": original.names}))
    ids_coco = [c["coco_id"] for c in categorias]
    res_o = original.val(data=str(tmp / "coco.yaml"), split="test", imgsz=args.imgsz, device="cpu",
                         classes=ids_coco, plots=False, project=str(salida), name="original",
                         exist_ok=True, verbose=False)

    por_clase = {"adaptado": metricas_por_clase(res_a, range(5), nombres),
                 "original": metricas_por_clase(res_o, ids_coco, nombres)}
    resumen = {"imagenes_prueba": len(list((dataset / "images" / "test").glob("*.jpg"))),
               "imgsz": args.imgsz,
               "adaptado": globales(res_a), "original_coco_restringido": globales(res_o),
               "velocidad_ms_por_imagen_cpu_laptop": {k: round(v, 2) for k, v in res_a.speed.items()}}

    # 3) Errores del modelo adaptado con el umbral de operación.
    imagenes = sorted((dataset / "images" / "test").glob("*.jpg"))
    errores, por_imagen = analizar_errores(adaptado, imagenes, dataset / "labels" / "test", args.conf, nombres)
    campos = ["imagen", "tipo", "predicha", "real", "confianza", "iou", "area_relativa"]
    with open(salida / "errores_deteccion.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        w.writerows(errores)
    tipos = {}
    for e in errores:
        tipos[e["tipo"]] = tipos.get(e["tipo"], 0) + 1
    resumen["errores_con_umbral"] = {"conf": args.conf, "por_tipo": tipos}

    # 4) Ejemplos: aciertos (varios objetos, sin errores) y un ejemplo por tipo de error.
    aciertos = [r for r, (_, gt, pred, errs) in por_imagen.items() if not errs and len(gt) >= 2][:4]
    for i, ruta in enumerate(aciertos):
        _, gt, pred, _ = por_imagen[ruta]
        dibujar(ruta, gt, pred, nombres, salida / "ejemplos" / f"acierto_{i + 1}.jpg", "Acierto")
    dibujados = {}
    for e in errores:
        n = dibujados.get(e["tipo"], 0) + 1
        if n > 2:
            continue
        dibujados[e["tipo"]] = n
        ruta = dataset / "images" / "test" / e["imagen"]
        _, gt, pred, _ = por_imagen[ruta]
        dibujar(ruta, gt, pred, nombres, salida / "ejemplos" / f"error_{e['tipo']}_{n}.jpg",
                f"{e['tipo'].replace('_', ' ')}: {e['real'] or e['predicha']}")

    grafica_comparacion(por_clase, nombres, salida / "comparacion_por_clase.png")
    with open(salida / "por_clase.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["modelo", "clase", "precision", "recall", "map50", "map50_95"])
        for modelo, filas in por_clase.items():
            for n, m in filas.items():
                w.writerow([modelo, n] + ([round(m[k], 4) for k in ("precision", "recall", "map50", "map50_95")]
                                          if m else ["", "", "", ""]))
    resumen["por_clase"] = por_clase
    (salida / "metricas.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2))
    shutil.rmtree(tmp)

    print(f"{'modelo':28} {'P':>6} {'R':>6} {'mAP50':>6} {'mAP50-95':>8}")
    for etiqueta, g in (("adaptado", resumen["adaptado"]), ("original (COCO, 5 clases)", resumen["original_coco_restringido"])):
        print(f"{etiqueta:28} {g['precision']:6.3f} {g['recall']:6.3f} {g['map50']:6.3f} {g['map50_95']:8.3f}")
    print(f"Errores con conf ≥ {args.conf}: {tipos}")
    print(f"Resultados en {salida}")


if __name__ == "__main__":
    main()
