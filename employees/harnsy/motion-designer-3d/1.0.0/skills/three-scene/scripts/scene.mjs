// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// scene.mjs: a deterministic Three.js scene built from a shot file (shot/v1) and its baked track
// (track/v1, written by the shot-plan skill's plan.py). It never reads the clock: frame i shows
// exactly track[i]. Anything random must use window.__rand (seeded from format.seed); Math.random
// is replaced by it too. All files come from the project folder; nothing is fetched from the web.
//
// The page exposes window.__scene = { ready, frames, fps, width, height, seek(i), info } for
// capture.mjs. Open it as scene.html?shot=shot.json&track=track.json.
//
// Extend it per shot (a new subject kind, a post effect), but keep the contract: state comes
// only from the frame number, and seek(i) renders once and resolves when the frame is drawn.

import * as THREE from 'three';
import { SVGLoader } from 'three/addons/loaders/SVGLoader.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const q = new URLSearchParams(location.search);
const SHOT_URL = q.get('shot') || 'shot.json';
const TRACK_URL = q.get('track') || 'track.json';
const D2R = Math.PI / 180;

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

async function json(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

function makeMaterial(def) {
  return new THREE.MeshStandardMaterial({
    color: new THREE.Color(def.color),
    metalness: def.metalness ?? 0,
    roughness: def.roughness ?? 0.5,
  });
}

// SVG has y pointing down; mirror it and flip each triangle so faces still point outwards.
function mirrorY(geo) {
  geo.scale(1, -1, 1);
  const g = geo.index ? geo.toNonIndexed() : geo;
  for (const name of Object.keys(g.attributes)) {
    const at = g.attributes[name];
    const n = at.itemSize;
    for (let i = 0; i < at.count; i += 3) {
      for (let k = 0; k < n; k++) {
        const a = at.array[(i + 1) * n + k];
        at.array[(i + 1) * n + k] = at.array[(i + 2) * n + k];
        at.array[(i + 2) * n + k] = a;
      }
    }
    at.needsUpdate = true;
  }
  return g;
}

function fit(object, size) {
  const box = new THREE.Box3().setFromObject(object);
  const dim = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const k = size / Math.max(dim.x, dim.y, dim.z);
  const holder = new THREE.Group();
  object.position.sub(center);
  holder.add(object);
  holder.scale.setScalar(k);
  return holder;
}

async function buildSubject(shot, mats) {
  const s = shot.subject;
  if (s.kind === 'svg') {
    const data = new SVGLoader().parse(await (await fetch(s.file)).text());
    const group = new THREE.Group();
    // depth and bevel are given in metres after fitting: extrude in SVG units, scaled back below
    const box = new THREE.Box3();
    for (const p of data.paths) for (const sp of p.subPaths) for (const pt of sp.getPoints()) box.expandByPoint(new THREE.Vector3(pt.x, pt.y, 0));
    const svgSize = Math.max(box.max.x - box.min.x, box.max.y - box.min.y) || 1;
    const unit = svgSize / s.size; // SVG units per metre
    for (const path of data.paths) {
      const fill = (path.userData?.style?.fill || '').toLowerCase();
      if (!fill || fill === 'none') continue;
      const matName = (s.materials_by_fill || {})[fill] || s.material;
      const shapes = SVGLoader.createShapes(path);
      for (const shape of shapes) {
        let geo = new THREE.ExtrudeGeometry(shape, {
          depth: s.depth * unit,
          bevelEnabled: (s.bevel || 0) > 0,
          bevelThickness: (s.bevel || 0) * unit,
          bevelSize: (s.bevel || 0) * unit,
          bevelSegments: 4,
          curveSegments: 24,
        });
        geo = mirrorY(geo);
        geo.computeVertexNormals();
        const mesh = new THREE.Mesh(geo, mats[matName]);
        mesh.castShadow = true;
        group.add(mesh);
      }
    }
    return fit(group, s.size);
  }
  if (s.kind === 'gltf') {
    const gltf = await new GLTFLoader().loadAsync(s.file);
    gltf.scene.traverse((o) => { if (o.isMesh) o.castShadow = true; });
    return fit(gltf.scene, s.size);
  }
  // primitives: parts in metres, no fitting
  const group = new THREE.Group();
  const geos = {
    box: (z) => new THREE.BoxGeometry(z[0], z[1], z[2]),
    cylinder: (z) => new THREE.CylinderGeometry(z[0] / 2, z[0] / 2, z[1], 96),
    cone: (z) => new THREE.ConeGeometry(z[0] / 2, z[1], 96),
    sphere: (z) => new THREE.SphereGeometry(z[0] / 2, 96, 48),
    torus: (z) => new THREE.TorusGeometry(z[0] / 2, z[1] / 2, 48, 128),
  };
  for (const p of s.parts) {
    const mesh = new THREE.Mesh(geos[p.shape](p.size || [1, 1, 1]), mats[p.material]);
    mesh.position.fromArray(p.position || [0, 0, 0]);
    mesh.rotation.set(...(p.rotation || [0, 0, 0]).map((d) => d * D2R));
    mesh.castShadow = true;
    group.add(mesh);
  }
  return group;
}

async function main() {
  const [shot, track] = await Promise.all([json(SHOT_URL), json(TRACK_URL)]);
  if (track.shot !== shot.id || track.version !== shot.version) {
    throw new Error(`track.json is for ${track.shot} v${track.version}, shot is ${shot.id} v${shot.version}: bake again`);
  }
  const rand = mulberry32(shot.format.seed);
  window.__rand = rand;
  Math.random = rand;

  const { width: W, height: H } = shot.format;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(1);
  renderer.setSize(W, H);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  const tm = { aces: THREE.ACESFilmicToneMapping, agx: THREE.AgXToneMapping, neutral: THREE.NeutralToneMapping, none: THREE.NoToneMapping };
  renderer.toneMapping = tm[shot.look.tone_mapping || 'aces'];
  renderer.toneMappingExposure = shot.look.exposure ?? 1;
  document.body.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const bg = new THREE.Color(shot.look.background);
  scene.background = bg;

  const env = shot.environment || { kind: 'none' };
  if (env.kind === 'room') {
    const pm = new THREE.PMREMGenerator(renderer);
    scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture;
  } else if (env.kind === 'hdri') {
    const tex = await new HDRLoader().loadAsync(env.file);
    tex.mapping = THREE.EquirectangularReflectionMapping;
    scene.environment = tex;
  }
  scene.environmentIntensity = env.intensity ?? 1;

  const mats = {};
  for (const [name, def] of Object.entries(shot.materials || {})) mats[name] = makeMaterial(def);

  if (shot.look.floor) {
    const f = shot.look.floor;
    const floor = new THREE.Mesh(
      new THREE.PlaneGeometry(200, 200),
      // matte, no specular: a glossy floor turns grey at grazing angles (Fresnel) and shows the horizon
      new THREE.MeshLambertMaterial({ color: new THREE.Color(f.color) }),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.y = f.y ?? 0;
    floor.receiveShadow = !!f.shadow;
    scene.add(floor);
    scene.fog = new THREE.Fog(bg, 9, 24); // the floor fades into the background at the horizon
  }

  const lights = {};
  for (const li of shot.lights || []) {
    const color = new THREE.Color(li.color || '#ffffff');
    let l;
    if (li.type === 'ambient') l = new THREE.AmbientLight(color, li.intensity);
    else if (li.type === 'directional') l = new THREE.DirectionalLight(color, li.intensity);
    else if (li.type === 'point') l = new THREE.PointLight(color, li.intensity, li.distance ?? 0);
    else l = new THREE.SpotLight(color, li.intensity, li.distance ?? 0, (li.angle ?? 30) * D2R, 0.4);
    if (li.position) l.position.fromArray(li.position);
    if (li.shadow && l.shadow) {
      l.castShadow = true;
      l.shadow.mapSize.set(2048, 2048);
      l.shadow.bias = -0.0005;
      if (l.isDirectionalLight) Object.assign(l.shadow.camera, { left: -6, right: 6, top: 6, bottom: -6, near: 0.5, far: 30 });
    }
    scene.add(l);
    if (l.target) scene.add(l.target);
    lights[li.id || ''] = l;
  }

  const content = await buildSubject(shot, mats);
  const pivot = new THREE.Group();
  pivot.add(content);
  scene.add(pivot);
  const allMats = Object.values(mats);
  content.traverse((o) => { if (o.isMesh && !allMats.includes(o.material)) allMats.push(o.material); });

  const camera = new THREE.PerspectiveCamera(shot.camera.fov, W / H, 0.05, 200);
  const target = new THREE.Vector3();

  function apply(i) {
    const fr = track.track[Math.min(Math.max(i, 0), track.frames - 1)];
    camera.position.fromArray(fr.camera.position);
    camera.fov = fr.camera.fov;
    camera.updateProjectionMatrix();
    camera.lookAt(target.fromArray(fr.camera.target));
    const s = fr.subject;
    pivot.position.fromArray(s.position);
    pivot.rotation.set(s.rotation[0] * D2R, s.rotation[1] * D2R, s.rotation[2] * D2R, 'XYZ');
    pivot.scale.setScalar(Math.max(s.scale, 1e-4));
    pivot.visible = s.opacity > 0.001;
    for (const m of allMats) {
      const fade = s.opacity < 0.999;
      if (m.transparent !== fade) { m.transparent = fade; m.needsUpdate = true; }
      m.opacity = s.opacity;
    }
    for (const [id, st] of Object.entries(fr.lights || {})) {
      const l = lights[id];
      if (!l) continue;
      if (st.position) l.position.fromArray(st.position);
      if (st.intensity != null) l.intensity = st.intensity;
    }
  }

  // compile every material once before the first captured frame, so frame 0 is like the others
  apply(0);
  renderer.compile(scene, camera);
  renderer.render(scene, camera);

  window.__scene = {
    frames: track.frames, fps: track.fps, width: W, height: H,
    info: { three: THREE.REVISION, shot: shot.id, version: shot.version, seed: shot.format.seed },
    seek(i) {
      apply(i);
      renderer.render(scene, camera);
      return new Promise((resolve) => requestAnimationFrame(() => resolve(i)));
    },
  };
}

window.__sceneReady = main().then(() => true, (e) => { window.__sceneError = String(e && e.stack || e); return false; });
