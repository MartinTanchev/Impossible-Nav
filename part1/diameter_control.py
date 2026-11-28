"""Equal-diameter control: a small Euclidean grid whose start-goal distance
matches the non-Euclidean floor (~20 steps), same wall density, R=6, beta sweep.
Appends rows with floor='euclidean_small' to results_part1/cache.jsonl."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from impossible_nav.experiments import world_seed
from impossible_nav.geometry import GridGeometry
from impossible_nav.part1 import BETAS, evaluate
from impossible_nav.world import generate

OUT = Path(__file__).resolve().parents[1] / "results_part1" / "cache.jsonl"
done = {(r["floor"], r["R"], r["p"], r["i"]) for r in map(json.loads, OUT.read_text().splitlines())}
geo = GridGeometry(11, 11)
with open(OUT, "a") as f:
    for p in (0.0, 0.05, 0.1, 0.2, 0.3):
        for i in range(30):
            if ("euclidean_small", 6, p, i) in done:
                continue
            w = generate(geo, portal_fraction=p, portal_radius=6, seed=world_seed(p, i))
            row = evaluate(w, betas=BETAS, bound_check=True)
            row.update(floor="euclidean_small", R=6, p=p, i=i)
            f.write(json.dumps(row) + "\n")
print("done")
