"""One-way graph study: the believed-shortest-path agent (impossible_nav/oneway.py)
on grids and unit-disk graphs. Records every surprise (to check the lemma
delta <= r + b and how r, b grow with known one-way doors) and the dynamic
remaining-cost prediction at fixed points of each run. Resumable.
    python study/oneway/run.py [--seconds=900]"""
from __future__ import annotations
import json, sys, time, zlib
from multiprocessing import Pool
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from impossible_nav.geometry import GridGeometry, UnitDiskGeometry
from impossible_nav.oneway import INF, run_bsp
from impossible_nav.part1 import dist_to_goal
from impossible_nav.world import generate

OUT = ROOT / "results_study" / "oneway.jsonl"
FLOORS = {"grid37": lambda: GridGeometry(37, 37), "udg1369": lambda: UnitDiskGeometry(1369, seed=0)}
FRACTIONS = (0.05, 0.1, 0.2, 0.3)
RADII = (2, 3, 4, 6, 8)
WORLDS = 12
CHECKPOINTS = (0.0, 0.1, 0.25, 0.5, 0.75, 0.9)
_GEO = {}


def job(key):
    floor, p, R, i = key
    if floor not in _GEO:
        _GEO[floor] = FLOORS[floor]()
    geo = _GEO[floor]
    w = generate(geo, portal_fraction=p, portal_radius=R, seed=zlib.crc32(f"oneway|{floor}|{p}|{R}|{i}".encode()))
    d_w = dist_to_goal(w, w.step)
    d_f = dist_to_goal(w, w.floor_step)
    r = run_bsp(w)
    T = r["steps"]
    cps = []
    for f in CHECKPOINTS:
        t = int(f * T)
        if t >= len(r["trace"]):
            continue
        step, phi, s, sd, nd = r["trace"][t]
        q = s / t if t else 0.0
        dbar = sd / nd if nd else 0.0
        if phi == INF:
            pred = None
        else:
            pred = phi / (1 - q * dbar) if q * dbar < 1 else "blowup"
        cps.append(dict(f=f, t=t, phi=phi if phi < INF else None, q=q, dbar=dbar, pred=pred, actual=T - t))
    doors = sum(1 for c in w.free_cells() for a in w.actions if w.floor_step(c, a) != c)
    return dict(floor=floor, p=p, R=R, i=i, success=r["success"], steps=T, explore_steps=r["explore_steps"],
                d_w=int(d_w[w.start]), d_f=int(d_f[w.start]), phi0=r["phi0"], doors=doors,
                rewired=len(w.portals), irreversibility=w.irreversibility(),
                surprises=r["surprises"], checkpoints=cps)


def main():
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 900))
    done = set()
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            d = json.loads(line)
            done.add((d["floor"], d["p"], d["R"], d["i"]))
    todo = [(f, p, R, i) for f in FLOORS for p in FRACTIONS for R in RADII for i in range(WORLDS)
            if (f, p, R, i) not in done]
    t0, n = time.time(), 0
    with Pool(2) as pool, open(OUT, "a") as fh:
        for row in pool.imap_unordered(job, todo):
            fh.write(json.dumps(row, default=lambda x: None if x == INF else x) + "\n")
            fh.flush()
            n += 1
            if time.time() - t0 > budget:
                pool.terminate()
                break
    left = len(todo) - n
    print(f"ran {n} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
