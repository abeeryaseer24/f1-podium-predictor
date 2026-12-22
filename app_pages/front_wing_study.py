"""Front Wing Study: how a front wing's downforce changes with its angle and its height, solved in OpenFOAM."""
import altair as alt
import pandas as pd
import streamlit as st

import front_wing as F
from charts import dress
from style import stat_strip
from ui_kit import board, heat, section

CFD, TUNNEL, OTHER = "#e10600", "#27b4d2", "#e8b33a"
data = F.study()
exp = data["experiment"]
heights = sorted({r["height"] for r in data["sweep"] if r["alpha"] == 3})
angles = sorted({r["alpha"] for r in data["sweep"]})

st.caption("The 1998 Tyrrell's main front-wing element, without its flap. Pick a height and an angle.")
c1, c2, c3 = st.columns([3, 3, 2], vertical_alignment="center")
height = c1.select_slider("Ride height", heights, 0.224, key="fw_h",
                          format_func=lambda h: f"{h * F.CHORD_MM:.0f} mm")
alpha = c2.select_slider("Wing angle", angles, 1, key="fw_a", format_func=lambda a: f"{a}°")
view = c3.radio("Show", list(F.RAMPS), horizontal=True, key="fw_v")
now = F.case(alpha, height)
steady = now["cl_std"] <= F.STEADY

st.markdown(F.flow_svg(alpha, height, view) + F.ramp_key(view), unsafe_allow_html=True)

best = max((r for r in data["sweep"] if r["alpha"] == alpha), key=lambda r: r["cl"])
tunnel = F.tunnel_cl(alpha, height)
stat_strip([
    ("Downforce, Cl", f"{now['cl']:.2f}", "OpenFOAM, 2D section" + ("" if steady else f" · wobbles ±{now['cl_std']:.2f}"), True),
    ("Wind tunnel, CL", f"{tunnel:.2f}" if tunnel else "–", "the whole 3D wing" if tunnel else "not tested here", False),
    ("Best height at this angle", f"{best['height'] * F.CHORD_MM:.0f} mm", f"Cl {best['cl']:.2f}", False),
    ("Air lets go at", f"{now['separation']:.0%} chord" if now["separation"] else "Nowhere",
     "along the underside" if now["separation"] else "attached to the trailing edge", False),
])
if not steady:
    st.caption("The air is stalled and unsteady here, so this is an average and less certain than the rest.")

section("Lower is better, until it isn't", "Downforce against ride height at 1°. The dots are measured at the wing's centre.")
sec = exp["sectional_cl"]
rows = [(r["height"], r["cl"], "OpenFOAM, k-ω SST") for r in data["sweep"] if r["alpha"] == 1]
rows += [(r["height"], r["cl"], "OpenFOAM, Spalart-Allmaras") for r in data["sa"]]
rows += [(h, v, "Wind tunnel") for h, v in zip(sec["h"], sec["experiment"])]
df = pd.DataFrame(rows, columns=["h", "Downforce, Cl", "Source"])
df["Ride height (mm)"] = df["h"] * F.CHORD_MM
names = ["OpenFOAM, k-ω SST", "OpenFOAM, Spalart-Allmaras", "Wind tunnel"]
base = alt.Chart(df).encode(
    x=alt.X("Ride height (mm):Q", scale=alt.Scale(domain=[0, 195])),
    y=alt.Y("Downforce, Cl:Q", scale=alt.Scale(domain=[0.8, 1.8])),
    color=alt.Color("Source:N", scale=alt.Scale(domain=names, range=[CFD, OTHER, TUNNEL]), legend=alt.Legend(orient="top", title=None)),
    tooltip=["Source:N", alt.Tooltip("Ride height (mm):Q", format=".0f"), alt.Tooltip("Downforce, Cl:Q", format=".3f")])
st.altair_chart(dress(base.transform_filter("datum.Source != 'Wind tunnel'").mark_line(strokeWidth=2.5, point=alt.OverlayMarkDef(size=30))
                      + base.transform_filter("datum.Source == 'Wind tunnel'").mark_point(size=110, filled=True)).properties(height=330),
                use_container_width=True)

section("Where the downforce comes from", f"Pressure along the wing at {alpha}° and {height * F.CHORD_MM:.0f} mm. "
        "Up is suction; the gap between the lines is the downforce.")
taps = exp["cp"].get(f"{height:g}") if alpha == 1 else None
rows = [(x, cp, f"OpenFOAM, {side}") for key, side in (("suction", "underside"), ("pressure", "top"))
        for x, cp in zip(*now[key])]
rows += [(x, cp, "Wind tunnel") for key in ("suction", "pressure") if taps and key in taps for x, cp in zip(*taps[key])]
df = pd.DataFrame(rows, columns=["Along the wing (0 = nose, 1 = tail)", "Pressure, Cp", "Source"])
names = ["OpenFOAM, underside", "OpenFOAM, top"] + (["Wind tunnel"] if taps else [])
base = alt.Chart(df).encode(
    x=alt.X("Along the wing (0 = nose, 1 = tail):Q", scale=alt.Scale(domain=[0, 1])),
    y=alt.Y("Pressure, Cp:Q", scale=alt.Scale(reverse=True)),
    color=alt.Color("Source:N", scale=alt.Scale(domain=names, range=[CFD, OTHER, TUNNEL][:len(names)]), legend=alt.Legend(orient="top", title=None)),
    order="Along the wing (0 = nose, 1 = tail):Q",
    tooltip=["Source:N", alt.Tooltip("Pressure, Cp:Q", format=".2f")])
st.altair_chart(dress(base.transform_filter("datum.Source != 'Wind tunnel'").mark_line(strokeWidth=2.5)
                      + base.transform_filter("datum.Source == 'Wind tunnel'").mark_point(size=70, filled=True)).properties(height=330),
                use_container_width=True)
if not taps:
    st.caption("Measured pressures are shown at 1° and 37, 63 or 125 mm.")

solved = F.three_d()
if solved:
    section("The whole wing in 3D", "Both halves with their endplates, at 1°. Colour is the pressure on the surface: red pulls the wing down.")
    near = min(solved, key=lambda r: abs(r["height"] - height))
    F.wing_3d(near, st.session_state.get("dark", True))
    st.markdown(F.ramp_key("Pressure"), unsafe_allow_html=True)
    st.caption(f"Shown at {near['height'] * F.CHORD_MM:.0f} mm. The middle works hardest: Cl {near['span'][0][1]:.2f} there, "
               f"{near['cl_wing']:.2f} for the whole wing, because air leaks round the tips.")
    cl = exp["cl_height"]
    rows = [(r["height"], r["cl"], "OpenFOAM, 3D") for r in solved]
    rows += [(h, v, name) for key, name in (("fixed", "Wind tunnel, tripped"), ("free", "Wind tunnel, clean"))
             for h, v in zip(cl["h"], cl[key])]
    df = pd.DataFrame(rows, columns=["h", "Downforce, CL", "Source"])
    df["Ride height (mm)"] = df["h"] * F.CHORD_MM
    names = ["OpenFOAM, 3D", "Wind tunnel, tripped", "Wind tunnel, clean"]
    base = alt.Chart(df).encode(
        x=alt.X("Ride height (mm):Q", scale=alt.Scale(domain=[0, 195])),
        y=alt.Y("Downforce, CL:Q", scale=alt.Scale(domain=[0.6, 1.8])),
        color=alt.Color("Source:N", scale=alt.Scale(domain=names, range=[CFD, TUNNEL, OTHER]), legend=alt.Legend(orient="top", title=None)),
        tooltip=["Source:N", alt.Tooltip("Ride height (mm):Q", format=".0f"), alt.Tooltip("Downforce, CL:Q", format=".3f")])
    st.altair_chart(dress(base.transform_filter("datum.Source == 'OpenFOAM, 3D'").mark_line(strokeWidth=2.5, point=alt.OverlayMarkDef(size=30))
                          + base.transform_filter("datum.Source != 'OpenFOAM, 3D'").mark_point(size=90, filled=True)).properties(height=330),
                    use_container_width=True)
    st.caption("Tripped means a strip near the nose made the air turbulent from the start, which is what the simulation assumes, "
               "so those are the dots to compare with.")

section("Every case", "Downforce (Cl) at each angle and height. A ~ marks a stalled, unsteady case.")
top, low = max(r["cl"] for r in data["sweep"]), min(r["cl"] for r in data["sweep"])
cells = {(f"{r['alpha']}°", f"{r['height'] * F.CHORD_MM:.0f} mm"):
         (("~" if r["cl_std"] > F.STEADY else "") + f"{r['cl']:.2f}", (r["cl"] - low) / (top - low))
         for r in data["sweep"] if r["height"] in heights}
heat([f"{a}°" for a in angles], [f"{h * F.CHORD_MM:.0f} mm" for h in heights], cells, legend=("Less downforce", "More downforce"))

section("How close is it?", "The simulated section against the pressure taps at the wing's centre, at 1°.")
rows = []
for h, measured in zip(sec["h"], sec["experiment"]):
    solved = F.case(1, h)["cl"]
    gap = solved / measured - 1
    rows.append({"colour": CFD, "cells": [(f"{h * F.CHORD_MM:.0f} mm", f"{h:g} chords"), (measured, f"{measured:.2f}"),
                                          (solved, f"{solved:.2f}"), (abs(gap), f"{gap:+.0%}")]})
board([("Ride height", "label"), ("Wind tunnel", "bar"), ("OpenFOAM", "bar"), ("Difference", "scale_low")], rows)
st.caption("The simulated section has no wing tips, so it should read a little high. Doubling the number of mesh "
           "cells lowers it by 1.5 to 2.7%.")

left, right = st.columns([3, 2], vertical_alignment="center")
left.caption(f"Ride heights are for the full-size car. Tunnel data: [J. Zerihan, University of Southampton, 2001]"
             f"(https://eprints.soton.ac.uk/426058).")
right.page_link("app_pages/academy_m4.py", label="Learn it: Academy 4.4 The front wing",
                icon=":material/school:", query_params={"ch": "4.4"})
