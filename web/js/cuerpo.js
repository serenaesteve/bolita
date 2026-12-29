// El cuerpo de Bolita: una bola blandita en Three.js que ocupa siempre el hueco que le deja la página.
import * as THREE from "/vendor/three.module.min.js";

const quieta = matchMedia("(prefers-reduced-motion: reduce)");
const lerp = (a, b, k) => a + (b - a) * k;
const limitar = (v, a, b) => Math.min(b, Math.max(a, v));

class Muelle {
  constructor(valor, fuerza = 120, freno = 14) { this.v = valor; this.meta = valor; this.vel = 0; this.f = fuerza; this.r = freno; }
  paso(dt) {
    this.vel += ((this.meta - this.v) * this.f - this.vel * this.r) * dt;
    this.v += this.vel * dt;
    return this.v;
  }
  fijar(v) { this.v = this.meta = v; this.vel = 0; }
}

// Cómo pone la cara según el ánimo: ojo (alto), arco (ojos de sonrisa), rubor, y hacia dónde mira.
const CARAS = {
  tranquila: { ojo: 1, arco: 0, rubor: .5 },
  feliz: { ojo: 1, arco: 1, rubor: .95 },
  sorprendida: { ojo: 1.28, arco: 0, rubor: .55 },
  triste: { ojo: .78, arco: 0, rubor: .3, y: -.2, caida: 1 },
  carinosa: { ojo: 1.08, arco: 0, rubor: 1, ladeo: .12 },
  curiosa: { ojo: 1.12, arco: 0, rubor: .55, ladeo: -.1 },
};

function estudio(renderer) {
  // Las luces del «plató» que se reflejan en la bola: melocotón arriba, rosa y lila a los lados.
  const e = new THREE.Scene();
  const fondo = new THREE.Mesh(new THREE.SphereGeometry(10, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide,
    vertexShader: "varying vec3 p; void main(){ p = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }",
    fragmentShader: `varying vec3 p; void main(){ vec3 d = normalize(p);
      vec3 c = mix(vec3(.80,.60,.69), vec3(1.,.985,.975), smoothstep(-1.,.35,d.y));
      c = mix(c, vec3(.78,.72,1.), .26*smoothstep(.1,1.,d.x)); c = mix(c, vec3(1.,.80,.74), .2*smoothstep(.1,1.,-d.x));
      gl_FragColor = vec4(c, 1.); }`,
  }));
  e.add(fondo);
  const panel = (x, y, z, ancho, alto, fuerza) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(ancho, alto), new THREE.MeshBasicMaterial({ color: new THREE.Color(fuerza, fuerza, fuerza) }));
    m.position.set(x, y, z); m.lookAt(0, 0, 0); e.add(m);
  };
  panel(-4, 6, 4, 4, 3, 4);
  panel(6, 2, 3, 1.4, 5, 2.2);
  const pm = new THREE.PMREMGenerator(renderer);
  const mapa = pm.fromScene(e, .035).texture;
  pm.dispose();
  return mapa;
}

export function crearCuerpo(lienzo, hueco) {
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas: lienzo, alpha: true, antialias: true });
  } catch {
    return null;
  }
  let densidad = Math.min(devicePixelRatio || 1, 2);
  const escena = new THREE.Scene();
  const reflejo = estudio(renderer);      // en cada material: así envMapIntensity cuenta
  const DIST = 14;
  const camara = new THREE.PerspectiveCamera(22, 1, 1, 40);
  camara.position.z = DIST;
  const sol = new THREE.DirectionalLight(0xfff6f0, .42);
  sol.position.set(-3, 6, 6);
  escena.add(sol);

  // ── el cuerpo ──
  const u = {
    uT: { value: 0 }, uTemblor: { value: 0 }, uHundido: { value: 0 }, uDonde: { value: new THREE.Vector3(0, 0, 1) },
    uRubor: { value: .5 }, uMofletes: { value: [new THREE.Vector3(), new THREE.Vector3()] },
  };
  const piel = new THREE.MeshPhysicalMaterial({
    envMap: reflejo, color: 0xffffff, roughness: .42, envMapIntensity: .85, clearcoat: .35, clearcoatRoughness: .28,
    sheen: .25, sheenRoughness: .5, sheenColor: new THREE.Color(0xffdfe6),
  });
  piel.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, u);
    s.vertexShader = s.vertexShader.replace("#include <common>", `#include <common>
      uniform float uT, uTemblor, uHundido; uniform vec3 uDonde; varying vec3 vSitio;`)
      .replace("#include <beginnormal_vertex>", `#include <beginnormal_vertex>
        vec3 dd = position - uDonde; float hondo = uHundido * exp(-dot(dd, dd) * 5.);
        objectNormal = normalize(objectNormal - dd * hondo * 10.);`)
      .replace("#include <begin_vertex>", `#include <begin_vertex>
        vSitio = position;
        transformed -= normal * hondo;
        transformed += normal * uTemblor * (sin(position.y * 5. + uT * 17.) * .6 + sin(position.x * 4. - uT * 13.) * .4);
        // se asienta: la base se aplana sin hacer pico y engorda una pizca
        transformed.xz *= 1. + .028 * smoothstep(.3, -.8, position.y);
        float q = clamp(.5 + .5 * (-.945 - transformed.y) / .13, 0., 1.);
        transformed.y = mix(transformed.y, -.945, q) + .13 * q * (1. - q);`);
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      uniform float uRubor; uniform vec3 uMofletes[2]; varying vec3 vSitio;`)
      .replace("#include <color_fragment>", `#include <color_fragment>
        for (int i = 0; i < 2; i++) { vec3 q = (vSitio - uMofletes[i]) * vec3(1., 1.45, 1.);
          diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1., .42, .50), uRubor * .62 * exp(-dot(q, q) * 34.)); }`);
  };
  const cuerpo = new THREE.Group();
  const bola = new THREE.Mesh(new THREE.SphereGeometry(1, 128, 96), piel);
  cuerpo.add(bola);
  escena.add(cuerpo);

  // ── la cara: cuelga del centro, así al girar resbala por la bola ──
  const cara = new THREE.Group();
  cuerpo.add(cara);
  const negro = new THREE.MeshPhysicalMaterial({ envMap: reflejo, color: 0x120a10, roughness: .12, clearcoat: 1, clearcoatRoughness: .06, envMapIntensity: .4 });
  const brillo = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const enBola = (yaw, pitch, r = 1) => new THREE.Vector3(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)).multiplyScalar(r);
  const ojos = [-1, 1].map((lado) => {
    const g = new THREE.Group();
    g.position.copy(enBola(lado * .31, .07, .985));
    g.lookAt(g.position.clone().multiplyScalar(2));
    const abierto = new THREE.Group();
    const globo = new THREE.Mesh(new THREE.SphereGeometry(1, 40, 28), negro);
    globo.scale.set(.112, .158, .045);
    const luz = new THREE.Mesh(new THREE.CircleGeometry(.036, 24), brillo);
    luz.position.set(-.032, .066, .05);
    const luz2 = new THREE.Mesh(new THREE.CircleGeometry(.016, 16), brillo);
    luz2.position.set(.036, -.058, .05);
    abierto.add(globo, luz, luz2);
    const arco = new THREE.Mesh(new THREE.TorusGeometry(.105, .027, 14, 32, Math.PI), negro);
    arco.position.set(0, -.03, .012);
    // las puntas del arco, redondas
    for (const x of [-.105, .105]) {
      const punta = new THREE.Mesh(new THREE.SphereGeometry(.027, 14, 10), negro);
      punta.position.x = x;
      arco.add(punta);
    }
    g.add(abierto, arco);
    cara.add(g);
    return { g, abierto, arco, lado };
  });
  const mofletes = [-1, 1].map((l) => enBola(l * .6, -.17));

  // ── la sombra en el suelo ──
  const tela = document.createElement("canvas");
  tela.width = tela.height = 128;
  const c2 = tela.getContext("2d");
  const grad = c2.createRadialGradient(64, 64, 0, 64, 64, 64);
  grad.addColorStop(0, "rgba(94,38,74,.62)"); grad.addColorStop(.45, "rgba(110,48,88,.26)"); grad.addColorStop(1, "rgba(110,48,88,0)");
  c2.fillStyle = grad; c2.fillRect(0, 0, 128, 128);
  const sombra = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(tela), transparent: true, depthWrite: false }));
  escena.add(sombra);

  // ── estado ──
  const m = {
    x: new Muelle(0, 60, 13), y: new Muelle(0, 60, 13), r: new Muelle(1, 70, 14),
    chafado: new Muelle(0, 210, 11), hundido: new Muelle(0, 260, 13), ladeo: new Muelle(0, 50, 9),
    yaw: new Muelle(0, 70, 14), pitch: new Muelle(0, 70, 14),
    ojo: new Muelle(1, 260, 22), arco: new Muelle(0, 260, 26), rubor: new Muelle(.5, 40, 12),
  };
  let animo = "tranquila", estado = "quieta", tapada = false, dormida = false;
  let alto = 0, velAlto = 0;                    // el salto
  let temblor = 0, nivel = 0, nivelMeta = 0;
  let mirada = null, vistazo = [0, 0], proximoVistazo = 2, proximoParpadeo = 1.5, parpadeo = 0;
  let caricia = 0, ultimaVida = performance.now(), colocada = false;

  // de noche, menos luz en el plató y una sombra más oscura que el suelo
  const noche = matchMedia("(prefers-color-scheme: dark)");
  const alumbrar = () => { piel.envMapIntensity = noche.matches ? .86 : .95; sombra.material.color.set(noche.matches ? 0x120812 : 0xffffff); };
  noche.addEventListener("change", alumbrar);
  alumbrar();

  let W = 0, H = 0, porPixel = 1;
  function medir() {
    W = innerWidth; H = innerHeight;
    renderer.setPixelRatio(densidad);
    renderer.setSize(W, H, false);
    camara.aspect = W / H;
    camara.updateProjectionMatrix();
    porPixel = 2 * Math.tan(THREE.MathUtils.degToRad(camara.fov / 2)) * DIST / H;
  }
  addEventListener("resize", medir);
  medir();

  const despertar = () => { ultimaVida = performance.now(); if (dormida) { dormida = false; hueco.classList.remove("dormida"); saltar(1.6); } };
  function saltar(fuerza = 2.4) {
    if (quieta.matches) return;
    m.chafado.vel += 2.2;
    if (alto <= 0.01) velAlto = fuerza;
  }

  addEventListener("pointermove", (e) => {
    mirada = [e.clientX, e.clientY, performance.now()];
    ultimaVida = Math.max(ultimaVida, performance.now() - 45000);
  }, { passive: true });

  hueco.addEventListener("pointerdown", (e) => {
    despertar();
    const caja = hueco.getBoundingClientRect();
    const dx = limitar((e.clientX - caja.left - caja.width / 2) / (caja.width / 2), -.95, .95);
    const dy = limitar(-(e.clientY - caja.top - caja.height / 2) / (caja.height / 2), -.95, .95);
    const z = Math.sqrt(Math.max(.05, 1 - dx * dx - dy * dy));
    u.uDonde.value.set(dx, dy, z).normalize();
    m.hundido.meta = .26;
    m.chafado.vel += 1.4;
  });
  const soltar = () => {
    if (!m.hundido.meta) return;
    m.hundido.meta = 0; temblor = .035; caricia = 1.5;
    saltar(1.7);
  };
  addEventListener("pointerup", soltar);
  addEventListener("pointercancel", soltar);
  hueco.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); despertar(); caricia = 1.5; temblor = .035; saltar(2); } });

  let antes = performance.now(), t = 0, lentos = 0;
  function cuadro(ahora) {
    requestAnimationFrame(cuadro);
    if (document.hidden) { antes = ahora; return; }
    const real = (ahora - antes) / 1000;
    antes = ahora;
    // si el equipo va justo, menos píxeles antes que tirones
    lentos = real > .034 ? lentos + 1 : Math.max(0, lentos - 1);
    if (lentos > 50 && densidad > 1) { densidad = 1; lentos = 0; medir(); }
    const total = Math.min(real, .1), pasos = Math.max(1, Math.ceil(total / .012));
    const calma = quieta.matches;
    t += total;

    // ── qué quiere hacer ──
    const c = CARAS[animo] || CARAS.tranquila;
    if (!dormida && estado === "quieta" && ahora - ultimaVida > 75000) { dormida = true; hueco.classList.add("dormida"); }
    caricia = Math.max(0, caricia - total);
    const mimo = caricia > 0;
    let ojo = c.ojo, arco = c.arco, yaw = 0, pitch = c.y || 0, ladeo = c.ladeo || 0;
    const caja = hueco.getBoundingClientRect();
    const cx = caja.left + caja.width / 2, cy = caja.top + caja.height / 2;

    if (t > proximoVistazo) {
      vistazo = Math.random() < .45 ? [0, 0] : [(Math.random() - .5) * .7, (Math.random() - .4) * .35];
      proximoVistazo = t + 1.2 + Math.random() * 3.2;
    }
    if (mirada && ahora - mirada[2] < 2600) {
      yaw = limitar((mirada[0] - cx) / (W * .5), -1, 1) * .55;
      pitch += limitar((cy - mirada[1]) / (H * .5), -1, 1) * .34;
    } else { yaw = vistazo[0]; pitch += vistazo[1]; }
    if (estado === "escuchando") { ojo = 1.2; arco = 0; pitch = .05; yaw *= .4; ladeo = .14; }
    if (estado === "pensando") { arco = 0; ojo = .95; yaw = .38 + Math.sin(t * .9) * .12; pitch = .36; ladeo = Math.sin(t * 1.7) * .11; }
    if (estado === "hablando") { yaw *= .55; ladeo += Math.sin(t * 2.3) * .05; }
    if (mimo) { arco = 1; pitch += .05; }
    if (dormida) { ojo = .05; arco = -1; pitch = -.16; yaw = 0; ladeo = .1; }
    if (tapada) { ojo = .05; arco = -1; pitch = .02; yaw = -.34; }
    if (calma) { yaw *= .5; ladeo = 0; }
    m.yaw.meta = yaw; m.pitch.meta = pitch; m.ladeo.meta = ladeo;
    m.arco.meta = arco; m.ojo.meta = ojo; m.rubor.meta = mimo || tapada ? 1 : c.rubor;

    if (t > proximoParpadeo) { parpadeo = 1; proximoParpadeo = t + (Math.random() < .2 ? .28 : 2 + Math.random() * 3.6); }
    parpadeo = Math.max(0, parpadeo - total * 6.5);

    // ── dónde está ──
    const radio = Math.min(caja.width, caja.height) / 2 * .86;
    m.x.meta = (cx - W / 2) * porPixel; m.y.meta = (H / 2 - cy) * porPixel; m.r.meta = Math.max(.01, radio * porPixel);
    if (!colocada || calma) { m.x.fijar(m.x.meta); m.y.fijar(m.y.meta); m.r.fijar(m.r.meta); colocada = true; }

    nivel = lerp(nivel, nivelMeta, 1 - Math.exp(-total * 22));
    const respira = dormida ? Math.sin(t * 1.25) * .035 : Math.sin(t * 2.1) * .014;
    let meta = calma ? 0 : -respira;
    if (estado === "hablando") meta -= nivel * .13;
    if (estado === "escuchando") meta -= nivel * .1;
    if (estado === "pensando" && !calma) meta += Math.sin(t * 3.4) * .03;
    if (dormida) meta += .07;
    m.chafado.meta = meta;

    for (let i = 0; i < pasos; i++) {
      const dt = total / pasos;
      for (const k in m) m[k].paso(dt);
      if (alto > 0 || velAlto > 0) {
        velAlto -= 11 * dt;
        alto += velAlto * dt;
        if (alto <= 0) { alto = 0; m.chafado.vel += Math.min(4.2, -velAlto * 1.35); velAlto = 0; }
      }
    }
    temblor *= Math.exp(-total * 2.6);

    // ── pintarlo ──
    const r = m.r.v;
    const enAire = limitar(velAlto * .05, -.12, .12);
    const ch = limitar(m.chafado.v - enAire, -.3, .42);
    const sy = 1 - ch, sx = 1 / Math.sqrt(sy);           // al aplastarse se ensancha: no pierde volumen
    // cuando cruza la pantalla se inclina hacia donde va
    const inercia = limitar(-m.x.vel / (r * 26), -.3, .3);
    cuerpo.scale.set(r * sx, r * sy, r * sx);
    cuerpo.position.set(m.x.v, m.y.v - r * (1 - sy) + alto * r, 0);
    cuerpo.rotation.z = m.ladeo.v + inercia;
    cara.rotation.set(-m.pitch.v, m.yaw.v, 0);
    cara.updateMatrix();
    mofletes.forEach((p, i) => u.uMofletes.value[i].copy(p).applyMatrix4(cara.matrix));
    u.uT.value = t; u.uTemblor.value = calma ? 0 : temblor; u.uHundido.value = m.hundido.v; u.uRubor.value = m.rubor.v;

    const cierre = 1 - Math.sin(Math.min(1, parpadeo) * Math.PI) * .94;
    const a = m.arco.v, sonrie = limitar(Math.abs(a) * 2 - 1, 0, 1), abre = limitar(1 - Math.abs(a) * 2, 0, 1);
    for (const o of ojos) {
      o.abierto.visible = abre > .02;
      o.abierto.scale.set(1 + (1 - m.ojo.v) * -.25, Math.max(.05, m.ojo.v * cierre * abre), 1);
      o.g.rotation.z = c.caida && !mimo && !dormida ? o.lado * -.22 : 0;
      o.arco.visible = sonrie > .02;
      o.arco.scale.set(1, Math.max(.05, sonrie) * (a < 0 ? -.55 : 1), 1);
    }
    const lejos = 1 / (1 + alto * 1.3);
    sombra.position.set(m.x.v, m.y.v - r * .93, -.6);
    sombra.scale.set(r * 2.75 * sx * lerp(.7, 1, lejos), r * .5, 1);
    sombra.material.opacity = .95 * lejos;
    renderer.render(escena, camara);
  }
  requestAnimationFrame(cuadro);

  return {
    animo(a) { animo = CARAS[a] ? a : "tranquila"; if (a === "sorprendida") saltar(2.1); despertar(); },
    estado(e) { estado = e; if (e !== "quieta") despertar(); if (e !== "hablando" && e !== "escuchando") nivelMeta = 0; },
    nivel(n) { nivelMeta = limitar(n, 0, 1); },
    comer() { despertar(); temblor = .03; if (!quieta.matches) m.chafado.vel -= 4.4; caricia = .7; },
    saltar(f) { despertar(); saltar(f); },
    tapar(si) { tapada = si; if (si) despertar(); },
    despertar,
  };
}
