"""Front Wing Study: OpenFOAM results for a 1998 Tyrrell front wing, next to its wind tunnel tests.

The cases are solved offline (cfd/front_wing on the front-wing-cfd branch) and packed into
data/front_wing. The section, the tunnel forces and the pressures are from J. Zerihan's PhD thesis
(University of Southampton, 2001).
"""
import base64
import io
import json
import math
from pathlib import Path

import numpy as np
import streamlit as st
from PIL import Image

FOLDER = Path(__file__).resolve().parent.parent / "data" / "front_wing"
WINDOW = (-0.35, 1.75, 0.0, 0.75)        # what the flow pictures cover, in chords
CHORD_MM = 223.4 / 0.8                   # the real car's wing: the tunnel model is 80% scale
SPEED_TOP, CP_RANGE = 2.2, (-4.0, 1.0)   # the scales the pictures were packed with
STEADY = 0.02                            # more wobble than this in Cl and a case is marked unsteady

RAMPS = {
    "Air speed": [(0, "#14213d"), (.25, "#2563a8"), (.45, "#4fb3bf"), (.6, "#f2e8a0"), (.78, "#f08a3c"), (1, "#c1121f")],
    "Pressure": [(0, "#c1121f"), (.35, "#f08a3c"), (.6, "#f2e8a0"), (.8, "#e8ecef"), (1, "#2563a8")],
}


@st.cache_data(show_spinner=False)
def study():
    return json.loads((FOLDER / "study.json").read_text())


@st.cache_resource(show_spinner=False)
def pictures():
    with np.load(FOLDER / "flow.npz") as f:
        return {k: f[k] for k in f.files}


def case(alpha, height):
    return next((r for r in study()["sweep"] if r["alpha"] == alpha and r["height"] == height), None)


def tunnel_cl(alpha, height):
    """The whole wing's downforce in the tunnel, or None where it was not tested."""
    t = study()["experiment"]["cl_incidence"]
    row = t["alpha"].get(str(alpha))
    return row[t["h"].index(height)] if row and height in t["h"] else None


def outline(alpha, height):
    """The section turned to an incidence about its quarter chord and set at a ride height."""
    pts = np.array(study()["section"])

    def turn(degrees):
        a = math.radians(degrees)
        d = pts - [0.25, 0]
        return np.column_stack([d[:, 0] * math.cos(a) - d[:, 1] * math.sin(a) + 0.25,
                                d[:, 0] * math.sin(a) + d[:, 1] * math.cos(a)])
    return turn(alpha - 1) + [0, height - turn(-1)[:, 1].min()]


@st.cache_data(show_spinner=False, max_entries=200)
def flow_svg(alpha, height, view):
    """The solved air round the wing as one picture: colours, the wing, the moving ground."""
    values = pictures()[f"{alpha:g}_{height:g}"][0 if view == "Air speed" else 1]
    stops = RAMPS[view]
    at = [s for s, _ in stops]
    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c in stops], float)
    level = np.clip((values.astype(float) - 1) / 254, 0, 1)
    image = np.stack([np.interp(level, at, rgb[:, i]) for i in range(3)], -1).astype("u1")[::-1]
    data = io.BytesIO()
    Image.fromarray(image).resize((1260, 450), Image.BICUBIC).save(data, "JPEG", quality=88)
    x0, x1, y0, y1 = WINDOW
    px = lambda p: f"{(p[0] - x0) / (x1 - x0) * 1260:.1f},{(y1 - p[1]) / (y1 - y0) * 450:.1f}"
    shape = " ".join(px(p) for p in outline(alpha, height))
    name = f"{view} round the front wing at {alpha} degrees and a ride height of {height} chords"
    return (f'<svg viewBox="0 0 1260 470" role="img" aria-label="{name}" style="width:100%;height:auto;'
            f'display:block;border-radius:14px"><image width="1260" height="450" '
            f'href="data:image/jpeg;base64,{base64.b64encode(data.getvalue()).decode()}"/>'
            f'<polygon points="{shape}" fill="#101018" stroke="#101018" stroke-width="5" stroke-linejoin="round"/>'
            f'<rect y="450" width="1260" height="20" fill="#33333f"/></svg>')


def ramp_key(view):
    """The colour scale under the picture."""
    stops = ",".join(f"{c} {s * 100:.0f}%" for s, c in RAMPS[view])
    low, high = (("0", f"{SPEED_TOP:g}× car speed") if view == "Air speed"
                 else (f"Cp {CP_RANGE[0]:g} (suction)", f"Cp +{CP_RANGE[1]:g} (pushing)"))
    return (f'<div class="kt-key"><span>{low}</span><span class="ramp" style="background:'
            f'linear-gradient(90deg,{stops})"></span><span>{high}</span></div>')
