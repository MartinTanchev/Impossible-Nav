"""Online sweep on two floors (Euclidean grid, unit-disk graph): baseline
agents plus three breadcrumb check policies, with sealed pockets filled (main)
and kept (trap stress test). Resumable.  python study/run_online.py [--seconds=270]"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from impossible_nav.agents import AGENTS, BREADCRUMB_VARIANTS
from impossible_nav.experiments import evaluate_world, world_seed
from impossible_nav.geometry import GridGeometry, UnitDiskGeometry
from impossible_nav.world import generate

OUT = Path(__file__).resolve().parents[1] / "results_study" / "online.jsonl"
FLOORS = {"grid37": lambda: GridGeometry(37, 37), "udg1369": lambda: UnitDiskGeometry(1369, seed=0)}
FRACTIONS = (0.0, 0.05, 0.1, 0.2, 0.3)
WORLDS = 30
WORLDS_KEPT = 15  # trap stress test: fewer worlds, budget-exhausting runs are slow
AGENT_SET = AGENTS[:3] + BREADCRUMB_VARIANTS


def main():
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 270))
    done = set()
    if OUT.exists():
        for line in OUT.read_text().splitlines():
            r = json.loads(line)
            done.add((r["floor"], r["pockets"], r["p"], r["i"]))
    todo = [(f, pk, p, i) for pk in ("filled", "kept") for f in FLOORS for p in FRACTIONS
            for i in range(WORLDS if pk == "filled" else WORLDS_KEPT) if (f, pk, p, i) not in done]
    geos, t0, n = {}, time.time(), 0
    with open(OUT, "a") as fh:
        for f, pk, p, i in todo:
            if time.time() - t0 > budget:
                break
            if f not in geos:
                geos[f] = FLOORS[f]()
            w = generate(geos[f], portal_fraction=p, portal_radius=6, seed=world_seed(p, i),
                         fill_pockets=pk == "filled")
            row = evaluate_world(w, agents=AGENT_SET, offline=True)
            row.update(floor=f, pockets=pk, p=p, i=i)
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            n += 1
    left = len(todo) - n
    print(f"ran {n} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
