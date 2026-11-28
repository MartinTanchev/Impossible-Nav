"""What does a thrashing run look like? Instrumented replay of failed,
non-trapped runs from results_study/online.jsonl vs successful runs at the same p."""
from __future__ import annotations
import json, sys, statistics as st
from collections import deque
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from impossible_nav.agents import AGENTS, run_agent
from impossible_nav.experiments import world_seed
from impossible_nav.geometry import GridGeometry, UnitDiskGeometry
from impossible_nav.part1 import dist_to_goal
from impossible_nav.world import generate

AG = "Portal-aware directed"
geos = {"grid37": GridGeometry(37, 37), "udg1369": UnitDiskGeometry(1369, seed=0)}
rows = {}
for l in (ROOT / "results_study/online.jsonl").read_text().splitlines():
    r = json.loads(l); rows[(r["floor"], r["pockets"], r["p"], r["i"])] = r

def scc_of_goal(w):
    """cells that can reach the goal AND be reached from the goal (goal's SCC)"""
    d_to = dist_to_goal(w, w.step) >= 0
    seen = np.zeros(w.geometry.n, bool); seen[w.goal] = True; q = deque([w.goal])
    while q:
        c = q.popleft()
        for _, x in w.successors(c):
            if not seen[x]: seen[x] = True; q.append(x)
    return d_to & seen, d_to

out = []
for (f, pk, p, i), r in rows.items():
    if pk != "filled" or p < 0.2:
        continue
    status = "success" if r[f"{AG}|success"] else ("trapped" if r[f"{AG}|trapped"] else "thrash")
    w = generate(geos[f], portal_fraction=p, portal_radius=6, seed=world_seed(p, i))
    run = run_agent(w, AGENTS[2])
    d_w = dist_to_goal(w, w.step)
    scc, can = scc_of_goal(w)
    traj = run.trajectory
    dw_traj = np.array([d_w[c] for c in traj])
    free = len(w.free_cells())
    out.append(dict(floor=f, p=p, i=i, status=status, steps=run.steps, surprises=run.surprises,
                    replans=run.replans, explore=run.explore_moves,
                    distinct=len(set(traj)) / free,
                    start_in_goal_scc=bool(scc[w.start]), goal_scc_share=float(scc.sum() / free),
                    can_reach_share=float(can.sum() / free),
                    dW_start=int(d_w[w.start]), dW_min=int(dw_traj.min()),
                    frac_time_outside_scc=float(np.mean([not scc[c] for c in traj])),
                    steps_per_surprise=run.steps / max(run.surprises, 1)))
(ROOT / "results_study/thrash_diag.json").write_text(json.dumps(out))
for f in geos:
    for s in ("success", "thrash"):
        v = [o for o in out if o["floor"] == f and o["status"] == s]
        if not v: continue
        m = lambda k: st.mean(float(o[k]) for o in v)
        print(f"{f:8s} {s:8s} n={len(v):2d} steps {m('steps'):6.0f} surprises {m('surprises'):5.0f} "
              f"explore% {100*m('explore')/m('steps'):4.0f} distinct {m('distinct'):.2f} "
              f"start_in_goalSCC {m('start_in_goal_scc'):.2f} goalSCC {m('goal_scc_share'):.2f} "
              f"dW_start {m('dW_start'):5.1f} dW_min {m('dW_min'):4.1f} out_of_SCC {m('frac_time_outside_scc'):.2f} "
              f"steps/surprise {m('steps_per_surprise'):5.1f}")
