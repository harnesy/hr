#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""render.py: build a Blender scene from a shot file (shot/v1) and its baked track (track/v1),
then render it frame by frame to PNG files.

Run it with Blender's own Python, in the background, or with the bpy module:
  blender -b --factory-startup --python render.py -- --shot shot.json --track track.json --out frames/
  python3 render.py --shot shot.json --track track.json --out frames/        (a venv with: pip install bpy)

The shot file uses three.js axes (metres, Y up, the camera looks down -Z). This script turns them
into Blender's (Z up, -Y is the front): a point (x, y, z) becomes (x, -z, y). Every animated value
is keyed on every frame from track.json, so the motion matches the three-scene render frame for frame;
materials and lights are close, not identical (two different renderers).

Deterministic: fixed fps, frame-by-frame keys, Cycles seed from format.seed (never animated),
a fixed thread count. Blender reads only local files; a URL in the shot is refused by plan.py.
Blender is GPL software; this script only calls it, and the frames it renders belong to the hirer.
"""
import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
import warnings

import bpy
from mathutils import Matrix, Quaternion, Vector

warnings.filterwarnings("ignore", category=DeprecationWarning)  # use_nodes is still needed before Blender 5
D2R = math.pi / 180
C = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))  # three.js axes -> Blender axes
WATTS_PER_CANDELA = 4 * math.pi / 683  # the convention the glTF importer and exporter use


def parse():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(prog="render.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--shot", required=True)
    ap.add_argument("--track", required=True)
    ap.add_argument("--out", required=True, help="folder for frame-00001.png ... and render.json")
    ap.add_argument("--engine", default="cycles", choices=("cycles", "eevee", "workbench"),
                    help="cycles works without a GPU; eevee and workbench need a GPU or a display")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--denoise", choices=("on", "off"), default="on")
    ap.add_argument("--threads", type=int, default=4, help="CPU threads (keep it modest on a shared machine)")
    ap.add_argument("--percent", type=int, default=100, help="resolution percentage, e.g. 50 for a draft")
    ap.add_argument("--from", dest="start", type=int, default=0, help="first frame, 0-based")
    ap.add_argument("--to", dest="stop", type=int, default=None, help="stop before this frame")
    ap.add_argument("--save", help="also save the built scene as a .blend file (for a person to open)")
    return ap.parse_args(argv)


def srgb_to_linear(hexcolor):
    h = hexcolor.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return out


def conv(v):
    return Vector((v[0], -v[2], v[1]))


def euler_three(deg):
    """three.js Euler, order XYZ: matrix = Rx * Ry * Rz, then moved into Blender axes."""
    rx = Matrix.Rotation(deg[0] * D2R, 3, "X")
    ry = Matrix.Rotation(deg[1] * D2R, 3, "Y")
    rz = Matrix.Rotation(deg[2] * D2R, 3, "Z")
    return C @ (rx @ ry @ rz) @ C.transposed()


def make_material(name, d):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(d["color"]), 1)
    bsdf.inputs["Metallic"].default_value = d.get("metalness", 0.0)
    bsdf.inputs["Roughness"].default_value = d.get("roughness", 0.5)
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    return m


def fade_to_background(m, background, near=9.0, far=24.0):
    """Blend a material into the background colour with distance, like the fog of the three.js scene."""
    nt = m.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    cam = nt.nodes.new("ShaderNodeCameraData")
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs["From Min"].default_value, rng.inputs["From Max"].default_value = near, far
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*srgb_to_linear(background), 1)
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(cam.outputs["View Distance"], rng.inputs["Value"])
    nt.links.new(rng.outputs["Result"], mix.inputs[0])
    nt.links.new(bsdf.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


def link(obj, parent=None):
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent


def fit_objects(objs, size, base):
    """Centre the objects on their joint bounding box and scale the largest side to `size`."""
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    k = size / max(hi - lo)
    m = Matrix.Scale(k, 4) @ Matrix.Translation(-(lo + hi) / 2)
    for o in objs:
        o.matrix_world = base @ m @ o.matrix_world
    return k


def build_svg(shot, s, mats, folder):
    before = set(bpy.data.objects)
    bpy.ops.preferences.addon_enable(module="io_curve_svg")
    bpy.ops.import_curve.svg(filepath=os.path.join(folder, s["file"]))
    curves = [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]
    if not curves:
        raise SystemExit("error: the SVG gave no filled shapes")
    for o in curves:  # the importer puts them in their own collection; keep them in the scene only
        for col in list(o.users_collection):
            col.objects.unlink(o)
        bpy.context.scene.collection.objects.link(o)
    # size first, in the SVG plane (X, Y), so depth and bevel can be given in final metres
    pts = [o.matrix_world @ Vector(c) for o in curves for c in o.bound_box]
    span = max(max(p.x for p in pts) - min(p.x for p in pts), max(p.y for p in pts) - min(p.y for p in pts))
    k = s["size"] / span
    by_fill = {f.lower(): name for f, name in (s.get("materials_by_fill") or {}).items()}
    for o in curves:
        o.data.dimensions = "2D"
        o.data.fill_mode = "BOTH"
        o.data.extrude = s["depth"] / 2 / k
        o.data.bevel_depth = s.get("bevel", 0) / k
        o.data.bevel_resolution = 4
        o.data.resolution_u = 24
        fill = None
        if o.active_material is not None:
            col = o.active_material.diffuse_color
            fill = "#" + "".join(f"{round(lin_to_srgb(col[i]) * 255):02x}" for i in range(3))
        name = nearest_fill(fill, by_fill) or s["material"]
        o.data.materials.clear()
        o.data.materials.append(mats[name])
    # the SVG lies in Blender's XY plane facing +Z; turn it to face the camera side (-Y)
    fit_objects(curves, s["size"], Matrix.Rotation(math.pi / 2, 4, "X"))
    return curves


def lin_to_srgb(c):
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def nearest_fill(fill, by_fill):
    if not fill or not by_fill:
        return None
    rgb = [int(fill[i:i + 2], 16) for i in (1, 3, 5)]
    best, dist = None, 1e9
    for f, name in by_fill.items():
        d = sum((a - int(f[i:i + 2], 16)) ** 2 for a, i in zip(rgb, (1, 3, 5)))
        if d < dist:
            best, dist = name, d
    return best if dist < 30 ** 2 else None


def build_gltf(s, folder):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(folder, s["file"]))  # converts Y up to Z up itself
    new = [o for o in bpy.data.objects if o not in before]
    roots = [o for o in new if o.parent not in new]
    meshes = [o for o in new if o.type == "MESH"]
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    m = Matrix.Scale(s["size"] / max(hi - lo), 4) @ Matrix.Translation(-(lo + hi) / 2)
    for o in roots:
        o.matrix_world = m @ o.matrix_world
    return roots


def build_primitives(s, mats):
    objs = []
    for i, p in enumerate(s["parts"]):
        z = p.get("size", [1, 1, 1])
        shape = p["shape"]
        if shape == "box":
            bpy.ops.mesh.primitive_cube_add(size=1)
            o = bpy.context.active_object
            o.scale = (z[0], z[2], z[1])
        elif shape in ("cylinder", "cone"):
            if shape == "cylinder":
                bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=z[0] / 2, depth=z[1])
            else:
                bpy.ops.mesh.primitive_cone_add(vertices=96, radius1=z[0] / 2, depth=z[1])
            o = bpy.context.active_object
        elif shape == "sphere":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=z[0] / 2)
            o = bpy.context.active_object
            bpy.ops.object.shade_smooth()
        else:  # torus: three.js lays it in XY (axis Z); turn Blender's to match
            bpy.ops.mesh.primitive_torus_add(major_radius=z[0] / 2, minor_radius=z[1] / 2,
                                             major_segments=128, minor_segments=48)
            o = bpy.context.active_object
            o.rotation_euler = (math.pi / 2, 0, 0)
            bpy.ops.object.shade_smooth()
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        rot = euler_three(p.get("rotation", [0, 0, 0])).to_4x4()
        o.matrix_world = Matrix.Translation(conv(p.get("position", [0, 0, 0]))) @ rot
        o.data.materials.append(mats[p["material"]])
        o.name = f"part-{i + 1}"
        objs.append(o)
    return objs


def world(shot, folder):
    w = bpy.data.worlds.new("World")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    cam_bg = nt.nodes.new("ShaderNodeBackground")
    cam_bg.inputs["Color"].default_value = (*srgb_to_linear(shot["look"]["background"]), 1)
    env = shot.get("environment") or {"kind": "none"}
    light_bg = nt.nodes.new("ShaderNodeBackground")
    amb = sum(li["intensity"] for li in shot.get("lights", []) if li["type"] == "ambient")
    if env["kind"] == "hdri":
        tex = nt.nodes.new("ShaderNodeTexEnvironment")
        tex.image = bpy.data.images.load(os.path.join(folder, env["file"]))
        nt.links.new(tex.outputs["Color"], light_bg.inputs["Color"])
        light_bg.inputs["Strength"].default_value = env.get("intensity", 1.0)
    else:
        # "room": an even, soft grey surround standing in for three.js RoomEnvironment
        level = env.get("intensity", 1.0) * 0.6 if env["kind"] == "room" else 0.0
        light_bg.inputs["Color"].default_value = (1, 1, 1, 1)
        light_bg.inputs["Strength"].default_value = level + amb * 0.3
    # the camera sees the plain background colour; everything else is lit by the environment
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(path.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(light_bg.outputs[0], mix.inputs[1])
    nt.links.new(cam_bg.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])


def add_light(li):
    t = li["type"]
    if t == "ambient":
        return None
    kind = {"directional": "SUN", "point": "POINT", "spot": "SPOT"}[t]
    data = bpy.data.lights.new(li.get("id") or t, kind)
    data.color = srgb_to_linear(li.get("color", "#ffffff"))
    if kind == "SUN":
        data.energy = li["intensity"]
        data.angle = 3 * D2R
    else:
        data.energy = li["intensity"] * WATTS_PER_CANDELA  # candela -> W as glTF does
        data.shadow_soft_size = 0.15
        if kind == "SPOT":
            data.spot_size = 2 * li.get("angle", 30) * D2R
    obj = bpy.data.objects.new(li.get("id") or t, data)
    link(obj)
    return obj


def aim(obj, pos, target):
    obj.location = conv(pos)
    d = conv(target) - conv(pos)
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = d.to_track_quat("-Z", "Y")


def main():
    a = parse()
    started = time.time()
    with open(a.shot, encoding="utf-8") as fh:
        shot = json.load(fh)
    with open(a.track, encoding="utf-8") as fh:
        track = json.load(fh)
    if track.get("shot") != shot["id"] or track.get("version") != shot["version"]:
        raise SystemExit(f"error: track.json is for {track.get('shot')} v{track.get('version')}, "
                         f"shot is {shot['id']} v{shot['version']}: bake again with plan.py")
    folder = os.path.dirname(os.path.abspath(a.shot))
    f = shot["format"]
    random.seed(f["seed"])

    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = f["width"], f["height"]
    sc.render.resolution_percentage = a.percent
    sc.render.fps, sc.render.fps_base = f["fps"], 1.0
    sc.frame_start, sc.frame_end = 1, track["frames"]
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.image_settings.color_depth = "8"
    sc.render.use_motion_blur = False
    sc.render.threads_mode = "FIXED"
    sc.render.threads = max(1, a.threads)
    tone = {"aces": ["ACES 1.3", "Filmic"], "agx": ["AgX"], "neutral": ["Khronos PBR Neutral"], "none": ["Standard"]}
    for name in tone[shot["look"].get("tone_mapping", "aces")] + ["AgX"]:
        try:
            sc.view_settings.view_transform = name  # ACES 1.3 exists in Blender 5.x; older ones fall back to Filmic
            break
        except TypeError:
            continue
    # Blender's ACES 1.3 view maps dark and mid tones much lower than three.js ACESFilmic: measured on the
    # example shot, +2.5 EV brings the plain background and the lit metal back in line with the three.js render.
    # Light units stay physical; this is a camera setting. Other views need no offset.
    offset = {"ACES 1.3": 2.5}.get(sc.view_settings.view_transform, 0.0)
    sc.view_settings.exposure = math.log2(max(shot["look"].get("exposure", 1.0), 1e-3)) + offset

    if a.engine == "cycles":
        sc.render.engine = "CYCLES"
        sc.cycles.device = "CPU"
        sc.cycles.samples = a.samples
        sc.cycles.seed = f["seed"]
        sc.cycles.use_animated_seed = False
        sc.cycles.use_denoising = a.denoise == "on"
        sc.cycles.use_adaptive_sampling = False
    elif a.engine == "eevee":
        sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in {
            e.identifier for e in sc.render.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE_NEXT"
        sc.eevee.taa_render_samples = a.samples
    else:
        sc.render.engine = "BLENDER_WORKBENCH"

    world(shot, folder)
    mats = {name: make_material(name, d) for name, d in (shot.get("materials") or {}).items()}

    floor = shot["look"].get("floor")
    if floor:
        bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, floor.get("y", 0)))
        fl = bpy.context.active_object
        fl.name = "floor"
        fm = make_material("floor", {"color": floor["color"], "roughness": 1.0})
        fb = next(n for n in fm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        fb.inputs["Specular IOR Level"].default_value = 0.0  # matte, like the three.js floor
        fade_to_background(fm, shot["look"]["background"])
        fl.data.materials.append(fm)
        if not floor.get("shadow", True):
            fl.visible_shadow = False

    pivot = bpy.data.objects.new("subject", None)
    link(pivot)
    s = shot["subject"]
    if s["kind"] == "svg":
        parts = build_svg(shot, s, mats, folder)
    elif s["kind"] == "gltf":
        parts = build_gltf(s, folder)
    else:
        parts = build_primitives(s, mats)
    for o in parts:
        mw = o.matrix_world.copy()
        o.parent = pivot
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = mw
    used = {m for o in pivot.children_recursive if getattr(o, "data", None) is not None
            and hasattr(o.data, "materials") for m in o.data.materials if m}

    lights = {}
    for li in shot.get("lights", []):
        obj = add_light(li)
        if obj is None:
            continue
        lights[li.get("id", "")] = (li, obj)
        if li.get("position"):
            aim(obj, li["position"], [0, 0, 0])

    cam_data = bpy.data.cameras.new("camera")
    cam_data.sensor_fit = "VERTICAL"
    cam_data.clip_start, cam_data.clip_end = 0.05, 200
    cam = bpy.data.objects.new("camera", cam_data)
    link(cam)
    sc.camera = cam

    # key every frame from the baked track: the motion is the track, nothing is interpolated here
    prev_q = None
    for fr in track["track"]:
        n = fr["frame"] + 1
        c = fr["camera"]
        aim(cam, c["position"], c["target"])
        cam_data.angle_y = c["fov"] * D2R
        cam.keyframe_insert("location", frame=n)
        cam.keyframe_insert("rotation_quaternion", frame=n)
        cam_data.keyframe_insert("lens", frame=n)
        st = fr["subject"]
        q = euler_three(st["rotation"]).to_quaternion()
        if prev_q is not None and q.dot(prev_q) < 0:
            q = Quaternion((-q.w, -q.x, -q.y, -q.z))
        prev_q = q
        pivot.rotation_mode = "QUATERNION"
        pivot.location = conv(st["position"])
        pivot.rotation_quaternion = q
        pivot.scale = (max(st["scale"], 1e-4),) * 3
        for path in ("location", "rotation_quaternion", "scale"):
            pivot.keyframe_insert(path, frame=n)
        hidden = st["opacity"] <= 0.001
        for o in [pivot] + list(pivot.children_recursive):
            o.hide_render = hidden
            o.keyframe_insert("hide_render", frame=n)
        for m in used:
            bsdf = next(nd for nd in m.node_tree.nodes if nd.type == "BSDF_PRINCIPLED")
            bsdf.inputs["Alpha"].default_value = st["opacity"]
            bsdf.inputs["Alpha"].keyframe_insert("default_value", frame=n)
        for lid, val in (fr.get("lights") or {}).items():
            if lid not in lights:
                continue
            li, obj = lights[lid]
            if val.get("position"):
                aim(obj, val["position"], [0, 0, 0])
                obj.keyframe_insert("location", frame=n)
                obj.keyframe_insert("rotation_quaternion", frame=n)
            if val.get("intensity") is not None:
                e = val["intensity"] if obj.data.type == "SUN" else val["intensity"] * WATTS_PER_CANDELA
                obj.data.energy = e
                obj.data.keyframe_insert("energy", frame=n)

    if a.save:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.save))

    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    stop = min(a.stop if a.stop is not None else track["frames"], track["frames"])
    files = []
    for i in range(a.start, stop):
        sc.frame_set(i + 1)
        name = f"frame-{i + 1:05d}.png"
        sc.render.filepath = os.path.join(out, name)
        bpy.ops.render.render(write_still=True)
        with open(sc.render.filepath, "rb") as fh:
            files.append({"frame": i, "file": name, "sha256": hashlib.sha256(fh.read()).hexdigest()})
        print(f"frame {i + 1}/{track['frames']}", flush=True)
    report = {
        "shot": shot["id"], "version": shot["version"], "approved": track.get("approved") is True,
        "fps": f["fps"], "seed": f["seed"],
        "width": f["width"] * a.percent // 100, "height": f["height"] * a.percent // 100,
        "frames_total": track["frames"], "from": a.start, "to": stop,
        "blender": bpy.app.version_string, "engine": sc.render.engine,
        "view_transform": sc.view_settings.view_transform, "exposure_ev": round(sc.view_settings.exposure, 3),
        "samples": a.samples, "denoise": a.denoise, "threads": sc.render.threads,
        "seconds": round(time.time() - started, 1), "files": files,
    }
    with open(os.path.join(out, "render.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    if not report["approved"]:
        print("DRAFT: the track has no owner's OK recorded; these frames are a draft, not the final render")
    print(f"ok: {'' if report['approved'] else 'DRAFT '}{len(files)} frames {report['width']}x{report['height']} at {f['fps']} fps -> {out} "
          f"(Blender {report['blender']}, {report['engine']}, {a.samples} samples, {report['seconds']} s)")


if __name__ == "__main__":
    main()
