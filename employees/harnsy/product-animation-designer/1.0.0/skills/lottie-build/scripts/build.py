#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""build.py: build a Lottie animation (JSON) and a dotLottie file (.lottie) from a motion spec.

The motion spec is the JSON file the motion-brief skill writes and the owner approves
(see ../../motion-brief/scripts/spec.example.json). Its "layers" list says what is drawn:
ellipses, rectangles, SVG path data, or elements taken from the hirer's own SVG file; and how
each layer moves: keyframes in milliseconds with an easing per segment.

Colour tokens become Lottie slots ("sid"), so a theme can swap them without a rebuild:
lottie-web 5.11+ reads "slots"; the .lottie file carries every theme of the spec in t/<id>.json.

Outputs (in --out, a folder of your own work, never next to the inputs):
  <name>.json          the Lottie animation
  <name>.lottie        the dotLottie archive (manifest.json, a/<name>.json, t/<theme>.json)
  <name>.themes.json   theme values per token, for lottie-web players (handoff skill)
  <name>.build.json    what was built: frames, sizes, tokens, warnings

Standard library only. Exit codes: 0 built, 2 bad input, 3 refused (not approved, would overwrite).
"""

import argparse
import gzip
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

GENERATOR = "lottie-build (harnsy product animation designer)"

# CSS easing keywords (CSS Easing Functions Level 1) as cubic-bezier control points.
EASINGS = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
    # Our working defaults, not from a standard:
    "snappy-out": (0.2, 0.0, 0.0, 1.0),
    "overshoot": (0.34, 1.56, 0.64, 1.0),
}

LINE_CAP = {"butt": 1, "round": 2, "square": 3}
LINE_JOIN = {"miter": 1, "round": 2, "bevel": 3}


class SpecError(Exception):
    pass


def r3(x):
    """Round for a compact file; keep ints as ints."""
    if isinstance(x, (list, tuple)):
        return [r3(v) for v in x]
    y = round(float(x), 3)
    return int(y) if y == int(y) else y


# ---------------------------------------------------------------- colours ----------------------------------------------

def hex_to_rgba(value):
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})([0-9a-fA-F]{2})?", str(value).strip())
    if not m:
        raise SpecError(f"bad colour {value!r}: use #RRGGBB or #RRGGBBAA")
    h = m.group(1)
    a = int(m.group(2), 16) / 255 if m.group(2) else 1.0
    return [round(int(h[i:i + 2], 16) / 255, 4) for i in (0, 2, 4)] + [round(a, 4)]


class Colours:
    def __init__(self, tokens):
        self.tokens = {k: hex_to_rgba(v) for k, v in (tokens or {}).items()}
        self.used = set()

    def resolve(self, ref):
        """A token name or a literal #hex. Returns (rgba, token or None)."""
        if isinstance(ref, str) and ref in self.tokens:
            self.used.add(ref)
            return self.tokens[ref], ref
        if isinstance(ref, str) and ref.startswith("#"):
            return hex_to_rgba(ref), None
        raise SpecError(f"colour {ref!r} is neither a token of the spec nor #RRGGBB")


# ---------------------------------------------------------------- SVG geometry -----------------------------------------

def _arc_to_cubics(x1, y1, rx, ry, phi_deg, large, sweep, x2, y2):
    """SVG elliptical arc (endpoint form) to a list of cubic segments (c1, c2, end)."""
    if (x1, y1) == (x2, y2):
        return []
    if rx == 0 or ry == 0:
        return [((x1, y1), (x2, y2), (x2, y2))]
    rx, ry = abs(rx), abs(ry)
    phi = math.radians(phi_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = (x1p ** 2) / (rx ** 2) + (y1p ** 2) / (ry ** 2)
    if lam > 1:
        s = math.sqrt(lam)
        rx, ry = rx * s, ry * s
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    coef = math.sqrt(max(0.0, num / den)) if den else 0.0
    if large == sweep:
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2

    def ang(ux, uy, vx, vy):
        a = math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)
        return a

    t1 = ang(1, 0, (x1p - cxp) / rx, (y1p - cyp) / ry)
    dt = ang((x1p - cxp) / rx, (y1p - cyp) / ry, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    n = max(1, int(math.ceil(abs(dt) / (math.pi / 2) - 1e-9)))
    step = dt / n
    k = 4 / 3 * math.tan(step / 4)
    out = []

    def pt(t):
        x, y = rx * math.cos(t), ry * math.sin(t)
        return cp * x - sp * y + cx, sp * x + cp * y + cy

    def d(t):
        x, y = -rx * math.sin(t), ry * math.cos(t)
        return cp * x - sp * y, sp * x + cp * y

    t = t1
    for _ in range(n):
        p0, p3 = pt(t), pt(t + step)
        d0, d3 = d(t), d(t + step)
        c1 = (p0[0] + k * d0[0], p0[1] + k * d0[1])
        c2 = (p3[0] - k * d3[0], p3[1] - k * d3[1])
        out.append((c1, c2, p3))
        t += step
    out[-1] = (out[-1][0], out[-1][1], (x2, y2))
    return out


_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def parse_path_d(d):
    """SVG path data to subpaths: list of {"start": (x, y), "segs": [(c1, c2, end)], "closed": bool}."""
    toks = _TOKEN.findall(d)
    i, cmd = 0, None
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    last_c2 = None   # last cubic control point (for S)
    last_q = None    # last quadratic control point (for T)
    subs = []
    sub = None

    def num():
        nonlocal i
        if i >= len(toks) or re.fullmatch(r"[A-Za-z]", toks[i]):
            raise SpecError(f"path data: number expected near token {i} of {d[:60]!r}")
        v = float(toks[i])
        i += 1
        return v

    def flag():
        nonlocal i
        t = toks[i]
        # flags may be packed ("a1 1 0 01 10 10"): take the first digit only
        if len(t) > 1 and t[0] in "01" and not t.startswith(("0.", "1.")):
            toks[i] = t[1:]
            return int(t[0])
        i += 1
        return int(float(t))

    def ensure_sub():
        nonlocal sub
        if sub is None:
            sub = {"start": cur, "segs": [], "closed": False}
            subs.append(sub)

    def line_to(p):
        nonlocal cur
        ensure_sub()
        sub["segs"].append((cur, p, p))
        cur = p

    while i < len(toks):
        if re.fullmatch(r"[A-Za-z]", toks[i]):
            cmd = toks[i]
            i += 1
        elif cmd is None:
            raise SpecError("path data must start with M")
        rel = cmd.islower()
        c = cmd.upper()
        ox, oy = (cur if rel else (0.0, 0.0))
        if c == "M":
            p = (num() + ox, num() + oy)
            cur = start = p
            sub = {"start": p, "segs": [], "closed": False}
            subs.append(sub)
            cmd = "l" if rel else "L"   # further pairs are line-to
            last_c2 = last_q = None
        elif c == "L":
            line_to((num() + ox, num() + oy))
            last_c2 = last_q = None
        elif c == "H":
            line_to((num() + (cur[0] if rel else 0.0), cur[1]))
            last_c2 = last_q = None
        elif c == "V":
            line_to((cur[0], num() + (cur[1] if rel else 0.0)))
            last_c2 = last_q = None
        elif c == "C":
            c1 = (num() + ox, num() + oy)
            c2 = (num() + ox, num() + oy)
            p = (num() + ox, num() + oy)
            ensure_sub()
            sub["segs"].append((c1, c2, p))
            cur, last_c2, last_q = p, c2, None
        elif c == "S":
            c1 = (2 * cur[0] - last_c2[0], 2 * cur[1] - last_c2[1]) if last_c2 else cur
            c2 = (num() + ox, num() + oy)
            p = (num() + ox, num() + oy)
            ensure_sub()
            sub["segs"].append((c1, c2, p))
            cur, last_c2, last_q = p, c2, None
        elif c in "QT":
            if c == "Q":
                q = (num() + ox, num() + oy)
            else:
                q = (2 * cur[0] - last_q[0], 2 * cur[1] - last_q[1]) if last_q else cur
            p = (num() + ox, num() + oy)
            c1 = (cur[0] + 2 / 3 * (q[0] - cur[0]), cur[1] + 2 / 3 * (q[1] - cur[1]))
            c2 = (p[0] + 2 / 3 * (q[0] - p[0]), p[1] + 2 / 3 * (q[1] - p[1]))
            ensure_sub()
            sub["segs"].append((c1, c2, p))
            cur, last_q, last_c2 = p, q, None
        elif c == "A":
            rx, ry, phi = num(), num(), num()
            large, sweep = flag(), flag()
            p = (num() + ox, num() + oy)
            ensure_sub()
            sub["segs"].extend(_arc_to_cubics(cur[0], cur[1], rx, ry, phi, large, sweep, p[0], p[1]))
            cur, last_c2, last_q = p, None, None
        elif c == "Z":
            if sub is not None:
                sub["closed"] = True
            cur = start
            sub = None
            last_c2 = last_q = None
        else:
            raise SpecError(f"path command {cmd!r} not supported")
    return [s for s in subs if s["segs"]]


def to_lottie_bezier(sub, mapper):
    """One subpath to Lottie's {"i", "o", "v", "c"}: tangents relative to their vertex."""
    pts = [mapper(sub["start"])]
    outs, ins = [[0, 0]], [[0, 0]]
    for c1, c2, end in sub["segs"]:
        c1, c2, end = mapper(c1), mapper(c2), mapper(end)
        prev = pts[-1]
        outs[-1] = [c1[0] - prev[0], c1[1] - prev[1]]
        pts.append(end)
        ins.append([c2[0] - end[0], c2[1] - end[1]])
        outs.append([0, 0])
    closed = sub["closed"]
    if closed and len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-6:
        ins[0] = ins[-1]
        pts.pop(); ins.pop(); outs.pop()
    return {"i": r3(ins), "o": r3(outs), "v": r3(pts), "c": closed}


def make_mapper(viewbox, fit):
    """Map SVG user units (viewBox) into a target box (x, y, w, h) on the canvas: uniform, centred."""
    vx, vy, vw, vh = viewbox
    fx, fy, fw, fh = fit
    s = min(fw / vw, fh / vh)
    ox = fx + (fw - vw * s) / 2 - vx * s
    oy = fy + (fh - vh * s) / 2 - vy * s
    return (lambda p: (p[0] * s + ox, p[1] * s + oy)), s


def svg_shapes(item, base_dir, canvas):
    """Shapes from the hirer's SVG file: one element by id, or every drawable element."""
    path = os.path.join(base_dir, item["file"])
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as e:
        raise SpecError(f"cannot read SVG {path}: {e}")
    vb = root.get("viewBox")
    if vb:
        viewbox = [float(v) for v in re.split(r"[\s,]+", vb.strip())]
    else:
        viewbox = [0.0, 0.0, float(re.sub(r"[a-z]+$", "", root.get("width", "0")) or 0),
                   float(re.sub(r"[a-z]+$", "", root.get("height", "0")) or 0)]
    if viewbox[2] <= 0 or viewbox[3] <= 0:
        raise SpecError(f"{path}: no viewBox and no width/height")
    mapper, scale = make_mapper(viewbox, item.get("fit", [0, 0, canvas[0], canvas[1]]))

    def local(tag):
        return tag.rsplit("}", 1)[-1]

    parents = {c: p for p in root.iter() for c in p}
    if item.get("id"):
        els = [e for e in root.iter() if e.get("id") == item["id"]]
        if not els:
            raise SpecError(f"{path}: no element with id {item['id']!r}")
        el = els[0]
        targets = [el] if local(el.tag) != "g" else [e for e in el.iter() if e is not el]
    else:
        targets = list(root.iter())
    shapes = []
    for el in targets:
        tag = local(el.tag)
        if tag not in ("path", "circle", "ellipse", "rect", "line", "polyline", "polygon"):
            continue
        node = el
        while node is not None:
            if node.get("transform"):
                raise SpecError(f"{path}: element {el.get('id') or tag} sits under a transform; "
                                "flatten transforms in the SVG first (ask the owner for a flattened export)")
            node = parents.get(node)
        f = lambda k, d=0.0: float(el.get(k, d))
        if tag == "path":
            for sub in parse_path_d(el.get("d", "")):
                shapes.append({"ty": "sh", "d": 1, "ks": {"a": 0, "k": to_lottie_bezier(sub, mapper)}})
        elif tag in ("circle", "ellipse"):
            rx = f("r") if tag == "circle" else f("rx")
            ry = f("r") if tag == "circle" else f("ry")
            c = mapper((f("cx"), f("cy")))
            shapes.append({"ty": "el", "d": 1, "p": {"a": 0, "k": r3(c)},
                           "s": {"a": 0, "k": r3([2 * rx * scale, 2 * ry * scale])}})
        elif tag == "rect":
            x, y, w, h = f("x"), f("y"), f("width"), f("height")
            c = mapper((x + w / 2, y + h / 2))
            shapes.append({"ty": "rc", "d": 1, "p": {"a": 0, "k": r3(c)},
                           "s": {"a": 0, "k": r3([w * scale, h * scale])},
                           "r": {"a": 0, "k": r3(float(el.get("rx", el.get("ry", 0))) * scale)}})
        else:
            if tag == "line":
                d = f"M{f('x1')} {f('y1')} L{f('x2')} {f('y2')}"
            else:
                d = "M" + el.get("points", "").strip() + (" Z" if tag == "polygon" else "")
            for sub in parse_path_d(d):
                shapes.append({"ty": "sh", "d": 1, "ks": {"a": 0, "k": to_lottie_bezier(sub, mapper)}})
    if not shapes:
        raise SpecError(f"{path}: nothing drawable found for {item}")
    return shapes


# ---------------------------------------------------------------- properties -------------------------------------------

class Timing:
    def __init__(self, fps, frames, loop=False):
        self.fps, self.frames, self.loop = fps, frames, loop
        self.warnings = []

    def frame(self, ms, where, limit=None):
        f = ms * self.fps / 1000.0
        fr = round(f)
        if abs(f - fr) > 1e-6:
            self.warnings.append(f"{where}: {ms} ms is not on a frame at {self.fps} fps; rounded to frame {fr}")
        # A loop may end its keyframes on the out point: that value equals the first frame's.
        if limit is None:
            limit = self.frames if self.loop else self.frames - 1
        if fr > limit:
            self.warnings.append(f"{where}: keyframe at {ms} ms is after the last frame ({self.frames - 1}); "
                                 "it will never be shown")
        return fr


def easing_of(name, where):
    if name is None:
        return EASINGS["ease-in-out"]
    if name == "hold":
        return "hold"
    if isinstance(name, list) and len(name) == 4:
        return tuple(float(v) for v in name)
    if name in EASINGS:
        return EASINGS[name]
    raise SpecError(f"{where}: unknown easing {name!r}; use {', '.join(EASINGS)}, hold or [x1, y1, x2, y2]")


def animated(keys, dims, timing, where, convert=lambda v: v):
    """Keyframes [[ms, value, easing?], ...] to a Lottie animated property."""
    if not isinstance(keys, list) or not keys:
        raise SpecError(f"{where}: keyframes must be a non-empty list of [ms, value, easing?]")
    if len(keys) == 1:
        return {"a": 0, "k": r3(convert(keys[0][1]))}
    out = []
    last_t = -1
    for n, kf in enumerate(keys):
        if not isinstance(kf, list) or len(kf) < 2:
            raise SpecError(f"{where}: keyframe {n} must be [ms, value, easing?]")
        t = timing.frame(float(kf[0]), where)
        if t < last_t:
            raise SpecError(f"{where}: keyframes must be in time order")
        last_t = t
        val = convert(kf[1])
        k = {"t": t, "s": r3(val if isinstance(val, list) else [val])}
        if n < len(keys) - 1:
            e = easing_of(kf[2] if len(kf) > 2 else None, where)
            if e == "hold":
                k["h"] = 1
            else:
                x1, y1, x2, y2 = e
                d = dims
                k["o"] = {"x": [x1] * d, "y": [y1] * d}
                k["i"] = {"x": [x2] * d, "y": [y2] * d}
        out.append(k)
    return {"a": 1, "k": out}


def scalar(v, timing, where):
    if isinstance(v, list):
        return animated(v, 1, timing, where)
    return {"a": 0, "k": r3(v)}


def colour_prop(ref, colours, slots, where, timing=None):
    if isinstance(ref, list):   # animated colour: literal values, themes cannot swap it
        conv = lambda v: colours.resolve(v)[0]
        return animated(ref, 4, timing, where, conv), True
    rgba, token = colours.resolve(ref)
    prop = {"a": 0, "k": rgba}
    if token:
        prop["sid"] = token
        slots[token] = {"p": {"a": 0, "k": rgba}}
    return prop, False


# ---------------------------------------------------------------- layers -----------------------------------------------

def static_transform(origin):
    return {"o": {"a": 0, "k": 100}, "r": {"a": 0, "k": 0}, "p": {"a": 0, "k": r3(origin)},
            "a": {"a": 0, "k": r3(origin)}, "s": {"a": 0, "k": [100, 100]}}


def build_layer(spec_layer, ind_of, colours, slots, timing, base_dir, canvas, frames, warnings):
    lid = spec_layer.get("id")
    if not lid:
        raise SpecError("every layer needs an id")
    where = f"layer {lid}"
    origin = spec_layer.get("origin", [canvas[0] / 2, canvas[1] / 2])
    ks = static_transform(origin)
    anim = spec_layer.get("animate", {}) or {}
    known = {"position", "scale", "rotation", "opacity", "trim_start", "trim_end", "trim_offset",
             "stroke_width", "fill_color", "stroke_color"}
    for k in anim:
        if k not in known:
            raise SpecError(f"{where}: unknown animate key {k!r}; known: {', '.join(sorted(known))}")
    if "position" in anim:
        ks["p"] = animated(anim["position"], 2, timing, f"{where} position")
    if "scale" in anim:
        ks["s"] = animated(anim["scale"], 2, timing, f"{where} scale",
                           lambda v: v if isinstance(v, list) else [v, v])
    if "rotation" in anim:
        ks["r"] = animated(anim["rotation"], 1, timing, f"{where} rotation")
    if "opacity" in anim:
        ks["o"] = animated(anim["opacity"], 1, timing, f"{where} opacity")

    layer = {"ddd": 0, "ind": ind_of[lid], "nm": lid, "sr": 1, "ks": ks, "ao": 0,
             "ip": 0, "op": frames, "st": 0, "bm": 0}
    if spec_layer.get("parent"):
        if spec_layer["parent"] not in ind_of:
            raise SpecError(f"{where}: parent {spec_layer['parent']!r} is not a layer id")
        layer["parent"] = ind_of[spec_layer["parent"]]
    if spec_layer.get("null"):
        layer["ty"] = 3
        return layer

    items = []
    for n, sh in enumerate(spec_layer.get("shapes", [])):
        if "ellipse" in sh:
            e = sh["ellipse"]
            items.append({"ty": "el", "d": 1, "p": {"a": 0, "k": r3(e["center"])}, "s": {"a": 0, "k": r3(e["size"])}})
        elif "rect" in sh:
            e = sh["rect"]
            items.append({"ty": "rc", "d": 1, "p": {"a": 0, "k": r3(e["center"])}, "s": {"a": 0, "k": r3(e["size"])},
                          "r": {"a": 0, "k": r3(e.get("radius", 0))}})
        elif "path" in sh:
            e = sh["path"]
            mapper = make_mapper(e["viewbox"], e.get("fit", [0, 0] + list(canvas)))[0] if "viewbox" in e \
                else (lambda p: p)
            for sub in parse_path_d(e["d"]):
                items.append({"ty": "sh", "d": 1, "ks": {"a": 0, "k": to_lottie_bezier(sub, mapper)}})
        elif "svg" in sh:
            items.extend(svg_shapes(sh["svg"], base_dir, canvas))
        else:
            raise SpecError(f"{where}: shape {n} must be ellipse, rect, path or svg")
    if not items:
        raise SpecError(f"{where}: no shapes (use \"null\": true for a layer that only moves its children)")
    for n, it in enumerate(items):
        it["nm"] = f"{lid}-shape-{n + 1}"

    if any(k in anim for k in ("trim_start", "trim_end", "trim_offset")):
        items.append({"ty": "tm", "nm": f"{lid}-trim", "m": 1,
                      "s": animated(anim["trim_start"], 1, timing, f"{where} trim_start") if "trim_start" in anim else {"a": 0, "k": 0},
                      "e": animated(anim["trim_end"], 1, timing, f"{where} trim_end") if "trim_end" in anim else {"a": 0, "k": 100},
                      "o": animated(anim["trim_offset"], 1, timing, f"{where} trim_offset") if "trim_offset" in anim else {"a": 0, "k": 0}})
    stroke, fill = spec_layer.get("stroke"), spec_layer.get("fill")
    if not stroke and not fill:
        raise SpecError(f"{where}: give a stroke, a fill or both")
    if stroke:
        c, anim_c = colour_prop(anim.get("stroke_color", stroke.get("color")), colours, slots, f"{where} stroke", timing)
        if anim_c:
            warnings.append(f"{where}: animated stroke colour uses literal values; themes do not change it")
        st = {"ty": "st", "nm": f"{lid}-stroke", "c": c, "o": {"a": 0, "k": 100},
              "w": animated(anim["stroke_width"], 1, timing, f"{where} stroke_width") if "stroke_width" in anim
              else {"a": 0, "k": r3(stroke.get("width", 2))},
              "lc": LINE_CAP[stroke.get("cap", "round")], "lj": LINE_JOIN[stroke.get("join", "round")], "ml": 4}
        items.append(st)
    if fill:
        c, anim_c = colour_prop(anim.get("fill_color", fill.get("color")), colours, slots, f"{where} fill", timing)
        if anim_c:
            warnings.append(f"{where}: animated fill colour uses literal values; themes do not change it")
        items.append({"ty": "fl", "nm": f"{lid}-fill", "c": c, "o": {"a": 0, "k": r3(fill.get("opacity", 100))}, "r": 1})
    items.append({"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]},
                  "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}, "sk": {"a": 0, "k": 0}, "sa": {"a": 0, "k": 0}})
    layer["ty"] = 4
    layer["shapes"] = [{"ty": "gr", "nm": lid, "np": len(items), "it": items}]
    return layer


def build(spec, base_dir):
    for key in ("name", "canvas", "fps", "duration_ms", "layers"):
        if key not in spec:
            raise SpecError(f"spec has no {key!r}")
    name = spec["name"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise SpecError("name: lowercase letters, digits and -, e.g. success-check")
    w, h = int(spec["canvas"]["width"]), int(spec["canvas"]["height"])
    fps = spec["fps"]
    frames = int(round(spec["duration_ms"] * fps / 1000))
    if frames < 2:
        raise SpecError("duration too short for the frame rate")
    timing = Timing(fps, frames, bool(spec.get("loop")))
    colours = Colours(spec.get("tokens"))
    slots, warnings = {}, []
    spec_layers = spec["layers"]
    ids = [l.get("id") for l in spec_layers]
    if len(set(ids)) != len(ids):
        raise SpecError("layer ids must be unique")
    # The spec lists layers back to front; Lottie draws its first layer on top.
    ind_of = {lid: n + 1 for n, lid in enumerate(reversed(ids))}
    layers = [build_layer(l, ind_of, colours, slots, timing, base_dir, (w, h), frames, warnings)
              for l in reversed(spec_layers)]
    markers = []
    for st in spec.get("states", []) or []:
        if "from_ms" in st and "to_ms" in st:
            a = timing.frame(st["from_ms"], f"state {st.get('id')}", frames)
            b = timing.frame(st["to_ms"], f"state {st.get('id')}", frames)
            markers.append({"cm": st["id"], "tm": a, "dr": max(0, b - a)})
    anim = {"v": "5.12.0", "fr": fps, "ip": 0, "op": frames, "w": w, "h": h, "nm": name, "ddd": 0,
            "assets": [], "layers": layers, "markers": markers,
            "meta": {"g": GENERATOR}}
    if slots:
        anim["slots"] = slots
    unused = sorted(set(colours.tokens) - colours.used)
    if unused:
        warnings.append(f"tokens not used by any layer: {', '.join(unused)}")
    themes = {}
    for theme_id, values in (spec.get("themes") or {}).items():
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", theme_id):
            raise SpecError(f"theme id {theme_id!r}: lowercase letters, digits and -")
        themes[theme_id] = {}
        for token, hexv in values.items():
            if token not in colours.tokens:
                raise SpecError(f"theme {theme_id}: {token!r} is not a token of the spec")
            themes[theme_id][token] = hex_to_rgba(hexv)
    return anim, themes, timing.warnings + warnings


def dotlottie_bytes(name, anim_json, themes):
    """dotLottie v2 archive: manifest.json, a/<id>.json, t/<theme>.json (themes override slots)."""
    import io
    manifest = {"version": "2", "generator": GENERATOR,
                "animations": [{"id": name, **({"themes": sorted(themes)} if themes else {})}]}
    if themes:
        manifest["themes"] = [{"id": t} for t in sorted(themes)]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def add(arc, data):
            zi = zipfile.ZipInfo(arc, date_time=(2026, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, data)
        add("manifest.json", json.dumps(manifest, separators=(",", ":")))
        add(f"a/{name}.json", anim_json)
        for t, values in sorted(themes.items()):
            rules = [{"type": "Color", "id": tok, "value": rgba} for tok, rgba in sorted(values.items())]
            add(f"t/{t}.json", json.dumps({"rules": rules}, separators=(",", ":")))
    return buf.getvalue()


def made_by_us(path, build_report):
    """True only for this script's own earlier output: its build report exists, and a .json or .lottie
    carries this script's generator mark (meta.g)."""
    if not os.path.exists(build_report):
        return False
    try:
        if path.endswith(".lottie"):
            with zipfile.ZipFile(path) as z:
                anims = [n for n in z.namelist() if n.startswith("a/") and n.endswith(".json")]
                return bool(anims) and all(json.loads(z.read(n)).get("meta", {}).get("g") == GENERATOR for n in anims)
        if path.endswith(".build.json"):
            return True
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if path.endswith(".themes.json"):
            return isinstance(data, dict) and "default" in data
        return data.get("meta", {}).get("g") == GENERATOR
    except (OSError, ValueError, zipfile.BadZipFile, AttributeError):
        return False


def main():
    ap = argparse.ArgumentParser(description="Build Lottie JSON and .lottie from an approved motion spec.")
    ap.add_argument("spec", help="motion spec JSON (from motion-brief)")
    ap.add_argument("--out", required=True, help="output folder (your own out/ folder; created if missing)")
    ap.add_argument("--draft", action="store_true",
                    help="build a spec the owner has not approved yet (files are marked draft, for review only)")
    ap.add_argument("--replace", action="store_true",
                    help="replace outputs of an earlier build in --out (never an input file)")
    a = ap.parse_args()

    try:
        with open(a.spec, encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, json.JSONDecodeError) as e:
        print(f"error: cannot read spec: {e}", file=sys.stderr)
        return 2
    approved = spec.get("approved") or {}
    if not (approved.get("by") and approved.get("on")) and not a.draft:
        print("refused: the spec has no approval (\"approved\": {\"by\", \"on\", \"version\"}). "
              "Send the motion-brief summary to the owner first, or pass --draft for a review build.",
              file=sys.stderr)
        return 3
    base_dir = os.path.dirname(os.path.abspath(a.spec))
    try:
        anim, themes, warnings = build(spec, base_dir)
    except (SpecError, KeyError, TypeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    name = spec["name"] + ("-draft" if a.draft and not approved.get("by") else "")
    if name != spec["name"]:
        anim["nm"] = name
    os.makedirs(a.out, exist_ok=True)
    outs = {k: os.path.join(a.out, f"{name}{k}") for k in (".json", ".lottie", ".themes.json", ".build.json")}
    inputs = {os.path.abspath(a.spec)}
    for l in spec["layers"]:
        for sh in l.get("shapes", []):
            if "svg" in sh:
                inputs.add(os.path.abspath(os.path.join(base_dir, sh["svg"]["file"])))
    source_dirs = {os.path.dirname(p) for p in inputs}
    if os.path.abspath(a.out) in source_dirs:
        print("refused: --out is the owner's source folder; use your own out/ folder", file=sys.stderr)
        return 3
    for p in outs.values():
        if os.path.abspath(p) in inputs:
            print(f"refused: output {p} is an input file; pick another --out", file=sys.stderr)
            return 3
        if os.path.exists(p) and not a.replace:
            print(f"refused: {p} exists; pass --replace to rebuild your own earlier output, or use a new --out",
                  file=sys.stderr)
            return 3
        if os.path.exists(p) and a.replace and not made_by_us(p, outs[".build.json"]):
            print(f"refused: {p} was not made by build.py; nothing is overwritten", file=sys.stderr)
            return 3
    anim_json = json.dumps(anim, separators=(",", ":"))
    lottie_bytes = dotlottie_bytes(name, anim_json, themes)
    with open(outs[".json"], "w", encoding="utf-8") as fh:
        fh.write(anim_json)
    with open(outs[".lottie"], "wb") as fh:
        fh.write(lottie_bytes)
    base_theme = {tok: rgba for tok, rgba in Colours(spec.get("tokens")).tokens.items()}
    with open(outs[".themes.json"], "w", encoding="utf-8") as fh:
        json.dump({"default": base_theme, **themes}, fh, indent=1)
    report = {
        "name": name, "draft": name != spec["name"], "spec_version": spec.get("version"),
        "frames": anim["op"], "fps": anim["fr"], "duration_s": round(anim["op"] / anim["fr"], 3),
        "size": [anim["w"], anim["h"]], "layers": len(anim["layers"]),
        "json_bytes": len(anim_json.encode()), "json_gzip_bytes": len(gzip.compress(anim_json.encode(), 9)),
        "lottie_bytes": len(lottie_bytes), "slots": sorted(anim.get("slots", {})), "themes": sorted(themes),
        "markers": [m["cm"] for m in anim["markers"]], "warnings": warnings,
    }
    with open(outs[".build.json"], "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    for wmsg in warnings:
        print(f"WARN {wmsg}")
    print(f"built {outs['.json']} ({report['json_bytes']} B, gzip {report['json_gzip_bytes']} B), "
          f"{outs['.lottie']} ({report['lottie_bytes']} B): {report['frames']} frames at {report['fps']} fps, "
          f"{report['duration_s']} s, {report['layers']} layers, slots {report['slots'] or 'none'}, "
          f"themes {report['themes'] or 'none'}")
    print("next: python3 check-lottie.py", outs[".json"], "--spec", a.spec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
