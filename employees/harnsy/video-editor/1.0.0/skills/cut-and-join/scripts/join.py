#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Cut the segments of an edit job out of their sources and join them into one edit master.

usage: python3 join.py <job.json> --out <edit.mov> [--engine ffmpeg|moviepy] [--afade 0.01]
                       [--crf 16] [--preset medium]

Every segment is re-encoded, so every cut is frame-accurate whatever the keyframes are. Each
segment is brought to the job's canvas (canvas.width x canvas.height, default: the first clip's
size) by fitting it inside and padding the rest black, square pixels, the job's fps (default 30),
4:2:0. Audio is brought to 48 kHz stereo; a source without audio gets silence of the right
length. A clip's "gain_db" (from the loudness skill's segments command) changes that segment's
level before the join. --afade puts a short fade (seconds) at both ends of each segment's audio, so a cut does
not click (0 to turn off).
Output: an edit master, H.264 (CRF 16 by default, near-lossless) with PCM audio in a .mov, and
<out>.marks.json with each segment's place in the edit. Then the length is measured with ffprobe
and compared with the plan: OFF when it is more than one frame away.
Engine ffmpeg (default): one ffmpeg run, Python 3 standard library. Engine moviepy: the same
edit through MoviePy 2 (pip install moviepy), for a pipeline that is already in Python.
Paths in the job are relative to the job file. Refuses an --out that is one of the job's source
files. Exit 0 ok, 1 error, 3 length OFF.
"""
import argparse
import json
import os
import subprocess
import sys


def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height',
                        '-of', 'json', path], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    v = next(s for s in j['streams'] if s['codec_type'] == 'video')
    return {'duration': float(j['format']['duration']), 'w': v['width'], 'h': v['height'],
            'audio': any(s['codec_type'] == 'audio' for s in j['streams'])}


def plan(job, base):
    segs, t = [], 0.0
    for c in job['clips']:
        src = os.path.join(base, c['src'])
        info = probe(src)
        a = float(c.get('in', 0))
        b = float(c.get('out', info['duration']))
        segs.append({'id': str(c['id']), 'src': src, 'in': a, 'out': b, 'len': b - a, 'audio': info['audio'],
                     'start': round(t, 3), 'end': round(t + b - a, 3), 'w': info['w'], 'h': info['h'],
                     'gain': float(c.get('gain_db', 0))})
        t += b - a
    return segs, t


def run_ffmpeg(segs, W, H, fps, out, crf, preset, afade):
    cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y']
    for s in segs:
        cmd += ['-ss', f'{s["in"]:.3f}', '-t', f'{s["len"]:.3f}', '-i', s['src']]
    parts, labels = [], ''
    for i, s in enumerate(segs):
        parts.append(f'[{i}:v]setpts=PTS-STARTPTS,fps={fps},scale={W}:{H}:force_original_aspect_ratio=decrease,'
                     f'pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:black,setsar=1,format=yuv420p,trim=duration={s["len"]:.3f}[v{i}]')
        if s['audio']:
            a = f'[{i}:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,' \
                f'apad,atrim=duration={s["len"]:.3f}'
        else:
            a = f'anullsrc=r=48000:cl=stereo,atrim=duration={s["len"]:.3f}'
        if s['gain']:
            a += f',volume={s["gain"]:+.2f}dB'
        if afade > 0 and s['len'] > 4 * afade:
            a += f',afade=t=in:d={afade},afade=t=out:st={s["len"] - afade:.3f}:d={afade}'
        parts.append(a + f'[a{i}]')
        labels += f'[v{i}][a{i}]'
    parts.append(f'{labels}concat=n={len(segs)}:v=1:a=1[v][a]')
    cmd += ['-filter_complex', ';'.join(parts), '-map', '[v]', '-map', '[a]',
            '-c:v', 'libx264', '-crf', str(crf), '-preset', preset, '-pix_fmt', 'yuv420p',
            '-c:a', 'pcm_s16le', out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'error: ffmpeg failed: {r.stderr[-800:]}')


def run_moviepy(segs, W, H, fps, out, crf, preset, afade):
    try:
        import numpy as np  # installed with MoviePy
        from moviepy import AudioClip, CompositeVideoClip, VideoFileClip, concatenate_videoclips
        from moviepy.audio.fx import AudioFadeIn, AudioFadeOut
    except ImportError:
        sys.exit('error: MoviePy 2 is not installed (pip install moviepy), or use --engine ffmpeg')
    clips, opened = [], []
    for s in segs:
        src = VideoFileClip(s['src'])
        opened.append(src)
        c = src.subclipped(s['in'], s['out'])
        scale = min(W / c.w, H / c.h)
        c = c.resized((max(2, round(c.w * scale / 2) * 2), max(2, round(c.h * scale / 2) * 2)))
        c = CompositeVideoClip([c.with_position('center')], size=(W, H), bg_color=(0, 0, 0)).with_duration(s['len'])
        if s['audio'] and c.audio is not None:
            if s['gain']:
                c = c.with_volume_scaled(10 ** (s['gain'] / 20))
            if afade > 0 and s['len'] > 4 * afade:
                c = c.with_audio(c.audio.with_effects([AudioFadeIn(afade), AudioFadeOut(afade)]))
        else:
            c = c.with_audio(AudioClip(lambda t: np.zeros((len(t), 2)) if np.ndim(t) else np.zeros(2),
                                       duration=s['len'], fps=48000))
        clips.append(c)
    final = concatenate_videoclips(clips, method='chain')
    final.write_videofile(out, fps=fps, codec='libx264', audio_codec='pcm_s16le', audio_fps=48000,
                          preset=preset, ffmpeg_params=['-crf', str(crf), '-pix_fmt', 'yuv420p'], logger=None)
    for c in opened:
        c.close()


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip())
        return 0 if len(sys.argv) > 1 else 1
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('job')
    ap.add_argument('--out', required=True)
    ap.add_argument('--engine', choices=['ffmpeg', 'moviepy'], default='ffmpeg')
    ap.add_argument('--afade', type=float, default=0.01)
    ap.add_argument('--crf', type=int, default=16)
    ap.add_argument('--preset', default='medium')
    o = ap.parse_args()
    job = json.load(open(o.job, encoding='utf-8'))
    base = os.path.dirname(os.path.abspath(o.job))
    segs, total = plan(job, base)
    out_real = os.path.realpath(o.out)
    for s in segs:
        if os.path.realpath(s['src']) == out_real:
            sys.exit(f'error: --out {o.out} is the source of clip {s["id"]}; it would be overwritten. '
                     f'Write the master into work/ and never over a source file.')
    canvas = job.get('canvas') or {}
    W = int(canvas.get('width') or segs[0]['w'])
    H = int(canvas.get('height') or segs[0]['h'])
    fps = float(canvas.get('fps') or 30)
    if W % 2 or H % 2:
        sys.exit(f'error: canvas {W}x{H}: width and height must be even for 4:2:0 video')
    os.makedirs(os.path.dirname(os.path.abspath(o.out)), exist_ok=True)
    print(f'joining {len(segs)} segments, {total:.3f} s, canvas {W}x{H} at {fps:g} fps, engine {o.engine}')
    (run_moviepy if o.engine == 'moviepy' else run_ffmpeg)(segs, W, H, fps, o.out, o.crf, o.preset, o.afade)
    got = probe(o.out)['duration']
    marks = {'name': job.get('name'), 'fps': fps, 'canvas': [W, H], 'total': round(total, 3),
             'measured': round(got, 3), 'cuts': [s['start'] for s in segs[1:]],
             'segments': [{k: s[k] for k in ('id', 'in', 'out', 'start', 'end')} | {'src': os.path.relpath(s['src'], base)}
                          for s in segs]}
    json.dump(marks, open(o.out + '.marks.json', 'w', encoding='utf-8'), indent=2)
    for s in segs:
        g = f'  gain {s["gain"]:+.1f} dB' if s['gain'] else ''
        print(f'  {s["id"]:>6}  {os.path.basename(s["src"])}  {s["in"]:.3f}-{s["out"]:.3f}  ->  edit {s["start"]:.3f}-{s["end"]:.3f}{g}')
    off = abs(got - total) > 1.0 / fps + 1e-3
    print(f'{o.out}: {got:.3f} s (plan {total:.3f} s) {"OFF" if off else "ok"}; marks -> {o.out}.marks.json')
    return 3 if off else 0


if __name__ == '__main__':
    sys.exit(main())
