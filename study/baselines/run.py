"""Baselines sweep: D* Lite and a learned reversibility-aware agent vs the
portal-aware agent and its goal-directed fix, on random and zoned worlds.
Resumable.  python study/baselines/run.py [--seconds=250]"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from impossible_nav.agents import BASELINE_AGENTS
from impossible_nav.experiments import evaluate_world, world_seed
from impossible_nav.geometry import GridGeometry, UnitDiskGeometry
from impossible_nav.world import generate

OUT = ROOT / "results_study" / "baselines.jsonl"
FLOORS = {"grid37": lambda: GridGeometry(37, 37), "udg1369": lambda: UnitDiskGeometry(1369, seed=0)}
WORLD_TYPES = {"random": None, "zoned": 0.25}
FRACTIONS = (0.1, 0.2, 0.3)
WORLDS = 20


def main():
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 250))
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l); done.add((r["floor"], r["worlds"], r["p"], r["i"]))
    todo = [(f, wt, p, i) for wt in WORLD_TYPES for f in FLOORS for p in FRACTIONS for i in range(WORLDS)
            if (f, wt, p, i) not in done]
    geos, t0, k = {}, time.time(), 0
    with open(OUT, "a") as fh:
        for f, wt, p, i in todo:
            if time.time() - t0 > budget:
                break
            geos.setdefault(f, FLOORS[f]())
            w = generate(geos[f], portal_fraction=p, portal_radius=6, seed=world_seed(p, i),
                         zone_share=WORLD_TYPES[wt])
            row = evaluate_world(w, agents=BASELINE_AGENTS, offline=False)
            row.update(floor=f, worlds=wt, p=p, i=i, irreversibility=w.irreversibility())
            fh.write(json.dumps(row) + "\n"); fh.flush(); k += 1
    left = len(todo) - k
    print(f"ran {k} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
