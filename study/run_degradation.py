"""Dataset for the degradation model: offline A* (with reopening) in impossible
spaces on Euclidean grids of 4 sizes and unit-disk graphs of 2 sizes, sweeping
door density p, door reach R and heuristic scale beta.
Resumable: rerun until it prints 'complete'.
    python study/run_degradation.py [--seconds=270]"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from impossible_nav.experiments import world_seed
from impossible_nav.geometry import GabrielGeometry, GridGeometry, HexGeometry, UnitDiskGeometry
from impossible_nav.part1 import astar_cost, dist_to_goal, reachable_from
from impossible_nav.world import generate

OUT = Path(__file__).resolve().parents[1] / "results_study" / "degradation.jsonl"
# name: (floor factory, family, heuristic). "geometric" = the floor's own metric
# (Manhattan / Euclidean over r); "exact" = precomputed floor distance d_F
# (zero slack at beta = 1 on any floor, like a nav-mesh distance field).
FLOORS = {
    "grid15": (lambda: GridGeometry(15, 15), "grid", "geometric"),
    "grid25": (lambda: GridGeometry(25, 25), "grid", "geometric"),
    "grid37": (lambda: GridGeometry(37, 37), "grid", "geometric"),
    "grid51": (lambda: GridGeometry(51, 51), "grid", "geometric"),
    "udg625": (lambda: UnitDiskGeometry(625, seed=0), "udg", "geometric"),
    "udg1369": (lambda: UnitDiskGeometry(1369, seed=0), "udg", "geometric"),
    "udg625x": (lambda: UnitDiskGeometry(625, seed=0), "udg-exact", "exact"),
    "udg1369x": (lambda: UnitDiskGeometry(1369, seed=0), "udg-exact", "exact"),
    "grid37x": (lambda: GridGeometry(37, 37), "grid-exact", "exact"),
    # fresh floors for the pre-registered test (PREREG.md); not used in model design
    "hex25": (lambda: HexGeometry(25, 25), "hex", "geometric"),
    "hex37": (lambda: HexGeometry(37, 37), "hex", "geometric"),
    "gab625x": (lambda: GabrielGeometry(625, seed=0), "gabriel-exact", "exact"),
    "gab1369x": (lambda: GabrielGeometry(1369, seed=0), "gabriel-exact", "exact"),
}
RADII = (2, 3, 4, 6, 8)
FRACTIONS = (0.05, 0.1, 0.2, 0.3)
BETAS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5)
WORLDS = 12
WORLDS_DENSE = 24  # more worlds where errors were largest (p >= 0.2)


def evaluate(world, heuristic="geometric"):
    geo, s, g = world.geometry, world.start, world.goal
    d_w = dist_to_goal(world, world.step)
    d_f = dist_to_goal(world, world.floor_step)
    h = geo.lb_to([g]) if heuristic == "geometric" else np.maximum(d_f, 0).astype(float)
    rel = reachable_from(world, s) & (d_w >= 0) & (d_f > 0)
    opt = int(d_w[s])
    _, dij = astar_cost(s, g, world.successors, lambda c: 0.0, reopen=False)
    src = np.array([c for (c, _a) in world.portals])
    dst = np.array(list(world.portals.values()))
    ok = (d_f[src] >= 0) & (d_f[dst] >= 0)
    row = {"opt": opt, "L": int(d_f[s]), "dijkstra_expanded": dij,
           "irreversibility": world.irreversibility(),
           "tau_floor_start": float(h[s] / d_f[s]),
           "tau_floor_mean": float(np.mean(h[rel] / d_f[rel])),
           "door_shortcut_share": float((d_f[dst][ok] < d_f[src][ok] - 1).mean()) if ok.any() else 0.0}
    for b in BETAS:
        cost, exp = astar_cost(s, g, world.successors, lambda c, b=b: b * float(h[c]), reopen=True)
        row[f"b{b}|ratio"] = cost / opt
        row[f"b{b}|expanded"] = exp
    return row


def main():
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 270))
    OUT.parent.mkdir(exist_ok=True)
    done = set()
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            r = json.loads(line)
            done.add((r["floor"], r["R"], r["p"], r["i"]))
    todo = [(f, R, p, i) for f in FLOORS for R in RADII for p in FRACTIONS
            for i in range(WORLDS_DENSE if p >= 0.2 else WORLDS) if (f, R, p, i) not in done]
    geos, t0, n = {}, time.time(), 0
    with open(OUT, "a") as fh:
        for f, R, p, i in todo:
            if time.time() - t0 > budget:
                break
            factory, family, heur = FLOORS[f]
            if f not in geos:
                geos[f] = factory()
            w = generate(geos[f], portal_fraction=p, portal_radius=R, seed=world_seed(p, i) + 7 * R)
            row = evaluate(w, heur)
            row.update(floor=f, family=family, heuristic=heur, R=R, p=p, i=i)
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            n += 1
    left = len(todo) - n
    print(f"ran {n} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
