"""Thrashing fixes sweep. Resumable.  python study/thrash/run.py [--seconds=240]"""
from __future__ import annotations
import json, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from impossible_nav.agents import AGENTS, THRASH_VARIANTS
from impossible_nav.experiments import evaluate_world, world_seed
from impossible_nav.geometry import GridGeometry, UnitDiskGeometry
from impossible_nav.world import generate

OUT = ROOT / "results_study" / "thrash.jsonl"
FLOORS = {"grid37": lambda: GridGeometry(37, 37), "udg1369": lambda: UnitDiskGeometry(1369, seed=0)}
CELLS = [("filled", p, 30) for p in (0.05, 0.1, 0.2, 0.3)] + [("kept", p, 15) for p in (0.1, 0.2, 0.3)]
AGENT_SET = [AGENTS[2]] + THRASH_VARIANTS


def main():
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 240))
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l); done.add((r["floor"], r["pockets"], r["p"], r["i"]))
    todo = [(f, pk, p, i) for f in FLOORS for pk, p, n in CELLS for i in range(n) if (f, pk, p, i) not in done]
    geos, t0, k = {}, time.time(), 0
    with open(OUT, "a") as fh:
        for f, pk, p, i in todo:
            if time.time() - t0 > budget:
                break
            geos.setdefault(f, FLOORS[f]())
            w = generate(geos[f], portal_fraction=p, portal_radius=6, seed=world_seed(p, i),
                         fill_pockets=pk == "filled")
            row = evaluate_world(w, agents=AGENT_SET, offline=False)
            row.update(floor=f, pockets=pk, p=p, i=i, irreversibility=w.irreversibility())
            fh.write(json.dumps(row) + "\n"); fh.flush(); k += 1
    left = len(todo) - k
    print(f"ran {k} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
