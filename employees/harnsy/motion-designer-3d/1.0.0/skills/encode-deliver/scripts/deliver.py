#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""deliver.py: check a folder of rendered frames, then encode them into web video files with a
poster and a contact sheet, within the size targets written before encoding.

usage:
  python3 deliver.py --frames frames/ --fps 30 --out out/ --name mark-reveal \\
      --formats mp4,webm --max-mb mp4=4,webm=3 --poster-t 5.0

Frames are frame-00001.png, frame-00002.png ... (as three-scene's capture.mjs and
blender-render's render.py write them). Steps:
  1. frame check: numbering has no gaps, every frame has the same size (even width and height),
     flat frames (one colour: a failed render) and runs of identical frames are listed;
  2. encode: MP4 (H.264, yuv420p, fast start) and WebM (VP9); a file over its target is encoded
     again in two passes at the bitrate the target allows;
  3. poster (JPEG) at --poster-t, contact sheet (JPEG grid at most 800 px wide);
  4. ffprobe every output: codec, size in pixels, frame rate, frame count, duration, bytes.
Writes <out>/deliver.json. Exit 1 when a check fails or a target cannot be met.
Python 3.8+, standard library, ffmpeg and ffprobe on PATH.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys

FRAME = re.compile(r"^frame-(\d{5})\.png$")


def run(cmd, quiet=True):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        raise SystemExit(f"error: {' '.join(cmd[:3])} ... failed:\n{p.stderr[-2000:]}")
    return p.stdout if quiet else p.stdout + p.stderr


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def check_frames(folder, fps):
    names = sorted(n for n in os.listdir(folder) if FRAME.match(n))
    problems, notes = [], []
    if not names:
        return [], ["no frame-00001.png ... files in the folder"], notes
    nums = [int(FRAME.match(n).group(1)) for n in names]
    gaps = sorted(set(range(nums[0], nums[-1] + 1)) - set(nums))
    if gaps:
        problems.append(f"missing frames: {gaps[:20]}{' ...' if len(gaps) > 20 else ''}")
    sizes = {}
    hashes = []
    for n in names:
        sz = png_size(os.path.join(folder, n))
        sizes.setdefault(sz, []).append(n)
        with open(os.path.join(folder, n), "rb") as fh:
            hashes.append(hashlib.sha256(fh.read()).hexdigest())
    if None in sizes:
        problems.append(f"not PNG: {sizes[None][:5]}")
    if len(sizes) > 1:
        problems.append(f"frames differ in size: {', '.join(f'{k[0]}x{k[1]} ({len(v)})' for k, v in sizes.items() if k)}")
    w, h = next(iter(sizes))
    if w % 2 or h % 2:
        problems.append(f"{w}x{h}: H.264 with yuv420p needs even width and height")
    # flat frames: luma range under 3 levels means one colour, usually a render that failed
    out = run(["ffmpeg", "-v", "error", "-framerate", str(fps), "-start_number", str(nums[0]),
               "-i", os.path.join(folder, "frame-%05d.png"),
               "-vf", "signalstats,metadata=print:file=-", "-f", "null", "-"])
    ymin = [float(x) for x in re.findall(r"lavfi\.signalstats\.YMIN=([\d.]+)", out)]
    ymax = [float(x) for x in re.findall(r"lavfi\.signalstats\.YMAX=([\d.]+)", out)]
    flat = [nums[i] for i, (a, b) in enumerate(zip(ymin, ymax)) if b - a < 3]
    if flat:
        msg = f"flat (one-colour) frames: {flat[:20]}{' ...' if len(flat) > 20 else ''}"
        (problems if len(flat) > max(1, len(names) // 10) else notes).append(msg)
    runs, i = [], 0
    while i < len(hashes):
        j = i
        while j + 1 < len(hashes) and hashes[j + 1] == hashes[i]:
            j += 1
        if j - i + 1 >= 2:
            runs.append(f"{nums[i]}-{nums[j]}")
        i = j + 1
    if runs:
        notes.append(f"identical frames (holds, or a frozen render): {', '.join(runs[:10])}")
    return names, problems, notes, (w, h), nums[0]


def probe(path):
    out = run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
               "stream=codec_name,width,height,r_frame_rate,nb_read_frames,pix_fmt:format=duration,size",
               "-of", "json", path])
    d = json.loads(out)
    s, f = d["streams"][0], d["format"]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return {"file": os.path.basename(path), "codec": s["codec_name"], "pix_fmt": s.get("pix_fmt"),
            "width": s["width"], "height": s["height"], "fps": round(num / den, 3),
            "frames": int(s.get("nb_read_frames", 0)), "duration": round(float(f["duration"]), 3),
            "bytes": int(f["size"])}


def encode(fmt, src, start, fps, out, crf, threads, bitrate=None, scale=None):
    base = ["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-start_number", str(start), "-i", src]
    vf = ["-vf", f"scale={scale}:-2:flags=lanczos"] if scale else []
    if fmt == "mp4":
        codec = ["-c:v", "libx264", "-preset", "slow", "-pix_fmt", "yuv420p", "-profile:v", "high",
                 "-threads", str(threads), "-movflags", "+faststart", "-an"]
        if bitrate is None:
            run(base + vf + codec + ["-crf", str(crf), out])
        else:
            log = out + ".pass"
            run(base + vf + codec + ["-b:v", f"{bitrate}k", "-pass", "1", "-passlogfile", log, "-f", "mp4", os.devnull])
            run(base + vf + codec + ["-b:v", f"{bitrate}k", "-pass", "2", "-passlogfile", log, out])
            for f in os.listdir(os.path.dirname(out) or "."):
                if f.startswith(os.path.basename(log)):
                    os.remove(os.path.join(os.path.dirname(out) or ".", f))
    else:
        codec = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p", "-row-mt", "1", "-deadline", "good",
                 "-cpu-used", "2", "-threads", str(threads), "-an"]
        if bitrate is None:
            run(base + vf + codec + ["-crf", str(crf + 12), "-b:v", "0", out])
        else:
            log = out + ".pass"
            run(base + vf + codec + ["-b:v", f"{bitrate}k", "-pass", "1", "-passlogfile", log, "-f", "webm", os.devnull])
            run(base + vf + codec + ["-b:v", f"{bitrate}k", "-pass", "2", "-passlogfile", log, out])
            for f in os.listdir(os.path.dirname(out) or "."):
                if f.startswith(os.path.basename(log)):
                    os.remove(os.path.join(os.path.dirname(out) or ".", f))


def main():
    ap = argparse.ArgumentParser(description="Check rendered frames and encode web files with a poster.")
    ap.add_argument("--frames", required=True, help="folder with frame-00001.png ...")
    ap.add_argument("--fps", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", required=True, help="base name of the output files")
    ap.add_argument("--formats", default="mp4,webm")
    ap.add_argument("--max-mb", default="", help="size targets, e.g. mp4=4,webm=3 (megabytes, 1 MB = 1,000,000 bytes)")
    ap.add_argument("--crf", type=int, default=20, help="H.264 CRF; VP9 uses this + 12")
    ap.add_argument("--scale", type=int, help="output width in pixels (height follows), e.g. 960")
    ap.add_argument("--poster-t", type=float, default=0.0, help="poster time in seconds")
    ap.add_argument("--sheet", type=int, default=12, help="frames in the contact sheet")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()

    res = check_frames(a.frames, a.fps)
    if len(res) == 3:
        print(f"error: {res[1][0]}")
        return 1
    names, problems, notes, (w, h), start = res
    for n in notes:
        print(f"note: {n}")
    for p in problems:
        print(f"error: {p}")
    if problems:
        return 1
    count = len(names)
    print(f"frames ok: {count} frames {w}x{h}, {count / a.fps:.2f} s at {a.fps} fps")

    os.makedirs(a.out, exist_ok=True)
    src = os.path.join(a.frames, "frame-%05d.png")
    targets = {k: float(v) for k, v in (x.split("=") for x in a.max_mb.split(",") if x)}
    outputs, failed = [], False
    for fmt in [x for x in a.formats.split(",") if x]:
        if fmt not in ("mp4", "webm"):
            print(f"error: unknown format {fmt}")
            return 1
        out = os.path.join(a.out, f"{a.name}.{fmt}")
        encode(fmt, src, start, a.fps, out, a.crf, a.threads, scale=a.scale)
        info = probe(out)
        limit = targets.get(fmt)
        if limit and info["bytes"] > limit * 1e6:
            kbps = int(limit * 1e6 * 8 / (count / a.fps) / 1000 * 0.95)
            print(f"note: {info['file']} is {info['bytes'] / 1e6:.2f} MB, over {limit} MB: two passes at {kbps} kbit/s")
            encode(fmt, src, start, a.fps, out, a.crf, a.threads, bitrate=kbps, scale=a.scale)
            info = probe(out)
        info["target_mb"] = limit
        ok = (not limit or info["bytes"] <= limit * 1e6) and info["frames"] == count \
            and abs(info["duration"] - count / a.fps) <= 1.5 / a.fps
        info["ok"] = ok
        failed |= not ok
        outputs.append(info)
        print(f"{'ok' if ok else 'FAILED'}: {info['file']} {info['codec']} {info['width']}x{info['height']} "
              f"{info['fps']} fps, {info['frames']} frames, {info['duration']} s, {info['bytes'] / 1e6:.2f} MB"
              + (f" (target {limit} MB)" if limit else ""))

    pidx = min(count - 1, max(0, int(round(a.poster_t * a.fps))))
    poster = os.path.join(a.out, f"{a.name}-poster.jpg")
    vf = f"scale={a.scale}:-2:flags=lanczos" if a.scale else "null"
    run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(a.frames, names[pidx]), "-vf", vf, "-q:v", "3", poster])
    step = max(1, count // a.sheet)
    cols = 4
    rows = -(-min(a.sheet, -(-count // step)) // cols)
    tile_w = 800 // cols
    sheet = os.path.join(a.out, f"{a.name}-sheet.jpg")
    run(["ffmpeg", "-v", "error", "-y", "-framerate", str(a.fps), "-start_number", str(start), "-i", src, "-vf",
         f"select='not(mod(n\\,{step}))',scale={tile_w}:-2,tile={cols}x{rows}", "-frames:v", "1", "-q:v", "7", sheet])
    report = {"frames": count, "width": w, "height": h, "fps": a.fps, "duration": round(count / a.fps, 3),
              "notes": notes, "outputs": outputs,
              "poster": {"file": os.path.basename(poster), "frame": pidx + 1, "bytes": os.path.getsize(poster)},
              "sheet": {"file": os.path.basename(sheet), "every": step, "bytes": os.path.getsize(sheet)}}
    with open(os.path.join(a.out, "deliver.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(f"poster: {os.path.basename(poster)} (frame {pidx + 1}); sheet: {os.path.basename(sheet)} (every {step}th frame)")
    print("FAILED: see the lines above" if failed else f"ok: {len(outputs)} file(s) in {a.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
