// Detector YOLO (ONNX) ejecutado localmente con ONNX Runtime Web (WebAssembly).
// El preprocesamiento (letterbox) y la decodificación + NMS replican
// entrenamiento/exportar.py, donde se verificaron contra Ultralytics.
import * as ort from '../vendor/ort/ort.wasm.min.mjs';

ort.env.wasm.wasmPaths = new URL('../vendor/ort/', import.meta.url).href;
ort.env.wasm.numThreads = 1;  // sin cross-origin isolation no hay hilos en el navegador

export class Detector {
  static async cargar(base = new URL('../modelo/', import.meta.url).href) {
    const meta = await (await fetch(base + 'metadata.json')).json();
    const sesion = await ort.InferenceSession.create(base + 'detector.onnx', {
      executionProviders: ['wasm'], graphOptimizationLevel: 'all',
    });
    return new Detector(sesion, meta);
  }

  constructor(sesion, meta) {
    this.sesion = sesion;
    this.meta = meta;
    this.n = meta.imgsz;
    this.umbral = meta.umbral_confianza;
    this.umbralIou = meta.umbral_iou;
    this.lienzo = new OffscreenCanvas(this.n, this.n);
    this.ctx = this.lienzo.getContext('2d', { willReadFrequently: true });
    this.entrada = new Float32Array(3 * this.n * this.n);
  }

  // fuente: ImageBitmap, HTMLVideoElement, HTMLImageElement o ImageData.
  // Devuelve detecciones con cajas normalizadas (0-1) respecto a la imagen original.
  async detectar(fuente, ancho, alto) {
    const n = this.n;
    const escala = Math.min(n / ancho, n / alto);
    const w = Math.round(ancho * escala), h = Math.round(alto * escala);
    const dx = Math.floor((n - w) / 2), dy = Math.floor((n - h) / 2);
    this.ctx.fillStyle = 'rgb(114,114,114)';
    this.ctx.fillRect(0, 0, n, n);
    if (fuente instanceof ImageData) {
      const tmp = new OffscreenCanvas(ancho, alto);
      tmp.getContext('2d').putImageData(fuente, 0, 0);
      fuente = tmp;
    }
    this.ctx.drawImage(fuente, dx, dy, w, h);
    const px = this.ctx.getImageData(0, 0, n, n).data;
    const plano = n * n;
    for (let i = 0; i < plano; i++) {
      this.entrada[i] = px[i * 4] / 255;
      this.entrada[plano + i] = px[i * 4 + 1] / 255;
      this.entrada[2 * plano + i] = px[i * 4 + 2] / 255;
    }
    const tensor = new ort.Tensor('float32', this.entrada, [1, 3, n, n]);
    const inicio = performance.now();
    const salida = await this.sesion.run({ [this.sesion.inputNames[0]]: tensor });
    const ms = performance.now() - inicio;
    const detecciones = this.decodificar(salida[this.sesion.outputNames[0]], escala, dx, dy, ancho, alto);
    return { detecciones, ms };
  }

  decodificar(t, escala, dx, dy, ancho, alto) {
    const [, filas, total] = t.dims;  // [1, 4 + nc, N]
    const d = t.data, nc = filas - 4;
    const candidatas = [];
    for (let i = 0; i < total; i++) {
      let mejor = 0, clase = 0;
      for (let c = 0; c < nc; c++) {
        const p = d[(4 + c) * total + i];
        if (p > mejor) { mejor = p; clase = c; }
      }
      if (mejor < this.umbral) continue;
      const cx = d[i], cy = d[total + i], w = d[2 * total + i], h = d[3 * total + i];
      candidatas.push({
        clase, confianza: mejor,
        x1: (cx - w / 2 - dx) / escala, y1: (cy - h / 2 - dy) / escala,
        x2: (cx + w / 2 - dx) / escala, y2: (cy + h / 2 - dy) / escala,
      });
    }
    candidatas.sort((a, b) => b.confianza - a.confianza);
    const elegidas = [];
    for (const c of candidatas) {
      if (elegidas.every((e) => e.clase !== c.clase || iou(e, c) <= this.umbralIou)) elegidas.push(c);
    }
    return elegidas.map((e) => ({
      clase: e.clase,
      clave: this.meta.clases[e.clase].clave,
      nombre: this.meta.clases[e.clase].nombre,
      confianza: e.confianza,
      caja: {  // normalizada y recortada a la imagen
        x: clamp(e.x1 / ancho), y: clamp(e.y1 / alto),
        w: clamp(e.x2 / ancho) - clamp(e.x1 / ancho), h: clamp(e.y2 / alto) - clamp(e.y1 / alto),
      },
    }));
  }
}

const clamp = (v) => Math.min(Math.max(v, 0), 1);

function iou(a, b) {
  const ix = Math.max(0, Math.min(a.x2, b.x2) - Math.max(a.x1, b.x1));
  const iy = Math.max(0, Math.min(a.y2, b.y2) - Math.max(a.y1, b.y1));
  const inter = ix * iy;
  const union = (a.x2 - a.x1) * (a.y2 - a.y1) + (b.x2 - b.x1) * (b.y2 - b.y1) - inter;
  return union > 0 ? inter / union : 0;
}
