"""Resume las bitácoras JSON de las pruebas funcionales en el teléfono.

Lee resultados/pruebas_ra/*.json (descargadas desde la app) y produce
resultados/pruebas_ra/resumen.csv y resumen.json con: latencia de inferencia,
tiempo selección→ficha, tiempo solicitud→panel, anclajes creados/eliminados y
pérdidas/recuperaciones del seguimiento por prueba.

Uso: python -m entrenamiento.resumir_pruebas
"""

import csv
import json

import numpy as np

from deteccion.comun import RAIZ

CARPETA = RAIZ / "resultados" / "pruebas_ra"


def percentil(v, q):
    return round(float(np.percentile(v, q)), 1) if v else None


def main():
    archivos = sorted(p for p in CARPETA.glob("*.json") if p.name != "resumen.json")
    if not archivos:
        print(f"No hay bitácoras en {CARPETA}")
        return
    filas, todas_inf = [], []
    for ruta in archivos:
        eventos = json.loads(ruta.read_text())["bitacora"]
        por = lambda e: [x for x in eventos if x["evento"] == e]
        inf = [x["ms"] for x in por("inferencia")]
        todas_inf += inf
        filas.append({
            "prueba": ruta.stem, "inferencias": len(inf),
            "inferencia_mediana_ms": percentil(inf, 50), "inferencia_p90_ms": percentil(inf, 90),
            "max_objetos_simultaneos": max((len(x["objetos"]) for x in por("inferencia")), default=0),
            "seleccion_a_ficha_ms": percentil([x["ms_hasta_ficha"] for x in por("seleccion")], 50),
            "solicitud_a_panel_ms": percentil([x["ms_desde_solicitud"] for x in por("panel_visible")], 50),
            "anclajes_creados": len(por("anclaje_creado")), "anclajes_manuales":
                sum(x.get("modo") == "manual" for x in por("anclaje_creado")),
            "sin_superficie": len(por("anclaje_sin_superficie")),
            "paneles_eliminados": len(por("panel_eliminado")),
            "perdidas_seguimiento": len(por("seguimiento_perdido")),
            "recuperaciones": len(por("seguimiento_recuperado")),
        })
    with open(CARPETA / "resumen.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    resumen = {"pruebas": filas, "global": {"inferencias": len(todas_inf),
               "inferencia_mediana_ms": percentil(todas_inf, 50), "inferencia_p90_ms": percentil(todas_inf, 90)}}
    (CARPETA / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=2))
    for f in filas:
        print(f)
    print(resumen["global"])


if __name__ == "__main__":
    main()
