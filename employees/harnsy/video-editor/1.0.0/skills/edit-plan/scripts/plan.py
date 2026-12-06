#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Check an edit job file (JSON) against the real source files before anything is cut.

usage: python3 plan.py check <job.json> [--timeline OUT.json]

Reads every source with ffprobe and checks: required fields; clip ids unique; every source exists
and has video; 0 <= in < out <= the source's duration; every segment at least one frame long at
the job's fps; sources without audio (silence is filled in, said so); the captions file parses
(SRT or WebVTT), its cues are in order and end before the edit does; every delivery preset is
known (from ../../deliver/scripts/presets.json when that file is there) and every fit is crop,
pad or blur; the loudness target and true-peak ceiling are plausible numbers.
Prints the edit timeline: each segment with its source times and its place in the edit, the cut
times, and the total length. --timeline writes the same as JSON for the other steps.
Paths in the job are relative to the job file. Python 3 standard library; needs ffprobe.
Exit 0 ok, 1 problems found, 2 unreadable job.
"""
import argparse
import json
import os
import re
import subprocess
import sys

FITS = {'crop', 'pad', 'blur'}


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'format=duration:stream=codec_type,width,height,r_frame_rate',
                        '-of', 'json', path], capture_output=True, text=True)
    if r.returncode:
        return None
    j = json.loads(r.stdout)
    v = next((s for s in j.get('streams', []) if s.get('codec_type') == 'video'), None)
    a = any(s.get('codec_type') == 'audio' for s in j.get('streams', []))
    fps = 0.0
    if v and v.get('r_frame_rate', '0/0') != '0/0':
        n, d = v['r_frame_rate'].split('/')
        fps = float(n) / float(d or 1)
    return {'duration': float(j.get('format', {}).get('duration') or 0), 'video': v is not None,
            'audio': a, 'width': v and v.get('width'), 'height': v and v.get('height'), 'fps': fps}


TS = re.compile(r'(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})')


def secs(m):
    h, mi, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000


def read_cues(path):
    """Cues of an SRT or WebVTT file as (start, end, text)."""
    text = open(path, encoding='utf-8-sig').read().replace('\r\n', '\n')
    cues = []
    for block in re.split(r'\n\s*\n', text.strip()):
        lines = block.split('\n')
        for i, line in enumerate(lines):
            if '-->' in line:
                ts = TS.findall(line)
                if len(ts) < 2:
                    break
                a, b = (secs(TS.search(p)) for p in line.split('-->')[:2])
                cues.append((a, b, '\n'.join(lines[i + 1:]).strip()))
                break
    return cues


def load_presets():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'deliver', 'scripts', 'presets.json')
    try:
        return json.load(open(p, encoding='utf-8'))['presets']
    except (OSError, ValueError, KeyError):
        return None


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip())
        return 0 if len(sys.argv) > 1 else 2
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('cmd', choices=['check'])
    ap.add_argument('job')
    ap.add_argument('--timeline')
    o = ap.parse_args()
    try:
        job = json.load(open(o.job, encoding='utf-8'))
    except (OSError, ValueError) as e:
        print(f'error: cannot read {o.job}: {e}', file=sys.stderr)
        return 2
    base = os.path.dirname(os.path.abspath(o.job))
    errs, notes = [], []
    canvas = job.get('canvas') or {}
    fps = float(canvas.get('fps') or 30)
    if not job.get('name') or not re.fullmatch(r'[a-z0-9][a-z0-9._-]*', str(job.get('name'))):
        errs.append('"name": lowercase letters, digits, ".", "_" or "-" (used in file names)')
    clips = job.get('clips') or []
    if not clips:
        errs.append('no "clips"')
    seen, t, rows = set(), 0.0, []
    for c in clips:
        cid = str(c.get('id', '?'))
        if cid in seen:
            errs.append(f'clip {cid}: duplicate id')
        seen.add(cid)
        src = c.get('src')
        if not src:
            errs.append(f'clip {cid}: no "src"')
            continue
        path = os.path.join(base, src)
        info = probe(path) if os.path.exists(path) else None
        if info is None:
            errs.append(f'clip {cid}: cannot read {src}')
            continue
        if not info['video']:
            errs.append(f'clip {cid}: {src} has no video stream')
        a, b = c.get('in', 0), c.get('out', info['duration'])
        if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            errs.append(f'clip {cid}: "in" and "out" are seconds (numbers)')
            continue
        if a < 0 or b <= a:
            errs.append(f'clip {cid}: in {a} / out {b}: want 0 <= in < out')
        if b > info['duration'] + 1e-3:
            errs.append(f'clip {cid}: out {b} s is past the end of {src} ({info["duration"]:.3f} s)')
        if (b - a) * fps < 1:
            errs.append(f'clip {cid}: shorter than one frame at {fps:g} fps')
        if not info['audio']:
            notes.append(f'clip {cid}: {src} has no audio: silence is filled in for {b - a:.2f} s')
        if info['fps'] and abs(info['fps'] - fps) > 0.01:
            notes.append(f'clip {cid}: source is {info["fps"]:.3f} fps, the edit {fps:g} fps: frames are dropped or repeated')
        rows.append({'id': cid, 'src': src, 'in': a, 'out': b, 'length': round(b - a, 3),
                     'start': round(t, 3), 'end': round(t + b - a, 3),
                     'size': f'{info["width"]}x{info["height"]}', 'note': c.get('note', '')})
        t += b - a
    total = round(t, 3)
    cap = job.get('captions')
    if cap:
        cp = os.path.join(base, cap)
        if not os.path.exists(cp):
            errs.append(f'captions: no such file {cap}')
        else:
            cues = read_cues(cp)
            if not cues:
                errs.append(f'captions: no cues found in {cap} (SRT or WebVTT expected)')
            prev = 0.0
            for i, (s, e, _) in enumerate(cues, 1):
                if e <= s:
                    errs.append(f'captions cue {i}: ends before it starts')
                if s + 1e-3 < prev:
                    errs.append(f'captions cue {i}: starts before the previous cue ends')
                prev = e
            if cues and cues[-1][1] > total + 1e-3:
                errs.append(f'captions: last cue ends at {cues[-1][1]:.3f} s, after the edit ({total:.3f} s)')
    presets = load_presets()
    outs = job.get('deliver') or []
    if not outs:
        errs.append('no "deliver" list: say which formats to make')
    for d in outs:
        p = d.get('preset')
        if presets is not None and p not in presets:
            errs.append(f'deliver: unknown preset {p!r} (known: {", ".join(sorted(presets))})')
        if d.get('fit', 'crop') not in FITS:
            errs.append(f'deliver {p}: fit must be one of {", ".join(sorted(FITS))}')
    ld = job.get('loudness') or {}
    tgt, tp = ld.get('target', -14), ld.get('tp', -1.5)
    if not (-31 <= tgt <= -5):
        errs.append(f'loudness target {tgt} LUFS is outside -31..-5')
    if not (-9 <= tp <= 0):
        errs.append(f'true-peak ceiling {tp} dBTP is outside -9..0')

    print(f'{"id":>6}  {"src":<24} {"in":>7} {"out":>7} {"len":>6}  {"edit start":>10} {"edit end":>8}')
    for r in rows:
        print(f'{r["id"]:>6}  {r["src"][:24]:<24} {r["in"]:7.2f} {r["out"]:7.2f} {r["length"]:6.2f}  {r["start"]:10.2f} {r["end"]:8.2f}')
    cuts = [r['start'] for r in rows[1:]]
    print(f'cuts at: {", ".join(f"{c:.2f}" for c in cuts) or "none"} s | total {total:.2f} s at {fps:g} fps')
    for n in notes:
        print('note:', n)
    if o.timeline:
        json.dump({'name': job.get('name'), 'fps': fps, 'total': total, 'cuts': cuts, 'segments': rows},
                  open(o.timeline, 'w', encoding='utf-8'), indent=2)
        print('timeline ->', o.timeline)
    for e in errs:
        print('problem:', e)
    print('ok' if not errs else f'{len(errs)} problem(s)')
    return 1 if errs else 0


if __name__ == '__main__':
    sys.exit(main())
