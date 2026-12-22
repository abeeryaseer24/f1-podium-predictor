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


def main(folder):
    folder.mkdir(parents=True, exist_ok=True)
    study = {"sweep": [], "sa": [], "grid": [], "three_d": []}
    pictures = {}
    for path in sorted((HERE / "results").glob("*.json")):
        d = json.loads(path.read_text())
        level, sa = d.get("level", "medium"), d.get("model") == "SpalartAllmaras"
        if d.get("three_d"):
            study["three_d"].append({**short(d), "level": level, "cl_wing": d["cl_wing"], "span": d["span"]})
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
