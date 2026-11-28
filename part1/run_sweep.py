"""Part 1 sweep: radius x fraction x worlds on both floors, beta sweep at R=6.
Resumable: rerun until it prints 'complete'.   python part1/run_sweep.py [--quick]"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from impossible_nav.experiments import world_seed
from impossible_nav.geometry import GridGeometry, HyperbolicGeometry
from impossible_nav.part1 import BETAS, evaluate
from impossible_nav.world import generate

OUT = Path(__file__).resolve().parents[1] / "results_part1"
RADII = (2, 3, 4, 6, 8, None)
FRACTIONS = (0.05, 0.1, 0.2, 0.3)
MAIN_R = 6


def jobs(worlds):
    for floor in ("euclidean", "non_euclidean"):
        yield floor, MAIN_R, 0.0, None  # no impossible doors: radius irrelevant
        for R in RADII:
            for p in FRACTIONS:
                yield floor, R, p, None
    # expand worlds
def all_jobs(worlds):
    for floor, R, p, _ in jobs(worlds):
        for i in range(worlds):
            yield floor, R, p, i


def main():
    quick = "--quick" in sys.argv
    worlds = 6 if quick else 30
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 270))
    OUT.mkdir(exist_ok=True)
    cache = OUT / ("cache_quick.jsonl" if quick else "cache.jsonl")
    done = set()
    if cache.exists():
        for line in cache.read_text().splitlines():
            r = json.loads(line)
            done.add((r["floor"], r["R"], r["p"], r["i"]))
    geos = {"euclidean": GridGeometry(37, 37), "non_euclidean": HyperbolicGeometry(7)}
    todo = [j for j in all_jobs(worlds) if j not in done]
    t0, n = time.time(), 0
    with open(cache, "a") as f:
        for floor, R, p, i in todo:
            if time.time() - t0 > budget:
                break
            w = generate(geos[floor], portal_fraction=p, portal_radius=R, seed=world_seed(p, i))
            main_r = R == MAIN_R
            row = evaluate(w, betas=BETAS if main_r else (1.0,), bound_check=R is not None)
            row.update(floor=floor, R=R, p=p, i=i)
            f.write(json.dumps(row) + "\n")
            f.flush()
            n += 1
    left = len(todo) - n
    print(f"ran {n} worlds in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
