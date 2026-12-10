# Realidad aumentada espacial con detección de objetos

Aplicación web de realidad aumentada (WebXR + ARCore) que reconoce cinco categorías de objetos (**taza, botella, ratón, teclado y celular**) con un detector **YOLO11n adaptado mediante *fine-tuning***. El usuario selecciona un objeto detectado, consulta su ficha y coloca un panel informativo **anclado al entorno físico**, que permanece en su lugar al cambiar de punto de vista. **La detección se ejecuta localmente en el teléfono** con ONNX Runtime Web: no se envían imágenes a ningún servidor.

> Proyecto de la asignatura Inteligencia Artificial, Ingeniería en Computación, FES Aragón, UNAM.

## Estado del proyecto

| Componente | Estado |
|---|---|
| Cadena de datos (importación, pre-anotación, anotador, división por sesión) | Lista; probada con imágenes de ejemplo de COCO |
| Entrenamiento, evaluación contra el modelo original y exportación a ONNX | Lista; probada con el dataset de ejemplo |
| App de RA (`app/index.html`) y modo sin RA (`app/escritorio.html`) | Lista; el detector JavaScript se verificó en Chrome contra Python |
| **Dataset propio (fotos)** | **Pendiente:** seguir [docs/guia_captura.md](docs/guia_captura.md) |
| **Pruebas en el teléfono** | **Pendiente:** seguir [docs/pruebas_funcionales.md](docs/pruebas_funcionales.md) |
| Reporte técnico | Pendiente de los resultados con el dataset propio |

> Los modelos y resultados incluidos ahora corresponden al **dataset de ejemplo** (348 imágenes de COCO val2017) y solo demuestran que la cadena funciona de punta a punta. Se reemplazarán al entrenar con las fotos propias.

## Arquitectura

Ver [docs/arquitectura.md](docs/arquitectura.md) (diagrama de componentes y justificación de tecnologías). En resumen:

```
cámara (WebXR camera-access) → detector YOLO11n ONNX (local) → cuadros y selección → ficha del catálogo
      → rayo por la base del objeto (hit-test ARCore) → anclaje espacial → panel 3D (Three.js)
```

## Estructura

```
app/                       Aplicación web (se publica tal cual)
├── index.html             App de RA
├── escritorio.html        Modo de prueba sin RA (webcam o imagen)
├── viabilidad.html        Prueba de viabilidad de seguimiento y anclajes
├── catalogo.json          Fichas de las 5 categorías
├── js/                    detector.js (ONNX), app.js (WebXR), panel.js (panel 3D)
├── modelo/                detector.onnx + metadata.json (modelo exportado)
└── vendor/                three.js 0.160 y onnxruntime-web 1.30 (MIT), sin CDN
config/categorias.yaml     Categorías y su equivalencia con COCO
deteccion/comun.py         Rutas, categorías, manifiesto y etiquetas
herramientas/              importar_fotos, preanotar, anotador, dividir_dataset, ejemplo_coco
entrenamiento/             entrenar, evaluar, exportar, resumir_pruebas
modelos/                   Pesos adaptados (.pt)
resultados/                Evolución del entrenamiento, métricas, errores y ejemplos
notebooks/                 experimentacion.ipynb
docs/                      Arquitectura, guía de captura, pruebas, despliegue
```

## Requisitos de hardware

- **Teléfono:** Android compatible con [ARCore](https://developers.google.com/ar/devices), con Chrome actualizado (WebXR con `camera-access`, `hit-test` y `anchors`) y al menos 3 GB de RAM.
- **Entrenamiento:** cualquier computadora con Python 3.10 o superior. Se desarrolló en una laptop con AMD Ryzen 5 4600H (6 núcleos y 12 hilos), 8 GB de RAM y sin GPU. Una época con unas 300 imágenes a 416 px tarda alrededor de un minuto en CPU.

## Instalación

```bash
git clone https://github.com/cuevasedu04/realidadAumentada.git
cd realidadAumentada
python3 -m venv .venv && source .venv/bin/activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
```

## Ejecución de la app

La app es estática y se abre por HTTPS en Chrome para Android. Ver [docs/despliegue.md](docs/despliegue.md):

- **GitHub Pages:** `https://cuevasedu04.github.io/realidadAumentada/` (se publica con `.github/workflows/pages.yml`).
- **Red local:** `./herramientas/servir_app.sh` más la bandera de Chrome indicada.

Uso:
1. **Iniciar cámara y reconocimiento.**
2. Toca un cuadro para ver la ficha.
3. **Colocar panel.**
4. Muévete alrededor del panel.
5. **Eliminar** o **Reemplazar** el panel.

En **Ajustes y pruebas** se cambia el umbral de confianza y se descarga la bitácora de mediciones.

## Cadena del dataset y del modelo

```bash
# 1. Fotos propias en datos/originales/{desarrollo,prueba}/<sesión>/  (ver docs/guia_captura.md)
python -m herramientas.importar_fotos      # orientación, sin EXIF/GPS, 1280 px, casi duplicados
python -m herramientas.preanotar           # propuestas del YOLO original
python -m herramientas.anotador            # revisión manual en http://127.0.0.1:8765
python -m herramientas.dividir_dataset     # división por sesión y verificación de fugas
# 2. Modelo
python -m entrenamiento.entrenar --nombre adaptado
python -m entrenamiento.evaluar            # prueba: adaptado vs original (COCO)
python -m entrenamiento.exportar           # ONNX → app/modelo/ con verificación
# 3. Después de las pruebas en el teléfono (bitácoras en resultados/pruebas_ra/)
python -m entrenamiento.resumir_pruebas
```

Para repetir todo con el dataset de ejemplo: `python -m herramientas.ejemplo_coco` y después agrega `--datos datos_ejemplo` a cada comando.

## Licencias y atribuciones

- **Ultralytics YOLO11** y sus pesos preentrenados: AGPL-3.0 ([ultralytics/ultralytics](https://github.com/ultralytics/ultralytics)). El modelo adaptado deriva de ellos y se distribuye bajo la misma licencia.
- **ONNX Runtime Web** 1.30.0: MIT (Microsoft). **three.js** 0.160.0: MIT. Ambos se incluyen sin modificar en `app/vendor/`.
- **COCO 2017** (solo para el dataset de ejemplo, que no se redistribuye): anotaciones CC BY 4.0; cada imagen conserva su licencia de Flickr, registrada en `datos_ejemplo/manifiesto.csv`. Se descarga con `herramientas/ejemplo_coco.py`. Las figuras de `resultados/` y del notebook muestran algunas de esas imágenes con fines académicos y se reemplazarán con las fotos propias.
- **Dataset propio:** fotografías tomadas por el autor, sin datos personales.
