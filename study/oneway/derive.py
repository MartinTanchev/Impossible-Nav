"""Why does a surprise cost about 2 steps? Same worlds as study/oneway/run.py
(plus wall-free grids as a control). Per world: the floor-only prediction of the
mean surprise cost (impossible_nav.oneway.floor_delta_prediction, computed from
the map before moving) and the agent's realized costs split into
delta = 1 + jump + model. Resumable.  python study/oneway/derive.py [--seconds=900]"""
from __future__ import annotations
import json, sys, time, zlib
from multiprocessing import Pool
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from impossible_nav.geometry import GridGeometry, UnitDiskGeometry
from impossible_nav.oneway import floor_delta_prediction, run_bsp, surprise_cost_from_floor
from impossible_nav.world import generate

OUT = ROOT / "results_study" / "oneway_derive.jsonl"
# name: (floor, wall density, random tie-breaking among equally short believed routes)
FLOORS = {"grid37": (lambda: GridGeometry(37, 37), 0.22, False),
          "udg1369": (lambda: UnitDiskGeometry(1369, seed=0), 0.22, False),
          "grid37open": (lambda: GridGeometry(37, 37), 0.0, False),
          "grid37-randtie": (lambda: GridGeometry(37, 37), 0.22, True),
          "grid37open-randtie": (lambda: GridGeometry(37, 37), 0.0, True)}
FRACTIONS = (0.05, 0.1, 0.2, 0.3)
RADII = (2, 3, 4, 6, 8)
WORLDS = 12
_GEO = {}


def job(key):
    floor, p, R, i = key
    if floor not in _GEO:
        _GEO[floor] = FLOORS[floor][0]()
    tag = floor.split("-")[0].replace("open", "")
    w = generate(_GEO[floor], wall_density=FLOORS[floor][1], portal_fraction=p, portal_radius=R,
                 seed=zlib.crc32(f"oneway|{tag}|{p}|{R}|{i}".encode()))
    pred, lin, off = floor_delta_prediction(w, R)
    band, band_jump, band_model = surprise_cost_from_floor(w, R, seed=i)
    r = run_bsp(w, tie_seed=i + 17 if FLOORS[floor][2] else None)
    sp = [s for s in r["surprises"] if "jump" in s]
    mean = lambda xs: sum(xs) / len(xs) if xs else None
    return dict(floor=floor, p=p, R=R, i=i, success=r["success"], explored=r["explore_steps"] > 0,
                steps=r["steps"], phi0=r["phi0"], untried=r["untried_steps"], n_surprises=len(r["surprises"]),
                pred=pred, pred_linear=lin, pred_offroute=off, band=band, band_jump=band_jump, band_model=band_model,
                n_delta=len(sp),
                delta=mean([s["delta"] for s in sp]), jump=mean([s["jump"] for s in sp]),
                model=mean([s["model"] for s in sp]), sum_delta=sum(s["delta"] for s in sp))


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
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            n += 1
            if time.time() - t0 > budget:
                pool.terminate()
                break
    left = len(todo) - n
    print(f"ran {n} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
