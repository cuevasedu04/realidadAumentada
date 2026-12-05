// Panel informativo 3D: una ficha del catálogo dibujada en un canvas y usada
// como textura de un plano de Three.js. El grupo se posiciona con la pose del
// anclaje; solo el plano gira (eje vertical) para mirar al usuario.
import * as THREE from '../vendor/three.module.min.js';

const COLORES = ['#e5533d', '#2a78d6', '#1baf7a', '#eda100', '#b05cd6'];

function envolver(ctx, texto, x, y, ancho, alto) {
  let linea = '';
  for (const palabra of texto.split(' ')) {
    const prueba = linea ? `${linea} ${palabra}` : palabra;
    if (ctx.measureText(prueba).width > ancho && linea) {
      ctx.fillText(linea, x, y);
      linea = palabra;
      y += alto;
    } else {
      linea = prueba;
    }
  }
  if (linea) ctx.fillText(linea, x, y);
  return y + alto;
}

export function crearPanel(deteccion, ficha) {
  const W = 1024, H = 760;
  const lienzo = document.createElement('canvas');
  lienzo.width = W; lienzo.height = H;
  const ctx = lienzo.getContext('2d');
  const color = COLORES[deteccion.clase] ?? '#2a78d6';

  ctx.fillStyle = 'rgba(16, 20, 24, 0.92)';
  ctx.beginPath(); ctx.roundRect(0, 0, W, H, 36); ctx.fill();
  ctx.fillStyle = color;
  ctx.beginPath(); ctx.roundRect(0, 0, W, 18, [36, 36, 0, 0]); ctx.fill();

  ctx.fillStyle = '#f2f2f0';
  ctx.font = 'bold 72px system-ui, sans-serif';
  ctx.fillText(ficha.nombre, 48, 112);
  ctx.font = '30px system-ui, sans-serif';
  ctx.fillStyle = '#a9b0b6';
  ctx.fillText(`Confianza ${(deteccion.confianza * 100).toFixed(0)} % · ${new Date().toLocaleTimeString()}`, 48, 162);

  ctx.fillStyle = color;
  ctx.font = 'bold 32px system-ui, sans-serif';
  ctx.fillText('Función', 48, 226);
  ctx.fillStyle = '#f2f2f0';
  ctx.font = '32px system-ui, sans-serif';
  let y = envolver(ctx, ficha.funcion, 48, 268, W - 96, 40);

  ctx.fillStyle = color;
  ctx.font = 'bold 32px system-ui, sans-serif';
  ctx.fillText('Características', 48, y + 22);
  ctx.fillStyle = '#f2f2f0';
  ctx.font = '30px system-ui, sans-serif';
  y += 64;
  for (const c of ficha.caracteristicas) y = envolver(ctx, `• ${c}`, 48, y, W - 96, 38);

  ctx.fillStyle = '#c3c2b7';
  ctx.font = '27px system-ui, sans-serif';
  envolver(ctx, ficha.descripcion, 48, y + 22, W - 96, 35);

  const ancho = 0.32;  // metros
  const plano = new THREE.Mesh(
    new THREE.PlaneGeometry(ancho, ancho * H / W),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(lienzo), transparent: true, side: THREE.DoubleSide }),
  );
  plano.position.y = 0.06 + (ancho * H / W) / 2;  // flota sobre el punto de anclaje

  const poste = new THREE.Mesh(new THREE.CylinderGeometry(0.004, 0.004, 0.06, 12),
    new THREE.MeshBasicMaterial({ color }));
  poste.position.y = 0.03;
  const base = new THREE.Mesh(new THREE.RingGeometry(0.02, 0.03, 32).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide }));

  const grupo = new THREE.Group();
  grupo.matrixAutoUpdate = false;
  grupo.add(plano, poste, base);
  grupo.userData.plano = plano;
  return grupo;
}
