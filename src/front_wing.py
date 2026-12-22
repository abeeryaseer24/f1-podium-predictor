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
import streamlit.components.v1 as components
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


def stamp(name):
    """Changes when a new study is packed, so a running app drops the old one."""
    return (FOLDER / name).stat().st_mtime_ns


@st.cache_data(show_spinner=False, max_entries=1)
def load_study(version):
    return json.loads((FOLDER / "study.json").read_text())


def study():
    return load_study(stamp("study.json"))


@st.cache_resource(show_spinner=False, max_entries=1)
def load_pictures(version):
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


def flow_svg(alpha, height, view):
    """The solved air round the wing as one picture: colours, the wing, the moving ground."""
    return draw_flow(alpha, height, view, stamp("flow.npz"))


@st.cache_data(show_spinner=False, max_entries=200)
def draw_flow(alpha, height, view, version):
    values = load_pictures(version)[f"{alpha:g}_{height:g}"][0 if view == "Air speed" else 1]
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


def three_d():
    """The 3D cases, lowest first, all on one mesh: the finest one solved at every height."""
    solved = {level: sorted((r for r in study()["three_d"] if r["level"] == level), key=lambda r: r["height"])
              for level in ("medium", "coarse")}
    return solved["medium"] if len(solved["medium"]) == len(solved["coarse"]) else solved["coarse"]


def wing_3d(row, dark=True, height=430):
    """The whole wing to turn round, coloured by the pressure OpenFOAM found on it."""
    data = {**row["skin"], "stops": RAMPS["Pressure"], "range": CP_RANGE, "dark": dark}
    components.html(PAGE.replace("__DATA__", json.dumps(data)).replace(
        "__THREE__", "https://cdn.jsdelivr.net/npm/three@0.160.0"), height=height)


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><style>
 html,body{margin:0;height:100%;overflow:hidden;font-family:Inter,system-ui,sans-serif}
 #wrap{position:relative;height:100%;border-radius:14px;overflow:hidden}canvas{display:block}
 #bar{position:absolute;left:12px;bottom:12px;display:flex;gap:8px}
 button{font:600 12px Inter,system-ui,sans-serif;padding:9px 14px;border-radius:999px;cursor:pointer;border:1px solid var(--b);background:var(--p);color:var(--t)}
 #hint{position:absolute;right:14px;bottom:20px;font-size:11px;color:var(--m);pointer-events:none}
</style><script type="importmap">{"imports":{"three":"__THREE__/build/three.module.js","three/addons/":"__THREE__/examples/jsm/"}}</script>
</head><body><div id="wrap"><div id="bar"><button id="under">Underside</button><button id="top">Top</button></div>
<div id="hint">Drag to turn · scroll to zoom</div></div>
<script type="module">
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
const D=__DATA__;
const T=D.dark?{bg:"#0f0f16",p:"#1e1e29",b:"#2c2c3a",t:"#f5f5f7",m:"#a3a3b2",g:"#2b2b36",grid:"#3a3a48"}
              :{bg:"#f0f0ec",p:"#ffffff",b:"#d9d9d4",t:"#15151e",m:"#55556a",g:"#d6d6d0",grid:"#bdbdb6"};
const wrap=document.getElementById("wrap");for(const[k,v]of Object.entries(T))wrap.style.setProperty("--"+k,v);
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));
wrap.insertBefore(renderer.domElement,wrap.firstChild);
const scene=new THREE.Scene();scene.background=new THREE.Color(T.bg);
const camera=new THREE.PerspectiveCamera(35,1,.01,100);
const stops=D.stops.map(([s,c])=>[s,new THREE.Color(c)]);
function colour(cp){const v=Math.min(1,Math.max(0,(cp-D.range[0])/(D.range[1]-D.range[0])));
  for(let i=1;i<stops.length;i++)if(v<=stops[i][0]){const[a,ca]=stops[i-1],[b,cb]=stops[i];return ca.clone().lerp(cb,(v-a)/(b-a));}
  return stops[stops.length-1][1];}
// Stations from one tip to the other: the solved half and its mirror image. The half is solved at the
// middle of each strip, so its ends are carried out to the centreline and the tip.
const half=D.z.map((z,i)=>[z,D.cp[i]]);half.push([D.tip,D.cp[D.cp.length-1]]);
const rows=[...half.map(([z,c])=>[-z,c]).reverse(),...half],n=D.ring.length,pos=[],col=[],idx=[];
for(const[z,cps]of rows)D.ring.forEach(([x,y],i)=>{pos.push(x,y,z);const c=colour(cps[i]);col.push(c.r,c.g,c.b);});
for(let r=0;r+1<rows.length;r++)for(let i=0;i+1<n;i++){const a=r*n+i,b=a+n;idx.push(a,b,a+1,a+1,b,b+1);}
const geo=new THREE.BufferGeometry();geo.setAttribute("position",new THREE.Float32BufferAttribute(pos,3));
geo.setAttribute("color",new THREE.Float32BufferAttribute(col,3));geo.setIndex(idx);
scene.add(new THREE.Mesh(geo,new THREE.MeshBasicMaterial({vertexColors:true,side:THREE.DoubleSide})));
const[x0,x1,y0,y1]=D.plate,plate=new THREE.PlaneGeometry(x1-x0,y1-y0);
for(const z of[-D.tip,D.tip]){
  const m=new THREE.Mesh(plate,new THREE.MeshBasicMaterial({color:T.m,transparent:true,opacity:.22,side:THREE.DoubleSide,depthWrite:false}));
  m.position.set((x0+x1)/2,(y0+y1)/2,z);scene.add(m);
  const e=new THREE.LineSegments(new THREE.EdgesGeometry(plate),new THREE.LineBasicMaterial({color:T.m}));e.position.copy(m.position);scene.add(e);}
const road=new THREE.GridHelper(8,32,T.grid,T.grid);road.position.set(.5,0,0);scene.add(road);
const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
const mid=(Math.min(...D.ring.map(p=>p[1]))+Math.max(...D.ring.map(p=>p[1])))/2;controls.target.set(.5,mid,0);
function view(below){const far=.9*Math.max(1,1.9/camera.aspect);
  camera.position.set(.5-3.6*far,mid+(below?-2.6:2.4)*far,5*far);road.visible=!below;controls.update();}
document.getElementById("under").onclick=()=>view(true);document.getElementById("top").onclick=()=>view(false);
function size(){renderer.setSize(wrap.clientWidth,wrap.clientHeight);camera.aspect=wrap.clientWidth/Math.max(1,wrap.clientHeight);camera.updateProjectionMatrix();}
addEventListener("resize",size);size();view(true);
renderer.setAnimationLoop(()=>{controls.update();road.visible=camera.position.y>0;renderer.render(scene,camera);});
</script></body></html>"""
