#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Review every generated take: measured facts, frames to look at, a checklist, then the picks.

usage:
  python3 review.py scan   --takes <work/takes> --shots <shots.json> --out <work/review> [--every 1]
  python3 review.py mark   <work/review/review.json> <take> (--pass all|k1,k2 | --fail k1,k2) [--note text]
  python3 review.py select <work/review/review.json> --pick s1=s1-t2 [--pick ...] [--drop s3=reason]
                           --out <work/selects.json>

scan    For each <shot>-t<n>.mp4 in the takes folder (with its .json record from generate, or
        a stand-in record from rough-cut): length, size, frame rate, codec and audio (ffprobe);
        black stretches and frozen stretches (ffmpeg blackdetect, freezedetect); one frame every
        --every seconds plus the last, at 640 px wide, in <out>/<take>/; and a contact sheet per
        take, <out>/<take>-sheet.jpg (4 frames a row, under 800 px wide). Compares length, aspect
        and audio with the shot list. Writes review.json and review.md with the manual checklist.
        Look at every sheet and every frame yourself before marking anything.
mark    Records your manual verdict on a take: the checklist keys are real_person, logo_or_brand,
        text, artefacts, prompt_match, does_not_show, continuity. "all" passes every key.
select  Picks one take per shot. Refuses a take with a manual key not passed or a hard flag
        (wrong length, wrong aspect, black stretch). Every shot is picked or dropped with a reason.

Reads only the takes and the shot list; writes only into --out (never into the takes folder).
Exit code: 0 ok, 1 usage or tool error, 3 refused (unreviewed or failing take, shot left out).
"""
import argparse
import glob
import json
import math
import os
import re
import shutil
import subprocess
import sys

KEYS = ['real_person', 'logo_or_brand', 'text', 'artefacts', 'prompt_match', 'does_not_show', 'continuity']
CHECKLIST = {
    'real_person': 'No real or identifiable person, face, celebrity likeness or voice in any frame.',
    'logo_or_brand': 'No logo, brand name, real product or packaging, and no copyrighted character.',
    'text': 'No garbled or unplanned text; planned text is spelled right.',
    'artefacts': ('No morphing, melting, extra limbs or fingers, flicker, warping or broken physics that shows; '
                  'no more than three flashes in any one second (WCAG 2.3.1) — a take that flashes more fails.'),
    'prompt_match': 'Shows what the prompt asked for, with the camera move and mood planned.',
    'does_not_show': 'Shows nothing from the shot\'s and the list\'s "does not show".',
    'continuity': 'Fits the shots next to it: light, colour, direction of movement.',
}
DUR_TOL = 0.5      # seconds; our working default
ASPECT_TOL = 0.02  # 2 %; our working default


def die(msg, code=1):
    print(msg); sys.exit(code)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(path):
    r = run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_streams', '-show_format', path])
    if r.returncode:
        return None
    d = json.loads(r.stdout)
    v = next((s for s in d.get('streams', []) if s.get('codec_type') == 'video'), {})
    a = [s for s in d.get('streams', []) if s.get('codec_type') == 'audio']
    num, den = (v.get('r_frame_rate') or '0/1').split('/')
    try:
        dur = round(float(d.get('format', {}).get('duration') or 0), 3)
    except ValueError:
        dur = 0.0
    return {'duration': dur, 'width': v.get('width'),
            'height': v.get('height'), 'fps': round(float(num) / float(den or 1), 3), 'codec': v.get('codec_name'),
            'audio': bool(a), 'bytes': int(d.get('format', {}).get('size') or 0)}


def detect(path):
    r = run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-vf',
             'blackdetect=d=0.3:pix_th=0.10,freezedetect=n=-60dB:d=1,metadata=mode=print:file=-', '-an', '-f', 'null', '-'])
    text = r.stderr + r.stdout
    black = [(float(a), float(b)) for a, b in re.findall(r'black_start:([\d.]+) black_end:([\d.]+)', text)]
    fs = [float(x) for x in re.findall(r'freeze_start[=:]\s*([\d.]+)', text)]
    fe = [float(x) for x in re.findall(r'freeze_end[=:]\s*([\d.]+)', text)]
    freeze = list(zip(fs, fe + [None] * (len(fs) - len(fe))))
    return black, freeze


def contact_sheet(frames, sheet, tile=190, gap=4, cols=4):
    """Frames of one take side by side, 4 a row, at most 4 x 194 = 776 px wide."""
    p = probe(frames[0]) if frames else None
    if not p:
        return subprocess.CompletedProcess([], 1, '', 'no frames')
    h = round(tile * p['height'] / p['width'] / 2) * 2
    n = len(frames)
    inputs = [x for f in frames for x in ('-i', f)]
    if n == 1:
        return run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *inputs, '-vf', f'scale={tile}:{h}', '-q:v', '5', sheet])
    layout = '|'.join(f'{(i % cols) * (tile + gap)}_{(i // cols) * (h + gap)}' for i in range(n))
    graph = (''.join(f'[{i}:v]scale={tile}:{h}[f{i}];' for i in range(n)) + ''.join(f'[f{i}]' for i in range(n))
             + f'xstack=inputs={n}:layout={layout}:fill=0x202020')
    return run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *inputs, '-filter_complex', graph, '-q:v', '5', sheet])


def expected_aspect(shot):
    if shot.get('ratio'):
        w, h = shot['ratio'].split(':')
        return int(w) / int(h)
    w, h = shot.get('aspect', '16:9').split(':')
    return int(w) / int(h)


def scan(o):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        die('ffmpeg and ffprobe are needed on PATH')
    with open(o.shots, encoding='utf-8') as f:
        doc = json.load(f)
    shots = {s['id']: s for s in doc.get('shots', [])}
    takes_dir, out = os.path.abspath(o.takes), os.path.abspath(o.out)
    if out == takes_dir or os.path.commonpath([out, takes_dir]) == takes_dir:
        die('refusing to write the review inside the takes folder: give another --out')
    os.makedirs(out, exist_ok=True)
    clips = sorted(glob.glob(os.path.join(takes_dir, '*.mp4')))
    if not clips:
        die(f'no .mp4 takes in {o.takes}')
    review = {'shots_file': os.path.abspath(o.shots), 'takes_dir': takes_dir, 'checklist': CHECKLIST, 'takes': {}}
    prev = os.path.join(out, 'review.json')
    if os.path.exists(prev):
        with open(prev, encoding='utf-8') as f:
            old = json.load(f).get('takes', {})
    else:
        old = {}
    for clip in clips:
        name = os.path.splitext(os.path.basename(clip))[0]
        m = re.match(r'(.+)-(t\d+|standin)$', name)
        sid = m.group(1) if m else name
        meta_path = os.path.join(takes_dir, name + '.json')
        meta = json.load(open(meta_path, encoding='utf-8')) if os.path.exists(meta_path) else {}
        shot = shots.get(sid)
        info = probe(clip)
        flags = []
        if info is None:
            flags.append(('hard', 'ffprobe cannot read the file'))
            info = {}
        if shot is None:
            flags.append(('hard', f'no shot {sid!r} in the shot list'))
        else:
            if info and abs(info['duration'] - float(shot['seconds'])) > DUR_TOL:
                flags.append(('hard', f'length {info["duration"]} s, planned {shot["seconds"]} s'))
            if info.get('width') and info.get('height'):
                asp = info['width'] / info['height']
                if abs(asp - expected_aspect(shot)) / expected_aspect(shot) > ASPECT_TOL:
                    flags.append(('hard', f'aspect {info["width"]}x{info["height"]} is not the planned one'))
            planned_audio = shot.get('audio', shot.get('model') in ('veo3.1', 'veo3.1_fast', 'gemini-omni-1.2-flash'))
            if info.get('audio') and not planned_audio:
                flags.append(('soft', 'has an audio track, the shot was planned silent: listen or strip it in the cut'))
        black, freeze = detect(clip) if info else ([], [])
        for a, b in black:
            flags.append(('hard', f'black from {a:.2f} s to {b:.2f} s'))
        for a, b in freeze:
            flags.append(('soft', f'no movement from {a:.2f} s' + (f' to {b:.2f} s' if b else ' to the end')))
        fdir = os.path.join(out, name)
        if os.path.isdir(fdir):
            shutil.rmtree(fdir)
        os.makedirs(fdir)
        dur = info.get('duration') or 0
        times = [t for t in range(0, int(math.floor(dur)) + 1, max(1, int(o.every)))]
        for t in times:
            run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-ss', str(t), '-i', clip, '-frames:v', '1',
                 '-vf', 'scale=640:-2', '-q:v', '4', os.path.join(fdir, f't{t:03d}.jpg')])
        run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-sseof', '-0.1', '-i', clip, '-frames:v', '1',
             '-vf', 'scale=640:-2', '-q:v', '4', os.path.join(fdir, 'last.jpg')])
        frames = sorted(glob.glob(os.path.join(fdir, 't*.jpg'))) + [os.path.join(fdir, 'last.jpg')]
        frames = [f for f in frames if os.path.exists(f)]
        sheet = os.path.join(out, name + '-sheet.jpg')
        r = contact_sheet(frames, sheet)
        if r.returncode:
            flags.append(('soft', 'contact sheet failed: ' + r.stderr.strip()[-200:]))
        keep = old.get(name, {})
        review['takes'][name] = {
            'shot': sid, 'file': os.path.basename(clip), 'generated': bool(meta.get('generated', not meta.get('standin'))),
            'standin': bool(meta.get('standin')), 'provider': meta.get('provider'), 'model': meta.get('model'),
            'probe': info, 'flags': [{'level': lv, 'text': t} for lv, t in flags],
            'frames': os.path.relpath(fdir, out), 'sheet': os.path.basename(sheet),
            'manual': keep.get('manual') or {k: None for k in KEYS}, 'note': keep.get('note', '')}
        print(f'{name}: {info.get("duration")} s {info.get("width")}x{info.get("height")} '
              f'{"audio" if info.get("audio") else "silent"}; {len(frames)} frames; '
              + ('; '.join(f'{lv.upper()}: {t}' for lv, t in flags) or 'no automatic flags'))
    write(review, out)
    print(f'wrote {os.path.join(out, "review.json")} and review.md: now look at every sheet and frame, then mark each take')
    return 0


def write(review, out):
    with open(os.path.join(out, 'review.json'), 'w', encoding='utf-8') as f:
        json.dump(review, f, indent=2)
    lines = ['# Take review', '', 'Checklist (every take, by looking at its frames):', '',
             *[f'- `{k}`: {v}' for k, v in CHECKLIST.items()], '']
    for name, t in review['takes'].items():
        kind = 'STAND-IN, not generated' if t['standin'] else f'generated by {t["provider"]} / {t["model"]}'
        p = t['probe'] or {}
        lines += [f'## {name} ({kind})', '', f'![{name}]({t["sheet"]})', '',
                  f'{p.get("duration")} s, {p.get("width")}x{p.get("height")}, {p.get("fps")} fps, '
                  f'{"with audio" if p.get("audio") else "silent"}, {p.get("bytes")} bytes', '']
        lines += [f'- {fl["level"].upper()}: {fl["text"]}' for fl in t['flags']] or ['- no automatic flags']
        lines += ['', '| Check | Result |', '|---|---|']
        lines += [f'| {k} | {"pass" if v is True else "FAIL" if v is False else "not checked"} |' for k, v in t['manual'].items()]
        if t.get('note'):
            lines += ['', f'Note: {t["note"]}']
        lines.append('')
    with open(os.path.join(out, 'review.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def mark(o):
    review = load(o.review)
    t = review['takes'].get(o.take) or die(f'no take {o.take!r} in the review')
    for arg, val in ((o.pass_, True), (o.fail, False)):
        if arg:
            keys = KEYS if arg == 'all' else arg.split(',')
            for k in keys:
                if k not in KEYS:
                    die(f'unknown check {k!r}; checks: {", ".join(KEYS)}')
                t['manual'][k] = val
    if o.note:
        t['note'] = o.note
    write(review, os.path.dirname(os.path.abspath(o.review)))
    print(f'{o.take}: ' + ', '.join(f'{k}={"pass" if v else "FAIL" if v is False else "-"}' for k, v in t['manual'].items()))
    return 0


def select(o):
    review = load(o.review)
    with open(review['shots_file'], encoding='utf-8') as f:
        shots = [s['id'] for s in json.load(f).get('shots', [])]
    picks = dict(p.split('=', 1) for p in o.pick or [])
    drops = dict(d.split('=', 1) for d in o.drop or [])
    errs, out = [], {'takes_dir': review['takes_dir'], 'shots_file': review['shots_file'], 'shots': []}
    for sid in shots:
        if sid in drops:
            out['shots'].append({'shot': sid, 'dropped': drops[sid]})
            continue
        name = picks.get(sid)
        if not name:
            errs.append(f'shot {sid}: pick a take or drop it with a reason (--drop {sid}=...)')
            continue
        t = review['takes'].get(name)
        if not t or t['shot'] != sid:
            errs.append(f'shot {sid}: {name} is not a reviewed take of this shot')
            continue
        bad = [k for k, v in t['manual'].items() if v is not True]
        if bad:
            errs.append(f'{name}: not passed: {", ".join(bad)}')
        hard = [f['text'] for f in t['flags'] if f['level'] == 'hard']
        if hard:
            errs.append(f'{name}: {"; ".join(hard)}')
        out['shots'].append({'shot': sid, 'take': name, 'file': t['file'], 'generated': t['generated'],
                             'standin': t['standin'], 'provider': t['provider'], 'model': t['model'],
                             'soft_flags': [f['text'] for f in t['flags'] if f['level'] == 'soft'],
                             'note': t.get('note', '')})
    if errs:
        print('\n'.join('REFUSED: ' + e for e in errs)); return 3
    if os.path.exists(o.out):
        die(f'{o.out} exists: write the new selection under another name')
    with open(o.out, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)
    print(f'wrote {o.out}: ' + ', '.join(s.get('take') or f'{s["shot"]} dropped' for s in out['shots']))
    return 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip()); return 0 if len(sys.argv) > 1 else 1
    cmd = sys.argv[1]
    ap = argparse.ArgumentParser(prog=f'review.py {cmd}')
    if cmd == 'scan':
        ap.add_argument('--takes', required=True); ap.add_argument('--shots', required=True)
        ap.add_argument('--out', required=True); ap.add_argument('--every', type=float, default=1)
        return scan(ap.parse_args(sys.argv[2:]))
    if cmd == 'mark':
        ap.add_argument('review'); ap.add_argument('take')
        ap.add_argument('--pass', dest='pass_'); ap.add_argument('--fail'); ap.add_argument('--note')
        return mark(ap.parse_args(sys.argv[2:]))
    if cmd == 'select':
        ap.add_argument('review'); ap.add_argument('--pick', action='append'); ap.add_argument('--drop', action='append')
        ap.add_argument('--out', required=True)
        return select(ap.parse_args(sys.argv[2:]))
    die(f'unknown command {cmd!r}')


if __name__ == '__main__':
    sys.exit(main())
