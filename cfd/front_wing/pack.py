"""Pack the solved cases and the wind tunnel data into the two small files the app reads.

python pack.py <the app's data folder>
"""
import json
import sys
from pathlib import Path

import numpy as np

import mesh

HERE = Path(__file__).parent
KEEP = ("alpha", "height", "cl", "cd", "cl_std", "separation", "cells", "yplus_max")
SPEED_TOP, CP_RANGE = 2.2, (-4.0, 1.0)


def short(d):
    row = {k: (round(d[k], 5) if isinstance(d[k], float) else d[k]) for k in KEEP}
    for side in ("suction", "pressure"):
        x, cp = np.array(d["cp_" + side])
        i = np.unique(np.linspace(0, len(x) - 1, 90).astype(int))
        row[side] = [np.round(x[i], 3).tolist(), np.round(cp[i], 3).tolist()]
    return row


def skin(path, height):
    """The pressure on the 3D wing as a grid: points round the section by stations along the span."""
    f = np.load(path)
    p, cp = f["xyz"].astype(float), f["cp"].astype(float)
    line = mesh.place(mesh.section(), 1.0, height)
    line = np.vstack([line, line[:1]])
    step = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]
    p, cp = p[order := np.argsort(p[:, 2], kind="stable")], cp[order]
    stations, wanted = np.linspace(0, step[-1], 81), []
    rows = np.split(np.arange(len(p)), np.flatnonzero(np.diff(p[:, 2]) > 1e-4) + 1)
    for row in rows:
        # where each face centre sits along the outline
        a, b = line[:-1], line[1:]
        d = b - a
        t = np.clip(((p[row, None, :2] - a) * d).sum(2) / (d ** 2).sum(1), 0, 1)
        gap = np.hypot(*np.moveaxis(a + t[..., None] * d - p[row, None, :2], 2, 0))
        k = gap.argmin(1)
        s = step[k] + t[np.arange(len(row)), k] * np.hypot(*d[k].T)
        o = np.argsort(s)
        wanted.append(np.interp(stations, s[o], cp[row][o], period=step[-1]).round(2).tolist())
    ring = np.column_stack([np.interp(stations, step, line[:, i]) for i in (0, 1)])
    base = mesh.place(np.array([[0.0, 0.0]]), 1.0, height)[0, 1]
    x0, x1, y0, y1 = mesh.PLATE
    return {"ring": ring.round(4).tolist(), "z": [round(float(p[r, 2].mean()), 4) for r in rows], "cp": wanted,
            "plate": [x0, x1, round(base + y0, 4), round(base + y1, 4)], "tip": round(mesh.SPAN, 4)}


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    study = {"sweep": [], "sa": [], "grid": [], "three_d": []}
    pictures = {}
    for path in sorted((HERE / "results").glob("*.json")):
        d = json.loads(path.read_text())
        level, sa = d.get("level", "medium"), d.get("model") == "SpalartAllmaras"
        if d.get("three_d"):
            study["three_d"].append({**short(d), "level": level, "cl_wing": round(d["cl_wing"], 5), "span": d["span"],
                                     "skin": skin(path.with_suffix("").as_posix() + ".surface.npz", d["height"])})
            continue
        if sa and level == "medium":
            study["sa"].append(short(d))
        if not sa and d["alpha"] == 1 and d["height"] in (0.09, 0.224):
            study["grid"].append({k: d[k] for k in ("height", "cells", "cl", "cd")} | {"level": level})
        if not sa and level == "medium":
            study["sweep"].append(short(d))
            f = np.load(path.with_suffix("").as_posix() + ".flow.npz")
            speed, cp = np.hypot(f["u"].astype(float), f["v"].astype(float)), f["cp"].astype(float)
            pack = lambda v, lo, hi: np.nan_to_num(1 + 254 * np.clip((v - lo) / (hi - lo), 0, 1), nan=0).astype("u1")
            pictures[f"{d['alpha']:g}_{d['height']:g}"] = np.stack([pack(speed, 0, SPEED_TOP), pack(cp, *CP_RANGE)])
    study["experiment"] = json.loads((HERE / "experiment.json").read_text())
    study["section"] = np.round(mesh.smooth(mesh.section(), 0.5), 4).tolist()
    (folder / "study.json").write_text(json.dumps(study, separators=(",", ":")))
    np.savez_compressed(folder / "flow.npz", **pictures)
    print({k: len(v) for k, v in study.items()}, [(p.name, p.stat().st_size // 1024) for p in folder.iterdir()])


if __name__ == "__main__":
    main(Path(sys.argv[1]))
