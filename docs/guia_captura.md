# Guía de captura de fotografías

Esta guía define cómo tomar y organizar las fotos del dataset. Seguirla evita los dos problemas que más afectan la evaluación de un detector: **fotos casi idénticas en entrenamiento y prueba** y un modelo que **memoriza objetos concretos** en lugar de aprender la categoría.

## 1. Categorías

| Clave | Objeto | Qué cuenta | Qué NO cuenta |
|---|---|---|---|
| `taza` | Taza | Tazas y jarros con asa, de cualquier material | Vasos sin asa, termos |
| `botella` | Botella | Botellas de agua, refresco o termo-botella | Latas, vasos |
| `raton` | Ratón | Ratones de computadora, con o sin cable | Touchpad de laptop |
| `teclado` | Teclado | Teclados externos de computadora | Teclado integrado de una laptop |
| `celular` | Teléfono celular | Smartphones, con o sin funda | Tabletas |

> **Evita que aparezcan laptops en las fotos.** Su teclado integrado se confunde con la categoría `teclado` y no se anota.

## 2. Ejemplares: usa varios de cada objeto

El sistema debe reconocer **categorías**, no memorizar *tu* taza. Consigue **al menos 3 ejemplares distintos por categoría** (pídelos prestados en casa) y **aparta uno** que nunca aparezca en las fotos de desarrollo:

| Categoría | Ejemplares para desarrollo | Ejemplar reservado (solo prueba y demostración) |
|---|---|---|
| Taza | 3 o más | 1 o más |
| Botella | 3 o más | 1 o más |
| Ratón | 2 o más | 1 o más |
| Teclado | 2 o más | 1 o más |
| Celular | 2 o más | 1 o más |

Anota en `docs/ejemplares.md` qué ejemplares usaste en cada conjunto (por ejemplo «taza blanca UNAM — desarrollo»).

## 3. Cantidades

Los mínimos del proyecto son 60 fotos de desarrollo y 10 de prueba por categoría. Conviene superarlos con margen, porque algunas fotos se descartarán al revisar duplicados.

| Conjunto | Fotos por categoría (objeto principal) | Escenas con 2 o más objetos | Total aproximado |
|---|---|---|---|
| Desarrollo (entrenamiento y validación) | **70** | 50 | ≈ 400 |
| Prueba (reservado) | **12** | 15 | ≈ 75 |

En las escenas con varios objetos se anotan **todas** las instancias visibles de las cinco categorías.

## 4. Variaciones obligatorias

Combina, a lo largo de las fotos de cada categoría:

- **Iluminación:** luz de día, lámpara de noche, luz tenue, contraluz suave.
- **Perspectiva:** frontal, lateral, desde arriba, en ángulo de 45°, con el objeto girado.
- **Distancia:** cerca (30 cm, el objeto llena la foto) a lejos (2 m, el objeto ocupa poco espacio).
- **Fondo y lugar:** escritorio, mesa de cocina, cama, piso, repisa, sillón y exterior.
- **Situación:** el objeto parcialmente tapado, cortado por el borde de la foto o en la mano de alguien (sin mostrar la cara).

## 5. Sesiones y organización de carpetas

Una **sesión** es un lugar con una iluminación concreta, por ejemplo «escritorio, de noche, con lámpara». Las fotos de una misma sesión se parecen mucho entre sí. Por eso la división entre entrenamiento, validación y prueba se hace **por sesión completa**, nunca foto por foto.

```
fotos/
├── desarrollo/
│   ├── s01_escritorio_dia/
│   ├── s02_cocina_noche/
│   └── …                     (10 sesiones o más, en lugares distintos)
└── prueba/
    ├── p01_sala_tarde/
    └── …                     (3 sesiones o más, en lugares NO usados en desarrollo)
```

Reglas:

1. **Las sesiones de prueba se hacen en lugares distintos** a todos los de desarrollo y usan los **ejemplares reservados** (además de algunos de desarrollo).
2. **Nunca extraigas fotogramas de un video** ni uses ráfagas: entre una foto y la siguiente, muévete, cambia el ángulo o mueve el objeto.
3. No edites ni recortes las fotos. El aumento de datos lo hace el entrenamiento y **no cuenta** para los mínimos.
4. Toma las fotos con la cámara normal del teléfono, en orientación horizontal o vertical, sin filtros ni zoom digital.

## 6. Privacidad

- **Celulares:** pantalla apagada o mostrando un fondo neutro, nunca conversaciones, notificaciones ni fotos personales.
- **Sin rostros** ni documentos con datos personales en la escena.
- La ubicación GPS de las fotos (EXIF) se **elimina automáticamente** al importarlas con `herramientas/importar_fotos.py`.

## 7. Transferencia

Copia la carpeta `fotos/` completa a `realidadAumentada/datos/originales/`, respetando la estructura `desarrollo/<sesión>/` y `prueba/<sesión>/`. El resto (redimensionado, detección de duplicados, pre-anotación y división) se hace con los scripts del repositorio.
