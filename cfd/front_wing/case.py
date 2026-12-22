"""Build, run and read one OpenFOAM case of the front wing.

Everything is in chords and free-stream speeds, so U = 1, c = 1 and the viscosity is 1 / Re.
Run on the machine with Docker: python case.py '{"alpha": 1, "height": 0.224}'
"""
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from scipy.interpolate import LinearNDInterpolator

import mesh

RE = 4.5e5                          # 0.430 to 0.462 million in the tunnel
NU = 1 / RE
K_IN = 1.5 * 0.002 ** 2             # 0.2% turbulence intensity, as measured in the tunnel
OMEGA_IN = K_IN / (5 * NU)
IMAGE = "opencfd/openfoam-default:2412"
HEAD = "FoamFile {{ version 2.0; format ascii; class {}; object {}; }}\n"
WINDOW = (-0.35, 1.75, 0.0, 0.75)   # the part of the flow kept for pictures
GRID = (252, 90)


def write(path, text, kind="dictionary"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEAD.format(kind, path.name) + text)


def field(path, dims, inside, patches, kind="volScalarField"):
    body = "".join(f"  {name} {{ {rule} }}\n" for name, rule in patches.items())
    write(path, f"dimensions {dims};\ninternalField uniform {inside};\nboundaryField\n{{\n{body}}}\n", kind)


def setup(root, c):
    three_d, model = c.get("three_d", False), c.get("model", "kOmegaSST")
    walls = ["wing"] + (["tip"] if three_d else []) + (["plate"] if three_d and c.get("plate", True) else [])
    ends = ({"back": "type symmetryPlane;", "front": "type slip;"} if three_d
            else {"back": "type empty;", "front": "type empty;"})

    def patches(inlet, outlet, roof, ground, wall):
        return {"inlet": inlet, "outlet": outlet, "roof": roof, "ground": ground,
                **{w: wall for w in walls}, **ends}
    zero = "type zeroGradient;"
    fixed = "type fixedValue; value uniform {};".format
    back = "type inletOutlet; inletValue uniform {0}; value uniform {0};".format
    z = root / "0"
    field(z / "U", "[0 1 -1 0 0 0 0]", "(1 0 0)",
          patches(fixed("(1 0 0)"), back("(0 0 0)").replace("value uniform (0 0 0)", "value uniform (1 0 0)"),
                  "type slip;", fixed("(1 0 0)"), "type noSlip;"), "volVectorField")
    field(z / "p", "[0 2 -2 0 0 0 0]", 0, patches(zero, fixed(0), "type slip;", zero, zero))
    if model == "kOmegaSST":
        field(z / "k", "[0 2 -2 0 0 0 0]", K_IN,
              patches(fixed(K_IN), back(K_IN), "type slip;", fixed(1e-12), fixed(1e-12)))
        wall = f"type omegaWallFunction; blended true; value uniform {OMEGA_IN};"
        field(z / "omega", "[0 0 -1 0 0 0 0]", OMEGA_IN,
              patches(fixed(OMEGA_IN), back(OMEGA_IN), "type slip;", wall, wall))
    else:
        field(z / "nuTilda", "[0 2 -1 0 0 0 0]", 3 * NU,
              patches(fixed(3 * NU), back(3 * NU), "type slip;", fixed(0), fixed(0)))
    low = "type nutLowReWallFunction; value uniform 0;"
    calc = "type calculated; value uniform 0;"
    field(z / "nut", "[0 2 -1 0 0 0 0]", 0, patches(calc, calc, "type slip;", low, low))

    write(root / "constant/transportProperties", f"transportModel Newtonian;\nnu {NU};\n")
    write(root / "constant/turbulenceProperties",
          f"simulationType RAS;\nRAS {{ RASModel {model}; turbulence on; printCoeffs off; }}\n")
    steps = c.get("steps", 1500 if three_d else 4000)
    area = mesh.SPAN if three_d else 0.1
    write(root / "system/controlDict", f"""
application simpleFoam; startFrom latestTime; startTime 0; stopAt endTime; endTime {steps}; deltaT 1;
writeControl timeStep; writeInterval {steps}; purgeWrite 1; writeFormat ascii; writePrecision 7;
timeFormat general; timePrecision 8; runTimeModifiable false;
functions
{{
  coeffs {{ type forceCoeffs; libs (forces); writeControl timeStep; writeInterval 1; patches ({' '.join(walls)});
    rho rhoInf; rhoInf 1; liftDir (0 -1 0); dragDir (1 0 0); pitchAxis (0 0 1); CofR (0.25 0 0);
    magUInf 1; lRef 1; Aref {area}; log false; }}
  wingOnly {{ $coeffs; patches (wing); }}
  extremes {{ type fieldMinMax; libs (fieldFunctionObjects); fields (U p k); location true; mode magnitude; log false;
    writeControl timeStep; writeInterval 1; }}
  yPlus {{ type yPlus; libs (fieldFunctionObjects); writeControl onEnd; }}
  wallShearStress {{ type wallShearStress; libs (fieldFunctionObjects); patches (wing); writeControl onEnd; }}
  skin {{ type surfaces; libs (sampling); writeControl onEnd; surfaceFormat raw; interpolationScheme cell;
    fields (p wallShearStress); surfaces {{ wing {{ type patch; patches (wing); interpolate false; }} }} }}
  slice {{ type surfaces; libs (sampling); writeControl onEnd; surfaceFormat raw; interpolationScheme cellPoint;
    fields (p U); surfaces {{ mid {{ type cuttingPlane; interpolate true;
      planeType pointAndNormal; pointAndNormalDict {{ point (0 0 {0.004 if three_d else 0.05}); normal (0 0 1); }} }} }} }}
}}
""")
    write(root / "system/fvSchemes", """
ddtSchemes { default steadyState; }
gradSchemes { default Gauss linear; grad(U) cellLimited Gauss linear 1; }
divSchemes { default none; div(phi,U) bounded Gauss linearUpwind grad(U);
  div(phi,k) bounded Gauss limitedLinear 1; div(phi,omega) bounded Gauss limitedLinear 1;
  div(phi,nuTilda) bounded Gauss limitedLinear 1; div((nuEff*dev2(T(grad(U))))) Gauss linear; }
laplacianSchemes { default Gauss linear limited corrected 0.5; }
interpolationSchemes { default linear; }
snGradSchemes { default limited corrected 0.5; }
wallDist { method meshWave; }
""")
    write(root / "system/fvSolution", """
solvers
{
  p { PRESSURE }
  Phi { $p; }
  "(U|k|omega|nuTilda)" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-10; relTol 0.1; nSweeps 2; }
}
SIMPLE { nNonOrthogonalCorrectors 0; consistent yes; }
potentialFlow { nNonOrthogonalCorrectors 5; }
relaxationFactors { equations { U 0.8; k 0.7; omega 0.7; nuTilda 0.7; } fields { p 0.9; } }
""")
    solution = root / "system/fvSolution"
    if c.get("calm"):       # smaller steps in the accurate stage too, for the lowest ride heights
        text = solution.read_text()
        for old, new in (("U 0.8; k 0.7; omega 0.7; nuTilda 0.7;", "U 0.6; k 0.5; omega 0.5; nuTilda 0.5;"), ("p 0.9;", "p 0.5;")):
            assert old in text
            text = text.replace(old, new)
        solution.write_text(text)
    solution.write_text(solution.read_text().replace("PRESSURE", {
        "gamg": "solver GAMG; smoother GaussSeidel; tolerance 1e-8; relTol 0.05;",
        "dic": "solver GAMG; smoother DICGaussSeidel; tolerance 1e-9; relTol 0.01; maxIter 60;",
        "pcg": "solver PCG; preconditioner FDIC; tolerance 1e-9; relTol 0.02; maxIter 600;"}[c.get("p_solver", "dic" if three_d else "gamg")]))
    write(root / "system/decomposeParDict", "numberOfSubdomains 4;\nmethod scotch;\n")
    kinds = {"back": "symmetryPlane" if three_d else "empty", "front": "patch" if three_d else "empty",
             "wing": "wall", "ground": "wall", **({"tip": "wall"} if three_d else {})}
    write(root / "system/changeDictionaryDict", "boundary {\n" + "".join(
        f"  {n} {{ type {t}; {'inGroups (wall);' if t == 'wall' else ''} }}\n" for n, t in kinds.items()) + "}\n")
    solve = "mpirun --allow-run-as-root --oversubscribe -np 4 simpleFoam -parallel"
    gentle = c.get("gentle", 400 if three_d else 0)
    commands = ["gmshToFoam wing.msh", "changeDictionary -constant -enableFunctionEntries"]
    if "plate" in walls:
        assert c["alpha"] == 1, "the endplate box is only square to the axes at 1 degree"
        xa, xb, ya, yb = mesh.PLATE
        base = mesh.place(np.array([[0.0, 0.0]]), 1.0, c["height"])[0, 1]
        s = mesh.SPAN
        write(root / "system/topoSetDict", f"""actions (
  {{ name plate; type faceSet; action new; source boxToFace;
     box ({xa} {base + ya} {s - 1e-4}) ({xb} {base + yb} {s + 1e-4}); }}
  {{ name plate; type faceZoneSet; action new; source setToFaceZone; faceSet plate; }} );\n""")
        write(root / "system/createBafflesDict", """internalFacesOnly true;
baffles { plate { type faceZone; zoneName plate; patchPairs { type wall; name plate; } } }\n""")
        commands += ["topoSet", "createBaffles -overwrite"]
    commands += ["renumberMesh -overwrite", "checkMesh"]
    if not three_d:
        solve = "simpleFoam"
    if gentle:
        # The first steps use first-order schemes and heavy damping, so the start does not blow up
        commands += ["restore0", "gentle", *(["decomposePar"] if three_d else []), solve + " | tee log.start", "accurate", solve]
    else:
        commands += ["restore0", "potentialFoam", *(["decomposePar"] if three_d else []), solve]
    lines = ["#!/bin/bash", ". /usr/lib/openfoam/openfoam2412/etc/bashrc", "set -e", "cd /case", "cp -r 0 0.keep"]
    swaps = {
        "restore0": "rm -rf 0 && cp -r 0.keep 0",
        "gentle": "\n".join([
            "cp -r system system.keep",
            f"sed -i 's/endTime {steps};/endTime {gentle};/; s/writeInterval {steps};/writeInterval {gentle};/' system/controlDict",
            "sed -i 's/linearUpwind grad(U)/upwind/; s/limitedLinear 1/upwind/g' system/fvSchemes",
            "sed -i 's/consistent yes/consistent no/; s/U 0[.][0-9]*; k 0[.][0-9]*; omega 0[.][0-9]*; nuTilda 0[.][0-9]*;/U 0.5; k 0.4; omega 0.4; nuTilda 0.4;/; "
            "s/p 0[.][0-9]*;/p 0.25;/' system/fvSolution"]),
        "accurate": "rm -rf system && mv system.keep system",
    }
    for n, cmd in enumerate(commands):
        if cmd in swaps:
            lines.append(swaps[cmd])
        else:
            tool = "simpleFoam" if "simpleFoam" in cmd else cmd.split()[0]
            lines.append(f"{cmd.split(' | ')[0]} > log.{'start' if 'log.start' in cmd else tool} 2>&1")
    (root / "run.sh").write_text("\n".join(lines) + "\n")


def read(root, c):
    """Average the forces, and pull the pressure, the separation point and the flow picture."""
    def table(path):
        rows = [line.split() for line in open(path) if not line.startswith("#")]
        names = [line for line in open(path) if line.startswith("# Time")][0][1:].split()
        return {n: np.array([float(r[i]) for r in rows]) for i, n in enumerate(names)}
    post = root / "postProcessing"
    last = lambda folder: max((post / folder).iterdir(), key=lambda q: float(q.name))   # the final write
    f = table(last("coeffs") / "coefficient.dat")
    n = max(200, len(f["Cl"]) // 4)
    out = {**c, "cl": f["Cl"][-n:].mean(), "cd": f["Cd"][-n:].mean(), "cl_std": f["Cl"][-n:].std(),
           "cl_drift": f["Cl"][-n // 2:].mean() - f["Cl"][-n:-n // 2].mean(),
           "steps_run": len(f["Cl"]), "history": np.round(f["Cl"][::max(1, len(f["Cl"]) // 200)], 4).tolist()}
    if c.get("three_d"):
        w = table(last("wingOnly") / "coefficient.dat")
        out["cl_wing"], out["cd_wing"] = w["Cl"][-n:].mean(), w["Cd"][-n:].mean()
    for line in open(last("yPlus") / "yPlus.dat"):
        part = line.split()
        if len(part) == 5 and part[1] == "wing":
            out["yplus_max"], out["yplus_mean"] = float(part[3]), float(part[4])
    log = (root / "log.checkMesh").read_text()
    out["cells"] = int([x for x in log.splitlines() if x.strip().startswith("cells:")][0].split()[1])

    skin = {p.name.split("_")[0]: np.loadtxt(p) for p in last("skin").glob("*.raw")}
    p, tau = skin["p"], skin["wallShearStress"]
    # back into the wing's own axes: 0 at the nose, 1 at the trailing edge, as the pressure taps are placed
    outline = mesh.place(mesh.section(), c["alpha"], c["height"])
    nose = mesh.place(np.array([[0.0, 0.0]]), c["alpha"], c["height"])[0]
    a = np.radians(c["alpha"] - 1)
    d = p[:, :2] - nose
    x = d[:, 0] * np.cos(a) + d[:, 1] * np.sin(a)
    y = -d[:, 0] * np.sin(a) + d[:, 1] * np.cos(a)
    own = mesh.section()
    half = len(own) // 2
    order = np.argsort(own[half:, 0]), np.argsort(own[:half + 1, 0])
    middle = (np.interp(x, own[half:, 0][order[0]], own[half:, 1][order[0]])
              + np.interp(x, own[:half + 1, 0][order[1]], own[:half + 1, 1][order[1]])) / 2
    centre = np.abs(p[:, 2] - p[:, 2].min()) < 1e-6      # the strip of faces nearest the wing centre
    for side, pick in (("suction", centre & (y < middle)), ("pressure", centre & (y >= middle))):
        i = np.where(pick)[0][np.argsort(x[pick])]
        keep = i[np.unique(np.linspace(0, len(i) - 1, 160).astype(int))]
        out["cp_" + side] = [np.round(x[keep], 4).tolist(), np.round(2 * p[keep, 3], 4).tolist()]
        if side == "suction":
            along = tau[i, 3] * np.cos(a) + tau[i, 4] * np.sin(a)
            xs = x[i]
            along = along * np.sign(np.median(along[(xs > 0.1) & (xs < 0.25)]))
            behind = (xs > 0.3) & (xs < 0.995)
            back = behind & (along < 0)
            out["separation"] = round(float(xs[back].min()), 4) if back.sum() > 2 else None
    if c.get("three_d"):
        span = []
        for z in np.unique(np.round(p[:, 2], 5)):
            on = np.abs(p[:, 2] - z) < 1e-5
            lo, hi = on & (y < middle), on & (y >= middle)
            grid = np.linspace(0.004, 0.996, 300)
            pair = [np.interp(grid, x[m][np.argsort(x[m])], 2 * p[m, 3][np.argsort(x[m])]) for m in (lo, hi)]
            span.append([round(float(z / mesh.SPAN), 4), round(float(np.trapezoid(pair[1] - pair[0], grid)), 4)])
        out["span"] = span
        q = np.random.default_rng(0).permutation(len(p))[:24000]
        np.savez_compressed(root / "surface.npz", xyz=p[q, :3].astype("f4"), cp=(2 * p[q, 3]).astype("f4"))

    cut = {q.name.split("_")[0]: np.loadtxt(q) for q in last("slice").glob("*.raw")}
    near = lambda t: t[(t[:, 0] > -0.6) & (t[:, 0] < 2.0) & (t[:, 1] < 1.0)]
    u, pr = near(cut["U"]), near(cut["p"])
    gx, gy = np.meshgrid(np.linspace(*WINDOW[:2], GRID[0]), np.linspace(*WINDOW[2:], GRID[1]))
    from matplotlib.path import Path as Outline
    hole = Outline(outline).contains_points(np.column_stack([gx.ravel(), gy.ravel()])).reshape(gx.shape)
    vel = LinearNDInterpolator(u[:, :2], u[:, 3:5])(gx, gy)
    pres = LinearNDInterpolator(pr[:, :2], 2 * pr[:, 3])(gx, gy)
    vel[hole], pres[hole] = np.nan, np.nan
    np.savez_compressed(root / "flow.npz", u=vel[..., 0].astype("f2"), v=vel[..., 1].astype("f2"),
                        cp=pres.astype("f2"))
    return out


def name(c):
    return "{}_{}_a{:g}_h{:g}_{}{}".format("3d" if c.get("three_d") else "2d",
                                         "sa" if c.get("model") == "SpalartAllmaras" else "sst",
                                         c["alpha"], c["height"], c.get("level", "medium"),
                                          "_" + c["tag"] if "tag" in c else "")


def run(c, results="results"):
    began = time.time()
    root, keep = Path("runs") / name(c), Path(results)
    keep.mkdir(exist_ok=True)
    root.mkdir(parents=True, exist_ok=True)
    try:
        mesh.build(c["alpha"], c["height"], c.get("level", "medium"), root / "wing.msh", c.get("three_d", False),
                   wall_y=c.get("wall_y", 4e-5), inner_layer=c.get("inner_layer", True), ground_y=c.get("ground_y", 1e-4))
        setup(root, c)
        done = subprocess.run(["docker", "run", "--rm", "--entrypoint", "/bin/bash", "-v", f"{root.resolve()}:/case",
                               IMAGE, "/case/run.sh"], capture_output=True, text=True)
        if done.returncode:
            last = max(root.glob("log.*"), key=lambda f: f.stat().st_mtime, default=None)
            lines = last.read_text().splitlines() if last else []
            check = (root / "log.checkMesh").read_text()[-1500:] if (root / "log.checkMesh").exists() else ""
            solved = [x for x in lines if "Solving for" in x or x.startswith(("Time =", "bounding", "--> FOAM"))]
            spots = []
            for f in sorted((root / "postProcessing/extremes").rglob("*.dat")):
                rows = [x for x in f.read_text().splitlines() if x[:1] != "#"]
                spots += [str(f), f.read_text().splitlines()[1]] + rows[:9] + rows[9::30] + rows[-24:]
            lines += spots
            raise RuntimeError("\n".join([*spots, "", done.stderr[-500:], check, str(last), *lines[-12:], *solved[:25], "...", *solved[-45:]]))
        out = read(root, c)
        for extra in ("flow", "surface"):
            if (root / f"{extra}.npz").exists():
                (root / f"{extra}.npz").replace(keep / f"{name(c)}.{extra}.npz")
        out["minutes"] = round((time.time() - began) / 60, 1)
        (keep / f"{name(c)}.json").write_text(json.dumps(out))
        print(name(c), {k: out[k] for k in ("cl", "cd", "cl_std", "yplus_max", "separation", "cells", "minutes")})
    except Exception as e:
        import traceback
        (keep / f"{name(c)}.failed.txt").write_text(traceback.format_exc()[-12000:])
        print(name(c), "FAILED", str(e)[-1500:])


if __name__ == "__main__":
    run(json.loads(sys.argv[1]))
