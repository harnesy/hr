#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Render platform files from one edit master, check them, and make review images.

usage:
  deliver.py render <job.json> --in <master> --out <dir> [--only PRESET,...] [--no-captions] [--parallel]
  deliver.py check  <file.mp4> --preset NAME [--target LUFS] [--tp DBTP] [--subs FILE] [--report DIR]
  deliver.py guides <file> --preset NAME --at S --out <guide.jpg>
  deliver.py sheet  <file> --out <sheet.jpg> [--cols 4] [--rows 2] [--width 800]

render: for every entry of the job's "deliver" list (the batch), in one ffmpeg pass per file:
reframe the master to the preset's frame (fit "crop" fills and crops, with "focus_x"/"focus_y" from
0 to 1 for where to crop; "pad" fits inside with black bars; "blur" fits inside over a blurred,
filled copy), square pixels, the preset's fps, 4:2:0; burn the job's captions laid out inside the
preset's safe area (through ../../captions-burn/scripts/captions.py ass) and write sidecar .srt
and .vtt; encode H.264 (preset's CRF, profile, level, capped bitrate) with AAC at the preset's rate,
fast start for web players. Audio is taken as it is: normalise the master first (loudness skill).
An entry may override any preset value: width, height, fps, fit, crf, safe, loudness, name.
Then runs check on each file and writes <dir>/report.md and <dir>/report.json.
check: ffprobe and file facts against the preset: H.264, yuv420p, frame size, square pixels, fps,
AAC, sample rate, stereo, fast start (moov before mdat), size, duration, loudness and true peak
against the target (preset's unless given), sidecar captions inside the duration. Prints one
line per fact, ok/OFF; exit 3 on any OFF.
guides: one frame with the preset's safe area drawn over it, for the owner's review.
sheet: a contact sheet (a grid of frames spread over the file) as a JPEG, quality about 70.
render refuses an output folder that holds a job source (a clip, the captions or the master).
Presets are working defaults in presets.json, not platform promises: read the platform's current
spec page before delivery and override in the job. Nothing is uploaded or published.
Python 3 standard library; needs ffmpeg (libx264, libass for captions) and ffprobe.
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
CAPTIONS = os.path.join(HERE, '..', '..', 'captions-burn', 'scripts', 'captions.py')


def presets():
    return json.load(open(os.path.join(HERE, 'presets.json'), encoding='utf-8'))['presets']


def spec(job, d):
    allp = presets()
    if d.get('preset') not in allp:
        sys.exit(f'error: unknown preset {d.get("preset")!r} (known: {", ".join(sorted(allp))})')
    p = json.loads(json.dumps(allp[d['preset']]))
    for k, v in d.items():
        if k in ('video', 'audio', 'safe', 'loudness') and isinstance(v, dict):
            p[k].update(v)
        elif k == 'crf':
            p['video']['crf'] = v
        else:
            p[k] = v
    if 'loudness' in job and 'loudness' not in d:
        p['loudness'].update({k: job['loudness'][k] for k in ('target', 'tp') if k in job['loudness']})
    p['name'] = d.get('name') or f'{job["name"]}-{d["preset"]}'
    return p


def reframe(p):
    W, H, fit = p['width'], p['height'], p.get('fit', 'crop')
    fx, fy = float(p.get('focus_x', 0.5)), float(p.get('focus_y', 0.5))
    if fit == 'crop':
        chain = f'scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-{W})*{fx}:(ih-{H})*{fy}'
    elif fit == 'pad':
        chain = f'scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black'
    elif fit == 'blur':
        chain = (f'split[bg0][fg0];[bg0]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},'
                 f'boxblur=24:2,eq=brightness=-0.08[bg];[fg0]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];'
                 f'[bg][fg]overlay=(W-w)/2:(H-h)/2')
    else:
        sys.exit(f'error: fit {fit!r}: want crop, pad or blur')
    return chain + f',setsar=1,fps={p["fps"]},format=yuv420p'


def esc(path):
    return path.replace('\\', '/').replace(':', '\\:').replace("'", "\\'").replace(',', '\\,')


def render_one(job, base, d, master, out, captions):
    p = spec(job, d)
    name = p['name']
    vf = '[0:v]' + reframe(p)
    if captions:
        ass = os.path.join(out, name + '.ass')
        sf = p['safe']
        r = subprocess.run([sys.executable, CAPTIONS, 'ass', captions, ass, '--size', f'{p["width"]}x{p["height"]}',
                            '--safe', f'{sf["top"]},{sf["bottom"]},{sf["left"]},{sf["right"]}',
                            *sum(([f'--{k.replace("_", "-")}', str(v)] for k, v in (p.get('captions') or {}).items()), [])],
                           capture_output=True, text=True)
        print(r.stdout, end='')
        if r.returncode:
            return name, f'captions layout failed: {r.stdout[-300:]}{r.stderr[-300:]}'
        vf += f',ass={esc(ass)}'
        for ext in ('srt', 'vtt'):
            subprocess.run([sys.executable, CAPTIONS, 'convert', captions, os.path.join(out, f'{name}.{ext}')],
                           capture_output=True, text=True, check=True)
    vf += '[v]'
    v, a = p['video'], p['audio']
    rate = float(v.get('maxrate', '8M').rstrip('Mk')) * (1000 if v.get('maxrate', '8M').endswith('M') else 1)
    dst = os.path.join(out, name + '.mp4')
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', master, '-filter_complex', vf,
           '-map', '[v]', '-map', '0:a:0?', '-c:v', 'libx264', '-preset', 'slow', '-crf', str(v['crf']),
           '-profile:v', v['profile'], '-level:v', str(v['level']), '-maxrate', v['maxrate'],
           '-bufsize', f'{int(rate * 2)}k', '-g', str(int(p['fps'] * 2)), '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', a['bitrate'], '-ar', str(a['rate']), '-ac', '2',
           '-movflags', '+faststart', dst]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        return name, f'ffmpeg failed: {r.stderr[-600:]}'
    return name, None


def atoms(path):
    """Top-level MP4 boxes in order (to see whether moov comes before mdat)."""
    out = []
    with open(path, 'rb') as f:
        size_total = os.path.getsize(path)
        pos = 0
        while pos < size_total and len(out) < 64:
            f.seek(pos)
            h = f.read(16)
            if len(h) < 8:
                break
            size = int.from_bytes(h[:4], 'big')
            kind = h[4:8].decode('latin-1')
            if size == 1:
                size = int.from_bytes(h[8:16], 'big')
            elif size == 0:
                size = size_total - pos
            if size < 8:
                break
            out.append(kind)
            pos += size
    return out


def loud(path, target, tp):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-vn', '-af',
                        f'loudnorm=I={target}:TP={tp}:LRA=11:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True)
    e = r.stderr
    j = json.loads(e[e.rindex('{'):e.rindex('}') + 1])
    return float(j['input_i']), float(j['input_tp']), float(j['input_lra'])


def check(path, p, target=None, tp=None, subs=None):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'format=duration,size,bit_rate:stream=codec_type,codec_name,profile,level,pix_fmt,width,height,'
                        'sample_aspect_ratio,r_frame_rate,sample_rate,channels', '-of', 'json', path],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    v = next((s for s in j['streams'] if s['codec_type'] == 'video'), {})
    a = next((s for s in j['streams'] if s['codec_type'] == 'audio'), {})
    dur = float(j['format']['duration'])
    size = int(j['format']['size'])
    n, dd = v.get('r_frame_rate', '0/1').split('/')
    fps = float(n) / float(dd or 1)
    target = p['loudness']['target'] if target is None else target
    tp = p['loudness']['tp'] if tp is None else tp
    facts = []

    def fact(name, value, ok):
        facts.append({'fact': name, 'value': value, 'ok': bool(ok)})

    fact('video codec', f'{v.get("codec_name")} {v.get("profile", "")} level {v.get("level")}', v.get('codec_name') == 'h264')
    fact('pixel format', v.get('pix_fmt'), v.get('pix_fmt') == 'yuv420p')
    fact('frame', f'{v.get("width")}x{v.get("height")} (want {p["width"]}x{p["height"]})',
         (v.get('width'), v.get('height')) == (p['width'], p['height']))
    fact('pixel aspect', v.get('sample_aspect_ratio', '1:1'), v.get('sample_aspect_ratio', '1:1') in ('1:1', 'N/A'))
    fact('frame rate', f'{fps:.3f} fps (want {p["fps"]})', abs(fps - p['fps']) < 0.01)
    fact('audio', f'{a.get("codec_name")} {a.get("sample_rate")} Hz {a.get("channels")} ch',
         a.get('codec_name') == 'aac' and int(a.get('sample_rate') or 0) == p['audio']['rate'] and a.get('channels') == 2)
    order = atoms(path)
    fs = 'moov' in order and 'mdat' in order and order.index('moov') < order.index('mdat')
    fact('fast start', 'moov before mdat' if fs else f'boxes {order}', fs)
    fact('duration', f'{dur:.3f} s', dur > 0)
    fact('size', f'{size / 1048576:.2f} MB, {int(j["format"].get("bit_rate", 0)) / 1000:.0f} kb/s',
         size / 1048576 <= float(p.get('max_mb', 1e9)))
    if a:
        i, t, lra = loud(path, target, tp)
        fact('loudness', f'{i:.1f} LUFS (target {target:g} +/-1)', abs(i - target) <= 1.0)
        fact('true peak', f'{t:.1f} dBTP (ceiling {tp:g})', t <= tp)
        fact('loudness range', f'{lra:.1f} LU', True)
    if subs and os.path.exists(subs):
        sys.dont_write_bytecode = True  # keep the installed skill folder unchanged
        sys.path.insert(0, os.path.dirname(CAPTIONS))
        import captions as cp  # the captions-burn skill's reader
        cues = cp.read_cues(subs)
        last = cues[-1][1] if cues else 0
        fact('sidecar captions', f'{os.path.basename(subs)}: {len(cues)} cues, last ends {last:.2f} s', cues and last <= dur + 1e-3)
    print(f'{path}:')
    for f in facts:
        print(f'  {"ok " if f["ok"] else "OFF"}  {f["fact"]:<16} {f["value"]}')
    return {'file': os.path.basename(path), 'preset': p.get('label'), 'facts': facts, 'ok': all(f['ok'] for f in facts)}


def write_report(out, rows):
    json.dump(rows, open(os.path.join(out, 'report.json'), 'w', encoding='utf-8'), indent=2)
    md = ['# Delivery report', '', 'Presets are working defaults: check each platform\'s current spec page before upload. '
          'Nothing here was uploaded or published.', '']
    for r in rows:
        md += [f'## {r["file"]} ({"ok" if r["ok"] else "has OFF lines"})', '', f'Preset: {r["preset"]}', '',
               '| Fact | Value | Verdict |', '|---|---|---|']
        md += [f'| {f["fact"]} | {f["value"]} | {"ok" if f["ok"] else "OFF"} |' for f in r['facts']]
        md.append('')
    open(os.path.join(out, 'report.md'), 'w', encoding='utf-8').write('\n'.join(md))


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip())
        return 0 if len(sys.argv) > 1 else 1
    ap = argparse.ArgumentParser(add_help=False)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('render', add_help=False)
    p.add_argument('job')
    p.add_argument('--in', dest='master', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--only')
    p.add_argument('--no-captions', action='store_true')
    p.add_argument('--parallel', action='store_true')
    p = sp.add_parser('check', add_help=False)
    p.add_argument('file')
    p.add_argument('--preset', required=True)
    p.add_argument('--target', type=float)
    p.add_argument('--tp', type=float)
    p.add_argument('--subs')
    p.add_argument('--report')
    p = sp.add_parser('guides', add_help=False)
    p.add_argument('file')
    p.add_argument('--preset', required=True)
    p.add_argument('--at', type=float, default=1.0)
    p.add_argument('--out', required=True)
    p = sp.add_parser('sheet', add_help=False)
    p.add_argument('file')
    p.add_argument('--out', required=True)
    p.add_argument('--cols', type=int, default=4)
    p.add_argument('--rows', type=int, default=2)
    p.add_argument('--width', type=int, default=800)
    o = ap.parse_args()

    if o.cmd == 'render':
        job = json.load(open(o.job, encoding='utf-8'))
        base = os.path.dirname(os.path.abspath(o.job))
        out_real = os.path.realpath(o.out)
        inputs = [os.path.join(base, c['src']) for c in job.get('clips', []) if c.get('src')]
        inputs += [os.path.join(base, job['captions'])] if job.get('captions') else []
        inputs.append(o.master)
        for f in inputs:
            if os.path.dirname(os.path.realpath(f)) == out_real or os.path.realpath(f).startswith(out_real + os.sep):
                sys.exit(f'error: the output folder {o.out} contains a job source ({f}); rendering there could '
                         f'overwrite it. Use a separate out/ folder and never write over source files.')
        os.makedirs(o.out, exist_ok=True)
        todo = [d for d in job.get('deliver', []) if not o.only or d.get('preset') in o.only.split(',')]
        if not todo:
            sys.exit('error: nothing to deliver (check "deliver" and --only)')
        caps = None if o.no_captions or not job.get('captions') else os.path.join(base, job['captions'])
        fn = lambda d: render_one(job, base, d, o.master, o.out, caps)  # noqa: E731
        if o.parallel:
            with ThreadPoolExecutor(max_workers=3) as ex:
                results = list(ex.map(fn, todo))
        else:
            results = [fn(d) for d in todo]
        rows, failed = [], 0
        for d, (name, err) in zip(todo, results):
            if err:
                print(f'{name}: FAILED {err}')
                failed += 1
                continue
            sp_ = spec(job, d)
            subs = os.path.join(o.out, name + '.vtt') if caps else None
            rows.append(check(os.path.join(o.out, name + '.mp4'), sp_, subs=subs))
        write_report(o.out, rows)
        bad = failed + sum(not r['ok'] for r in rows)
        print(f'report -> {os.path.join(o.out, "report.md")}; {len(rows)} file(s), {bad} with problems')
        return 3 if bad else 0

    if o.cmd == 'check':
        allp = presets()
        if o.preset not in allp:
            sys.exit(f'error: unknown preset {o.preset}')
        row = check(o.file, allp[o.preset], o.target, o.tp, o.subs)
        if o.report:
            os.makedirs(o.report, exist_ok=True)
            write_report(o.report, [row])
        return 0 if row['ok'] else 3

    if o.cmd == 'guides':
        p = presets()[o.preset]
        s = p['safe']
        box = (f"drawbox=x=iw*{s['left']}:y=ih*{s['top']}:w=iw*(1-{s['left']}-{s['right']}):"
               f"h=ih*(1-{s['top']}-{s['bottom']}):color=yellow@0.9:t=6")
        dim_top = f"drawbox=x=0:y=0:w=iw:h=ih*{s['top']}:color=red@0.25:t=fill"
        dim_bot = f"drawbox=x=0:y=ih*(1-{s['bottom']}):w=iw:h=ih*{s['bottom']}:color=red@0.25:t=fill"
        r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(o.at), '-i', o.file,
                            '-frames:v', '1', '-vf', f'{dim_top},{dim_bot},{box},scale=-2:800', '-q:v', '4', o.out],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'error: ffmpeg failed: {r.stderr[-400:]}')
        print(f'guide -> {o.out} (yellow: safe area; red: platform overlays likely)')
        return 0

    if o.cmd == 'sheet':
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                            'stream=nb_read_packets', '-of', 'csv=p=0', o.file], capture_output=True, text=True)
        frames = int(r.stdout.strip().split(',')[0] or 0)
        n = o.cols * o.rows
        if frames < n:
            sys.exit(f'error: {frames} frames is fewer than {n} tiles')
        k = frames // n
        tw = (o.width - 2 * (o.cols - 1)) // o.cols // 2 * 2
        vf = (f"select='eq(mod(n+{k // 2}\\,{k})\\,0)',scale={tw}:-2,"
              f'tile={o.cols}x{o.rows}:padding=2:color=white')
        r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', o.file, '-vf', vf,
                            '-fps_mode', 'passthrough', '-frames:v', '1', '-q:v', '5', o.out], capture_output=True, text=True)
        if r.returncode:
            sys.exit(f'error: ffmpeg failed: {r.stderr[-400:]}')
        print(f'contact sheet ({o.cols}x{o.rows}, one frame in {k}) -> {o.out}')
        return 0


if __name__ == '__main__':
    sys.exit(main())
