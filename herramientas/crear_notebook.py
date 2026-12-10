"""Genera notebooks/experimentacion.ipynb (se ejecuta después con nbconvert).

Uso: python -m herramientas.crear_notebook
"""

import nbformat as nbf

from deteccion.comun import RAIZ

C = []
md = lambda t: C.append(nbf.v4.new_markdown_cell(t.strip()))
code = lambda t: C.append(nbf.v4.new_code_cell(t.strip()))

md("""
# Detección de objetos para realidad aumentada: experimentación

Notebook del detector de la aplicación de RA. Documenta:

1. Descripción del dataset
2. Preparación de datos
3. Arquitectura del modelo
4. Configuración de la transferencia de aprendizaje
5. Entrenamiento
6. Métricas y resultados
7. Comparación experimental
8. Visualización de detecciones
9. Exportación del modelo
10. Conclusiones del entrenamiento

Usa los mismos módulos del repositorio (`deteccion/`, `herramientas/`, `entrenamiento/`). Por defecto **lee los resultados del entrenamiento ya realizado** (`resultados/`), porque entrenar en CPU tarda alrededor de una hora; para repetirlo, cambia `ENTRENAR = True`.
""")
md("## 0. Entorno")
code("""
import os, sys
from pathlib import Path
if "google.colab" in sys.modules and not Path("realidadAumentada").exists():
    !git clone https://github.com/cuevasedu04/realidadAumentada.git
    %pip install -q ultralytics onnx onnxruntime imagehash
raiz = Path.cwd()
for c in [raiz, raiz.parent, raiz / "realidadAumentada"]:
    if (c / "deteccion").is_dir():
        raiz = c; break
os.chdir(raiz); sys.path.insert(0, str(raiz))

import json, platform, yaml, numpy as np, pandas as pd, matplotlib.pyplot as plt, torch, ultralytics
from PIL import Image
from deteccion.comun import DATOS, DATOS_EJEMPLO, cargar_categorias, nombres_clases, leer_etiquetas
DATOS_USADOS = DATOS if (DATOS / "manifiesto.csv").exists() else DATOS_EJEMPLO
ENTRENAR = False
print("Datos:", DATOS_USADOS.relative_to(raiz))
print(f"Python {platform.python_version()} · torch {torch.__version__} · ultralytics {ultralytics.__version__}")
AZUL, NARANJA, REJILLA = "#2a78d6", "#eb6834", "#e4e3de"
plt.rcParams.update({"figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False})
""")

md("## 1. Descripción del dataset")
code("""
manifiesto = pd.read_csv(DATOS_USADOS / "manifiesto.csv")
print(f"{len(manifiesto)} imágenes originales · {manifiesto.sesion.nunique()} sesiones · fuente: {manifiesto.fuente.unique().tolist()}")
pd.DataFrame(cargar_categorias())[["clave", "nombre", "coco_id", "coco_nombre"]]
""")
code("""
resumen = json.loads((DATOS_USADOS / "dataset" / "resumen.json").read_text())
tabla = pd.DataFrame({s: resumen[s]["instancias"] for s in ("train", "val", "test")})
tabla.loc["imágenes"] = [resumen[s]["imagenes"] for s in ("train", "val", "test")]
tabla.loc["sesiones"] = [resumen[s]["sesiones"] for s in ("train", "val", "test")]
tabla
""")
code("""
fig, ax = plt.subplots(figsize=(7, 2.8))
clases = nombres_clases(); x = np.arange(len(clases))
for k, (s, color) in enumerate([("train", AZUL), ("val", NARANJA), ("test", "#1baf7a")]):
    ax.bar(x + (k - 1) * 0.27, [resumen[s]["instancias"][c] for c in clases], 0.25, color=color, label=s)
ax.set_xticks(x, clases); ax.set_ylabel("Instancias anotadas"); ax.legend(frameon=False)
ax.yaxis.grid(True, color=REJILLA); ax.set_axisbelow(True); plt.tight_layout(); plt.show()
""")
code("""
# Ejemplos del conjunto de entrenamiento con sus anotaciones
COLORES = ["#e5533d", "#2a78d6", "#1baf7a", "#eda100", "#b05cd6"]
imgs = sorted((DATOS_USADOS / "dataset" / "images" / "train").glob("*.jpg"))[::37][:6]
fig, axes = plt.subplots(2, 3, figsize=(12, 7))
for ax, ruta in zip(axes.flat, imgs):
    im = Image.open(ruta); ax.imshow(im); ax.axis("off")
    for c, cx, cy, w, h in leer_etiquetas(DATOS_USADOS / "dataset" / "labels" / "train" / (ruta.stem + ".txt")):
        ax.add_patch(plt.Rectangle(((cx - w/2) * im.width, (cy - h/2) * im.height), w * im.width, h * im.height,
                                   fill=False, color=COLORES[c], lw=2))
        ax.text((cx - w/2) * im.width, (cy - h/2) * im.height, clases[c], color="white", fontsize=8, backgroundcolor=COLORES[c])
plt.tight_layout(); plt.show()
""")

md("""
## 2. Preparación de datos

1. `herramientas/importar_fotos.py`: corrige la orientación EXIF, **elimina los metadatos (GPS)**, redimensiona a 1280 px y descarta casi duplicados con *hash* perceptual (pHash).
2. `herramientas/preanotar.py` y `herramientas/anotador.py`: el YOLO original propone cuadros y cada imagen se **revisa manualmente**. Las revisiones quedan en `revision.csv`.
3. `herramientas/dividir_dataset.py`: división **por sesión completa** (entrenamiento y validación salen de las sesiones de desarrollo; prueba, de sesiones en lugares distintos) y verificación de fugas con pHash entre conjuntos.
4. El aumento de datos (mosaico, cambios de color HSV, escala, traslación, giro y volteo horizontal) se aplica **solo en memoria** durante el entrenamiento: no agrega archivos ni cuenta para los mínimos.
""")
code("""
!{sys.executable} -m herramientas.dividir_dataset --datos {DATOS_USADOS} 2>&1 | tail -8
""")

md("## 3. Arquitectura del modelo")
code("""
from ultralytics import YOLO
original = YOLO("yolo11n.pt")
print("Clases originales:", len(original.names))
print({c["coco_id"]: original.names[c["coco_id"]] for c in cargar_categorias()})
original.info(detailed=False)
cabeza = original.model.model[-1]
print("Cabeza de detección:", type(cabeza).__name__, "· nc =", cabeza.nc, "· escalas (strides) =", cabeza.stride.tolist())
""")
md("""
YOLO11n tiene tres partes. El **backbone** (bloques C3k2 y SPPF con atención C2PSA) extrae características. El **cuello** (FPN/PAN) las fusiona en tres escalas (8, 16 y 32 px). La **cabeza** *anchor-free* desacoplada predice, por cada celda, la caja (con distribución DFL) y una puntuación por clase.
""")

md("## 4. Configuración de la transferencia de aprendizaje")
code("""
registro = yaml.safe_load(open("resultados/entrenamiento/adaptado/registro.yaml"))
pd.Series(registro["hiperparametros"]).to_frame("valor")
""")
code("""
adaptado = YOLO("modelos/adaptado.pt")
c_o, c_a = original.model.model[-1], adaptado.model.model[-1]
print(f"Salidas de clase: original {c_o.nc} → adaptado {c_a.nc}")
# Cuánto cambiaron los pesos del backbone respecto a los preentrenados (prueba de fine-tuning real)
po, pa = dict(original.model.named_parameters()), dict(adaptado.model.named_parameters())
cambios = {n: float((pa[n] - po[n]).norm() / (po[n].norm() + 1e-12)) for n in po if n in pa and po[n].shape == pa[n].shape}
serie = pd.Series(cambios)
print(f"Tensores comparados: {len(serie)} · cambio relativo medio {serie.mean():.3f} · tensores sin cambio: {(serie < 1e-6).sum()}")
""")
md("""
Al partir de `yolo11n.pt` con un dataset de 5 clases, Ultralytics conserva los pesos del backbone y el cuello y **reinicializa solo las capas finales de clasificación** de la cabeza (80 → 5 salidas). Después actualiza **todos** los parámetros con AdamW (`lr0` = 0.002, coseno, 3 épocas de calentamiento). La celda anterior muestra que los pesos del backbone cambiaron respecto a los preentrenados: hubo un *fine-tuning* real, no solo un cambio de etiquetas.
""")

md("## 5. Entrenamiento")
code("""
if ENTRENAR:
    !{sys.executable} -m entrenamiento.entrenar --datos {DATOS_USADOS} --nombre adaptado
r = pd.read_csv("resultados/entrenamiento/adaptado/results.csv")
r.columns = [c.strip() for c in r.columns]
fig, axes = plt.subplots(1, 3, figsize=(13, 3.2))
for ax, (tr, va, titulo) in zip(axes[:2], [("train/box_loss", "val/box_loss", "Pérdida de caja"), ("train/cls_loss", "val/cls_loss", "Pérdida de clasificación")]):
    ax.plot(r.epoch, r[tr], color=AZUL, label="entrenamiento"); ax.plot(r.epoch, r[va], color=NARANJA, label="validación")
    ax.set_title(titulo, loc="left"); ax.set_xlabel("época"); ax.legend(frameon=False)
axes[2].plot(r.epoch, r["metrics/mAP50(B)"], color=AZUL, label="mAP@0.5")
axes[2].plot(r.epoch, r["metrics/mAP50-95(B)"], color=NARANJA, label="mAP@0.5:0.95")
axes[2].set_title("Validación", loc="left"); axes[2].set_xlabel("época"); axes[2].legend(frameon=False)
plt.tight_layout(); plt.show()
mejor = r.loc[r["metrics/mAP50(B)"].idxmax()]
print(f"Mejor época (validación): {int(mejor.epoch)} · mAP@0.5 = {mejor['metrics/mAP50(B)']:.3f} · duración {registro['duracion_min']} min")
""")

md("## 6. Métricas y resultados (conjunto de prueba)")
code("""
metricas = json.loads(open("resultados/evaluacion/metricas.json").read())
pd.DataFrame({"adaptado": metricas["adaptado"], "original (COCO, 5 clases)": metricas["original_coco_restringido"]}).T.round(3)
""")
code("""
pd.read_csv("resultados/evaluacion/por_clase.csv").pivot(index="clase", columns="modelo").round(3)
""")
code("""
from IPython.display import Image as Img, display
display(Img("resultados/evaluacion/adaptado/confusion_matrix_normalized.png", width=520))
""")

md("## 7. Comparación experimental")
code("""
display(Img("resultados/evaluacion/comparacion_por_clase.png", width=620))
errores = pd.read_csv("resultados/evaluacion/errores_deteccion.csv")
print("Errores del modelo adaptado con el umbral de la app:", metricas["errores_con_umbral"])
errores.head(15)
""")

md("## 8. Visualización de detecciones")
code("""
ejemplos = sorted(Path("resultados/evaluacion/ejemplos").glob("*.jpg"))
fig, axes = plt.subplots((len(ejemplos) + 2) // 3, 3, figsize=(13, 4.2 * ((len(ejemplos) + 2) // 3)))
for ax in axes.flat: ax.axis("off")
for ax, ruta in zip(axes.flat, ejemplos):
    ax.imshow(Image.open(ruta)); ax.set_title(ruta.stem.replace("_", " "), fontsize=9)
plt.tight_layout(); plt.show()
""")
md("En blanco, las anotaciones reales; en color, las predicciones del modelo adaptado con su confianza.")

md("## 9. Exportación del modelo")
code("""
import onnxruntime as ort
from entrenamiento.exportar import letterbox, decodificar
meta = json.loads(open("app/modelo/metadata.json").read())
s = ort.InferenceSession("app/modelo/detector.onnx", providers=["CPUExecutionProvider"])
print(meta["tamano_mb"], "MB · entrada", s.get_inputs()[0].shape, "· salida", s.get_outputs()[0].shape)
ruta = sorted((DATOS_USADOS / "dataset" / "images" / "test").glob("*.jpg"))[0]
x, esc, dx, dy = letterbox(Image.open(ruta).convert("RGB"), meta["imgsz"])
[(clases[c], round(p, 2)) for c, _, p in decodificar(s.run(None, {s.get_inputs()[0].name: x})[0], esc, dx, dy)]
""")
md("""
El modelo se exporta a ONNX (opset 17, entrada fija de 416 × 416, sin NMS integrada). La app lo ejecuta con ONNX Runtime Web y aplica en JavaScript el mismo *letterbox*, la decodificación y el NMS por clase. `entrenamiento/exportar.py` verifica que esta cadena reproduce las detecciones de Ultralytics.
""")

md("## 10. Conclusiones del entrenamiento")
md("_(Se completan con los resultados del dataset propio.)_")

nb = nbf.v4.new_notebook()
nb["cells"] = C
nb["metadata"] = {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}}
(RAIZ / "notebooks").mkdir(exist_ok=True)
nbf.write(nb, RAIZ / "notebooks" / "experimentacion.ipynb")
print("ok")
