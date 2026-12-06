#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Measure loudness (EBU R128) and normalise a video's or an audio file's sound to a target in two passes.

usage:
  loudness.py measure FILE... [--target -14] [--tp -1.5] [--lra 11] [--json OUT.json]
  loudness.py segments FILE --marks EDIT.marks.json [--target -14]
  loudness.py normalize IN OUT [--target -14] [--tp -1.5] [--lra 11] [--rate 48000] [--json OUT.json]

measure: integrated loudness (LUFS), true peak (dBTP), loudness range (LU), clipped samples and
silences of 2 s or more, per file; verdict ok when integrated is within 1 LU of the target and the
true peak is at or below the ceiling. Under 3 s of audio the integrated value is shaky: marked.
segments: integrated loudness of each segment of an edit (times from cut-and-join's marks file)
and the gain in dB that brings it to the target; put that gain into the job as the clip's
"gain_db" and join again, so the segments match before the whole edit is normalised.
normalize: pass 1 measures with ffmpeg's loudnorm; pass 2 applies the measured values in linear
mode (one gain for the whole file, no pumping). When the measured loudness range is above --lra,
the range target is raised to the measured range (up to 50 LU, loudnorm's maximum) so one linear gain
still works, and said so. If loudnorm still cannot reach the target linearly (the gain would pass the
true peak or loudness range limits) it falls back to dynamic mode: the script says so, so the owner can choose a lower
target or accept limiting. Video is copied untouched; audio is written as PCM in
.mov/.mkv/.wav, AAC 192k in .mp4/.m4a. Then the result is measured again.
--json writes the numbers (before, after, mode, verdict) for the delivery report.
Typical targets (check the platform's current guidance; they change): -14 LUFS for most
streaming and social players, -16 LUFS (common podcast and web practice), -23 LUFS / -1 dBTP for EBU R128
broadcast. Numbers only: a person still listens once before delivery.
Python 3 standard library; needs ffmpeg and ffprobe. Exit 0 ok, 1 off target or error.
"""
import argparse
import json
import os
import re
import subprocess
import sys


def duration(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def has_audio(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a', '-show_entries', 'stream=index',
                        '-of', 'csv=p=0', path], capture_output=True, text=True)
    return bool(r.stdout.strip())


def last_json(err):
    return json.loads(err[err.rindex('{'):err.rindex('}') + 1])


def analyse(path, target, tp, lra):
    f = (f'silencedetect=noise=-50dB:d=2,loudnorm=I={target}:TP={tp}:LRA={lra}:print_format=json')
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-vn', '-af', f, '-f', 'null', '-'],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'error: ffmpeg failed on {path}: {r.stderr[-400:]}')
    j = last_json(r.stderr)
    silences = re.findall(r'silence_duration:\s*([\d.]+)', r.stderr)
    return j, len(silences)


def clipped(path):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-vn', '-f', 's16le', '-ac', '1', '-'], capture_output=True)
    b = r.stdout[:len(r.stdout) - len(r.stdout) % 2]
    return sum(1 for v in memoryview(b).cast('h') if v >= 32766 or v <= -32767)


def report(path, target, tp, lra):
    if not has_audio(path):
        print(f'{path}: no audio stream')
        return {'file': path, 'audio': False, 'ok': False}
    j, sil = analyse(path, target, tp, lra)
    dur = duration(path)
    i, t, rng = float(j['input_i']), float(j['input_tp']), float(j['input_lra'])
    clips = clipped(path)
    ok_i, ok_tp = abs(i - target) <= 1.0, t <= tp
    shaky = ' (under 3 s: shaky)' if dur < 3 else ''
    print(f'{path}: {dur:.2f} s | integrated {i:.1f} LUFS (target {target:g}) {"ok" if ok_i else "OFF"}{shaky} | '
          f'true peak {t:.1f} dBTP (ceiling {tp:g}) {"ok" if ok_tp else "OVER"} | range {rng:.1f} LU | '
          f'clipped samples {clips} | silences >=2 s: {sil}')
    return {'file': path, 'audio': True, 'duration': round(dur, 3), 'integrated': i, 'true_peak': t, 'lra': rng,
            'threshold': float(j['input_thresh']), 'clipped': clips, 'silences': sil, 'target': target,
            'ceiling': tp, 'ok': ok_i and ok_tp and clips == 0, 'raw': j}


def segments(a):
    marks = json.load(open(a.marks, encoding='utf-8'))
    print(f'{a.file}: segments against {a.target:g} LUFS')
    rows = []
    for sgm in marks['segments']:
        st, en = float(sgm['start']), float(sgm['end'])
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-ss', f'{st:.3f}', '-t', f'{en - st:.3f}', '-i', a.file,
                            '-vn', '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
        m = re.findall(r'I:\s+(-?[\d.]+|-inf) LUFS', r.stderr)
        i = float(m[-1]) if m and m[-1] != '-inf' else None
        rows.append((sgm['id'], st, en, None if i is None or i <= -70 else i))
    levels = sorted(i for *_, i in rows if i is not None)
    mid = levels[len(levels) // 2] if levels else None
    for sid, st, en, i in rows:
        if i is None:
            print(f'  {sid:>6}  {st:7.2f}-{en:7.2f} s  silent')
            continue
        shaky = ' (under 3 s: shaky)' if en - st < 3 else ''
        print(f'  {sid:>6}  {st:7.2f}-{en:7.2f} s  {i:6.1f} LUFS  to target {a.target - i:+.1f} dB  '
              f'to match the middle segment ({mid:.1f}) gain_db {mid - i:+.1f}{shaky}')
    return 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip())
        return 0 if len(sys.argv) > 1 else 1
    ap = argparse.ArgumentParser(add_help=False)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('segments', add_help=False)
    p.add_argument('file')
    p.add_argument('--marks', required=True)
    p.add_argument('--target', type=float, default=-14.0)
    for n in ('measure', 'normalize'):
        p = sp.add_parser(n, add_help=False)
        p.add_argument('files', nargs='+')
        p.add_argument('--target', type=float, default=-14.0)
        p.add_argument('--tp', type=float, default=-1.5)
        p.add_argument('--lra', type=float, default=11.0)
        p.add_argument('--rate', type=int, default=48000)
        p.add_argument('--json')
    a = ap.parse_args()
    if a.cmd == 'segments':
        return segments(a)
    if a.cmd == 'measure':
        rows = [report(f, a.target, a.tp, a.lra) for f in a.files]
        bad = sum(not r['ok'] for r in rows)
        if a.json:
            json.dump([{k: v for k, v in r.items() if k != 'raw'} for r in rows], open(a.json, 'w'), indent=2)
        print('ok' if not bad else f'{bad} file(s) off target')
        return 1 if bad else 0
    if len(a.files) != 2:
        sys.exit('error: normalize takes IN OUT')
    src, dst = a.files
    if os.path.abspath(src) == os.path.abspath(dst):
        sys.exit('error: OUT must be another file')
    print('pass 1 (measure):')
    before = report(src, a.target, a.tp, a.lra)
    if not before['audio']:
        return 1
    j = before['raw']
    if float(j['input_lra']) > a.lra:
        new = min(50.0, round(float(j['input_lra']) + 0.5, 1))
        print(f'  note: measured range {float(j["input_lra"]):.1f} LU is above --lra {a.lra:g}; range target raised to {new:g} LU '
              f'so one linear gain can work. A range this wide usually means segments at different levels: '
              f'see the segments command.')
        a.lra = new
    f = (f'loudnorm=I={a.target}:TP={a.tp}:LRA={a.lra}:measured_I={j["input_i"]}:measured_TP={j["input_tp"]}:'
         f'measured_LRA={j["input_lra"]}:measured_thresh={j["input_thresh"]}:offset={j["target_offset"]}:'
         f'linear=true:print_format=json')
    ext = os.path.splitext(dst)[1].lower()
    ac = ['-c:a', 'aac', '-b:a', '192k'] if ext in ('.mp4', '.m4a') else ['-c:a', 'pcm_s16le']
    cv = [] if ext in ('.wav', '.m4a') else ['-c:v', 'copy']
    cmd = ['ffmpeg', '-hide_banner', '-nostats', '-y', '-i', src, '-map', '0:v?', '-map', '0:a:0', *cv,
           '-af', f, '-ar', str(a.rate), *ac]
    if ext in ('.wav', '.m4a'):
        cmd += ['-vn']
    r = subprocess.run(cmd + [dst], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'error: ffmpeg failed: {r.stderr[-600:]}')
    mode = last_json(r.stderr).get('normalization_type', '?')
    print(f'pass 2 (apply): -> {dst}, {a.rate} Hz, mode {mode}')
    if mode != 'linear':
        print(f'  NOTE: loudnorm used {mode} mode (one gain to the target would pass the true peak or loudness range limits, '
              f'so it limited and compressed). For one clean gain, lower --target; tell the owner which you chose.')
    print('result:')
    after = report(dst, a.target, a.tp, a.lra)
    if a.json:
        json.dump({'before': {k: v for k, v in before.items() if k != 'raw'},
                   'after': {k: v for k, v in after.items() if k != 'raw'}, 'mode': mode,
                   'target': a.target, 'ceiling': a.tp, 'lra': a.lra}, open(a.json, 'w'), indent=2)
    return 0 if after['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
