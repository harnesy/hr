#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Check caption files, convert SRT <-> WebVTT, and burn captions into a video inside the safe area.

usage:
  captions.py lint  <file.srt|.vtt> [--max-chars 32] [--max-lines 2] [--max-cps 17] [--min-dur 1.0]
                    [--max-dur 7.0] [--video V] [--marks edit.marks.json]
  captions.py convert <in.srt|.vtt> <out.srt|.vtt>
  captions.py ass   <in.srt|.vtt> <out.ass> (--preset NAME | --size WxH [--safe T,B,L,R])
                    [--font "DejaVu Sans"] [--font-size 0.05] [--position bottom|top] [--max-chars 32]
  captions.py burn  <video> <in.srt|.vtt> <out.mp4> (--preset NAME | --safe T,B,L,R) [ass options]
                    [--crf 16] [--fonts-dir DIR]

lint: at most --max-lines lines of --max-chars characters per cue, reading speed at most --max-cps
characters a second, each cue on screen between --min-dur and --max-dur seconds, cues in order and
not overlapping; with --video, the last cue ends before the video does; with --marks (from
cut-and-join), a cue that crosses a cut by less than 0.3 s on one side is flagged (it flashes).
ass: writes an ASS subtitle file for a frame of the given size: the text wrapped to --max-chars,
bottom (or top) centre, kept inside the safe area (fractions of the frame from presets.json in
../../deliver/scripts, or --safe), white text on a half-transparent dark box, font size a fraction
of the frame's smaller side. Prints the caption block's place and checks it fits the safe area.
burn: writes the ASS file next to <out>, burns it with ffmpeg's ass filter (needs ffmpeg built
with libass), copies the audio, and writes the sidecar files <out-stem>.srt and <out-stem>.vtt.
Fonts: only a font whose licence allows video use (DejaVu Sans, Noto Sans and other open fonts);
the script warns when fontconfig would substitute another font.
Python 3 standard library; needs ffmpeg and ffprobe for burn, fc-match for the font check.
Exit 0 ok, 1 problems or error.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

TS = re.compile(r'(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{3})')
HERE = os.path.dirname(os.path.abspath(__file__))
PRESETS = os.path.join(HERE, '..', '..', 'deliver', 'scripts', 'presets.json')


def secs(m):
    h, mi, s, ms = m.groups()
    return int(h or 0) * 3600 + int(mi) * 60 + int(s) + int(ms) / 1000


def read_cues(path):
    text = open(path, encoding='utf-8-sig').read().replace('\r\n', '\n')
    cues = []
    for block in re.split(r'\n\s*\n', text.strip()):
        lines = block.split('\n')
        for i, line in enumerate(lines):
            if '-->' in line:
                ends = [TS.search(p) for p in line.split('-->')[:2]]
                if all(ends):
                    body = [re.sub(r'<[^>]+>', '', x) for x in lines[i + 1:]]
                    cues.append([secs(ends[0]), secs(ends[1]), '\n'.join(body).strip()])
                break
    return cues


def stamp(t, sep):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f'{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}'


def write_cues(cues, path):
    if path.endswith('.vtt'):
        out = ['WEBVTT', '']
        for i, (a, b, t) in enumerate(cues, 1):
            out += [str(i), f'{stamp(a, ".")} --> {stamp(b, ".")}', t, '']
    else:
        out = []
        for i, (a, b, t) in enumerate(cues, 1):
            out += [str(i), f'{stamp(a, ",")} --> {stamp(b, ",")}', t, '']
    open(path, 'w', encoding='utf-8').write('\n'.join(out))


def wrap(text, width):
    """Balanced wrap: keep the author's line breaks if every line fits, else re-wrap the words."""
    lines = text.split('\n')
    if all(len(x) <= width for x in lines):
        return lines
    words, out, cur = text.split(), [], ''
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            out.append(cur)
            cur = w
        else:
            cur = f'{cur} {w}'.strip()
    out.append(cur)
    if len(out) == 2:  # balance two lines
        best = out
        allw = words
        for k in range(1, len(allw)):
            a, b = ' '.join(allw[:k]), ' '.join(allw[k:])
            if len(a) <= width and len(b) <= width and abs(len(a) - len(b)) < abs(len(best[0]) - len(best[1])):
                best = [a, b]
        out = best
    return out


def lint(o):
    cues = read_cues(o.file)
    probs = []
    if not cues:
        probs.append('no cues found')
    prev_end = 0.0
    cuts = []
    if o.marks:
        cuts = json.load(open(o.marks, encoding='utf-8')).get('cuts', [])
    for i, (a, b, t) in enumerate(cues, 1):
        lines = t.split('\n')
        dur = b - a
        chars = len(t.replace('\n', ' '))
        if len(lines) > o.max_lines:
            probs.append(f'cue {i}: {len(lines)} lines (max {o.max_lines})')
        for ln in lines:
            if len(ln) > o.max_chars:
                probs.append(f'cue {i}: line of {len(ln)} characters (max {o.max_chars}): {ln!r}')
        if dur < o.min_dur:
            probs.append(f'cue {i}: on screen {dur:.2f} s (min {o.min_dur})')
        if dur > o.max_dur:
            probs.append(f'cue {i}: on screen {dur:.2f} s (max {o.max_dur}); split it')
        if dur > 0 and chars / dur > o.max_cps:
            probs.append(f'cue {i}: {chars / dur:.1f} characters a second (max {o.max_cps}); shorten or hold longer')
        if a + 1e-3 < prev_end:
            probs.append(f'cue {i}: starts at {a:.3f} s, before the previous cue ends ({prev_end:.3f} s)')
        for c in cuts:
            if a < c < b and min(c - a, b - c) < 0.3:
                probs.append(f'cue {i}: crosses the cut at {c:.2f} s by {min(c - a, b - c):.2f} s; end or start it on the cut')
        prev_end = b
    if o.video and cues:
        d = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', o.video],
                                 capture_output=True, text=True).stdout.strip() or 0)
        if cues[-1][1] > d + 1e-3:
            probs.append(f'last cue ends at {cues[-1][1]:.3f} s, after the video ({d:.3f} s)')
    print(f'{o.file}: {len(cues)} cues')
    for p in probs:
        print('  problem:', p)
    print('  ok' if not probs else f'  {len(probs)} problem(s)')
    return 1 if probs else 0


def frame_and_safe(o):
    if getattr(o, 'preset', None):
        p = json.load(open(PRESETS, encoding='utf-8'))['presets'].get(o.preset)
        if not p:
            sys.exit(f'error: unknown preset {o.preset}')
        W, H, sf = p['width'], p['height'], p['safe']
        safe = [sf['top'], sf['bottom'], sf['left'], sf['right']]
    else:
        W, H = (int(x) for x in o.size.lower().split('x')) if o.size else (None, None)
        safe = [0.05, 0.08, 0.05, 0.05]
    if o.safe:
        safe = [float(x) for x in o.safe.split(',')]
    return W, H, safe


def font_check(font):
    if not shutil.which('fc-match'):
        print('  note: fc-match not found; cannot confirm the font is installed')
        return
    got = subprocess.run(['fc-match', '-f', '%{family}', font], capture_output=True, text=True).stdout
    if font.lower() not in got.lower():
        print(f'  WARNING: font {font!r} is not installed; fontconfig would use {got!r}. Install it or pass --font.')


def make_ass(src, dst, W, H, safe, o):
    cues = read_cues(src)
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    T, B, L, R = (round(f * d) for f, d in zip(safe, (H, H, W, W)))
    fs = round(min(W, H) * o.font_size)
    pad = max(4, round(fs * 0.25))
    align, mv = (8, T + pad) if o.position == 'top' else (2, B + pad)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{o.font},{fs},&H00FFFFFF,&H00FFFFFF,&H59000000,&H00000000,1,0,0,0,100,100,0,0,3,{pad},0,{align},{L + pad},{R + pad},{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    rows, most = [], 1
    for a, b, t in cues:
        lines = wrap(t, o.max_chars)
        most = max(most, len(lines))
        body = '\\N'.join(x.replace('{', '(').replace('}', ')') for x in lines)
        rows.append(f'Dialogue: 0,{ass_t(a)},{ass_t(b)},Cap,,0,0,0,,{body}')
    open(dst, 'w', encoding='utf-8').write(head + '\n'.join(rows) + '\n')
    block = round(most * fs * 1.25 + 2 * pad)
    widest = max((len(x) for _, _, t in cues for x in wrap(t, o.max_chars)), default=0)
    est_w = round(widest * fs * 0.55 + 2 * pad)
    room_w = W - L - R
    room_h = H - T - B
    print(f'  frame {W}x{H}, safe area top {T} bottom {B} left {L} right {R} px; font {o.font} {fs} px')
    print(f'  caption block: up to {most} line(s), about {est_w}x{block} px, {o.position} of the safe area')
    bad = 0
    if est_w > room_w:
        print(f'  WARNING: widest line is about {est_w} px, the safe area is {room_w} px wide: lower --font-size or --max-chars')
        bad = 1
    if block > room_h // 3:
        print(f'  WARNING: the caption block takes more than a third of the safe height ({room_h} px)')
        bad = 1
    font_check(o.font)
    return bad


def ass_t(t):
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f'{h}:{m:02d}:{s:02d}.{cs:02d}'


def burn(o):
    W, H, safe = frame_and_safe(o)
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height',
                        '-of', 'csv=p=0', o.video], capture_output=True, text=True)
    vw, vh = (int(x) for x in r.stdout.strip().split(',')[:2])
    if W and (vw, vh) != (W, H):
        print(f'  note: video is {vw}x{vh}, the preset {W}x{H}: the captions are laid out for the video\'s size')
    W, H = vw, vh
    stem = os.path.splitext(o.out)[0]
    ass = stem + '.ass'
    bad = make_ass(o.subs, ass, W, H, safe, o)
    if bad and not o.force:
        print('  not burned: fix the warnings above or pass --force')
        return 1
    vf = 'ass=' + ass.replace('\\', '/').replace(':', '\\:').replace("'", "\\'")
    if o.fonts_dir:
        vf += ':fontsdir=' + o.fonts_dir.replace(':', '\\:')
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', o.video, '-vf', vf,
           '-c:v', 'libx264', '-crf', str(o.crf), '-preset', 'medium', '-pix_fmt', 'yuv420p', '-c:a', 'copy', o.out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print('error: ffmpeg failed:', r.stderr[-800:], file=sys.stderr)
        return 1
    cues = read_cues(o.subs)
    write_cues(cues, stem + '.srt')
    write_cues(cues, stem + '.vtt')
    print(f'  burned -> {o.out}; sidecars {stem}.srt, {stem}.vtt; style file {ass}')
    return 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip())
        return 0 if len(sys.argv) > 1 else 1
    ap = argparse.ArgumentParser(add_help=False)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('lint', add_help=False)
    p.add_argument('file')
    p.add_argument('--max-chars', type=int, default=32)
    p.add_argument('--max-lines', type=int, default=2)
    p.add_argument('--max-cps', type=float, default=17)
    p.add_argument('--min-dur', type=float, default=1.0)
    p.add_argument('--max-dur', type=float, default=7.0)
    p.add_argument('--video')
    p.add_argument('--marks')
    p = sp.add_parser('convert', add_help=False)
    p.add_argument('src')
    p.add_argument('dst')
    for name in ('ass', 'burn'):
        p = sp.add_parser(name, add_help=False)
        if name == 'burn':
            p.add_argument('video')
            p.add_argument('subs')
            p.add_argument('out')
            p.add_argument('--crf', type=int, default=16)
            p.add_argument('--fonts-dir')
            p.add_argument('--force', action='store_true')
        else:
            p.add_argument('subs')
            p.add_argument('out')
            p.add_argument('--size')
        p.add_argument('--preset')
        p.add_argument('--safe')
        p.add_argument('--font', default='DejaVu Sans')
        p.add_argument('--font-size', type=float, default=0.05)
        p.add_argument('--position', choices=['bottom', 'top'], default='bottom')
        p.add_argument('--max-chars', type=int, default=32)
    o = ap.parse_args()
    if o.cmd == 'lint':
        return lint(o)
    if o.cmd == 'convert':
        cues = read_cues(o.src)
        if not cues:
            print(f'error: no cues in {o.src}', file=sys.stderr)
            return 1
        write_cues(cues, o.dst)
        print(f'{len(cues)} cues -> {o.dst}')
        return 0
    if o.cmd == 'ass':
        W, H, safe = frame_and_safe(o)
        if not W:
            sys.exit('error: give --preset or --size WxH')
        return make_ass(o.subs, o.out, W, H, safe, o)
    return burn(o)


if __name__ == '__main__':
    sys.exit(main())
