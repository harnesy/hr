"""step-check.py - a second opinion on an exported STEP file from OpenCascade:
does it read, is the shape valid, how many solids and faces, what volume and size.
Reads the file only; no network, no writes.

Needs the OpenCascade Python bindings (pip package cadquery-ocp, Apache-2.0; OpenCascade itself LGPL-2.1) in a
virtual environment the owner agreed to. Run with the venv's python, -I and -B (no cache files):

    <venv>/bin/python -I -B step-check.py part.step [--expect-volume V] [--tol-pct 0.5]

Exit 0: read, valid, exactly one solid (and volume within tolerance if asked).
Exit 1: a check failed. Exit 2: bad arguments or the bindings are missing.

Copyright (c) 2026 Pavel Buchnev (harnsy). MIT licence, see ../LICENSE.
"""
import argparse
import sys

ap = argparse.ArgumentParser()
ap.add_argument("step")
ap.add_argument("--expect-volume", type=float)
ap.add_argument("--tol-pct", type=float, default=0.5)
a = ap.parse_args()

try:
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.GProp import GProp_GProps
    from OCP.BRepGProp import BRepGProp
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE
except ImportError as e:
    print(f"error: OpenCascade bindings not found ({e}); install cadquery-ocp in a venv first", file=sys.stderr)
    sys.exit(2)

fails = []
r = STEPControl_Reader()
if r.ReadFile(a.step) != IFSelect_RetDone:
    print(f"FAIL {a.step}: not readable as STEP")
    sys.exit(1)
r.TransferRoots()
s = r.OneShape()
if s.IsNull():
    print(f"FAIL {a.step}: no shape transferred")
    sys.exit(1)


def count(kind):
    e = TopExp_Explorer(s, kind)
    n = 0
    while e.More():
        n += 1
        e.Next()
    return n


valid = BRepCheck_Analyzer(s).IsValid()
solids = count(TopAbs_SOLID)
faces = count(TopAbs_FACE)
p = GProp_GProps()
BRepGProp.VolumeProperties_s(s, p)
vol = p.Mass()
b = Bnd_Box()
BRepBndLib.Add_s(s, b)
lo, hi = b.CornerMin(), b.CornerMax()
size = (hi.X() - lo.X(), hi.Y() - lo.Y(), hi.Z() - lo.Z())

if not valid:
    fails.append("OpenCascade reports the shape as not valid")
if solids != 1:
    fails.append(f"{solids} solids, expected exactly one")
if vol <= 0:
    fails.append(f"volume {vol:.3f} is not positive")
if a.expect_volume is not None and abs(vol - a.expect_volume) > abs(a.expect_volume) * a.tol_pct / 100:
    fails.append(f"volume {vol:.3f} differs from {a.expect_volume} by more than {a.tol_pct}%")

print(f"{'OK' if not fails else 'FAIL'} {a.step}: valid={valid} solids={solids} faces={faces}")
print(f"  volume {vol:.3f} mm^3 (OpenCascade converts to mm)  size {size[0]:.3f} x {size[1]:.3f} x {size[2]:.3f}")
print("  note: the bounding box of OpenCascade may add a small gap around curved faces")
for f in fails:
    print(f"  fail: {f}")
sys.exit(1 if fails else 0)
