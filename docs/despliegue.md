# Cómo abrir la aplicación en el teléfono

WebXR solo funciona en un **contexto seguro** (HTTPS). El teléfono descarga los archivos estáticos de la aplicación y **toda la detección se ejecuta en el propio teléfono**: ni la laptop ni GitHub procesan imágenes.

## Requisitos del teléfono

- Android con soporte de **ARCore**. Revisa la [lista de dispositivos compatibles](https://developers.google.com/ar/devices) e instala «Servicios de Google Play para RA» desde Play Store.
- **Google Chrome** actualizado.

## Opción A: desde la laptop por Wi-Fi (para desarrollo)

1. Conecta la laptop y el teléfono a la misma red Wi-Fi.
2. En la laptop, ejecuta `./herramientas/servir_app.sh`, que imprime una URL como `http://10.150.16.248:8080/viabilidad.html`.
3. En Chrome del teléfono, abre `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, escribe `http://<IP>:8080` (la IP impresa), selecciona **Enabled** y reinicia Chrome.
4. Abre la URL impresa.

Si la página no carga, es probable que la red (por ejemplo, la de la universidad) aísle a los dispositivos entre sí. En ese caso, usa el hotspot del teléfono o la opción B.

## Opción B: GitHub Pages (para la demostración)

1. Haz `git push`. El flujo `.github/workflows/pages.yml` publica la carpeta `app/`.
2. En GitHub, ve a **Settings → Pages → Source: GitHub Actions** (solo la primera vez).
3. Abre `https://cuevasedu04.github.io/realidadAumentada/viabilidad.html`.

GitHub Pages requiere que el repositorio sea público, salvo en cuentas con plan de pago.
