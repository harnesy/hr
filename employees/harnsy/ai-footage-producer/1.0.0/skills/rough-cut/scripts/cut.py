#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Make stand-in clips for timing, and assemble the selected takes into a rough cut with a
hand-over note for the video editor.

usage:
  python3 cut.py standin <shots.json> --out <work/takes> [--font <file.ttf>]
  python3 cut.py build   <work/selects.json> --out <out> --name <name> [--work work]
                         [--trim s1=0.5:3.5 ...] [--size 1280x720] [--fps 24] [--crf 23]
                         [--audio none|keep] [--burn-label] [--ledger work/ledger.jsonl] [--font <file.ttf>]

standin  One silent clip per shot, of the planned length and frame size: a slowly moving
         gradient with «STAND-IN, NOT GENERATED», the shot id, provider and model and the start
         of the prompt burned in, plus a record (<shot>-standin.json, standin: true). Costs
         nothing and sends nothing: use it to check timing and order before any paid call.
build    Fits every selected take to one frame size and rate (scaled and padded, never stretched),
         applies --trim in:out seconds, joins them in shot order and writes, in --out:
           <name>.mp4            H.264, yuv420p, fast start (a rough cut, not a master)
           <name>-sheet.jpg      the middle frame of every shot, 4 a row, under 800 px wide
           <name>-edl.json       shot, take, source file, in, out, timeline start and end
           <name>-handover.md    for the video editor: what each shot is and who made it, which
                                 shots are AI-generated, the label, costs from the ledger, what
                                 is left to do
         --audio none (default) drops all audio; keep keeps each take's audio (silence where
         there is none). --burn-label writes the project's AI label small in a corner of every
         generated shot (the platform's own label is still the owner's job).

Never writes into the takes folder or over any existing file: pick a new --name instead.
Exit code: 0 ok, 1 usage or tool error, 3 refused (a path or a selection problem).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import textwrap

FONT_GUESSES = ['/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/TTF/DejaVuSans.ttf', '/Library/Fonts/Arial Unicode.ttf']
COLOURS = [('0x35506b', '0x6b8a99'), ('0x4a5b3c', '0x8a9a6b'), ('0x5b4a6b', '0x9a8aa8'), ('0x6b5535', '0xa8956b')]


def die(msg, code=1):
    print(msg); sys.exit(code)


def ff(args):
    r = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', *args], capture_output=True, text=True)
    if r.returncode:
        die('ffmpeg failed: ' + r.stderr.strip()[-600:])


def font(path):
    if path:
        return path if os.path.isfile(path) else die(f'font not found: {path}')
    for p in FONT_GUESSES:
        if os.path.isfile(p):
            return p
    if shutil.which('fc-match'):
        r = subprocess.run(['fc-match', '-f', '%{file}', 'DejaVu Sans'], capture_output=True, text=True)
        if r.returncode == 0 and os.path.isfile(r.stdout.strip()):
            return r.stdout.strip()
    die('no font found for burned-in text: pass --font with an openly licensed .ttf (for example DejaVu Sans)')


def frame_size(shot):
    if shot.get('ratio'):
        w, h = (int(x) for x in shot['ratio'].split(':'))
        return w, h
    lines = {'360p': 360, '720p': 720, '1080p': 1080, '4k': 2160}[shot.get('resolution', '720p')]
    w, h = (int(x) for x in shot.get('aspect', '16:9').split(':'))
    return (round(lines * w / h / 2) * 2, lines) if w >= h else (lines, round(lines * h / w / 2) * 2)


def inside(path, folder):
    path, folder = os.path.abspath(path), os.path.abspath(folder)
    return path == folder or os.path.commonpath([path, folder]) == folder


def esc(p):
    return p.replace('\\', '/').replace(':', '\\:').replace("'", "\\'")


def standin(o):
    with open(o.shots, encoding='utf-8') as f:
        doc = json.load(f)
    fnt = font(o.font)
    os.makedirs(o.out, exist_ok=True)
    for i, s in enumerate(doc.get('shots', [])):
        name = f'{s["id"]}-standin'
        mp4, meta = os.path.join(o.out, name + '.mp4'), os.path.join(o.out, name + '.json')
        if os.path.exists(mp4) or os.path.exists(meta):
            die(f'{mp4} exists: not overwritten')
        w, h = frame_size(s)
        lines = [f'shot {s["id"]}  |  {s["seconds"]} s  |  {s["provider"]} / {s["model"]}', '']
        wrapped = textwrap.wrap(s.get('prompt', ''), 52)
        lines += wrapped[:3]
        if len(wrapped) > 3:
            lines[-1] += ' ...'
        c0, c1 = COLOURS[i % len(COLOURS)]
        big, small = max(18, h // 14), max(12, h // 34)
        # one drawtext per line, each from its own file: no escaping of the prompt, no newline glyphs
        txts, vf = [], [f"drawtext=fontfile='{esc(fnt)}':text='STAND-IN, NOT GENERATED':fontsize={big}:fontcolor=white:"
                        f"box=1:boxcolor=black@0.55:boxborderw={big // 3}:x=(w-text_w)/2:y=h*0.22"]
        for k, line in enumerate(lines):
            if not line:
                continue
            t = os.path.join(o.out, f'{name}.{k}.txt')
            with open(t, 'w', encoding='utf-8') as f:
                f.write(line)
            txts.append(t)
            vf.append(f"drawtext=fontfile='{esc(fnt)}':textfile='{esc(t)}':fontsize={small}:fontcolor=white:"
                      f"box=1:boxcolor=black@0.45:boxborderw={small // 3}:x=(w-text_w)/2:y=h*0.50+{k}*{int(small * 1.6)}")
        ff(['-f', 'lavfi', '-i', f'gradients=s={w}x{h}:c0={c0}:c1={c1}:speed=0.03:r=24', '-t', str(s['seconds']),
            '-vf', ','.join(vf + ['format=yuv420p']), '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
            '-movflags', '+faststart', '-an', mp4])
        for t in txts:
            os.remove(t)
        with open(meta, 'w', encoding='utf-8') as f:
            json.dump({'shot': s['id'], 'take': 'standin', 'provider': s['provider'], 'model': s['model'],
                       'generated': False, 'standin': True,
                       'note': 'stand-in made locally with ffmpeg, not generated; nothing was sent to any provider'}, f, indent=2)
        print(f'wrote {mp4} ({w}x{h}, {s["seconds"]} s, stand-in)')
    return 0


def probe_dur(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def has_audio(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    return bool(r.stdout.strip())


def ledger_summary(path):
    if not path or not os.path.exists(path):
        return None
    last = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                e = json.loads(line)
                last[(e['shot'], e['take'])] = e
    paid = {k: e for k, e in last.items() if e['event'] != 'dry-run'}
    est = sum(float(e.get('est_usd') or 0) for e in paid.values())
    act = [e.get('actual_usd') for e in paid.values()]
    known = sum(float(a) for a in act if a is not None)
    return len(paid), len(last) - len(paid), est, known, sum(1 for a in act if a is None)


def build(o):
    with open(o.selects, encoding='utf-8') as f:
        sel = json.load(f)
    with open(sel['shots_file'], encoding='utf-8') as f:
        doc = json.load(f)
    shots = {s['id']: s for s in doc.get('shots', [])}
    takes_dir = sel['takes_dir']
    for d in (o.out, o.work):
        if inside(d, takes_dir):
            die(f'refusing to write into the takes folder ({d}): use out/ and work/ elsewhere', 3)
    outs = {k: os.path.join(o.out, f'{o.name}{k}') for k in ('.mp4', '-sheet.jpg', '-edl.json', '-handover.md')}
    for p in outs.values():
        if os.path.exists(p):
            die(f'{p} exists: not overwritten; choose another --name', 3)
    w, h = (int(x) for x in o.size.split('x'))
    trims = {}
    for t in o.trim or []:
        sid, span = t.split('=', 1)
        a, b = span.split(':')
        trims[sid] = (float(a), float(b))
    parts_dir = os.path.join(o.work, f'{o.name}-parts')
    if os.path.exists(parts_dir):
        die(f'{parts_dir} exists: choose another --name', 3)
    os.makedirs(parts_dir)
    os.makedirs(o.out, exist_ok=True)
    fnt = font(o.font) if o.burn_label else None
    edl, parts, t0 = [], [], 0.0
    used = [s for s in sel['shots'] if s.get('take')]
    if not used:
        die('nothing selected', 3)
    for i, s in enumerate(used):
        src = os.path.join(takes_dir, s['file'])
        if not os.path.isfile(src):
            die(f'missing take {src}', 3)
        full = probe_dur(src)
        a, b = trims.get(s['shot'], (0.0, full))
        if not 0 <= a < b <= full + 0.05:
            die(f'trim {s["shot"]}={a}:{b} is outside the take (0 to {full:.2f} s)', 3)
        vf = f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={o.fps},format=yuv420p'
        if o.burn_label and s.get('generated') and doc.get('ai_label'):
            lbl = os.path.join(parts_dir, 'label.txt')
            with open(lbl, 'w', encoding='utf-8') as f:
                f.write(doc['ai_label'])
            fs = max(12, h // 40)
            vf += (f",drawtext=fontfile='{esc(fnt)}':textfile='{esc(lbl)}':fontsize={fs}:fontcolor=white@0.85:"
                   f"box=1:boxcolor=black@0.35:boxborderw={fs // 3}:x=w-text_w-{fs}:y=h-text_h-{fs}")
        part = os.path.join(parts_dir, f'{i:02d}-{s["shot"]}.mp4')
        args = ['-ss', f'{a:.3f}', '-t', f'{b - a:.3f}', '-i', src]
        if o.audio == 'keep':
            if has_audio(src):
                args += ['-vf', vf, '-af', 'aresample=48000,aformat=channel_layouts=stereo', '-c:a', 'aac', '-b:a', '160k']
            else:
                args += ['-f', 'lavfi', '-t', f'{b - a:.3f}', '-i', 'anullsrc=r=48000:cl=stereo', '-map', '0:v', '-map', '1:a',
                         '-vf', vf, '-c:a', 'aac', '-b:a', '160k']
        else:
            args += ['-vf', vf, '-an']
        ff([*args, '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', part])
        d = probe_dur(part)
        parts.append(part)
        edl.append({'order': i + 1, 'shot': s['shot'], 'take': s['take'], 'source': s['file'], 'in': round(a, 3),
                    'out': round(b, 3), 'start': round(t0, 3), 'end': round(t0 + d, 3), 'generated': s.get('generated'),
                    'standin': s.get('standin'), 'provider': s.get('provider'), 'model': s.get('model'),
                    'soft_flags': s.get('soft_flags', []), 'note': s.get('note', '')})
        t0 += d
    lst = os.path.join(parts_dir, 'list.txt')
    with open(lst, 'w', encoding='utf-8') as f:
        f.writelines(f"file '{os.path.abspath(p)}'\n" for p in parts)
    ff(['-f', 'concat', '-safe', '0', '-i', lst, '-c:v', 'libx264', '-preset', 'medium', '-crf', str(o.crf),
        '-pix_fmt', 'yuv420p', *(['-c:a', 'aac', '-b:a', '160k'] if o.audio == 'keep' else ['-an']),
        '-movflags', '+faststart', outs['.mp4']])
    # contact sheet: the middle frame of every shot
    frames = []
    for e in edl:
        fp = os.path.join(parts_dir, f'mid-{e["order"]:02d}.jpg')
        ff(['-ss', f'{(e["start"] + e["end"]) / 2:.3f}', '-i', outs['.mp4'], '-frames:v', '1', '-q:v', '4', fp])
        frames.append(fp)
    tile = 190
    th = round(tile * h / w / 2) * 2
    n = len(frames)
    inputs = [x for fp in frames for x in ('-i', fp)]
    if n == 1:
        ff([*inputs, '-vf', f'scale={tile}:{th}', '-q:v', '6', outs['-sheet.jpg']])
    else:
        layout = '|'.join(f'{(i % 4) * (tile + 4)}_{(i // 4) * (th + 4)}' for i in range(n))
        ff([*inputs, '-filter_complex', ''.join(f'[{i}:v]scale={tile}:{th}[f{i}];' for i in range(n))
            + ''.join(f'[f{i}]' for i in range(n)) + f'xstack=inputs={n}:layout={layout}:fill=0x202020', '-q:v', '6', outs['-sheet.jpg']])
    with open(outs['-edl.json'], 'w', encoding='utf-8') as f:
        json.dump({'name': o.name, 'size': o.size, 'fps': o.fps, 'audio': o.audio, 'duration': round(t0, 3), 'shots': edl}, f, indent=2)
    handover(o, doc, sel, edl, t0, outs)
    print(f'wrote {outs[".mp4"]} ({t0:.2f} s, {os.path.getsize(outs[".mp4"])} bytes), {outs["-sheet.jpg"]}, '
          f'{outs["-edl.json"]}, {outs["-handover.md"]}')
    return 0


def handover(o, doc, sel, edl, total, outs):
    gen = [e for e in edl if e['generated']]
    stand = [e for e in edl if e['standin']]
    rows = ['| # | Time | Shot | Take | Made by | Source in-out | Notes |', '|---|---|---|---|---|---|---|']
    for e in edl:
        who = 'STAND-IN, not generated (local ffmpeg)' if e['standin'] else (
            f'AI-generated: {e["provider"]} / {e["model"]}' if e['generated'] else 'not generated')
        notes = '; '.join(e['soft_flags'] + ([e['note']] if e['note'] else [])) or ''
        rows.append(f'| {e["order"]} | {e["start"]:.2f}-{e["end"]:.2f} s | {e["shot"]} | {e["take"]} | {who} | '
                    f'{e["source"]} {e["in"]:.2f}-{e["out"]:.2f} s | {notes} |')
    dropped = [s for s in sel['shots'] if s.get('dropped')]
    led = ledger_summary(o.ledger)
    lines = [f'# Rough cut hand-over: {doc.get("project")} / {o.name}', '',
             f'For the video editor. A rough assembly of selected takes, {total:.2f} s, {o.size} at {o.fps} fps, '
             f'H.264, {"audio kept from the takes" if o.audio == "keep" else "no audio"}. '
             'It is not a master and it is not published anywhere.', '',
             *rows, '']
    if dropped:
        lines += ['Dropped shots: ' + '; '.join(f'{s["shot"]} ({s["dropped"]})' for s in dropped), '']
    lines += ['## AI-generated footage', '',
              (f'Shots {", ".join(e["shot"] for e in gen)} are AI-generated. ' if gen else 'No shot in this cut is AI-generated. ')
              + (f'Shots {", ".join(e["shot"] for e in stand)} are stand-ins made locally, not generated: replace them before finishing. ' if stand else '')
              + f'Label proposed by the shot list: «{doc.get("ai_label")}». '
              + ('It is burned in small on the generated shots. ' if o.burn_label and gen else 'It is not burned in. ')
              + 'Where a platform or the law asks for an AI label, the finished video carries it; the owner sets the platform\'s own label when publishing.', '',
              ('Google states that Gemini API videos carry an invisible SynthID watermark. ' if any(e['provider'] == 'gemini' and e['generated'] for e in edl) else '')
              + 'Keep the footage as delivered: never remove or hide a provider\'s watermark or label.', '',
              '## Cost', '']
    if led:
        n, dry, est, known, unknown = led
        lines.append(f'{n} paid call(s) in the ledger: estimated USD {est:.2f}, actual known USD {known:.2f}'
                     + (f', {unknown} with the actual cost not reported yet' if unknown else '') + f'; {dry} dry run(s) at no cost.')
    else:
        lines.append('No ledger given.')
    lines += ['', '## Rights', '',
              'Each provider\'s terms and usage policy apply to the generated footage (Runway: Terms of Use and Usage Policy; '
              'Google: Gemini API Additional Terms and Generative AI Prohibited Use Policy). The owner reads their plan\'s terms '
              'for commercial use; no commercial rights are promised here. Questions go to the contract reviewer.', '',
              '## Left for the video editor', '',
              '- Colour match between shots, final grade.',
              '- Sound: music and effects with a licence on record; no voice imitating a real person.',
              '- Titles and captions (the copywriter owns the words).',
              '- Final encodes per platform, and the AI label where the platform or the law asks for it.',
              '- Replace any stand-in before anything is published.', '',
              f'Files: {os.path.basename(outs[".mp4"])}, {os.path.basename(outs["-sheet.jpg"])}, '
              f'{os.path.basename(outs["-edl.json"])}; source takes in {os.path.basename(sel["takes_dir"].rstrip("/"))}/.']
    with open(outs['-handover.md'], 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip()); return 0 if len(sys.argv) > 1 else 1
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        die('ffmpeg and ffprobe are needed on PATH')
    cmd = sys.argv[1]
    ap = argparse.ArgumentParser(prog=f'cut.py {cmd}')
    if cmd == 'standin':
        ap.add_argument('shots'); ap.add_argument('--out', required=True); ap.add_argument('--font')
        return standin(ap.parse_args(sys.argv[2:]))
    if cmd == 'build':
        ap.add_argument('selects'); ap.add_argument('--out', required=True); ap.add_argument('--name', required=True)
        ap.add_argument('--work', default='work'); ap.add_argument('--trim', action='append')
        ap.add_argument('--size', default='1280x720'); ap.add_argument('--fps', type=int, default=24)
        ap.add_argument('--crf', type=int, default=23); ap.add_argument('--audio', choices=['none', 'keep'], default='none')
        ap.add_argument('--burn-label', action='store_true'); ap.add_argument('--ledger'); ap.add_argument('--font')
        return build(ap.parse_args(sys.argv[2:]))
    die(f'unknown command {cmd!r}')


if __name__ == '__main__':
    sys.exit(main())
