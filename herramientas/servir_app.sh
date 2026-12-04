#!/usr/bin/env bash
# Sirve la carpeta app/ en la red local para probarla desde el teléfono.
# Requiere habilitar en Chrome de Android la bandera
# chrome://flags/#unsafely-treat-insecure-origin-as-secure con la URL que se imprime.
set -euo pipefail
PUERTO="${1:-8080}"
IP="$(hostname -I | awk '{print $1}')"
cd "$(dirname "$0")/../app"
echo "Abre en el teléfono: http://${IP}:${PUERTO}/viabilidad.html"
echo "(agrega http://${IP}:${PUERTO} a la bandera de Chrome indicada arriba)"
python3 -m http.server "$PUERTO" --bind 0.0.0.0
