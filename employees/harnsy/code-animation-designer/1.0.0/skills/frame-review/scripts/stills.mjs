#!/usr/bin/env node
// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// stills.mjs: pull review stills and a contact sheet from a rendered video, and screen it
// for full-frame flashes. Reads the video only; writes new files only, never overwrites.
const HELP = `usage: node stills.mjs <video.mp4> --at T1,T2,... [options]

  --at LIST        times in seconds; "last" means the last frame (e.g. 0,2.5,6,last)
  --out-dir DIR    where the stills go (default ./out/review); created if missing
  --max N          longest side of each still in px (default 800)
  --name BASE      file name base (default: the video's name)
  --sheet          also write <base>-sheet.jpg: all stills in one image, 4 per row
  --no-flash       skip the flash screen
  -h, --help       this text

Flash screen: the whole frame's mean brightness, decoded at 64 px wide, converted to
relative luminance; a flash is a pair of opposite changes of at least 0.1 where the
darker state is below 0.8. More than 3 flashes inside any 1 s window is reported as
FLASH. It sees whole-frame changes only, not small flashing areas: a person still looks.

ffmpeg/ffprobe: FFMPEG_PATH / FFPROBE_PATH, else Revideo's copies under node_modules
(@ffmpeg-installer, @ffprobe-installer), else the ones on PATH.
Exit: 0 ok, 1 usage or tool error, 3 flash screen failed or a still could not be written.`;

import {spawnSync} from 'node:child_process';
import {existsSync, mkdirSync} from 'node:fs';
import path from 'node:path';

function findTool(name) {
  const env = process.env[name === 'ffprobe' ? 'FFPROBE_PATH' : 'FFMPEG_PATH'];
  if (env) return env;
  const plat = `${process.platform}-${process.arch}`;
  let dir = process.cwd();
  for (;;) {
    const p = path.join(dir, 'node_modules', `@${name}-installer`, plat, process.platform === 'win32' ? `${name}.exe` : name);
    if (existsSync(p)) return p;
    const up = path.dirname(dir);
    if (up === dir) break;
    dir = up;
  }
  return name;
}

function run(bin, args, binary = false) {
  const r = spawnSync(bin, args, {encoding: binary ? 'buffer' : 'utf8', maxBuffer: 512 * 1024 * 1024});
  if (r.error) throw new Error(`${bin}: ${r.error.message}`);
  if (r.status !== 0) throw new Error(`${bin} exited ${r.status}: ${String(r.stderr).trim().split('\n').slice(-3).join(' ')}`);
  return r.stdout;
}

function parseArgs(argv) {
  const a = argv.slice(2);
  if (!a.length || a.includes('-h') || a.includes('--help')) return null;
  const o = {file: a.shift(), outDir: path.join('out', 'review'), max: 800, sheet: false, flash: true};
  while (a.length) {
    const k = a.shift();
    const v = () => {
      if (!a.length) throw new Error(`${k} needs a value`);
      return a.shift();
    };
    if (k === '--at') o.at = v().split(',').map(s => s.trim()).filter(Boolean);
    else if (k === '--out-dir') o.outDir = v();
    else if (k === '--max') o.max = Number(v());
    else if (k === '--name') o.name = v();
    else if (k === '--sheet') o.sheet = true;
    else if (k === '--no-flash') o.flash = false;
    else throw new Error(`unknown option ${k}`);
  }
  if (!o.at || !o.at.length) throw new Error('--at is required');
  if (!(o.max >= 64)) throw new Error('--max must be at least 64');
  o.name ??= path.basename(o.file).replace(/\.[^.]+$/, '');
  return o;
}

function videoInfo(file) {
  const j = JSON.parse(run(findTool('ffprobe'), ['-v', 'error', '-count_frames', '-select_streams', 'v:0',
    '-show_entries', 'stream=width,height,r_frame_rate,nb_read_frames', '-of', 'json', file]));
  const s = j.streams[0];
  const [n, d] = String(s.r_frame_rate).split('/').map(Number);
  return {width: s.width, height: s.height, fps: d ? n / d : n, frames: Number(s.nb_read_frames)};
}

// sRGB value 0..1 to relative luminance
const lin = c => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);

function flashScreen(file, info) {
  const w = 64;
  const h = Math.max(2, Math.round((info.height / info.width) * w / 2) * 2);
  const raw = run(findTool('ffmpeg'), ['-v', 'error', '-i', file, '-map', '0:v:0', '-vf', `scale=${w}:${h}`,
    '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], true);
  const size = w * h;
  const lum = [];
  for (let off = 0; off + size <= raw.length; off += size) {
    let sum = 0;
    for (let i = off; i < off + size; i++) sum += lin(raw[i] / 255);
    lum.push(sum / size);
  }
  // transitions: direction changes of at least 0.1 with the darker side below 0.8
  const trans = [];
  let ref = lum[0];
  let dir = 0;
  for (let i = 1; i < lum.length; i++) {
    const v = lum[i];
    const dlt = v - ref;
    const nd = Math.sign(dlt);
    if (nd !== 0 && nd !== dir && Math.abs(dlt) >= 0.1 && Math.min(v, ref) < 0.8) {
      trans.push(i); // a change of direction big enough to count
      dir = nd;
      ref = v;
    } else if ((dir > 0 && v > ref) || (dir < 0 && v < ref)) {
      ref = v; // still moving the same way: follow the extreme
    }
  }
  const win = Math.round(info.fps);
  let worst = 0;
  let at = 0;
  for (let i = 0; i < trans.length; i++) {
    let j = i;
    while (j < trans.length && trans[j] - trans[i] < win) j++;
    const flashes = Math.floor((j - i) / 2);
    if (flashes > worst) {
      worst = flashes;
      at = trans[i] / info.fps;
    }
  }
  return {frames: lum.length, transitions: trans.length, worstFlashesPerSecond: worst, at};
}

function main() {
  let o;
  try {
    o = parseArgs(process.argv);
  } catch (e) {
    console.error(String(e.message));
    console.error(HELP);
    return 1;
  }
  if (!o) {
    console.log(HELP);
    return 0;
  }
  if (!existsSync(o.file)) {
    console.error(`no such file: ${o.file}`);
    return 1;
  }
  let bad = false;
  try {
    const info = videoInfo(o.file);
    const src = path.resolve(o.file);
    mkdirSync(o.outDir, {recursive: true});
    const frames = o.at.map(t => (t === 'last' ? info.frames - 1 : Math.min(info.frames - 1, Math.round(Number(t) * info.fps))));
    if (frames.some(f => !Number.isFinite(f) || f < 0)) throw new Error('--at takes seconds or "last"');
    const scale = `scale=w=${o.max}:h=${o.max}:force_original_aspect_ratio=decrease`;
    const written = [];
    for (const f of frames) {
      const t = (f / info.fps).toFixed(2);
      const dst = path.resolve(o.outDir, `${o.name}-f${String(f).padStart(5, '0')}-${t}s.jpg`);
      if (dst === src || existsSync(dst)) {
        console.error(`refusing to overwrite ${path.relative(process.cwd(), dst)}: use a new --out-dir or --name`);
        bad = true;
        continue;
      }
      run(findTool('ffmpeg'), ['-v', 'error', '-i', src, '-map', '0:v:0', '-vf', `select=eq(n\\,${f}),${scale}`,
        '-vsync', '0', '-frames:v', '1', '-q:v', '4', dst]);
      written.push(dst);
      console.log(`still frame ${f} (${t} s) -> ${path.relative(process.cwd(), dst)}`);
    }
    if (o.sheet && frames.length) {
      const dst = path.resolve(o.outDir, `${o.name}-sheet.jpg`);
      if (existsSync(dst)) {
        console.error(`refusing to overwrite ${path.relative(process.cwd(), dst)}`);
        bad = true;
      } else {
        const cols = Math.min(4, frames.length);
        const rows = Math.ceil(frames.length / cols);
        const tileW = Math.floor((o.max - (cols - 1) * 4) / cols / 2) * 2; // 4 px padding between tiles
        const sel = frames.map(f => `eq(n\\,${f})`).join('+');
        run(findTool('ffmpeg'), ['-v', 'error', '-i', src, '-map', '0:v:0', '-vf',
          `select=${sel},scale=${tileW}:-2,tile=${cols}x${rows}:padding=4:color=white`, '-vsync', '0', '-frames:v', '1', '-q:v', '4', dst]);
        console.log(`contact sheet (${frames.length} stills, ${cols} per row) -> ${path.relative(process.cwd(), dst)}`);
      }
    }
    if (o.flash) {
      const fl = flashScreen(src, info);
      const ok = fl.worstFlashesPerSecond <= 3;
      console.log(`${ok ? 'ok   ' : 'FLASH'} full-frame flash screen: at most ${fl.worstFlashesPerSecond} flashes in any 1 s` +
        `${fl.worstFlashesPerSecond ? ` (worst window starts ${fl.at.toFixed(2)} s)` : ''}, ${fl.frames} frames read`);
      if (!ok) bad = true;
    }
  } catch (e) {
    console.error(String(e.message));
    return 1;
  }
  return bad ? 3 : 0;
}

process.exit(main());
