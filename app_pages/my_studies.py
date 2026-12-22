"""My Studies: whole experiments written up. The first: a real front wing in OpenFOAM against its wind tunnel."""
import altair as alt
import pandas as pd
import streamlit as st

import front_wing as F
from charts import dress
from style import stat_strip
from ui_kit import board, section

CFD, TUNNEL, OTHER = "#e10600", "#27b4d2", "#e8b33a"
data = F.study()
exp = data["experiment"]
mm = lambda h: f"{h * F.CHORD_MM:.0f} mm"
wing = F.three_d()
flat = {r["height"]: r for r in data["sweep"] if r["alpha"] == 1}
centre = dict(zip(exp["sectional_cl"]["h"], exp["sectional_cl"]["experiment"]))
whole = dict(zip(exp["cl_height"]["h"], exp["cl_height"]["fixed"]))
gap = lambda solved, measured: solved / measured - 1
shared = [r for r in wing if r["height"] in centre]
miss_2d = [gap(flat[r["height"]]["cl"], centre[r["height"]]) for r in shared]
miss_3d = [gap(r["span"][0][1], centre[r["height"]]) for r in shared]
top = max(r["cl_wing"] for r in wing)
good = [r["height"] for r in wing if r["cl_wing"] > 0.99 * top]       # heights too close to call
best = f"{good[0] * F.CHORD_MM:.0f} to {mm(good[-1])}" if len(good) > 1 else mm(good[0])
percent = lambda v: f"{round(v * 100):+d}%" if round(v * 100) else "0%"
cases = len(data["sweep"]) + len(data["sa"]) + sum(g["level"] != "medium" for g in data["grid"]) + len(data["three_d"])

st.subheader("Study 1: how a front wing's downforce changes with height and angle")
st.caption("December 2026 · OpenFOAM on free cloud computers · checked against wind tunnel data from 2001")
stat_strip([
    ("Cases solved", f"{cases}", f"{cases - len(data['three_d'])} in 2D, {len(data['three_d'])} in 3D", False),
    ("Best ride height", best, "3D wing at 1°", True),
    ("2D error, mid-wing", f"{sum(map(abs, miss_2d)) / len(miss_2d):.0%}", "average gap to the tunnel", False),
    ("3D error, mid-wing", f"{sum(map(abs, miss_3d)) / len(miss_3d):.0%}", "average gap to the tunnel", False),
])

section("The question")
st.markdown("A front wing makes more downforce as it gets closer to the road, but only up to a point. **Where is that "
            "point, why does it exist, and can a free simulation find it?** The wing is the main element of the 1998 "
            "Tyrrell's front wing, because its shape and its wind tunnel results are both published.")

section("How it was done")
board([("Step", "label"), ("What was done", "text")], [
    {"colour": CFD, "cells": [("1. Shape", ""), "The wing's 88 measured surface points, copied from the thesis and set at each angle and height."]},
    {"colour": CFD, "cells": [("2. Mesh", ""), "The air split into small cells, thinnest against the wing and the road, where the flow changes fastest."]},
    {"colour": CFD, "cells": [("3. Solve", ""), "OpenFOAM's steady solver with the road moving at car speed, as in the tunnel."]},
    {"colour": CFD, "cells": [("4. Sweep", ""), "Seven angles and nine heights in 2D, then the whole wing with endplates in 3D at eight heights."]},
    {"colour": CFD, "cells": [("5. Check", ""), "Finer meshes, a second turbulence model, and the tunnel's forces and surface pressures."]},
])

section("What happened: the air lets go", "The same wing at 1°, high and low. Blue behind the wing is slow, separated air.")
for column, h in zip(st.columns(2), (0.313, 0.067)):
    row = flat[h]
    column.markdown(F.flow_svg(1, h, "Air speed"), unsafe_allow_html=True)
    column.caption(f"{mm(h)}: " + (f"the air lets go {row['separation']:.0%} of the way along the underside."
                                   if row["separation"] else "the air follows the wing to its tail."))
st.markdown(F.ramp_key("Air speed"), unsafe_allow_html=True)

section("2D, 3D and the wind tunnel", "Downforce at the middle of the wing, at 1°. The 3D line is the same wing with its tips and endplates.")
rows = [(h, r["cl"], "OpenFOAM, 2D") for h, r in flat.items()]
rows += [(r["height"], r["span"][0][1], "OpenFOAM, 3D") for r in wing]
rows += [(h, v, "Wind tunnel") for h, v in centre.items()]
df = pd.DataFrame(rows, columns=["h", "Downforce, Cl", "Source"])
df["Ride height (mm)"] = df["h"] * F.CHORD_MM
names = ["OpenFOAM, 3D", "OpenFOAM, 2D", "Wind tunnel"]
base = alt.Chart(df).encode(
    x=alt.X("Ride height (mm):Q", scale=alt.Scale(domain=[0, 195])),
    y=alt.Y("Downforce, Cl:Q", scale=alt.Scale(domain=[0.8, 1.6])),
    color=alt.Color("Source:N", scale=alt.Scale(domain=names, range=[CFD, OTHER, TUNNEL]), legend=alt.Legend(orient="top", title=None)),
    tooltip=["Source:N", alt.Tooltip("Ride height (mm):Q", format=".0f"), alt.Tooltip("Downforce, Cl:Q", format=".3f")])
st.altair_chart(dress(base.transform_filter("datum.Source != 'Wind tunnel'").mark_line(strokeWidth=2.5, point=alt.OverlayMarkDef(size=30))
                      + base.transform_filter("datum.Source == 'Wind tunnel'").mark_point(size=110, filled=True)).properties(height=340),
                use_container_width=True)

section("The whole wing", "Pressure on the 3D wing at 37 mm. Red pulls it down.")
F.wing_3d(next(r for r in wing if r["height"] == 0.134), st.session_state.get("dark", True), height=380)
st.markdown(F.ramp_key("Pressure"), unsafe_allow_html=True)

section("How close is it?", "3D against the tunnel at 1°, for the whole wing and for its middle.")
rows = []
for r in reversed(wing):
    h, mid = r["height"], r["span"][0][1]
    a = gap(r["cl_wing"], whole[h])
    b = gap(mid, centre[h]) if h in centre else None
    rows.append({"colour": CFD, "cells": [
        (mm(h), f"{h:g} chords"), (whole[h], f"{whole[h]:.2f}"), (r["cl_wing"], f"{r['cl_wing']:.2f}"), (abs(a), percent(a)),
        f"{centre[h]:.2f}" if b is not None else "not measured", f"{mid:.2f}", percent(b) if b is not None else "–"]})
board([("Ride height", "label"), ("Whole wing, tunnel", "bar"), ("Whole wing, 3D", "bar"), ("Gap", "scale_low"),
       ("Middle, tunnel", "text"), ("Middle, 3D", "text"), ("Gap", "text")], rows)
st.caption("The tunnel's whole-wing numbers are from tests where a strip near the nose made the air turbulent, as the simulation assumes.")

section("What went wrong", "What broke, why, and what was changed.")
board([("Problem", "label"), ("Cause", "text"), ("Fix", "text")], [
    {"colour": OTHER, "cells": [("The first 3D runs crashed", ""), "The pressure was not solved tightly enough during the slow start.",
                                "A stricter pressure solver."]},
    {"colour": OTHER, "cells": [("The finest 2D mesh crashed", ""), "Cells on the road behind the wing shrank to 0.00006 chords, beside far larger ones.",
                                "Spacing that shrinks evenly on every mesh. The rerun is not in yet."]},
    {"colour": OTHER, "cells": [("The finer 3D mesh crashed at 19 mm", ""), "It blew up soon after switching to the accurate settings.",
                                "A calmer second stage. The rerun is not in yet."]},
])

section("How far to trust it")
grid = {(g["height"], g["level"]): g["cl"] for g in data["grid"]}
mesh = [abs(gap(grid[h, "fine"], grid[h, "medium"])) for h in (0.09, 0.224)]
sa = max(abs(gap(r["cl"], flat[r["height"]]["cl"])) for r in data["sa"])
finer = wing[0]["level"] == "medium"
st.markdown(f"""
- **The trend is solid.** Downforce rises, peaks and falls in 2D, in 3D and in the tunnel, and the peaks sit within about 12 mm of each other.
- **The mesh still matters.** Doubling the 2D cells moves the answer by {min(mesh):.1%} to {max(mesh):.1%}. {"The 3D numbers are from the finer of two meshes." if finer else "The 3D numbers are from the coarser of two meshes, and the finer set is still being solved."}
- **So does the turbulence model.** Two standard models differ by up to {sa:.0%} close to the road.
- **The whole wing reads low.** The middle is close, so the missing downforce is probably towards the tips. The endplates were simplified to thin flat sheets, which could be part of it.
- **Steep and low is uncertain.** From 3° upwards, the lowest heights stall and never settle, so those numbers are averages.
- **The tunnel data has limits too.** Most of it was read off printed graphs, to about 0.01 in downforce.
""")

section("The answer")
st.markdown(f"At 1°, this wing works best at **{best}** in the 3D simulation, against 25 to 31 mm in the tunnel. Lower than that, the air "
            "under the wing has to slow down too sharply towards the tail and lets go. Adding the tips and endplates cut the average error at the "
            f"middle of the wing from {sum(map(abs, miss_2d)) / len(miss_2d):.0%} to {sum(map(abs, miss_3d)) / len(miss_3d):.0%}.")

a, b, c = st.columns(3)
a.page_link("app_pages/front_wing_study.py", label="Try every angle and height", icon=":material/tune:")
b.page_link("app_pages/academy_m4.py", label="Learn it: Academy 4.4", icon=":material/school:", query_params={"ch": "4.4"})
c.page_link("https://github.com/abeeryaseer24/f1-podium-predictor/tree/front-wing-cfd/cfd/front_wing",
            label="Simulation code on GitHub", icon=":material/code:")
st.caption("Wing shape and tunnel data: [J. Zerihan, An investigation into the aerodynamics of wings in ground effect, PhD thesis, "
           "University of Southampton, 2001](https://eprints.soton.ac.uk/426058).")
