#!/usr/bin/env node
// Copyright (c) 2026 Pavel Buchnev (harnsy)
// SPDX-License-Identifier: MIT
//
// check-render.mjs: compare a rendered MP4 with the numbers in the plan, using ffprobe.
// Optionally write a fast-start copy (and drop the audio track) into a NEW file, and
// compare the decoded frames of two renders. Never changes or overwrites the input.
const HELP = `usage: node check-render.mjs <video.mp4> [options]

Checks: width, height, frame rate, frame count, codec, pixel format, progressive
scan, fast start (index before media data), audio track present or not.

  --width N --height N   expected size in px (required)
  --fps N                expected frame rate (default 30)
  --seconds S            planned length of a FULL render: frames = S x fps, or one more
                         (Revideo keeps scene time a frame ahead, so a scene ends on
                         S x fps or S x fps + 1 frames depending on how its durations
                         round to frames; both pass, the line says which)
  --range A,B            the render was a partial range A..B seconds
                         (the end frame is rendered too: frames = (B-A) x fps + 1)
  --codec NAME           expected video codec (default h264)
  --pix-fmt NAME         expected pixel format (default yuv420p)
  --audio yes|no|any     expect an audio track (default any)
  --faststart OUT.mp4    write a fast-start copy (stream copy, no re-encode) to OUT.mp4,
                         then check that copy. OUT must not exist and must differ from the input.
  --drop-audio           with --faststart: leave the audio track out of the copy
  --same-frames OTHER    decode both files and compare per-frame hashes (determinism check)
  --json                 print the result as JSON
  -h, --help             this text

ffprobe/ffmpeg: FFPROBE_PATH / FFMPEG_PATH, else the copies Revideo installs under
node_modules (@ffprobe-installer, @ffmpeg-installer), else the ones on PATH.
Exit: 0 all checks pass, 1 usage or tool error, 3 a check failed.`;

import {spawnSync} from 'node:child_process';
import {existsSync, openSync, readSync, closeSync, statSync} from 'node:fs';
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

function run(bin, args) {
  const r = spawnSync(bin, args, {encoding: 'utf8', maxBuffer: 256 * 1024 * 1024});
  if (r.error) throw new Error(`${bin}: ${r.error.message}`);
  if (r.status !== 0) throw new Error(`${bin} exited ${r.status}: ${r.stderr.trim().split('\n').slice(-3).join(' ')}`);
  return r.stdout;
}

function parseArgs(argv) {
  const o = {fps: 30, codec: 'h264', pixFmt: 'yuv420p', audio: 'any', json: false, dropAudio: false};
  const a = argv.slice(2);
  if (!a.length || a.includes('-h') || a.includes('--help')) return null;
  o.file = a.shift();
  while (a.length) {
    const k = a.shift();
    const v = () => {
      if (!a.length) throw new Error(`${k} needs a value`);
      return a.shift();
    };
    if (k === '--width') o.width = Number(v());
    else if (k === '--height') o.height = Number(v());
    else if (k === '--fps') o.fps = Number(v());
    else if (k === '--seconds') o.seconds = Number(v());
    else if (k === '--range') o.range = v().split(',').map(Number);
    else if (k === '--codec') o.codec = v();
    else if (k === '--pix-fmt') o.pixFmt = v();
    else if (k === '--audio') o.audio = v();
    else if (k === '--faststart') o.faststart = v();
    else if (k === '--drop-audio') o.dropAudio = true;
    else if (k === '--same-frames') o.other = v();
    else if (k === '--json') o.json = true;
    else throw new Error(`unknown option ${k}`);
  }
  if (!o.width || !o.height) throw new Error('--width and --height are required');
  return o;
}

// Top-level MP4 boxes in file order; fast start means moov comes before mdat.
function topBoxes(file) {
  const fd = openSync(file, 'r');
  const size = statSync(file).size;
  const out = [];
  const buf = Buffer.alloc(16);
  let pos = 0;
  try {
    while (pos + 8 <= size && out.length < 64) {
      readSync(fd, buf, 0, 16, pos);
      let len = buf.readUInt32BE(0);
      const type = buf.toString('latin1', 4, 8);
      if (len === 1) len = Number(buf.readBigUInt64BE(8));
      else if (len === 0) len = size - pos;
      if (len < 8) break;
      out.push(type);
      pos += len;
    }
  } finally {
    closeSync(fd);
  }
  return out;
}

function probe(file) {
  const j = JSON.parse(run(findTool('ffprobe'), [
    '-v', 'error', '-count_frames', '-show_streams', '-show_format', '-of', 'json', file,
  ]));
  const v = (j.streams || []).find(s => s.codec_type === 'video');
  const a = (j.streams || []).find(s => s.codec_type === 'audio');
  if (!v) throw new Error(`${file}: no video stream`);
  const [n, d] = String(v.r_frame_rate).split('/').map(Number);
  const boxes = topBoxes(file);
  return {
    file,
    bytes: Number(j.format.size),
    duration: Number(j.format.duration),
    width: v.width,
    height: v.height,
    fps: d ? n / d : n,
    frames: Number(v.nb_read_frames ?? v.nb_frames),
    codec: v.codec_name,
    profile: v.profile,
    pixFmt: v.pix_fmt,
    fieldOrder: v.field_order ?? 'unknown',
    audio: a ? `${a.codec_name} ${a.channels ?? '?'} ch` : 'none',
    fastStart: boxes.indexOf('moov') > -1 && boxes.indexOf('moov') < boxes.indexOf('mdat'),
  };
}

function expectedFrames(o) {
  if (o.range) return [Math.round((o.range[1] - o.range[0]) * o.fps) + 1];
  if (o.seconds !== undefined) {
    const n = Math.round(o.seconds * o.fps);
    return [n, n + 1];
  }
  return undefined;
}

function check(p, o) {
  const rows = [];
  const add = (name, ok, got, want) => rows.push({name, ok, got, want});
  add('width', p.width === o.width, p.width, o.width);
  add('height', p.height === o.height, p.height, o.height);
  add('fps', Math.abs(p.fps - o.fps) < 1e-6, p.fps, o.fps);
  const ef = expectedFrames(o);
  if (ef !== undefined) {
    const note = ef.length > 1 && p.frames === ef[1] ? ' (planned length x fps + 1)' : '';
    add('frames', ef.includes(p.frames), `${p.frames}${note}`, ef.join(' or '));
  }
  add('codec', p.codec === o.codec, p.codec, o.codec);
  add('pixel format', p.pixFmt === o.pixFmt, p.pixFmt, o.pixFmt);
  add('scan', p.fieldOrder === 'progressive' || p.fieldOrder === 'unknown', p.fieldOrder, 'progressive');
  add('fast start', p.fastStart, p.fastStart ? 'yes' : 'no', 'yes');
  if (o.audio !== 'any') add('audio track', (p.audio !== 'none') === (o.audio === 'yes'), p.audio, o.audio);
  return rows;
}

function frameHashes(file) {
  const out = run(findTool('ffmpeg'), ['-v', 'error', '-i', file, '-map', '0:v:0', '-f', 'framemd5', '-']);
  return out.split('\n').filter(l => l && !l.startsWith('#')).map(l => l.split(',').pop().trim());
}

function report(p, rows, o) {
  if (o.json) return console.log(JSON.stringify({probe: p, checks: rows}, null, 2));
  console.log(`${p.file}: ${p.width}x${p.height}, ${p.fps} fps, ${p.frames} frames, ${p.duration.toFixed(3)} s, ` +
    `${p.codec} ${p.profile ?? ''} ${p.pixFmt}, audio ${p.audio}, ${(p.bytes / 1e6).toFixed(2)} MB`);
  for (const r of rows) console.log(`${r.ok ? 'ok  ' : 'FAIL'} ${r.name}: ${r.got}${r.ok ? '' : ` (want ${r.want})`}`);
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
  let failed = false;
  try {
    let target = o.file;
    if (o.faststart) {
      const src = path.resolve(o.file);
      const dst = path.resolve(o.faststart);
      if (dst === src) throw new Error('--faststart output must differ from the input');
      if (existsSync(dst)) throw new Error(`refusing to overwrite ${o.faststart}: choose a new file name`);
      if (!dst.toLowerCase().endsWith('.mp4')) throw new Error('--faststart output must end in .mp4');
      run(findTool('ffmpeg'), ['-v', 'error', '-i', src, '-map', '0:v:0', ...(o.dropAudio ? [] : ['-map', '0:a?']),
        '-c', 'copy', '-movflags', '+faststart', dst]);
      if (!o.json) console.log(`wrote ${o.faststart} (stream copy, fast start${o.dropAudio ? ', no audio track' : ''})`);
      target = o.faststart;
    }
    const p = probe(target);
    const rows = check(p, o);
    if (o.other) {
      const a = frameHashes(target);
      const b = frameHashes(o.other);
      const diff = a.findIndex((h, i) => h !== b[i]);
      const same = a.length === b.length && diff === -1;
      rows.push({name: `same frames as ${o.other}`, ok: same, got: same ? `${a.length} of ${a.length} equal` :
        `first difference at frame ${diff === -1 ? Math.min(a.length, b.length) : diff} (${a.length} vs ${b.length} frames)`, want: 'all equal'});
    }
    report(p, rows, o);
    failed = rows.some(r => !r.ok);
  } catch (e) {
    console.error(String(e.message));
    return 1;
  }
  return failed ? 3 : 0;
}

process.exit(main());
