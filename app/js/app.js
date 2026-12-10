// Aplicación de RA espacial: detección local de objetos + panel anclado al entorno.
//
// Flujo: cámara (WebXR camera-access) -> detector ONNX local -> cuadros sobre la
// vista -> el usuario toca un objeto -> ficha del catálogo -> rayo desde la
// cámara a través del objeto (hit-test de ARCore) -> anclaje espacial -> panel 3D
// cuya pose se actualiza cada cuadro con la del anclaje.
import * as THREE from '../vendor/three.module.min.js';
import { Detector } from './detector.js';
import { crearPanel } from './panel.js';

const $ = (id) => document.getElementById(id);
const COLORES = ['#e5533d', '#2a78d6', '#1baf7a', '#eda100', '#b05cd6'];
const LADO_CAPTURA = 416;        // lado mayor de la imagen que se envía al detector
const MIN_CONF_DUDOSA = 0.25;    // por debajo del umbral pero visible como "dudosa"
const MAX_PANELES = 3;

// ------------------------------------------------------------ bitácora y métricas
const bitacora = [];
const metricas = { inferencias: [], seleccionInfo: [], seleccionPanel: [] };
function registrar(evento, datos = {}) {
  bitacora.push({ t: Math.round(performance.now()), hora: new Date().toISOString(), evento, ...datos });
}
const mediana = (v) => { if (!v.length) return 0; const s = [...v].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
function aviso(texto, tipo = 'info') {
  const el = $('aviso');
  el.textContent = texto;
  el.className = `aviso ${tipo}`;
  el.hidden = !texto;
}

// ------------------------------------------------------------ escena 3D
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.xr.enabled = true;
renderer.xr.setReferenceSpaceType('local');
document.body.appendChild(renderer.domElement);
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(70, window.innerWidth / window.innerHeight, 0.01, 20);
const reticula = new THREE.Mesh(new THREE.RingGeometry(0.04, 0.055, 32).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ color: 0xffffff, opacity: 0.8, transparent: true }));
reticula.matrixAutoUpdate = false;
reticula.visible = false;
scene.add(reticula);

// ------------------------------------------------------------ estado
let detector, catalogo, sesion = null, gl, enlace = null;
let espacioVisor, fuenteCentro = null, hitCentro = null;
let detecciones = [], ocupado = false, ultimaDeteccion = 0, sinObjetosDesde = performance.now();
let seleccion = null;            // { deteccion, t0 }
let solicitudAnclaje = null;     // rayo pendiente hacia el objeto seleccionado
let seguimientoPerdido = false;
const paneles = [];              // { anchor, objeto, clave, creado }
let fb = null;                   // framebuffers para reducir la imagen de cámara
let voltear = true;              // orientación vertical de la imagen de cámara

// ------------------------------------------------------------ inicio
async function preparar() {
  try {
    [detector, catalogo] = await Promise.all([
      Detector.cargar(),
      fetch('catalogo.json').then((r) => r.json()),
    ]);
    $('umbral').value = detector.umbral;
    $('valorUmbral').textContent = detector.umbral.toFixed(2);
    $('estadoCarga').textContent = `Modelo cargado (${detector.meta.tamano_mb} MB, entrada ${detector.n} px).`;
  } catch (err) {
    $('estadoCarga').textContent = `Error al cargar el modelo: ${err.message}`;
    registrar('error_modelo', { mensaje: String(err) });
    return;
  }
  const soportado = navigator.xr && await navigator.xr.isSessionSupported('immersive-ar');
  if (!soportado) {
    $('estadoCarga').textContent += ' Este navegador o dispositivo no soporta RA (WebXR immersive-ar con ARCore).';
    return;
  }
  $('iniciar').disabled = false;
}

async function iniciar() {
  sesion = await navigator.xr.requestSession('immersive-ar', {
    requiredFeatures: ['hit-test', 'anchors'],
    optionalFeatures: ['dom-overlay', 'camera-access', 'local'],
    domOverlay: { root: $('overlay') },
  });
  const funciones = sesion.enabledFeatures ? [...sesion.enabledFeatures] : [];
  registrar('sesion_iniciada', { funciones });
  $('inicio').hidden = true;
  $('overlay').hidden = false;
  if (!funciones.includes('camera-access')) {
    aviso('Este dispositivo no permite leer la cámara dentro de WebXR: no es posible detectar objetos.', 'error');
  }
  gl = renderer.getContext();
  await renderer.xr.setSession(sesion);
  espacioVisor = await sesion.requestReferenceSpace('viewer');
  fuenteCentro = await sesion.requestHitTestSource({ space: espacioVisor });
  if (funciones.includes('camera-access')) enlace = new XRWebGLBinding(sesion, gl);
  sesion.addEventListener('end', terminar);
  renderer.setAnimationLoop(cuadro);
}

function terminar() {
  registrar('sesion_terminada', { paneles: paneles.length });
  paneles.length = 0;
  sesion = null;
  $('overlay').hidden = true;
  $('inicio').hidden = false;
}

// ------------------------------------------------------------ captura de cámara
function capturarCamara(vista) {
  // Reduce la imagen de cámara con blitFramebuffer (WebGL2) y la lee a la CPU.
  const W = vista.camera.width, H = vista.camera.height;
  const escala = LADO_CAPTURA / Math.max(W, H);
  const w = Math.round(W * escala), h = Math.round(H * escala);
  if (!fb || fb.w !== w || fb.h !== h) {
    fb = { w, h, lectura: gl.createFramebuffer(), destino: gl.createFramebuffer(),
      rb: gl.createRenderbuffer(), pixeles: new Uint8ClampedArray(w * h * 4) };
    gl.bindRenderbuffer(gl.RENDERBUFFER, fb.rb);
    gl.renderbufferStorage(gl.RENDERBUFFER, gl.RGBA8, w, h);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb.destino);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, fb.rb);
  }
  const textura = enlace.getCameraImage(vista.camera);
  gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fb.lectura);
  gl.framebufferTexture2D(gl.READ_FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, textura, 0);
  gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, fb.destino);
  // readPixels entrega las filas de abajo hacia arriba; el blit invertido las
  // deja de arriba hacia abajo (configurable si el dispositivo difiere).
  if (voltear) gl.blitFramebuffer(0, 0, W, H, 0, h, w, 0, gl.COLOR_BUFFER_BIT, gl.LINEAR);
  else gl.blitFramebuffer(0, 0, W, H, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.LINEAR);
  gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fb.destino);
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, fb.pixeles);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  renderer.resetState();
  return new ImageData(new Uint8ClampedArray(fb.pixeles), w, h);
}

async function detectar(imagen) {
  ocupado = true;
  const t0 = performance.now();
  try {
    const umbral = detector.umbral;
    detector.umbral = Math.min(MIN_CONF_DUDOSA, umbral);  // decodifica también las dudosas
    const { detecciones: todas, ms } = await detector.detectar(imagen, imagen.width, imagen.height);
    detector.umbral = umbral;
    detecciones = todas.map((d) => ({ ...d, dudosa: d.confianza < umbral }));
    metricas.inferencias.push(ms);
    if (metricas.inferencias.length > 200) metricas.inferencias.shift();
    if (detecciones.some((d) => !d.dudosa)) sinObjetosDesde = performance.now();
    if (imagen === ultimaMiniatura.pendiente) ultimaMiniatura.imagen = imagen;
    registrar('inferencia', { ms: +ms.toFixed(1), total_ms: +(performance.now() - t0).toFixed(1),
      objetos: detecciones.filter((d) => !d.dudosa).map((d) => `${d.clave}:${d.confianza.toFixed(2)}`) });
  } catch (err) {
    registrar('error_inferencia', { mensaje: String(err) });
  } finally {
    ocupado = false;
    ultimaDeteccion = performance.now();
  }
}
const ultimaMiniatura = { pendiente: null, imagen: null };

// ------------------------------------------------------------ dibujo 2D de detecciones
const lienzo2d = $('detecciones');
const ctx2d = lienzo2d.getContext('2d');
function dibujarDetecciones() {
  const W = lienzo2d.width = lienzo2d.clientWidth * devicePixelRatio;
  const H = lienzo2d.height = lienzo2d.clientHeight * devicePixelRatio;
  ctx2d.clearRect(0, 0, W, H);
  ctx2d.font = `${14 * devicePixelRatio}px system-ui`;
  for (const d of detecciones) {
    const { x, y, w, h } = d.caja;
    const sel = seleccion && seleccion.deteccion === d;
    ctx2d.setLineDash(d.dudosa ? [8, 6] : []);
    ctx2d.lineWidth = (sel ? 5 : 3) * devicePixelRatio;
    ctx2d.strokeStyle = d.dudosa ? 'rgba(255,255,255,0.6)' : COLORES[d.clase];
    ctx2d.strokeRect(x * W, y * H, w * W, h * H);
    const texto = d.dudosa ? `¿${d.nombre}? ${(d.confianza * 100).toFixed(0)} %`
      : `${sel ? '✔ ' : ''}${d.nombre} ${(d.confianza * 100).toFixed(0)} %`;
    const tw = ctx2d.measureText(texto).width + 10 * devicePixelRatio;
    ctx2d.fillStyle = d.dudosa ? 'rgba(0,0,0,0.55)' : COLORES[d.clase];
    ctx2d.fillRect(x * W, y * H - 22 * devicePixelRatio, tw, 22 * devicePixelRatio);
    ctx2d.fillStyle = '#fff';
    ctx2d.fillText(texto, x * W + 5 * devicePixelRatio, y * H - 6 * devicePixelRatio);
  }
  ctx2d.setLineDash([]);
  if ($('verMiniatura').checked && ultimaMiniatura.imagen) {
    const m = ultimaMiniatura.imagen;
    createImageBitmap(m).then((bmp) => ctx2d.drawImage(bmp, 8, H - m.height * 0.5 - 8, m.width * 0.5, m.height * 0.5));
  }
}

// ------------------------------------------------------------ selección
lienzo2d.addEventListener('beforexrselect', (e) => e.preventDefault());
$('controles').addEventListener('beforexrselect', (e) => e.preventDefault());
lienzo2d.addEventListener('pointerdown', (e) => {
  const r = lienzo2d.getBoundingClientRect();
  const u = (e.clientX - r.left) / r.width, v = (e.clientY - r.top) / r.height;
  const tocada = detecciones.filter((d) => !d.dudosa && u >= d.caja.x && u <= d.caja.x + d.caja.w
    && v >= d.caja.y && v <= d.caja.y + d.caja.h).sort((a, b) => a.caja.w * a.caja.h - b.caja.w * b.caja.h)[0];
  if (!tocada) {
    const dudosa = detecciones.find((d) => d.dudosa && u >= d.caja.x && u <= d.caja.x + d.caja.w
      && v >= d.caja.y && v <= d.caja.y + d.caja.h);
    aviso(dudosa ? `Confianza insuficiente (${(dudosa.confianza * 100).toFixed(0)} %) para identificar ese objeto. Acércate o mejora la iluminación.`
      : 'Toca dentro del cuadro de un objeto reconocido para seleccionarlo.', 'aviso');
    return;
  }
  const t0 = performance.now();
  seleccion = { deteccion: { ...tocada, caja: { ...tocada.caja } }, t0 };
  mostrarFicha(seleccion.deteccion);
  requestAnimationFrame(() => {
    const ms = performance.now() - t0;
    metricas.seleccionInfo.push(ms);
    registrar('seleccion', { clave: tocada.clave, confianza: +tocada.confianza.toFixed(3), ms_hasta_ficha: +ms.toFixed(1) });
  });
});

function mostrarFicha(d) {
  const f = catalogo[d.clave];
  $('ficha').hidden = false;
  $('fichaNombre').textContent = f.nombre;
  $('fichaConfianza').textContent = `Confianza ${(d.confianza * 100).toFixed(0)} %`;
  $('fichaDescripcion').textContent = f.descripcion;
  $('colocar').disabled = false;
  aviso('');
}

// ------------------------------------------------------------ anclaje
async function solicitarPanel(reemplazar) {
  if (!seleccion) return aviso('Primero selecciona un objeto reconocido.', 'aviso');
  if (seguimientoPerdido) return aviso('No es posible anclar mientras el seguimiento está perdido.', 'error');
  if (reemplazar && paneles.length) eliminarPanel(paneles.pop());
  const { caja } = seleccion.deteccion;
  // Punto cercano a la base del objeto: el rayo suele impactar la superficie de apoyo.
  const u = caja.x + caja.w / 2, v = caja.y + caja.h * 0.85;
  solicitudAnclaje = { u, v, t0: performance.now(), deteccion: seleccion.deteccion, intentos: 0, fuente: null };
  registrar('solicitud_anclaje', { clave: seleccion.deteccion.clave, u: +u.toFixed(3), v: +v.toFixed(3), reemplazo: reemplazar });
}

function rayoDesdePantalla(vista, u, v) {
  // Des-proyecta el punto (u, v) de la imagen con la matriz de proyección de la
  // vista para obtener la dirección del rayo en el espacio del visor.
  const inv = new THREE.Matrix4().fromArray(vista.projectionMatrix).invert();
  const p = new THREE.Vector4(2 * u - 1, 1 - 2 * v, -1, 1).applyMatrix4(inv);
  const dir = new THREE.Vector3(p.x / p.w, p.y / p.w, p.z / p.w).normalize();
  return new XRRay(new DOMPointReadOnly(0, 0, 0, 1), new DOMPointReadOnly(dir.x, dir.y, dir.z, 0));
}

async function procesarAnclaje(frame, vista, espacio) {
  const s = solicitudAnclaje;
  if (!s.fuente && !s.creando) {
    s.creando = true;
    s.fuente = await sesion.requestHitTestSource({ space: espacioVisor, offsetRay: rayoDesdePantalla(vista, s.u, s.v) });
    return;
  }
  if (!s.fuente) return;
  const resultados = frame.getHitTestResults(s.fuente);
  s.intentos++;
  if (resultados.length) {
    s.fuente.cancel();
    solicitudAnclaje = null;
    await crearAnclaje(resultados[0], s.deteccion, s.t0, 'automatico');
  } else if (s.intentos > 45) {   // ~1.5 s sin superficie en esa dirección
    s.fuente.cancel();
    solicitudAnclaje = null;
    registrar('anclaje_sin_superficie', { clave: s.deteccion.clave });
    $('colocarAqui').hidden = false;
    aviso('No encontré una superficie junto al objeto. Apunta la retícula a la mesa o al piso cercano y toca «Colocar en la retícula».', 'aviso');
  }
}

async function crearAnclaje(hit, deteccion, t0, modo) {
  try {
    const anchor = await hit.createAnchor();
    const objeto = crearPanel(deteccion, catalogo[deteccion.clave]);
    objeto.visible = false;
    scene.add(objeto);
    if (paneles.length >= MAX_PANELES) eliminarPanel(paneles.shift());
    paneles.push({ anchor, objeto, clave: deteccion.clave, t0, modo, mostrado: false });
    $('colocarAqui').hidden = true;
    $('eliminar').disabled = false;
    registrar('anclaje_creado', { clave: deteccion.clave, modo, ms: +(performance.now() - t0).toFixed(1) });
  } catch (err) {
    registrar('anclaje_error', { mensaje: String(err) });
    aviso(`No se pudo crear el anclaje: ${err.message}`, 'error');
  }
}

function eliminarPanel(p) {
  p.anchor.delete();
  scene.remove(p.objeto);
  registrar('panel_eliminado', { clave: p.clave });
  $('eliminar').disabled = paneles.length === 0;
}

// ------------------------------------------------------------ ciclo por cuadro
let fps = { n: 0, desde: performance.now(), valor: 0 };
function cuadro(tiempo, frame) {
  if (!frame) return;
  const espacio = renderer.xr.getReferenceSpace();
  const pose = frame.getViewerPose(espacio);

  const perdido = !pose || pose.emulatedPosition;
  if (perdido !== seguimientoPerdido) {
    seguimientoPerdido = perdido;
    registrar(perdido ? 'seguimiento_perdido' : 'seguimiento_recuperado');
    aviso(perdido ? 'Seguimiento perdido: mueve el teléfono despacio hacia una zona con textura e iluminación.' : '',
      perdido ? 'error' : 'info');
  }

  if (pose) {
    const vista = pose.views[0];
    if (enlace && vista.camera && !ocupado && !perdido) {
      const imagen = capturarCamara(vista);
      ultimaMiniatura.pendiente = imagen;
      detectar(imagen);
    }
    if (solicitudAnclaje) procesarAnclaje(frame, vista, espacio);
  }

  const hits = fuenteCentro ? frame.getHitTestResults(fuenteCentro) : [];
  hitCentro = hits[0] ?? null;
  reticula.visible = Boolean(hitCentro) && !perdido;
  if (hitCentro) reticula.matrix.fromArray(hitCentro.getPose(espacio).transform.matrix);

  // Paneles: pose del anclaje (mantenida por ARCore) y orientación hacia el usuario.
  const posCam = pose ? new THREE.Vector3().setFromMatrixPosition(new THREE.Matrix4().fromArray(pose.transform.matrix)) : null;
  for (const p of paneles) {
    const rastreado = frame.trackedAnchors && frame.trackedAnchors.has(p.anchor);
    const poseAnc = rastreado ? frame.getPose(p.anchor.anchorSpace, espacio) : null;
    p.objeto.visible = Boolean(poseAnc);
    if (!poseAnc) continue;
    p.objeto.matrix.fromArray(poseAnc.transform.matrix);
    if (posCam) {
      const pa = new THREE.Vector3().setFromMatrixPosition(p.objeto.matrix);
      p.objeto.userData.plano.rotation.y = Math.atan2(posCam.x - pa.x, posCam.z - pa.z);
    }
    if (!p.mostrado) {
      p.mostrado = true;
      const ms = performance.now() - p.t0;
      metricas.seleccionPanel.push(ms);
      registrar('panel_visible', { clave: p.clave, ms_desde_solicitud: +ms.toFixed(1) });
    }
  }

  if (performance.now() - sinObjetosDesde > 4000 && !seguimientoPerdido && $('aviso').hidden) {
    aviso('No reconozco ningún objeto. Apunta a una taza, botella, ratón, teclado o celular.', 'info');
    sinObjetosDesde = performance.now();
  }

  fps.n++;
  if (tiempo - fps.desde > 1000) {
    fps.valor = fps.n * 1000 / (tiempo - fps.desde); fps.n = 0; fps.desde = tiempo;
    $('metricas').textContent = `${fps.valor.toFixed(0)} FPS · inferencia ${mediana(metricas.inferencias).toFixed(0)} ms`
      + ` · objetos ${detecciones.filter((d) => !d.dudosa).length} · paneles ${paneles.length}`;
  }
  dibujarDetecciones();
  renderer.render(scene, camera);
}

// ------------------------------------------------------------ controles
$('iniciar').addEventListener('click', () => iniciar().catch((err) => {
  registrar('error_inicio', { mensaje: String(err) });
  $('estadoCarga').textContent = `No se pudo iniciar la sesión de RA: ${err.message}`;
}));
$('colocar').addEventListener('click', () => solicitarPanel(false));
$('reemplazar').addEventListener('click', () => solicitarPanel(true));
$('colocarAqui').addEventListener('click', () => {
  if (!hitCentro || !seleccion) return aviso('Apunta la retícula a una superficie detectada.', 'aviso');
  crearAnclaje(hitCentro, seleccion.deteccion, performance.now(), 'manual');
});
$('eliminar').addEventListener('click', () => { const p = paneles.pop(); if (p) eliminarPanel(p); });
$('salir').addEventListener('click', () => sesion && sesion.end());
$('umbral').addEventListener('input', (e) => {
  detector.umbral = +e.target.value;
  $('valorUmbral').textContent = detector.umbral.toFixed(2);
});
$('voltear').addEventListener('change', (e) => { voltear = !e.target.checked; registrar('voltear', { voltear }); });
for (const id of ['descargar', 'descargar2']) {
  $(id).addEventListener('click', () => {
    const datos = { bitacora, resumen: {
      inferencia_mediana_ms: +mediana(metricas.inferencias).toFixed(1),
      inferencias: metricas.inferencias.length,
      seleccion_a_ficha_mediana_ms: +mediana(metricas.seleccionInfo).toFixed(1),
      solicitud_a_panel_mediana_ms: +mediana(metricas.seleccionPanel).toFixed(1),
      user_agent: navigator.userAgent } };
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([JSON.stringify(datos, null, 2)], { type: 'application/json' }));
    a.download = `prueba_ra_${new Date().toISOString().slice(0, 19).replace(/:/g, '-')}.json`;
    a.click();
  });
}
preparar();
