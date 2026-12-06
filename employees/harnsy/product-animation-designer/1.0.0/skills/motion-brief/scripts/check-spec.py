#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""check-spec.py: check a motion spec and write the one-page summary the owner approves.

The motion spec (JSON, see spec.example.json) says what an animation is for, what starts it, its
states and timing, whether it loops and when it stops, what it shows under reduced motion, its
colour tokens and themes, its size budget, and (for lottie-build) what is drawn and how it moves.

  --stage brief   checks what the owner must decide (no layers needed yet)
  --stage build   also checks the layers, keyframes, SVG files and tokens lottie-build will use

Numbers marked «working default» below are our own starting points, not a standard: the owner may
change them in the spec.

Standard library only. Writes only the --md file, never over an existing file.
Exit codes: 0 no FAIL, 3 a FAIL line, 2 unreadable.
"""

import argparse
import json
import os
import re
import sys

MODES = {"final-frame", "first-frame", "frame", "hide"}
MEANINGS = {"decorative", "status", "content"}
# Our working defaults (not from a standard):
WD_STATUS_MAX_MS = 1500        # a one-shot status animation longer than this delays the message
WD_MICRO_MAX_MS = 400          # toggles and button feedback
WD_LOOP_MIN_MS, WD_LOOP_MAX_MS = 500, 3000   # one loop period of a loader
WD_BUDGET = {"json_kb": 30, "lottie_kb": 12}  # a UI icon; illustrations need their own number


def main():
    ap = argparse.ArgumentParser(description="Check a motion spec and write the owner's summary.")
    ap.add_argument("spec")
    ap.add_argument("--stage", choices=["brief", "build"], default="brief")
    ap.add_argument("--md", help="write the owner's summary (Markdown) to this new file")
    a = ap.parse_args()
    try:
        spec = json.load(open(a.spec, encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"error: cannot read spec: {e}", file=sys.stderr)
        return 2
    lines, fails = [], 0

    def say(level, msg):
        nonlocal fails
        lines.append((level, msg))
        fails += level == "FAIL"
        print(f"{level} {msg}")

    fmt = spec.get("format", "lottie")
    for key in ("name", "version", "purpose", "where", "trigger", "loop", "reduced_motion", "meaning"):
        if key not in spec or spec[key] in ("", None):
            say("FAIL", f"missing {key!r}")
    if "name" in spec and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", str(spec["name"])):
        say("FAIL", "name: lowercase letters, digits and -")
    if fmt not in ("lottie", "rive"):
        say("FAIL", "format must be lottie or rive")
    rm = spec.get("reduced_motion") or {}
    if rm and rm.get("mode") not in MODES:
        say("FAIL", f"reduced_motion.mode must be one of {sorted(MODES)}")
    if rm.get("mode") == "frame" and "frame_ms" not in rm:
        say("FAIL", "reduced_motion.mode frame needs frame_ms")
    meaning = spec.get("meaning")
    if meaning and meaning not in MEANINGS:
        say("FAIL", f"meaning must be one of {sorted(MEANINGS)}")
    if meaning in ("status", "content") and not spec.get("label"):
        say("FAIL", "a status or content animation needs a label: the words the page or a screen reader gives")

    dur = spec.get("duration_ms")
    if fmt == "lottie":
        for key in ("canvas", "fps", "duration_ms"):
            if key not in spec:
                say("FAIL", f"missing {key!r} (Lottie)")
        if spec.get("fps") and spec["fps"] > 60:
            say("WARN", f"{spec['fps']} fps: above 60 makes the file bigger without a visible gain")
    if spec.get("loop"):
        if not spec.get("stops_when"):
            say("FAIL", "a looping animation needs stops_when (what ends it); moving content that runs on "
                        "needs a way to stop (WCAG 2.2.2)")
        if dur and not (WD_LOOP_MIN_MS <= dur <= WD_LOOP_MAX_MS):
            say("WARN", f"one loop lasts {dur} ms; our working default for a loader is "
                        f"{WD_LOOP_MIN_MS}-{WD_LOOP_MAX_MS} ms")
    elif dur:
        if meaning == "status" and dur > WD_STATUS_MAX_MS:
            say("WARN", f"{dur} ms for a status animation; our working default is at most {WD_STATUS_MAX_MS} ms "
                        "so the message is not delayed")
        if spec.get("kind") == "micro" and dur > WD_MICRO_MAX_MS:
            say("WARN", f"{dur} ms for a toggle or button feedback; our working default is at most {WD_MICRO_MAX_MS} ms")
    states = spec.get("states") or []
    if not states:
        say("WARN", "no states: list what happens when, so the owner can picture it")
    for st in states:
        if dur and st.get("to_ms", 0) > dur:
            say("FAIL", f"state {st.get('id')} ends at {st.get('to_ms')} ms, after the animation ({dur} ms)")
    tokens = spec.get("tokens") or {}
    for t, v in tokens.items():
        if not re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", str(v)):
            say("FAIL", f"token {t}: {v!r} is not #RRGGBB")
    for th, vals in (spec.get("themes") or {}).items():
        for t in vals:
            if t not in tokens:
                say("FAIL", f"theme {th}: {t!r} is not a token")
    budget = spec.get("budget")
    if not budget and fmt == "lottie":
        say("WARN", f"no budget; our working default for a UI icon is JSON {WD_BUDGET['json_kb']} KB, "
                    f".lottie {WD_BUDGET['lottie_kb']} KB")
    if fmt == "rive":
        rv = spec.get("rive") or {}
        if not rv.get("file"):
            say("FAIL", "rive.file: the .riv the owner supplies (we wire it; we do not make it)")

    if a.stage == "build" and fmt == "lottie":
        layers = spec.get("layers") or []
        if not layers:
            say("FAIL", "no layers to build")
        base = os.path.dirname(os.path.abspath(a.spec))
        for l in layers:
            for sh in l.get("shapes", []):
                if "svg" in sh and not os.path.exists(os.path.join(base, sh["svg"].get("file", ""))):
                    say("FAIL", f"layer {l.get('id')}: SVG file {sh['svg'].get('file')} not found next to the spec")
            for prop, keys in (l.get("animate") or {}).items():
                if isinstance(keys, list):
                    for kf in keys:
                        if isinstance(kf, list) and dur and kf and kf[0] > dur:
                            say("FAIL", f"layer {l.get('id')} {prop}: keyframe at {kf[0]} ms is after the end ({dur} ms)")
            for style in ("stroke", "fill"):
                c = (l.get(style) or {}).get("color")
                if isinstance(c, str) and not c.startswith("#") and c not in tokens:
                    say("FAIL", f"layer {l.get('id')} {style}: colour {c!r} is not a token")
    approved = spec.get("approved") or {}
    if approved.get("by") and approved.get("on"):
        if approved.get("version") != spec.get("version"):
            say("FAIL", f"approved version {approved.get('version')} is not this version {spec.get('version')}: "
                        "a changed spec needs a new OK")
        else:
            say("ok", f"approved by {approved['by']} on {approved['on']} (version {spec.get('version')})")
    else:
        say("WARN", "not approved yet: send the summary to the owner")

    if a.md:
        if os.path.exists(a.md):
            print(f"refused: {a.md} exists; nothing is overwritten", file=sys.stderr)
            return 3
        md = [f"# Motion spec: {spec.get('name')} v{spec.get('version')}", "",
              f"- **What it is for:** {spec.get('purpose', '')}",
              f"- **Where:** {spec.get('where', '')}",
              f"- **Format:** {fmt}" + (f", {spec['canvas']['width']}x{spec['canvas']['height']}, {spec.get('fps')} fps"
                                       if fmt == "lottie" and spec.get("canvas") else ""),
              f"- **Starts when:** {spec.get('trigger', '')}",
              f"- **Length:** {dur} ms, " + ("loops until: " + str(spec.get("stops_when", "?")) if spec.get("loop")
                                            else "plays once; end: " + str(spec.get("end_state", "holds the last frame"))),
              f"- **Reduced motion:** {rm.get('mode', '?')}: {rm.get('why', '')}",
              f"- **Meaning:** {meaning}" + (f"; the words: “{spec.get('label')}”" if spec.get("label") else ""), ""]
        if states:
            md += ["| State | From | To | What happens |", "|---|---|---|---|"]
            md += [f"| {s.get('id')} | {s.get('from_ms', '')} ms | {s.get('to_ms', '')} ms | {s.get('what', '')} |" for s in states]
            md += [""]
        if tokens:
            md += ["- **Colours:** " + ", ".join(f"{k} {v}" for k, v in tokens.items())]
            for th, vals in (spec.get("themes") or {}).items():
                md += [f"- **Theme {th}:** " + ", ".join(f"{k} {v}" for k, v in vals.items())]
            md += [""]
        b = budget or WD_BUDGET
        md += [f"**Size budget:** JSON {b.get('json_kb')} KB, .lottie {b.get('lottie_kb')} KB"
               + ("" if budget else " (our working default)"), ""]
        if spec.get("not_doing"):
            md += ["**Not in this animation:**", ""] + [f"- {x}" for x in spec["not_doing"]] + [""]
        if spec.get("open_questions"):
            md += ["**Open questions (the default applies if you do not answer):**", ""]
            md += [f"- {q.get('q')} Default: {q.get('default')}" for q in spec["open_questions"]] + [""]
        warn = [m for lv, m in lines if lv in ("WARN", "FAIL") and "not approved" not in m]
        if warn:
            md += ["**Notes from the check:**", ""] + [f"- {m}" for m in warn] + [""]
        md += ["Reply OK to approve this version, or say what to change. Nothing is built for the product before your OK."]
        os.makedirs(os.path.dirname(os.path.abspath(a.md)), exist_ok=True)
        with open(a.md, "w", encoding="utf-8") as fh:
            fh.write("\n".join(md) + "\n")
        print(f"wrote {a.md}")
    print("result: " + ("FAIL" if fails else "ok") + f" ({fails} FAIL)")
    return 3 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
