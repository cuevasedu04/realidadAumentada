// Prueba de viabilidad (semana 1): seguimiento espacial, hit-test, anclajes y
// acceso a la cámara en WebXR, con un panel virtual genérico (sin modelo de IA).
import * as THREE from '../vendor/three.module.min.js';

const $ = (id) => document.getElementById(id);
const bitacora = [];
function registrar(evento, datos = {}) {
  const fila = { t: Math.round(performance.now()), evento, ...datos };
  bitacora.push(fila);
  $('bitacora').textContent = bitacora.map((f) => JSON.stringify(f)).join('\n');
}

function marcar(nombre, estado, detalle = '') {
  let li = document.querySelector(`li[data-req="${nombre}"]`);
  if (!li) {
    li = document.createElement('li');
    li.dataset.req = nombre;
    $('requisitos').appendChild(li);
  }
  const icono = { ok: '✔', error: '✘', aviso: '!' }[estado] ?? '…';
  li.innerHTML = `<span>${nombre}</span><span class="${estado}">${icono} ${detalle}</span>`;
}

// ---------------------------------------------------------------- soporte
async function comprobarSoporte() {
  marcar('Contexto seguro (HTTPS)', window.isSecureContext ? 'ok' : 'error',
    window.isSecureContext ? '' : 'abre la página por HTTPS');
  if (!navigator.xr) {
    marcar('WebXR', 'error', 'el navegador no expone navigator.xr');
    return false;
  }
  marcar('WebXR', 'ok');
  const ar = await navigator.xr.isSessionSupported('immersive-ar');
  marcar('Sesión immersive-ar (ARCore)', ar ? 'ok' : 'error', ar ? '' : 'no soportada');
  registrar('soporte', { webxr: true, immersiveAr: ar, userAgent: navigator.userAgent });
  return ar;
}

// ---------------------------------------------------------------- escena
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.xr.enabled = true;
renderer.xr.setReferenceSpaceType('local');
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(70, window.innerWidth / window.innerHeight, 0.01, 20);
scene.add(new THREE.HemisphereLight(0xffffff, 0x444444, 2));

const reticula = new THREE.Mesh(
  new THREE.RingGeometry(0.05, 0.07, 32).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ color: 0x3987e5 }));
reticula.matrixAutoUpdate = false;
reticula.visible = false;
scene.add(reticula);

function crearPanel(numero) {
  const lienzo = document.createElement('canvas');
  lienzo.width = 512; lienzo.height = 256;
  const ctx = lienzo.getContext('2d');
  ctx.fillStyle = 'rgba(16,20,24,0.88)'; ctx.fillRect(0, 0, 512, 256);
  ctx.strokeStyle = '#3987e5'; ctx.lineWidth = 8; ctx.strokeRect(4, 4, 504, 248);
  ctx.fillStyle = '#f2f2f0'; ctx.font = 'bold 44px sans-serif';
  ctx.fillText(`Anclaje #${numero}`, 32, 90);
  ctx.font = '28px sans-serif'; ctx.fillStyle = '#a9b0b6';
  ctx.fillText('Panel genérico de prueba', 32, 150);
  ctx.fillText(new Date().toLocaleTimeString(), 32, 200);
  const grupo = new THREE.Group();
  grupo.matrixAutoUpdate = false;
  const panel = new THREE.Mesh(new THREE.PlaneGeometry(0.24, 0.12),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(lienzo), transparent: true, side: THREE.DoubleSide }));
  panel.position.y = 0.12;  // el panel flota sobre el punto de anclaje
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.06, 12),
    new THREE.MeshBasicMaterial({ color: 0x3987e5 }));
  base.position.y = 0.03;
  grupo.add(panel, base);
  grupo.userData.panel = panel;
  return grupo;
}

// ---------------------------------------------------------------- sesión
let sesion = null;
let fuenteHitTest = null;
let ultimoHit = null;
const anclajes = [];  // { anchor, objeto, numero, creado }
let numeroAnclaje = 0;
let seguimientoPerdido = false;
let ultimaLecturaCamara = 0;
let enlaceGL = null;
let fps = { cuadros: 0, desde: performance.now(), valor: 0 };

async function iniciar() {
  // Todas las funciones se piden como opcionales para diagnosticar cuáles
  // concede el dispositivo; después se verifica que estén las indispensables.
  sesion = await navigator.xr.requestSession('immersive-ar', {
    requiredFeatures: [],
    optionalFeatures: ['local', 'hit-test', 'anchors', 'dom-overlay', 'camera-access', 'plane-detection'],
    domOverlay: { root: $('overlay') },
  });
  const habilitadas = sesion.enabledFeatures ? [...sesion.enabledFeatures] : [];
  registrar('sesion_iniciada', { caracteristicas: habilitadas });
  const tiene = (f) => habilitadas.includes(f);
  marcar('Hit-test (superficies)', tiene('hit-test') ? 'ok' : 'error', tiene('hit-test') ? '' : 'no concedido');
  marcar('Anclajes espaciales', tiene('anchors') ? 'ok' : 'error', tiene('anchors') ? '' : 'no concedido');
  marcar('Detección de planos', tiene('plane-detection') ? 'ok' : 'aviso', tiene('plane-detection') ? '' : 'opcional');
  marcar('Overlay DOM', tiene('dom-overlay') ? 'ok' : 'aviso', tiene('dom-overlay') ? '' : 'no disponible');
  marcar('Acceso a la cámara', tiene('camera-access') ? 'ok' : 'error',
    tiene('camera-access') ? '' : 'necesario para detectar objetos en RA');
  $('caracteristicas').textContent = `Funciones concedidas: ${habilitadas.join(', ') || '(ninguna)'}`;

  $('overlay').style.display = 'block';
  await renderer.xr.setSession(sesion);
  const espacioVisor = await sesion.requestReferenceSpace('viewer');
  if (tiene('hit-test')) fuenteHitTest = await sesion.requestHitTestSource({ space: espacioVisor });
  if (tiene('camera-access')) enlaceGL = new XRWebGLBinding(sesion, renderer.getContext());

  // Los toques sobre los botones del overlay no deben crear anclajes.
  $('overlay').querySelector('.barra').addEventListener('beforexrselect', (e) => e.preventDefault());
  sesion.addEventListener('select', colocarAnclaje);
  sesion.addEventListener('end', () => {
    registrar('sesion_terminada', { anclajes: anclajes.length });
    $('overlay').style.display = 'none';
    anclajes.length = 0;
    sesion = null;
  });
  renderer.setAnimationLoop(cuadro);
}

async function colocarAnclaje() {
  if (!ultimoHit) {
    registrar('anclaje_rechazado', { motivo: 'sin superficie detectada' });
    $('estado').textContent = 'Apunta a una superficie detectada (aparece el círculo azul).';
    return;
  }
  const inicio = performance.now();
  try {
    if (!ultimoHit.createAnchor) throw new Error('anclajes no disponibles');
    const anchor = await ultimoHit.createAnchor();
    const objeto = crearPanel(++numeroAnclaje);
    scene.add(objeto);
    anclajes.push({ anchor, objeto, numero: numeroAnclaje });
    registrar('anclaje_creado', { numero: numeroAnclaje, ms: Math.round(performance.now() - inicio) });
  } catch (err) {
    registrar('anclaje_error', { mensaje: String(err) });
  }
}

function eliminar(entrada) {
  entrada.anchor.delete();
  scene.remove(entrada.objeto);
  registrar('anclaje_eliminado', { numero: entrada.numero });
}

function leerCamara(frame, vista) {
  // Lectura de un fotograma de la cámara (una vez por segundo) para confirmar
  // que el detector podrá recibir imágenes durante la sesión de RA.
  if (!enlaceGL || !vista.camera || performance.now() - ultimaLecturaCamara < 1000) return;
  ultimaLecturaCamara = performance.now();
  const gl = renderer.getContext();
  const textura = enlaceGL.getCameraImage(vista.camera);
  const { width, height } = vista.camera;
  const inicio = performance.now();
  const fb = gl.createFramebuffer();
  gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, textura, 0);
  const pixeles = new Uint8Array(width * height * 4);
  gl.readPixels(0, 0, width, height, gl.RGBA, gl.UNSIGNED_BYTE, pixeles);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.deleteFramebuffer(fb);
  renderer.resetState();
  const ms = performance.now() - inicio;
  if (!leerCamara.reportado) {
    leerCamara.reportado = true;
    marcar('Lectura de fotogramas', 'ok', `${width}×${height}, ${ms.toFixed(1)} ms`);
    registrar('camara_leida', { width, height, ms: +ms.toFixed(1) });
  }
}

function cuadro(tiempo, frame) {
  if (!frame) return;
  const espacio = renderer.xr.getReferenceSpace();
  const poseVisor = frame.getViewerPose(espacio);

  // Pérdida y recuperación del seguimiento.
  const perdido = !poseVisor || poseVisor.emulatedPosition;
  if (perdido !== seguimientoPerdido) {
    seguimientoPerdido = perdido;
    registrar(perdido ? 'seguimiento_perdido' : 'seguimiento_recuperado');
  }

  if (poseVisor) {
    for (const vista of poseVisor.views) leerCamara(frame, vista);
  }

  const resultados = fuenteHitTest ? frame.getHitTestResults(fuenteHitTest) : [];
  ultimoHit = resultados.length ? resultados[0] : null;
  reticula.visible = Boolean(ultimoHit) && !perdido;
  if (ultimoHit) reticula.matrix.fromArray(ultimoHit.getPose(espacio).transform.matrix);

  // Cada panel toma su pose del anclaje que ARCore mantiene actualizado.
  const posCamara = new THREE.Vector3();
  if (poseVisor) posCamara.setFromMatrixPosition(new THREE.Matrix4().fromArray(poseVisor.transform.matrix));
  for (const a of anclajes) {
    if (!frame.trackedAnchors || !frame.trackedAnchors.has(a.anchor)) { a.objeto.visible = false; continue; }
    const pose = frame.getPose(a.anchor.anchorSpace, espacio);
    if (!pose) { a.objeto.visible = false; continue; }
    a.objeto.visible = true;
    a.objeto.matrix.fromArray(pose.transform.matrix);
    // Orienta solo el panel hacia el usuario (giro sobre el eje vertical).
    const posAnclaje = new THREE.Vector3().setFromMatrixPosition(a.objeto.matrix);
    a.objeto.userData.panel.rotation.y = Math.atan2(posCamara.x - posAnclaje.x, posCamara.z - posAnclaje.z);
  }

  fps.cuadros++;
  if (tiempo - fps.desde > 1000) {
    fps.valor = (fps.cuadros * 1000) / (tiempo - fps.desde);
    fps.cuadros = 0; fps.desde = tiempo;
  }
  $('estado').innerHTML = perdido
    ? '<b class="aviso">Seguimiento perdido.</b> Mueve el teléfono despacio y apunta a una zona con textura.'
    : `${ultimoHit ? 'Superficie detectada: toca para anclar un panel.' : 'Buscando superficies… mueve el teléfono lentamente.'}<br>`
      + `Anclajes: ${anclajes.length} · ${fps.valor.toFixed(0)} FPS`;

  renderer.render(scene, camera);
}

// ---------------------------------------------------------------- interfaz
$('iniciar').addEventListener('click', () => iniciar().catch((err) => {
  registrar('error_inicio', { mensaje: String(err) });
  marcar('Inicio de sesión', 'error', String(err.message || err));
}));
$('eliminar').addEventListener('click', () => { const a = anclajes.pop(); if (a) eliminar(a); });
$('limpiar').addEventListener('click', () => { while (anclajes.length) eliminar(anclajes.pop()); });
$('salir').addEventListener('click', () => sesion && sesion.end());
$('descargar').addEventListener('click', () => {
  const blob = new Blob([JSON.stringify(bitacora, null, 2)], { type: 'application/json' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `viabilidad_${new Date().toISOString().slice(0, 19)}.json`;
  a.click();
});

comprobarSoporte().then((ok) => { $('iniciar').disabled = !ok; });
