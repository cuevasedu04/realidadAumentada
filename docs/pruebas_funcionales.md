# Protocolo de pruebas funcionales (teléfono)

Estas pruebas se hacen **en el teléfono final**, con **objetos físicos y escenas no usadas en el entrenamiento**: usa los ejemplares reservados (ver `docs/guia_captura.md`) y lugares distintos a las sesiones de desarrollo.

En cada prueba, al terminar, abre **Ajustes y pruebas → Descargar bitácora** y guarda el JSON en `resultados/pruebas_ra/P<número>.json`. La bitácora registra con marca de tiempo:

- cada inferencia y su latencia;
- las selecciones, con el tiempo hasta mostrar la ficha;
- las solicitudes de anclaje, los anclajes creados y el tiempo hasta que el panel es visible;
- las pérdidas y recuperaciones del seguimiento;
- las eliminaciones de paneles.

Para las pruebas de estabilidad, coloca una regla o una hoja con marcas junto al punto de anclaje y toma capturas de pantalla desde cada punto de vista.

| # | Prueba | Condición | Procedimiento | Qué se mide | Criterio de éxito |
|---|---|---|---|---|---|
| P1 | Dos objetos simultáneos | Favorable: mesa con buena luz | Taza y ratón (reservados) separados unos 30 cm | Ambos detectados en la misma inferencia | Dos cuadros correctos en al menos 8 de 10 inferencias seguidas |
| P2 | Tres objetos y oclusión parcial | Difícil | Botella delante de un teclado, más un celular | Objetos detectados y confianza | Se registra qué se detecta y qué no |
| P3 | Selección y ficha | Favorable | Tocar cada objeto detectado | `ms_hasta_ficha` | Ficha correcta; latencia registrada |
| P4 | Creación de anclaje automática | Favorable | Seleccionar y tocar «Colocar panel» | `anclaje_creado`, `panel_visible` | Panel junto al objeto correcto |
| P5 | Estabilidad del panel | Favorable | Caminar 90° y 180° alrededor (unos 1.5 m) y volver | Desplazamiento visual del panel respecto a la marca | Desplazamiento menor a unos 5 cm |
| P6 | Pérdida y recuperación del seguimiento | Difícil | Tapar la cámara 3 s o apuntar a una pared lisa; después volver | `seguimiento_perdido` y `seguimiento_recuperado` | Aviso visible; el panel reaparece en su lugar |
| P7 | Eliminar panel | Favorable | «Eliminar» | `panel_eliminado` | El panel desaparece |
| P8 | Reemplazar panel | Favorable | Seleccionar otro objeto y tocar «Reemplazar» | Eliminación más creación | Un solo panel, con la ficha nueva |
| P9 | Colocación manual | Difícil: objeto en el borde de la mesa | Si no hay superficie, usar «Colocar en la retícula» | `anclaje_sin_superficie`, `modo: manual` | Panel colocado en la superficie elegida, con la ficha del objeto reconocido |
| P10 | Poca luz | Difícil: luz tenue | Repetir P1 | Detecciones y confianza | Se registra la degradación |
| P11 | Objeto no reconocible | Difícil | Apuntar a objetos de otras categorías (lápiz, libro) | Falsos positivos | Sin cuadros, o cuadros «dudosos» bajo el umbral |
| P12 | Distancia | Difícil | Objeto a 0.3 m, 1 m y 2 m | Detección por distancia | Se registra la distancia máxima detectada |
| P13 | Latencia sostenida | Favorable | 60 s de uso continuo | Mediana y percentil 90 de `inferencia.ms`; FPS | Valores reportados en el informe |

Después de las pruebas, ejecuta `python -m entrenamiento.resumir_pruebas` para generar la tabla de mediciones del reporte a partir de los JSON.
