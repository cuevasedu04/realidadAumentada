# Arquitectura del sistema

```mermaid
flowchart LR
  subgraph Telefono["Teléfono Android: Chrome + ARCore (todo se ejecuta localmente)"]
    CAM["1. Captura de imágenes<br/>WebXR camera-access"] --> RED["Reducción a 416 px<br/>blitFramebuffer + readPixels"]
    RED --> INF["3. Inferencia local<br/>ONNX Runtime Web (WASM)"]
    MOD[("2. Modelo de detección<br/>YOLO11n adaptado (ONNX)")] --> INF
    INF --> DEC["Decodificación + NMS<br/>umbral configurable"]
    DEC --> UI["8. Interfaz<br/>cuadros, selección, ficha"]
    UI -- "toque sobre un objeto" --> ASO["5. Asociación detección-posición<br/>rayo por la base del cuadro"]
    SEG["4. Seguimiento espacial<br/>ARCore 6DoF + planos"] --> ASO
    ASO -- "hit-test (offsetRay)" --> ANC["6. Gestor de anclajes<br/>createAnchor / delete"]
    CAT[("7. Catálogo<br/>catalogo.json")] --> UI
    CAT --> PAN["Panel 3D (Three.js)"]
    ANC -- "pose del anclaje en cada cuadro" --> PAN
    SEG -- "pérdida o recuperación" --> UI
  end
  subgraph Laptop["Computadora (solo desarrollo)"]
    DS["Dataset propio<br/>fotos + anotación revisada"] --> FT["Fine-tuning YOLO11n<br/>Ultralytics, CPU"] --> EXP["Exportación ONNX<br/>y verificación"]
  end
  EXP -. "archivo estático" .-> MOD
```

## Componentes y tecnologías

| # | Componente | Implementación | Justificación |
|---|---|---|---|
| 1 | Captura de imágenes | WebXR Raw Camera Access (`camera-access`) en Chrome para Android | Entrega el fotograma de la cámara **alineado con la vista de RA**, de modo que las coordenadas de una detección corresponden a las de la pantalla y a las del rayo de *hit-test*. |
| 2 | Modelo de detección | YOLO11n (Ultralytics), *fine-tuning* desde pesos COCO y exportado a ONNX (416 px) | Es el detector moderno más ligero (2.6 M parámetros, 10 MB): se entrena en CPU y corre en el navegador del teléfono. COCO ya contiene las cinco categorías, lo que permite una comparación válida contra el modelo original. |
| 3 | Inferencia local | ONNX Runtime Web 1.30 (WebAssembly SIMD), servido dentro de la app | No envía imágenes a ningún servidor y funciona sin conexión una vez cargada la app. WebAssembly está disponible en todos los Chrome para Android. |
| 4 | Seguimiento espacial | ARCore mediante WebXR (`immersive-ar`, espacio `local`) | Seguimiento 6DoF (odometría visual-inercial) y detección de planos del propio sistema, sin instalar una app nativa. |
| 5 | Asociación detección-posición | Rayo desde la cámara que pasa por un punto cercano a la base del cuadro seleccionado (`requestHitTestSource` con `offsetRay`) | La base del objeto suele estar sobre la superficie de apoyo, así que el rayo impacta la mesa junto al objeto. Si no hay superficie en esa dirección, el usuario elige un punto con la retícula (colocación manual, que el enunciado permite). |
| 6 | Gestor de anclajes | `XRHitTestResult.createAnchor()`, `frame.trackedAnchors` y `anchor.delete()` | ARCore corrige la pose del anclaje conforme refina su mapa, por lo que el panel permanece en su sitio al cambiar de punto de vista. |
| 7 | Catálogo | `app/catalogo.json` | Fichas con nombre, descripción (30–60 palabras), función y características. |
| 8 | Interfaz | Overlay DOM de WebXR (canvas 2D y botones) más Three.js para el panel 3D | Los cuadros y la ficha son 2D (información de la detección); el panel es un objeto 3D cuya posición depende del anclaje. |

## Flujo de una selección

1. Cada cuadro, si el detector está libre, se reduce el fotograma de la cámara a 416 px y se lanza una inferencia asíncrona.
2. Las detecciones se dibujan sobre la vista. Las que tienen confianza menor al umbral aparecen punteadas como «dudosas» y no se pueden seleccionar.
3. Al tocar un cuadro se muestra la ficha y se mide el tiempo hasta pintarla.
4. «Colocar panel» des-proyecta el punto (centro horizontal, 85 % de la altura del cuadro) con la matriz de proyección de la vista y crea una fuente de *hit-test* con ese rayo.
5. Con el primer impacto se crea el anclaje y el panel. En cada cuadro, el panel toma la pose de `anchorSpace` y solo gira sobre su eje vertical para mirar al usuario.
6. Si el seguimiento se pierde, la detección se pausa, los paneles se ocultan y aparece un aviso. Al recuperarse, los paneles reaparecen en su anclaje.
