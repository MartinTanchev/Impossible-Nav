"""DTN testbed sweep: plan-heuristic A* under unplanned contacts. Resumable.
    python study/dtn/run.py [--seconds=240]"""
from __future__ import annotations
import json, math, random, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from impossible_nav.dtn import add_unplanned, astar_time, earliest_arrival, make_plan

OUT = ROOT / "results_study" / "dtn.jsonl"
FRACTIONS = (0.1, 0.25, 0.5, 1.0)  # unplanned windows per planned window
REACHES = (1, 2, 3, None)
BETAS = (0.1, 0.25, 0.5, 0.7, 0.85, 1.0)
PLANS, QUERIES = 15, 5


def run_cell(p, R, i):
    plan = add_unplanned(make_plan(seed=i), p, R, seed=1000 * i + int(100 * p) + 7 * (R or 9))
    rng = random.Random(i * 31 + 7)
    rows, tries = [], 0
    while len(rows) < QUERIES and tries < 200:
        tries += 1
        src, dst = rng.sample(range(plan.n), 2)
        t0 = rng.randrange(0, 80)
        EW = earliest_arrival(plan, dst, True)
        EF = earliest_arrival(plan, dst, False)
        opt, L = EW[src, t0], EF[src, t0]
        if math.isinf(opt) or math.isinf(L) or opt == 0:
            continue
        row = dict(p=p, R=R, plan=i, q=len(rows), src=src, dst=dst, t0=t0, opt=float(opt), L=float(L),
                   unplanned=plan.contact_count("unplanned"), planned=plan.contact_count("planned"))
        _, dij = astar_time(plan, src, t0, dst, np.zeros_like(EF))
        row["dijkstra_expanded"] = dij
        fin = np.isfinite(EF) & np.isfinite(EW)
        for b in BETAS:
            h = b * EF
            cost, exp = astar_time(plan, src, t0, dst, h)
            delta = float(np.max(np.maximum(h[fin] - EW[fin], 0)))
            row[f"b{b}|ratio"] = cost / opt
            row[f"b{b}|expanded"] = exp
            row[f"b{b}|bound_ok"] = bool(cost - opt <= delta + 1e-9)
        hops = plan.hops[:, dst][:, None].repeat(plan.horizon + 1, axis=1).astype(float)
        cost, exp = astar_time(plan, src, t0, dst, hops)
        row["hops|ratio"], row["hops|expanded"] = cost / opt, exp
        rows.append(row)
    return rows


def main():
    budget = float(next((a.split("=")[1] for a in sys.argv if a.startswith("--seconds=")), 240))
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            r = json.loads(l); done.add((r["p"], r["R"], r["plan"]))
    todo = [(p, R, i) for p in FRACTIONS for R in REACHES for i in range(PLANS) if (p, R, i) not in done]
    t0, k = time.time(), 0
    with open(OUT, "a") as fh:
        for p, R, i in todo:
            if time.time() - t0 > budget:
                break
            for row in run_cell(p, R, i):
                fh.write(json.dumps(row) + "\n")
            fh.flush(); k += 1
    left = len(todo) - k
    print(f"ran {k} plans in {time.time() - t0:.0f}s, {left} left" + ("" if left else " -> complete"))


if __name__ == "__main__":
    main()
