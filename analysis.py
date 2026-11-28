"""Statistics behind the README claims. Run after run_demo.py (and optionally
`run_demo.py --keep-pockets --no-examples --out results_pockets`).

    python analysis.py

1. Paired sign test: classic (assumes reversibility) vs directed agent, same worlds.
2. Trap rates with sealed pockets filled vs kept.
3. Breadcrumb vs portal-aware agent: paired trap comparison, budget failures.
4. Where non-Euclidean (hyperbolic) traps happen (size, rim layer, floor degree).
"""

from __future__ import annotations

import json
import math
import random
import statistics as st
from collections import Counter
from pathlib import Path

import numpy as np

from impossible_nav.agents import AGENTS, run_agent
from impossible_nav.experiments import world_seed
from impossible_nav.geometry import HyperbolicGeometry
from impossible_nav.world import generate

CLASSIC, DIRECTED, PORTAL, CRUMB0, CRUMB3 = (a.name for a in AGENTS)


def load(path: Path):
    """Cache rows; later lines supersede earlier ones for the same world."""
    if not path.exists():
        return []
    rows = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        rows[(r["portal_fraction"], r["seed_index"])] = r
    return list(rows.values())


def sign_test(worse: int, better: int) -> float:
    n, k = worse + better, max(worse, better)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n) if n else 1.0


def paired(rows, fraction):
    d = [r[f"{CLASSIC}|step_ratio"] - r[f"{DIRECTED}|step_ratio"]
         for r in rows if r["portal_fraction"] == fraction
         and not math.isnan(r[f"{CLASSIC}|step_ratio"])
         and not math.isnan(r[f"{DIRECTED}|step_ratio"])]
    worse, better = sum(x > 0 for x in d), sum(x < 0 for x in d)
    rng = random.Random(0)
    boots = sorted(st.median(rng.choices(d, k=len(d))) for _ in range(2000))
    return worse, better, len(d), sign_test(worse, better), st.median(d), boots[50], boots[1949]


def main():
    print("1) Classic vs directed, paired over identical worlds (steps / optimal)")
    print("   geometry     frac  classic worse/better/n   sign p     median diff [95% bootstrap]")
    for geo in ("flat", "hyperbolic"):
        rows = load(Path("results") / geo / "cache.jsonl")
        for f in (0.1, 0.2, 0.3):
            w, b, n, p, med, lo, hi = paired(rows, f)
            print(f"   {geo:11s}  {f:.1f}   {w:3d} / {b:3d} / {n:3d}          {p:8.2g}   "
                  f"{med:+.2f} [{lo:+.2f}, {hi:+.2f}]")

    print("\n2) Portal-aware agent trapped (%), sealed pockets filled vs kept")
    for geo in ("flat", "hyperbolic"):
        filled = load(Path("results") / geo / "cache.jsonl")
        kept = load(Path("results_pockets") / geo / "cache.jsonl")
        for f in sorted({r["portal_fraction"] for r in filled}):
            a = [r[f"{PORTAL}|trapped"] for r in filled if r["portal_fraction"] == f]
            b = [r[f"{PORTAL}|trapped"] for r in kept if r["portal_fraction"] == f]
            kb = f"{100 * st.mean(b):5.1f}" if b else "  n/a"
            print(f"   {geo:11s} frac {f:.2f}: filled {100 * st.mean(a):5.1f}   kept {kb}")

    print("\n3) Breadcrumb vs portal-aware, paired over identical worlds (all fractions pooled)")
    print("   run          geometry     crumb  trapped only-crumb/only-portal  McNemar p   "
          "budget failures (crumb / portal)")
    for run in ("results", "results_pockets"):
        for geo in ("flat", "hyperbolic"):
            rows = load(Path(run) / geo / "cache.jsonl")
            if not rows or f"{CRUMB0}|trapped" not in rows[0]:
                continue
            for crumb in (CRUMB0, CRUMB3):
                oc = sum(r[f"{crumb}|trapped"] > r[f"{PORTAL}|trapped"] for r in rows)
                op = sum(r[f"{crumb}|trapped"] < r[f"{PORTAL}|trapped"] for r in rows)
                bc = sum(not r[f"{crumb}|success"] and not r[f"{crumb}|trapped"] for r in rows)
                bp = sum(not r[f"{PORTAL}|success"] and not r[f"{PORTAL}|trapped"] for r in rows)
                lam = crumb.split("=")[1].rstrip(")")
                print(f"   {run:15s} {geo:11s} λ={lam}   {oc:3d} / {op:3d}"
                      f"                  {sign_test(oc, op):8.2g}   {bc:3d} / {bp:3d}")

    print("\n4) Non-Euclidean (hyperbolic) traps with pockets filled: region size, rim layers, floor degree")
    h = HyperbolicGeometry(7)
    for f in (0.02, 0.05, 0.1, 0.15, 0.2, 0.3):
        for i in range(40):
            w = generate(h, portal_fraction=f, seed=world_seed(f, i))
            r = run_agent(w, AGENTS[2])
            if not r.trapped:
                continue
            seen, stack = {r.trajectory[-1]}, [r.trajectory[-1]]
            while stack:
                c = stack.pop()
                for _, n in w.successors(c):
                    if n not in seen:
                        seen.add(n)
                        stack.append(n)
            layers = dict(sorted(Counter(int(h.layer[c]) for c in seen).items()))
            deg = np.mean([sum(w.floor_step(c, a) != c for a in w.actions) for c in seen])
            print(f"   frac {f:.2f} world {i:2d}: {len(seen):3d} cells, layers {layers}, "
                  f"mean floor degree {deg:.2f}")


if __name__ == "__main__":
    main()
