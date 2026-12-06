#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""check-lottie.py: check a Lottie JSON or a .lottie file without a browser.

Works on files built by build.py and on files the hirer supplies (for example exported from a
design tool). It reads the file only; it never changes it.

Checks: the required fields of the format, keyframe order, frame rate and length (against the spec
when given), file size against the budget, features that cost speed or fail in some players
(expressions, masks, mattes, effects, images, text, 3D layers), anything that would load from the
network (external image or font URLs), colours not in the spec's tokens, slots and themes, and
opacity that flashes more than three times a second.

Standard library only. Exit codes: 0 no FAIL (WARN lines are advice), 3 a FAIL line, 2 unreadable.
"""

import argparse
import gzip
import json
import re
import sys
import zipfile

LAYER_TYPES = {0: "precomp", 1: "solid", 2: "image", 3: "null", 4: "shape", 5: "text"}
COMMON_FPS = {24, 25, 30, 48, 50, 60}


class Report:
    def __init__(self):
        self.lines, self.fails = [], 0

    def __call__(self, level, msg):
        self.lines.append(f"{level} {msg}")
        if level == "FAIL":
            self.fails += 1
        print(f"{level} {msg}")


def walk(node, path=""):
    """Yield (path, dict) for every object in the tree."""
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            yield from walk(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")


def to_hex(c):
    try:
        r, g, b = (max(0, min(255, round(float(v) * 255))) for v in c[:3])
    except (TypeError, ValueError):
        return None
    return f"#{r:02X}{g:02X}{b:02X}"


def flashes(keys, fps):
    """Count direction reversals of an animated scalar per second, the worst one-second window."""
    pts = [(k.get("t", 0), (k.get("s") or [0])[0]) for k in keys if isinstance(k, dict) and "s" in k]
    turns = []
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1][1], pts[i][1], pts[i + 1][1]
        if (b - a) * (c - b) < 0 and abs(b - a) >= 20 and abs(c - b) >= 20:
            turns.append(pts[i][0])
    worst = 0
    for t in turns:
        worst = max(worst, sum(1 for u in turns if t <= u < t + fps))
    return worst / 2  # two turns make one flash


def check_animation(anim, label, rep, spec, tokens):
    for key in ("w", "h", "fr", "ip", "op", "layers"):
        if key not in anim:
            rep("FAIL", f"{label}: no {key!r}: not a Lottie animation")
            return
    fr, ip, op = anim["fr"], anim["ip"], anim["op"]
    frames = op - ip
    rep("ok", f"{label}: {anim['w']}x{anim['h']}, {fr} fps, frames {ip}..{op} ({frames / fr:.3f} s), "
              f"{len(anim['layers'])} layers")
    if fr > 60:
        rep("WARN", f"{label}: {fr} fps is above 60; screens rarely show more, the file is bigger for nothing")
    elif fr not in COMMON_FPS:
        rep("WARN", f"{label}: {fr} fps is unusual (common: {sorted(COMMON_FPS)})")
    if spec:
        if spec.get("fps") and spec["fps"] != fr:
            rep("FAIL", f"{label}: {fr} fps, the spec says {spec['fps']}")
        if spec.get("duration_ms") and abs(frames / fr * 1000 - spec["duration_ms"]) > 1000 / fr:
            rep("FAIL", f"{label}: {frames / fr * 1000:.0f} ms, the spec says {spec['duration_ms']} ms")
        cw, ch = (spec.get("canvas") or {}).get("width"), (spec.get("canvas") or {}).get("height")
        if cw and (cw, ch) != (anim["w"], anim["h"]):
            rep("FAIL", f"{label}: canvas {anim['w']}x{anim['h']}, the spec says {cw}x{ch}")

    meta = anim.get("meta")
    if meta is not None:
        if not isinstance(meta, dict):
            rep("FAIL", f"{label}: 'meta' must be an object")
        else:
            if "k" in meta and not isinstance(meta["k"], list):
                rep("FAIL", f"{label}: meta.k (keywords) must be a list of strings")
            if "custom" in meta and not isinstance(meta["custom"], dict):
                rep("FAIL", f"{label}: meta.custom must be an object")

    kinds = {}
    for layer in anim["layers"]:
        t = LAYER_TYPES.get(layer.get("ty"), f"type {layer.get('ty')}")
        kinds[t] = kinds.get(t, 0) + 1
        for need in ("ty", "ip", "op"):
            if need not in layer:
                rep("FAIL", f"{label}: layer {layer.get('nm', '?')} has no {need!r}")
        if layer.get("ty") not in LAYER_TYPES:
            rep("WARN", f"{label}: layer {layer.get('nm', '?')} has an unknown type {layer.get('ty')}; players skip it")
        elif layer.get("ty") != 3 and "ks" not in layer:
            rep("FAIL", f"{label}: layer {layer.get('nm', '?')} has no transform 'ks'")
    rep("ok", f"{label}: layers by type: " + ", ".join(f"{v} {k}" for k, v in sorted(kinds.items())))

    feats = {"expressions": 0, "masks": 0, "mattes": 0, "effects": 0, "3d layers": 0}
    colours, keyframes, vertices, bad_order = set(), 0, 0, []
    sids = set()
    worst_flash = 0.0
    for path, obj in walk(anim):
        if path.startswith((".meta", ".markers")):
            continue
        if isinstance(obj.get("x"), str) and "k" in obj:
            feats["expressions"] += 1
        if obj.get("masksProperties"):
            feats["masks"] += 1
        if obj.get("tt"):
            feats["mattes"] += 1
        if obj.get("ef"):
            feats["effects"] += 1
        if obj.get("ddd") == 1 and "ks" in obj:
            feats["3d layers"] += 1
        if "sid" in obj:
            sids.add(obj["sid"])
        if obj.get("ty") in ("fl", "st") and isinstance(obj.get("c"), dict):
            c = obj["c"]
            if c.get("a") == 0 and isinstance(c.get("k"), list):
                hx = to_hex(c["k"])
                if hx:
                    colours.add(hx)
            elif c.get("a") == 1:
                for k in c.get("k", []):
                    if isinstance(k, dict) and k.get("s"):
                        hx = to_hex(k["s"])
                        if hx:
                            colours.add(hx)
        if "a" in obj and "k" in obj and obj.get("a") not in (0, 1):
            rep("FAIL", f"{label}: property at {path} has 'a' = {obj.get('a')!r}; it must be 0 (static) or 1 (animated)")
        if obj.get("a") == 1 and isinstance(obj.get("k"), list):
            ts = [k.get("t") for k in obj["k"] if isinstance(k, dict)]
            keyframes += len(ts)
            if any(t is None for t in ts):
                rep("FAIL", f"{label}: keyframe without 't' at {path}")
            elif ts != sorted(ts):
                bad_order.append(path)
            if path.endswith(".o") or path.endswith(".ks.o"):
                worst_flash = max(worst_flash, flashes(obj["k"], fr))
        if isinstance(obj.get("v"), list) and isinstance(obj.get("i"), list) and isinstance(obj.get("o"), list):
            vertices += len(obj["v"])
    for p in bad_order[:5]:
        rep("FAIL", f"{label}: keyframes out of time order at {p}")
    used = [f"{v} {k}" for k, v in feats.items() if v]
    if used:
        rep("WARN", f"{label}: uses {', '.join(used)}: costlier to play; test in the target player")
        if feats["expressions"]:
            rep("WARN", f"{label}: expressions need the full lottie-web build (lottie_light has none) and may not "
                        "play in other players")
    else:
        rep("ok", f"{label}: no expressions, masks, mattes, effects or 3D layers")
    rep("ok", f"{label}: {keyframes} keyframes, {vertices} path vertices")

    for a in anim.get("assets", []) or []:
        if "layers" in a:
            continue
        src = f"{a.get('u', '')}{a.get('p', '')}"
        if a.get("e") == 1 and not str(a.get("p", "")).startswith("data:"):
            rep("FAIL", f"{label}: image {a.get('id')} is marked embedded but is not a data: URL")
        elif a.get("e") == 1 or str(a.get("p", "")).startswith("data:"):
            rep("WARN", f"{label}: embedded image {a.get('id')} ({len(str(a.get('p', ''))) // 1024} KB as text): "
                        "a raster picture does not scale and makes the file heavy; use vector shapes where you can")
        elif re.match(r"^[a-z]+://", src):
            rep("FAIL", f"{label}: image {a.get('id')} loads from the network ({src[:80]}); embed it or ship it with the app")
        else:
            rep("WARN", f"{label}: image {a.get('id')} is a separate file ({src[:80]}); ship it next to the animation")
    for f in ((anim.get("fonts") or {}).get("list") or []):
        if re.match(r"^[a-z]+://", str(f.get("fPath", ""))):
            rep("FAIL", f"{label}: font {f.get('fName')} loads from the network ({str(f.get('fPath'))[:80]})")
    if kinds.get("text"):
        rep("WARN", f"{label}: text layers: words inside an animation are not translated and screen readers do not "
                    "read them; keep words in the page where you can")

    slots = set((anim.get("slots") or {}).keys())
    missing = sids - slots
    if missing:
        rep("WARN", f"{label}: properties name slots that are not defined: {', '.join(sorted(missing))}")
    if slots:
        rep("ok", f"{label}: slots {', '.join(sorted(slots))}")
    if tokens:
        allowed = {to_hex(v) for v in tokens.values()}
        off = sorted(c for c in colours if c not in allowed)
        if off:
            rep("WARN", f"{label}: colours not in the spec's tokens: {', '.join(off)}")
        else:
            rep("ok", f"{label}: every colour is a token ({', '.join(sorted(colours))})")
    else:
        rep("ok", f"{label}: colours {', '.join(sorted(colours)) or 'none'}")
    if worst_flash > 3:
        rep("FAIL", f"{label}: opacity flashes about {worst_flash:g} times in one second; keep it at three or fewer")


def hex_rgba(v):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(v).strip()[:7])
    return [int(m.group(1)[i:i + 2], 16) / 255 for i in (0, 2, 4)] if m else [0, 0, 0]


def main():
    ap = argparse.ArgumentParser(description="Check a Lottie JSON or .lottie file (read only).")
    ap.add_argument("file", help="a .json Lottie animation or a .lottie archive")
    ap.add_argument("--spec", help="the motion spec: frame rate, length, canvas, budgets and colour tokens")
    ap.add_argument("--budget-json-kb", type=float, help="size budget for the JSON (overrides the spec)")
    ap.add_argument("--budget-lottie-kb", type=float, help="size budget for the .lottie (overrides the spec)")
    a = ap.parse_args()
    rep = Report()
    spec = None
    if a.spec:
        try:
            spec = json.load(open(a.spec, encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"error: cannot read spec: {e}", file=sys.stderr)
            return 2
    budget = (spec or {}).get("budget") or {}
    bj = a.budget_json_kb or budget.get("json_kb")
    bl = a.budget_lottie_kb or budget.get("lottie_kb")
    tokens = {k: hex_rgba(v) for k, v in ((spec or {}).get("tokens") or {}).items()}

    try:
        raw = open(a.file, "rb").read()
    except OSError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if raw[:2] == b"PK":
        try:
            z = zipfile.ZipFile(a.file)
            names = z.namelist()
            manifest = json.loads(z.read("manifest.json"))
        except (zipfile.BadZipFile, KeyError, json.JSONDecodeError) as e:
            print(f"error: not a readable .lottie: {e}", file=sys.stderr)
            return 2
        rep("ok", f".lottie {len(raw)} B, manifest version {manifest.get('version', '1 (no version)')}, "
                  f"{len(names)} entries")
        if bl:
            rep("FAIL" if len(raw) / 1024 > bl else "ok", f".lottie {len(raw) / 1024:.1f} KB, budget {bl} KB")
        anims = manifest.get("animations") or []
        if not anims:
            rep("FAIL", ".lottie manifest lists no animations")
        for an in anims:
            aid = an.get("id")
            path = next((p for p in (f"a/{aid}.json", f"animations/{aid}.json") if p in names), None)
            if not path:
                rep("FAIL", f".lottie: animation {aid} has no a/{aid}.json")
                continue
            check_animation(json.loads(z.read(path)), f"{path}", rep, spec, tokens)
        for th in manifest.get("themes") or []:
            tp = f"t/{th.get('id')}.json"
            if tp not in names:
                rep("FAIL", f".lottie: theme {th.get('id')} has no {tp}")
                continue
            rules = json.loads(z.read(tp)).get("rules")
            if not isinstance(rules, list):
                rep("FAIL", f"{tp}: no 'rules' list")
            else:
                rep("ok", f"theme {th.get('id')}: {len(rules)} rule(s) for {', '.join(r.get('id', '?') for r in rules)}")
        for n in names:
            if n.startswith(("i/", "images/", "f/", "u/")):
                rep("WARN", f".lottie carries an asset {n}: check its licence and size")
    else:
        try:
            anim = json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"error: not JSON: {e}", file=sys.stderr)
            return 2
        size_kb = len(raw) / 1024
        gz = len(gzip.compress(raw, 9)) / 1024
        rep("ok", f"JSON {size_kb:.1f} KB ({gz:.1f} KB gzipped, as most servers send it)")
        if bj:
            rep("FAIL" if size_kb > bj else "ok", f"JSON {size_kb:.1f} KB, budget {bj} KB")
        check_animation(anim, "animation", rep, spec, tokens)
    print("result: " + ("FAIL" if rep.fails else "ok") + f" ({rep.fails} FAIL)")
    return 3 if rep.fails else 0


if __name__ == "__main__":
    sys.exit(main())
