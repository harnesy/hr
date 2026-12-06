// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// r3f-scene.jsx: the same capture contract as scene.mjs, for projects written in React Three Fiber.
// The Canvas never runs its own loop (frameloop="never"); seek(i) stores the frame number and calls
// R3F's advance(), which runs every useFrame callback once and renders once. Every component reads
// the frame from FrameContext (or the track) and never from state.clock or the delta.
//
// This template draws subject.kind "primitives" (and "gltf" through useLoader); for an SVG logo use
// scene.mjs, or port its buildSubject. Bundle it once, offline, with the project's esbuild:
//   npx esbuild r3f-scene.jsx --bundle --format=esm --jsx=automatic \
//     --define:process.env.NODE_ENV='"production"' --outfile=r3f-scene.js
// and capture r3f.html with capture.mjs --page r3f.html.

import React, { createContext, useContext, useMemo, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { Canvas, advance, useFrame, useLoader, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';

const D2R = Math.PI / 180;
const FrameContext = createContext({ current: 0 });

function Environment({ env }) {
  const { gl, scene } = useThree();
  useMemo(() => {
    if (env.kind === 'room') {
      scene.environment = new THREE.PMREMGenerator(gl).fromScene(new RoomEnvironment(), 0.04).texture;
      scene.environmentIntensity = env.intensity ?? 1;
    }
  }, [env, gl, scene]);
  return null;
}

function Part({ p, mats }) {
  const z = p.size || [1, 1, 1];
  const geo = {
    box: <boxGeometry args={[z[0], z[1], z[2]]} />,
    cylinder: <cylinderGeometry args={[z[0] / 2, z[0] / 2, z[1], 96]} />,
    cone: <coneGeometry args={[z[0] / 2, z[1], 96]} />,
    sphere: <sphereGeometry args={[z[0] / 2, 96, 48]} />,
    torus: <torusGeometry args={[z[0] / 2, z[1] / 2, 48, 128]} />,
  }[p.shape];
  return (
    <mesh castShadow position={p.position || [0, 0, 0]} rotation={(p.rotation || [0, 0, 0]).map((d) => d * D2R)}
      material={mats[p.material]}>
      {geo}
    </mesh>
  );
}

function Gltf({ s }) {
  const gltf = useLoader(GLTFLoader, s.file);
  const obj = useMemo(() => {
    const box = new THREE.Box3().setFromObject(gltf.scene);
    const k = s.size / Math.max(...box.getSize(new THREE.Vector3()).toArray());
    gltf.scene.position.sub(box.getCenter(new THREE.Vector3()));
    const g = new THREE.Group(); g.add(gltf.scene); g.scale.setScalar(k);
    gltf.scene.traverse((o) => { if (o.isMesh) o.castShadow = true; });
    return g;
  }, [gltf, s.size]);
  return <primitive object={obj} />;
}

function Rig({ shot, track }) {
  const frame = useContext(FrameContext);
  const pivot = useRef();
  const lights = useRef({});
  const { camera } = useThree();
  const mats = useMemo(() => Object.fromEntries(Object.entries(shot.materials || {}).map(([n, d]) => [n,
    new THREE.MeshStandardMaterial({ color: d.color, metalness: d.metalness ?? 0, roughness: d.roughness ?? 0.5 })])), [shot]);
  const target = useMemo(() => new THREE.Vector3(), []);
  useFrame(() => {
    const fr = track.track[Math.min(Math.max(frame.current, 0), track.frames - 1)];
    camera.position.fromArray(fr.camera.position);
    camera.fov = fr.camera.fov; camera.updateProjectionMatrix();
    camera.lookAt(target.fromArray(fr.camera.target));
    const s = fr.subject;
    pivot.current.position.fromArray(s.position);
    pivot.current.rotation.set(s.rotation[0] * D2R, s.rotation[1] * D2R, s.rotation[2] * D2R, 'XYZ');
    pivot.current.scale.setScalar(Math.max(s.scale, 1e-4));
    pivot.current.visible = s.opacity > 0.001;
    for (const m of Object.values(mats)) { m.transparent = s.opacity < 0.999; m.opacity = s.opacity; }
    for (const [id, st] of Object.entries(fr.lights || {})) {
      const l = lights.current[id];
      if (l && st.position) l.position.fromArray(st.position);
      if (l && st.intensity != null) l.intensity = st.intensity;
    }
  });
  const s = shot.subject;
  const f = shot.look.floor;
  return (
    <>
      <color attach="background" args={[shot.look.background]} />
      {f && <fog attach="fog" args={[shot.look.background, 9, 24]} />}
      <Environment env={shot.environment || { kind: 'none' }} />
      {(shot.lights || []).map((li, i) => {
        const ref = (o) => { if (o) lights.current[li.id || ''] = o; };
        const common = { ref, key: i, color: li.color || '#ffffff', intensity: li.intensity, position: li.position };
        if (li.type === 'ambient') return <ambientLight {...common} />;
        if (li.type === 'point') return <pointLight {...common} distance={li.distance ?? 0} />;
        if (li.type === 'spot') return <spotLight {...common} distance={li.distance ?? 0} angle={(li.angle ?? 30) * D2R} />;
        return <directionalLight {...common} castShadow={!!li.shadow} shadow-mapSize={[2048, 2048]} shadow-bias={-0.0005}
          shadow-camera-left={-6} shadow-camera-right={6} shadow-camera-top={6} shadow-camera-bottom={-6} />;
      })}
      {f && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, f.y ?? 0, 0]} receiveShadow={!!f.shadow}>
          <planeGeometry args={[200, 200]} />
          <meshLambertMaterial color={f.color} />
        </mesh>
      )}
      <group ref={pivot}>
        {s.kind === 'primitives' && s.parts.map((p, i) => <Part key={i} p={p} mats={mats} />)}
        {s.kind === 'gltf' && <Gltf s={s} />}
      </group>
    </>
  );
}

async function main() {
  const q = new URLSearchParams(location.search);
  const [shot, track] = await Promise.all([q.get('shot') || 'shot.json', q.get('track') || 'track.json']
    .map((u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); })));
  if (track.shot !== shot.id || track.version !== shot.version) throw new Error('track.json does not match the shot: bake again');
  if (shot.subject.kind === 'svg') throw new Error('r3f-scene draws primitives and gltf; use scene.mjs for an SVG logo');
  let seed = shot.format.seed >>> 0; // seeded stand-in for Math.random
  Math.random = () => { seed = (seed + 0x6d2b79f5) >>> 0; let t = seed; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const { width: W, height: H } = shot.format;
  const el = document.getElementById('root');
  el.style.width = `${W}px`; el.style.height = `${H}px`;
  const frame = { current: 0 };
  const tm = { aces: THREE.ACESFilmicToneMapping, agx: THREE.AgXToneMapping, neutral: THREE.NeutralToneMapping, none: THREE.NoToneMapping };
  let created;
  const ready = new Promise((resolve) => { created = resolve; });
  createRoot(el).render(
    <FrameContext.Provider value={frame}>
      <Canvas frameloop="never" dpr={1} shadows="percentage"
        gl={{ antialias: true, preserveDrawingBuffer: true, toneMapping: tm[shot.look.tone_mapping || 'aces'], toneMappingExposure: shot.look.exposure ?? 1 }}
        camera={{ fov: shot.camera.fov, near: 0.05, far: 200 }}
        onCreated={(state) => created(state)}>
        <React.Suspense fallback={null}>
          <Rig shot={shot} track={track} />
        </React.Suspense>
      </Canvas>
    </FrameContext.Provider>,
  );
  const state = await ready;
  // let Suspense resolve (a glTF) before the first frame
  for (let i = 0; i < 50 && !state.scene.getObjectByProperty('isMesh', true); i++) await new Promise((r) => setTimeout(r, 100));
  const step = () => new Promise((r) => requestAnimationFrame(r));
  window.__scene = {
    frames: track.frames, fps: track.fps, width: W, height: H,
    info: { three: THREE.REVISION, shot: shot.id, version: shot.version, seed: shot.format.seed, r3f: true },
    async seek(i) { frame.current = i; advance(i / track.fps); await step(); return i; },
  };
  await window.__scene.seek(0);
}

window.__sceneReady = main().then(() => true, (e) => { window.__sceneError = String(e && e.stack || e); return false; });
