"""Anotador web local para revisar y corregir los cuadros delimitadores.

Abre http://127.0.0.1:8765 en el navegador de la computadora. Cada vez que se
guarda una imagen, su estado pasa a "revisado" y se agrega una fila a
datos/revision.csv con los cuadros antes y después (evidencia de revisión).

Uso: python -m herramientas.anotador [--datos datos] [--puerto 8765]
"""

import argparse
import csv
import json
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from deteccion.comun import (DATOS, cargar_categorias, escribir_etiquetas, escribir_manifiesto,
                             leer_etiquetas, leer_manifiesto, ruta_etiqueta, ruta_imagen)

PAGINA = Path(__file__).with_name("anotador.html")


def crear_manejador(datos: Path):
    filas = leer_manifiesto(datos)
    categorias = [{"clave": c["clave"], "nombre": c["nombre"]} for c in cargar_categorias()]

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def responder(self, cuerpo: bytes, tipo="application/json", codigo=200):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def json(self, obj, codigo=200):
            self.responder(json.dumps(obj, ensure_ascii=False).encode(), codigo=codigo)

        def do_GET(self):
            partes = self.path.strip("/").split("/")
            if self.path == "/":
                return self.responder(PAGINA.read_bytes(), "text/html; charset=utf-8")
            if partes[:2] == ["api", "lista"]:
                return self.json({"categorias": categorias, "imagenes": [
                    {k: f[k] for k in ("conjunto", "sesion", "imagen", "estado")} for f in filas]})
            if len(partes) == 3 and partes[:2] == ["api", "imagen"]:
                return self.responder(ruta_imagen(datos, filas[int(partes[2])]).read_bytes(), "image/jpeg")
            if len(partes) == 3 and partes[:2] == ["api", "anotaciones"]:
                f = filas[int(partes[2])]
                return self.json({"cajas": leer_etiquetas(ruta_etiqueta(datos, f)), "estado": f["estado"]})
            self.json({"error": "no encontrado"}, 404)

        def do_POST(self):
            partes = self.path.strip("/").split("/")
            if len(partes) != 3 or partes[:2] != ["api", "anotaciones"]:
                return self.json({"error": "no encontrado"}, 404)
            f = filas[int(partes[2])]
            cuerpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            antes = leer_etiquetas(ruta_etiqueta(datos, f))
            despues = [(int(c[0]), *[min(max(float(v), 0.0), 1.0) for v in c[1:]]) for c in cuerpo["cajas"]]
            escribir_etiquetas(ruta_etiqueta(datos, f), despues)
            ahora = datetime.now().isoformat(timespec="seconds")
            f["estado"], f["revisado_en"] = "revisado", ahora
            escribir_manifiesto(datos, filas)
            registro = datos / "revision.csv"
            nuevo = not registro.exists()
            with open(registro, "a", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                if nuevo:
                    w.writerow(["fecha", "conjunto", "sesion", "imagen", "cuadros_antes",
                                "cuadros_despues", "modificado"])
                w.writerow([ahora, f["conjunto"], f["sesion"], f["imagen"], len(antes), len(despues),
                            "sí" if [tuple(round(v, 4) for v in c) for c in antes]
                            != [tuple(round(v, 4) for v in c) for c in despues] else "no"])
            self.json({"ok": True, "estado": "revisado"})

    return Manejador


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", type=Path, default=DATOS)
    ap.add_argument("--puerto", type=int, default=8765)
    args = ap.parse_args()
    servidor = ThreadingHTTPServer(("127.0.0.1", args.puerto), crear_manejador(args.datos))
    print(f"Anotador en http://127.0.0.1:{args.puerto}  (Ctrl+C para terminar)")
    servidor.serve_forever()


if __name__ == "__main__":
    main()
