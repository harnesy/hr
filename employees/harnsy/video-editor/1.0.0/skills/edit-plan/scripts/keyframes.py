#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Say whether a cut can be a stream copy or needs a re-encode, from the source's keyframes.

usage: python3 keyframes.py <source> [--at T ...] [--job job.json] [--engine auto|pyav|ffprobe]

A stream copy (no re-encode) starts a segment on the keyframe at or before the cut, so it is
frame-accurate only when an "in" point sits on a keyframe. For every time given (--at, or every
clip "in" of this source in --job), prints the keyframe at or before it, the gap, and
"copy ok" (gap under half a frame) or "re-encode". Also prints the keyframe count and the
largest keyframe interval.
Engine: PyAV (pip install av) reads packet flags without decoding; without PyAV, ffprobe does
the same more slowly. Python 3; needs ffprobe or PyAV. Exit 0 always on a readable file.
"""
import argparse
import bisect
import json
import os
import subprocess
import sys


def keyframes_pyav(path):
    import av  # optional dependency
    with av.open(path) as c:
        s = c.streams.video[0]
        rate = float(s.average_rate or s.guessed_rate or 30)
        times = [float(p.pts * p.time_base) for p in c.demux(s) if p.is_keyframe and p.pts is not None]
    return sorted(times), rate


def keyframes_ffprobe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'packet=pts_time,flags:stream=avg_frame_rate', '-of', 'json', path],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    n, d = (j.get('streams') or [{}])[0].get('avg_frame_rate', '30/1').split('/')
    rate = float(n) / float(d or 1) if float(d or 0) else 30.0
    times = [float(p['pts_time']) for p in j.get('packets', []) if 'K' in p.get('flags', '') and 'pts_time' in p]
    return sorted(times), rate


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip())
        return 0 if len(sys.argv) > 1 else 1
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('source')
    ap.add_argument('--at', type=float, nargs='*', default=[])
    ap.add_argument('--job')
    ap.add_argument('--engine', choices=['auto', 'pyav', 'ffprobe'], default='auto')
    o = ap.parse_args()
    if not os.path.exists(o.source):
        print(f'error: no such file {o.source}', file=sys.stderr)
        return 1
    at = list(o.at)
    if o.job:
        job = json.load(open(o.job, encoding='utf-8'))
        base = os.path.dirname(os.path.abspath(o.job))
        me = os.path.abspath(o.source)
        at += [c.get('in', 0) for c in job.get('clips', []) if os.path.abspath(os.path.join(base, c['src'])) == me]
    engine = o.engine
    if engine in ('auto', 'pyav'):
        try:
            kf, rate = keyframes_pyav(o.source)
            engine = 'pyav'
        except ImportError:
            if engine == 'pyav':
                print('error: PyAV is not installed (pip install av)', file=sys.stderr)
                return 1
            engine = 'ffprobe'
    if engine == 'ffprobe':
        kf, rate = keyframes_ffprobe(o.source)
    gaps = [b - a for a, b in zip(kf, kf[1:])]
    print(f'{o.source}: {len(kf)} keyframes, {rate:.3f} fps, largest interval {max(gaps) if gaps else 0:.2f} s (engine {engine})')
    half = 0.5 / rate
    for t in at:
        i = bisect.bisect_right(kf, t + 1e-6) - 1
        k = kf[i] if i >= 0 else 0.0
        gap = t - k
        verdict = 'copy ok' if gap < half else 're-encode'
        print(f'  cut at {t:8.3f} s: keyframe {k:8.3f} s, gap {gap:6.3f} s -> {verdict}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
