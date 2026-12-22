"""Mesh the Tyrrell 026 front-wing section over a moving ground, in 2D or 3D, with gmsh.

Lengths are in chords, the ground is y = 0. The section is Table 2 of Zerihan's thesis, which is
drawn at the reference incidence of 1 degree. Incidence turns it about the quarter chord, and ride
height is measured to its lowest point at zero incidence: both as in the wind tunnel.
"""
import argparse
import csv
import math
from pathlib import Path

import gmsh
import numpy as np
from scipy.interpolate import CubicSpline

HERE = Path(__file__).parent
SPAN = 550 / 223.4                 # half span
TUNNEL = 1050 / 223.4              # half width of the 2.1 m tunnel
PLATE = (-0.011, 1.108, -0.086, 0.362)   # endplate box at 1 degree: 250 x 100 mm, read off Figure 1a
LEVELS = {"coarse": 1.5, "medium": 1.0, "fine": 0.67, "finest": 0.45}


def section():
    """The closed outline from the upper trailing edge, round the nose, to the lower trailing edge."""
    rows = list(csv.DictReader(open(HERE / "wing_table2.csv")))
    side = {s: np.array([[float(r["x"]), float(r["y"])] for r in rows if r["surface"] == s])
            for s in ("suction", "pressure")}
    return np.vstack([side["pressure"][::-1], side["suction"][1:]])


def place(points, alpha, height):
    """Turn to an incidence about the quarter chord, then set the ride height."""
    def turn(p, degrees):
        a = math.radians(degrees)
        d = p - [0.25, 0.0]
        return np.column_stack([d[:, 0] * math.cos(a) - d[:, 1] * math.sin(a) + 0.25,
                                d[:, 0] * math.sin(a) + d[:, 1] * math.cos(a)])
    lift = height - turn(section(), -1.0)[:, 1].min()
    return turn(points, alpha - 1.0) + [0.0, lift]


def smooth(points, n):
    """Resample by arc length on a cubic spline, finer at the nose and the trailing edge."""
    s = np.r_[0, np.cumsum(np.hypot(*np.diff(points, axis=0).T))]
    curve = CubicSpline(s, points)
    fine = np.linspace(0, s[-1], 20001)
    xy = curve(fine)
    x = (xy[:, 0] - xy[:, 0].min()) / np.ptp(xy[:, 0])
    size = np.minimum(np.minimum(0.0012 + 0.10 * x, 0.0025 + 0.10 * (1 - x)), 0.010)
    count = np.r_[0, np.cumsum(np.diff(fine) / size[1:])]
    return curve(np.interp(np.linspace(0, count[-1], int(count[-1] * n) + 1), count, fine))


def build(alpha, height, level, out, three_d=False, wall_y=4e-5, spans=None, inner_layer=True, ground_y=1e-4):
    k = LEVELS[level]
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    geo = gmsh.model.geo
    outline = smooth(place(section(), alpha, height), 1 / k)
    pts = [geo.addPoint(x, y, 0) for x, y in outline]
    body = [geo.addLine(a, b) for a, b in zip(pts, pts[1:])]
    n_te = max(3, round(5 / k))
    base = geo.addLine(pts[-1], pts[0])
    for line in body:
        geo.mesh.setTransfiniteCurve(line, 2)
    geo.mesh.setTransfiniteCurve(base, n_te + 1)

    x0, x1, top = -8.0, 12.0, 7.0
    # The ground is cut into stretches so its cells follow the wing above
    ground_x = [x0, -1.0, -0.2, 1.3, 3.0, x1]
    g = [geo.addPoint(x, 0, 0) for x in ground_x]
    ground = [geo.addLine(a, b) for a, b in zip(g, g[1:])]
    near = min(0.010, 0.09 * height) * k
    # Growth per cell shrinks with the cells, so every level has the same spacing pattern. Without the
    # power of k the growth compounds over more cells and the finest mesh gets a sliver at x = 3.
    for line, (n, ratio) in zip(ground, [(round(45 / k), -1.09), (round(0.8 / (2.5 * near)) + 8, -1.02),
                                         (round(1.5 / near), 1.0), (round(1.7 / (2.2 * near)) + 10, 1.015),
                                         (round(50 / k), 1.09)]):
        geo.mesh.setTransfiniteCurve(line, n + 1, "Progression", math.copysign(abs(ratio) ** k, ratio))
    t1, t0 = geo.addPoint(x1, top, 0), geo.addPoint(x0, top, 0)
    outlet, roof, inlet = geo.addLine(g[-1], t1), geo.addLine(t1, t0), geo.addLine(t0, g[0])
    loop = geo.addCurveLoop(body + [base])
    air = geo.addPlaneSurface([geo.addCurveLoop(ground + [outlet, roof, inlet]), loop])
    inside = geo.addPlaneSurface([loop]) if three_d else None
    geo.synchronize()

    field = gmsh.model.mesh.field
    te = outline[[0, -1]].mean(axis=0)
    def box(size, xa, xb, ya, yb, blend):
        f = field.add("Box")
        for name, value in (("VIn", size * k), ("VOut", 0.6 * k), ("XMin", xa), ("XMax", xb),
                            ("YMin", ya), ("YMax", yb), ("Thickness", blend)):
            field.setNumber(f, name, value)
        return f
    boxes = [box(0.6, -9, -8.9, 0, 0.1, 0.1),
             box(0.02, -0.15, 1.6, 0, te[1] + 0.15, 1.5),
             box(0.04, 1.0, 4.0, 0, te[1] + 0.3, 4.0),
             box(near / k, -0.05, 1.05, 0, max(0.02, height), 0.6)]
    dist = field.add("Distance")
    field.setNumbers(dist, "CurvesList", body + [base])
    grow = field.add("Threshold")
    for name, value in (("InField", dist), ("SizeMin", 0.008 * k), ("SizeMax", 0.6 * k),
                        ("DistMin", 0.04), ("DistMax", 5.0)):
        field.setNumber(grow, name, value)
    low = field.add("Min")
    field.setNumbers(low, "FieldsList", boxes + [grow])
    field.setAsBackgroundMesh(low)
    for name in ("MeshSizeExtendFromBoundary", "MeshSizeFromPoints", "MeshSizeFromCurvature"):
        gmsh.option.setNumber("Mesh." + name, 0)

    # Boundary layers: on the wing, and on the ground, where the air outruns the belt under the wing
    gap = height + min(0.0, place(section(), alpha, height)[:, 1].min() - height)
    def layer(curves, first, ratio, thick, fan=None, ends=None, skip=None):
        f = field.add("BoundaryLayer")
        field.setNumbers(f, "CurvesList", curves)
        for name, value in (("Size", first), ("Ratio", ratio), ("Quads", 1), ("Thickness", thick)):
            field.setNumber(f, name, value)
        if fan:
            field.setNumbers(f, "FanPointsList", fan)
            field.setNumbers(f, "FanPointsSizesList", [max(4, round(7 / k))] * len(fan))
        if skip:
            field.setNumbers(f, "ExcludedSurfacesList", [skip])
        if ends:
            field.setNumbers(f, "PointsList", ends)
        field.setAsBoundaryLayer(f)
    ratio = 1 + 0.2 * k ** 0.7
    layer(body + [base], wall_y * k, ratio, min(0.02, 0.36 * gap), fan=[pts[0], pts[-1]], skip=inside)
    if three_d and inner_layer:       # beyond the tip the section is open air: grow the thin cells inwards there too
        layer(body + [base], wall_y * k, 1.5, 0.0028, skip=air)
    layer(ground, ground_y * k, ratio, min(0.02, 0.30 * gap), ends=[g[0], g[-1]])
    gmsh.option.setNumber("Mesh.Algorithm", 6)

    if three_d:
        zs = span_stations(k if spans is None else spans)
        inner = [z for z in zs if z <= SPAN + 1e-9]
        outer = [z for z in zs if z >= SPAN - 1e-9]

        def pull(surface, stations):
            depth = stations[-1] - stations[0]
            made = geo.extrude([(2, surface)], 0, 0, depth, [1] * (len(stations) - 1),
                               [(z - stations[0]) / depth for z in stations[1:]], recombine=True)
            return made[0][1], made[1][1]
        # Air and wing section are both swept to the tip, then on to the tunnel wall. The part of the
        # section inside the wing is meshed so the two sides match, but left out of the saved air.
        air_tip, air_in = pull(air, inner)
        section_tip, solid = pull(inside, inner)
        _, air_out = pull(air_tip, outer)
        _, section_out = pull(section_tip, outer)
        geo.synchronize()
        volumes = [air_in, air_out, section_out]
        names = classify(volumes, top, x0, x1, TUNNEL)
    else:
        ext = geo.extrude([(2, air)], 0, 0, 0.1, [1], recombine=True)
        geo.synchronize()
        volumes = [ext[1][1]]
        names = classify(volumes, top, x0, x1, 0.1)
    for name, tags in names.items():
        gmsh.model.addPhysicalGroup(2, tags, name=name)
    gmsh.model.addPhysicalGroup(3, volumes, name="air")
    gmsh.model.mesh.generate(3)
    gmsh.option.setNumber("Mesh.MshFileVersion", 2.2)
    gmsh.option.setNumber("Mesh.Binary", 0)
    kinds = {}
    for v in volumes:
        for t, n in zip(*gmsh.model.mesh.getElements(3, v)[:2]):
            kind = gmsh.model.mesh.getElementProperties(t)[0]
            kinds[kind] = kinds.get(kind, 0) + len(n)
    gmsh.write(str(out))
    gmsh.finalize()
    return kinds


def span_stations(k):
    """Spanwise planes: fine at the endplate, coarse at the centreline and the tunnel wall."""
    def side(length, first, ratio, largest):
        steps, total = [], 0.0
        while total < length:
            steps.append(min(first * ratio ** len(steps), largest))
            total += steps[-1]
        return np.r_[0, np.cumsum(steps)] * length / total
    inner = side(SPAN, 0.006 * k, 1.18, 0.12 * k)
    outer = side(TUNNEL - SPAN, 0.006 * k, 1.22, 0.35 * k)
    return np.r_[(SPAN - inner)[::-1], (SPAN + outer)[1:]]


def classify(volumes, top, x0, x1, depth):
    """Name every outside face of the air from where it sits."""
    names = {}
    for _, s in gmsh.model.getEntities(2):
        up, _ = gmsh.model.getAdjacencies(2, s)
        if sum(v in volumes for v in up) != 1:
            continue
        a = gmsh.model.getBoundingBox(2, s)
        flat = lambda i, v: abs(a[i] - v) < 1e-4 and abs(a[i + 3] - v) < 1e-4
        name = ("back" if flat(2, 0) else "front" if flat(2, depth) else "inlet" if flat(0, x0)
                else "outlet" if flat(0, x1) else "ground" if flat(1, 0) else "roof" if flat(1, top)
                else "tip" if flat(2, SPAN) else "wing")
        names.setdefault(name, []).append(s)
    return names


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--alpha", type=float, default=1.0)
    p.add_argument("--height", type=float, default=0.224)
    p.add_argument("--level", default="medium", choices=LEVELS)
    p.add_argument("--three-d", action="store_true")
    p.add_argument("--wall-y", type=float, default=4e-5)
    p.add_argument("--out", default="wing.msh")
    a = p.parse_args()
    print(build(a.alpha, a.height, a.level, a.out, a.three_d, a.wall_y))
