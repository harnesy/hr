#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""plan.py: check a 3D shot file (shot/v1 JSON) and bake it into a per-frame track.

The shot file is the contract between the owner and both renderers (three-scene and
blender-render). This script is the only place where keys are interpolated: it writes
track.json with one entry per frame, and both renderers read those numbers as they are,
so the browser render and the Blender render move the same way, frame for frame.

usage:
  python3 plan.py shot.json                      check only
  python3 plan.py shot.json --bake track.json    check, then write the per-frame track
  python3 plan.py shot.json --table 0.5          print the motion every 0.5 s (for the storyboard)
  python3 plan.py shot.json --require-approval   also refuse a shot file without the owner's OK

Exit 0 and a line starting with "ok:" when the file passes; exit 1 with "error:" lines otherwise.
Python 3.8+, standard library only.
"""
import argparse
import json
import math
import os
import re
import sys

EASES = {
    "linear": lambda x: x,
    "hold": lambda x: 0.0 if x < 1.0 else 1.0,
    "inQuad": lambda x: x * x,
    "outQuad": lambda x: 1 - (1 - x) * (1 - x),
    "inOutQuad": lambda x: 2 * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 2 / 2,
    "inCubic": lambda x: x ** 3,
    "outCubic": lambda x: 1 - (1 - x) ** 3,
    "inOutCubic": lambda x: 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2,
    "inSine": lambda x: 1 - math.cos(x * math.pi / 2),
    "outSine": lambda x: math.sin(x * math.pi / 2),
    "inOutSine": lambda x: -(math.cos(math.pi * x) - 1) / 2,
}
SUBJECT_KINDS = ("svg", "gltf", "primitives")
SHAPES = ("box", "cylinder", "sphere", "torus", "cone")
ENV_KINDS = ("none", "room", "hdri")
LIGHT_TYPES = ("directional", "point", "spot", "ambient")
TONE = ("aces", "agx", "neutral", "none")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

errors, warnings = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def is_vec3(v):
    return isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v)


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check_keys(where, keys, duration, channels):
    """keys: list of {t, ease?, <channel>: value}. channels: name -> 'vec3' | 'num'."""
    if not isinstance(keys, list) or not keys:
        err(f"{where}.keys: a non-empty list is needed")
        return
    last = -1.0
    for i, k in enumerate(keys):
        w = f"{where}.keys[{i}]"
        if not isinstance(k, dict) or not num(k.get("t")):
            err(f"{w}: needs a number t (seconds)")
            continue
        if k["t"] < 0 or k["t"] > duration + 1e-9:
            err(f"{w}: t={k['t']} is outside 0..{duration}")
        if k["t"] <= last:
            err(f"{w}: t must grow from key to key")
        last = k["t"]
        ease = k.get("ease", "linear")
        if ease not in EASES:
            err(f"{w}: unknown ease {ease!r}; one of {', '.join(EASES)}")
        known = set(channels) | {"t", "ease"}
        for key in k:
            if key not in known:
                err(f"{w}: unknown field {key!r}; this track takes {', '.join(sorted(channels))}")
        for ch, kind in channels.items():
            if ch in k:
                ok = is_vec3(k[ch]) if kind == "vec3" else num(k[ch])
                if not ok:
                    err(f"{w}.{ch}: expected {'[x, y, z]' if kind == 'vec3' else 'a number'}")
    for ch in channels:
        if ch in keys[0] or not any(ch in k for k in keys):
            continue
        warn(f"{where}: {ch} first appears after t=0; it holds that first value until then")


def sample(keys, ch, t):
    """Value of channel ch at time t: hold before the first and after the last key that sets it;
    between two keys, ease of the later key."""
    pts = [k for k in keys if ch in k]
    if not pts:
        return None
    if t <= pts[0]["t"]:
        return pts[0][ch]
    for a, b in zip(pts, pts[1:]):
        if t <= b["t"]:
            span = b["t"] - a["t"]
            x = 0.0 if span <= 0 else (t - a["t"]) / span
            e = EASES.get(b.get("ease", "linear"), EASES["linear"])(min(max(x, 0.0), 1.0))
            if isinstance(a[ch], list):
                return [round(p + (q - p) * e, 6) for p, q in zip(a[ch], b[ch])]
            return round(a[ch] + (b[ch] - a[ch]) * e, 6)
    return pts[-1][ch]


def check(shot, base, need_files, need_ok):
    if shot.get("schema") != "shot/v1":
        err('schema: must be "shot/v1"')
    if not isinstance(shot.get("id"), str) or not re.match(r"^[a-z0-9][a-z0-9-]{0,63}$", shot.get("id", "")):
        err("id: lowercase letters, digits and -, e.g. mark-reveal")
    if not isinstance(shot.get("version"), int) or shot.get("version", 0) < 1:
        err("version: a whole number from 1; a change after approval is a new version")
    appr = shot.get("approved") or {}
    if not (appr.get("by") and appr.get("date")):
        (err if need_ok else warn)("approved: no owner's OK recorded (by, date); render only a draft before it")

    f = shot.get("format") or {}
    w, h, fps, dur = f.get("width"), f.get("height"), f.get("fps"), f.get("duration")
    for name, v in (("width", w), ("height", h)):
        if not isinstance(v, int) or v < 64 or v > 7680:
            err(f"format.{name}: a whole number of pixels, 64..7680")
        elif v % 2:
            err(f"format.{name}: must be even (H.264 with yuv420p needs even sizes)")
    if fps not in (24, 25, 30, 50, 60):
        err("format.fps: one of 24, 25, 30, 50, 60 (a whole number, so frame times are exact)")
    if not num(dur) or dur <= 0 or dur > 120:
        err("format.duration: seconds, more than 0 and at most 120")
    if not isinstance(f.get("seed"), int):
        err("format.seed: a whole number; anything random in a scene draws from it")
    if errors:
        return
    if abs(dur * fps - round(dur * fps)) > 1e-6:
        err(f"format.duration: {dur} s at {fps} fps is not a whole number of frames")

    look = shot.get("look") or {}
    if not HEX.match(str(look.get("background", ""))):
        err("look.background: a colour like #0d1016")
    if look.get("tone_mapping", "aces") not in TONE:
        err(f"look.tone_mapping: one of {', '.join(TONE)}")
    floor = look.get("floor")
    if floor is not None and (not HEX.match(str(floor.get("color", ""))) or not num(floor.get("y", 0))):
        err("look.floor: {color: #rrggbb, y: number, shadow: true|false}")

    mats = shot.get("materials") or {}
    for name, m in mats.items():
        if not HEX.match(str(m.get("color", ""))):
            err(f"materials.{name}.color: a colour like #c9ced6")
        for p in ("metalness", "roughness"):
            if p in m and (not num(m[p]) or not 0 <= m[p] <= 1):
                err(f"materials.{name}.{p}: 0..1")

    def need_mat(where, name):
        if name not in mats:
            err(f"{where}: material {name!r} is not in materials")

    files = []
    s = shot.get("subject") or {}
    kind = s.get("kind")
    if kind not in SUBJECT_KINDS:
        err(f"subject.kind: one of {', '.join(SUBJECT_KINDS)}")
    elif kind in ("svg", "gltf"):
        if not s.get("file"):
            err(f"subject.file: the {kind} file the hirer supplied")
        else:
            files.append(("subject.file", s["file"]))
        if not num(s.get("size")) or s["size"] <= 0:
            err("subject.size: the subject's largest side in metres after fitting")
        if kind == "svg":
            need_mat("subject.material", s.get("material"))
            for fill, mname in (s.get("materials_by_fill") or {}).items():
                if not HEX.match(fill):
                    err(f"subject.materials_by_fill: {fill!r} is not a #rrggbb fill")
                need_mat(f"subject.materials_by_fill.{fill}", mname)
            if not num(s.get("depth")) or s["depth"] <= 0:
                err("subject.depth: extrusion depth in metres, after fitting")
    else:
        parts = s.get("parts")
        if not isinstance(parts, list) or not parts:
            err("subject.parts: a list of primitive parts")
        for i, p in enumerate(parts or []):
            w_ = f"subject.parts[{i}]"
            if p.get("shape") not in SHAPES:
                err(f"{w_}.shape: one of {', '.join(SHAPES)}")
            need_mat(f"{w_}.material", p.get("material"))
            for v in ("position", "rotation", "size"):
                if v in p and not is_vec3(p[v]):
                    err(f"{w_}.{v}: [x, y, z]")

    env = shot.get("environment") or {"kind": "none"}
    if env.get("kind") not in ENV_KINDS:
        err(f"environment.kind: one of {', '.join(ENV_KINDS)}")
    if env.get("kind") == "hdri":
        if not env.get("file"):
            err("environment.file: the .hdr file (a CC0 one, or one the hirer has the rights to)")
        else:
            files.append(("environment.file", env["file"]))

    for i, li in enumerate(shot.get("lights") or []):
        w_ = f"lights[{i}]"
        if li.get("type") not in LIGHT_TYPES:
            err(f"{w_}.type: one of {', '.join(LIGHT_TYPES)}")
        if not HEX.match(str(li.get("color", "#ffffff"))):
            err(f"{w_}.color: #rrggbb")
        if not num(li.get("intensity")):
            err(f"{w_}.intensity: a number")
        if li.get("type") != "ambient" and not is_vec3(li.get("position")) and "keys" not in li:
            err(f"{w_}.position: [x, y, z] or keys with position")
        if "keys" in li:
            check_keys(w_, li["keys"], dur, {"position": "vec3", "intensity": "num"})

    cam = shot.get("camera") or {}
    if not num(cam.get("fov")) or not 5 <= cam["fov"] <= 120:
        err("camera.fov: vertical field of view in degrees, 5..120")
    check_keys("camera", cam.get("keys"), dur, {"position": "vec3", "target": "vec3", "fov": "num"})
    for i, k in enumerate(cam.get("keys") or []):
        if is_vec3(k.get("position")) and is_vec3(k.get("target")) and k["position"] == k["target"]:
            err(f"camera.keys[{i}]: position and target are the same point")
    if cam.get("keys") and not ("position" in cam["keys"][0] and "target" in cam["keys"][0]):
        err("camera.keys[0]: needs both position and target")

    mo = shot.get("motion")
    if mo is not None:
        check_keys("motion", mo.get("keys"), dur,
                   {"position": "vec3", "rotation": "vec3", "scale": "num", "opacity": "num"})
        for i, k in enumerate(mo.get("keys") or []):
            if "opacity" in k and num(k["opacity"]) and not 0 <= k["opacity"] <= 1:
                err(f"motion.keys[{i}].opacity: 0..1")

    # assets: every file the render reads is listed with its licence, and is local
    listed = {}
    for i, a in enumerate(shot.get("assets") or []):
        if not a.get("file") or not str(a.get("licence", "")).strip():
            err(f"assets[{i}]: needs file and licence (e.g. CC0-1.0, or own work of the hirer)")
            continue
        listed[a["file"]] = a
    for where, fpath in files:
        if re.match(r"^[a-z]+://", fpath):
            err(f"{where}: {fpath} is a URL; download it once, record its licence, and use the local copy")
            continue
        if fpath not in listed:
            err(f"{where}: {fpath} is not in assets with its licence")
        if need_files and not os.path.isfile(os.path.join(base, fpath)):
            err(f"{where}: {fpath} not found next to the shot file")

    dnp = shot.get("does_not_promise")
    if not isinstance(dnp, list) or not dnp or not all(isinstance(x, str) and x.strip() for x in dnp):
        err("does_not_promise: list what the video does not show or promise (at least one line)")
    poster = shot.get("poster")
    if poster is not None and (not num(poster.get("t")) or not 0 <= poster["t"] < dur):
        err("poster.t: a time inside the video")


def bake(shot):
    f = shot["format"]
    fps, n = f["fps"], int(round(f["duration"] * f["fps"]))
    cam = shot["camera"]
    mo = (shot.get("motion") or {}).get("keys") or [{"t": 0}]
    lights = [li for li in shot.get("lights") or [] if "keys" in li]
    frames = []
    for i in range(n):
        t = i / fps
        fr = {
            "frame": i, "t": round(t, 6),
            "camera": {
                "position": sample(cam["keys"], "position", t),
                "target": sample(cam["keys"], "target", t),
                "fov": sample(cam["keys"], "fov", t) or cam["fov"],
            },
            "subject": {
                "position": sample(mo, "position", t) or [0, 0, 0],
                "rotation": sample(mo, "rotation", t) or [0, 0, 0],
                "scale": sample(mo, "scale", t) if sample(mo, "scale", t) is not None else 1.0,
                "opacity": sample(mo, "opacity", t) if sample(mo, "opacity", t) is not None else 1.0,
            },
            "lights": {},
        }
        for li in lights:
            fr["lights"][li.get("id", "")] = {
                "position": sample(li["keys"], "position", t) or li.get("position"),
                "intensity": sample(li["keys"], "intensity", t) if sample(li["keys"], "intensity", t) is not None
                else li["intensity"],
            }
        frames.append(fr)
    appr = shot.get("approved") or {}
    return {"schema": "track/v1", "shot": shot["id"], "version": shot["version"], "fps": fps,
            "approved": bool(appr.get("by") and appr.get("date")),
            "frames": n, "width": f["width"], "height": f["height"], "seed": f["seed"], "track": frames}


def main():
    ap = argparse.ArgumentParser(description="Check a shot/v1 file and bake its per-frame track.")
    ap.add_argument("shot")
    ap.add_argument("--bake", metavar="TRACK_JSON", help="write the per-frame track here")
    ap.add_argument("--table", metavar="SECONDS", type=float, help="print the motion every N seconds")
    ap.add_argument("--require-approval", action="store_true", help="refuse a shot without the owner's OK")
    ap.add_argument("--no-files", action="store_true", help="do not look for the asset files (planning only)")
    a = ap.parse_args()
    try:
        with open(a.shot, encoding="utf-8") as fh:
            shot = json.load(fh)
    except (OSError, ValueError) as e:
        print(f"error: {a.shot}: {e}")
        return 1
    check(shot, os.path.dirname(os.path.abspath(a.shot)), not a.no_files, a.require_approval)
    for w in warnings:
        print(f"warning: {w}")
    if errors:
        for e in errors:
            print(f"error: {e}")
        return 1
    tr = bake(shot)
    if a.table:
        step = max(1, int(round(a.table * tr["fps"])))
        print("   t   camera position        subject rotation       scale  opacity")
        for fr in tr["track"][::step] + [tr["track"][-1]]:
            c, s = fr["camera"], fr["subject"]
            print(f"{fr['t']:5.2f}  {fmt(c['position']):22} {fmt(s['rotation']):22} {s['scale']:5.2f}  {s['opacity']:4.2f}")
    if a.bake:
        with open(a.bake, "w", encoding="utf-8") as fh:
            json.dump(tr, fh, separators=(",", ":"))
    f = shot["format"]
    print(f"ok: {shot['id']} v{shot['version']}, {tr['frames']} frames at {f['fps']} fps, "
          f"{f['width']}x{f['height']}, seed {f['seed']}" + (f", track -> {a.bake}" if a.bake else "")
          + ("" if tr["approved"] else " (DRAFT: no owner's OK recorded)"))
    return 0


def fmt(v):
    return "[" + ", ".join(f"{x:.2f}" for x in v) + "]"


if __name__ == "__main__":
    sys.exit(main())
