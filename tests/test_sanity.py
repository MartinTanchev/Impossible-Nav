"""Sanity checks for both geometries.
Run: python -m pytest tests   (or: python tests/test_sanity.py)"""

import math
import sys
from collections import Counter, deque
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from impossible_nav.agents import AGENTS, run_agent
from impossible_nav.geometry import GridGeometry, HyperbolicGeometry, _apply
from impossible_nav.planners import astar, flat_map, geometric, portal_aware, zero
from impossible_nav.world import generate

GEOS = [GridGeometry(20, 20), HyperbolicGeometry(5)]


def true_dist_to_goal(world):
    """Exact distances to goal via BFS on the reversed directed graph."""
    rev = {}
    for c in world.free_cells():
        for _, n in world.successors(c):
            if n != c:
                rev.setdefault(n, set()).add(c)
    dist = {world.goal: 0}
    q = deque([world.goal])
    while q:
        c = q.popleft()
        for p in rev.get(c, ()):
            if p not in dist:
                dist[p] = dist[c] + 1
                q.append(p)
    return dist


def test_tiling_is_a_valid_45_tiling():
    h = HyperbolicGeometry(5)
    for i in range(h.n):  # adjacency is symmetric
        for j in h.floor[i]:
            assert j < 0 or i in h.floor[j]
    corners = Counter()
    for i in range(h.n):
        for k in range(4):
            z = _apply(h.mats[i], h.r_vertex * np.exp(1j * (k * math.pi / 2 + math.pi / 4)))
            corners[(round(z.real * 1e6), round(z.imag * 1e6))] += 1
    assert max(corners.values()) == 5  # 5 squares meet at every interior corner


def test_no_rewires_means_reversible():
    for g in GEOS:
        assert generate(g, portal_fraction=0.0, seed=3).irreversibility() == 0.0


def test_heuristics_admissible_and_consistent():
    for g in GEOS:
        for seed in range(8):
            for radius in (3, None):
                w = generate(g, portal_fraction=0.2, portal_radius=radius, seed=seed)
                dist = true_dist_to_goal(w)
                h = portal_aware(g, w.goal, w.portals)
                for c, d in dist.items():
                    assert h(c) <= d + 1e-9, (g.name, seed, c, h(c), d)
                    for _, n in w.successors(c):
                        if n != c:
                            assert h(c) <= 1 + h(n) + 1e-9
                # plain floor: geometric and flat-map must be admissible
                w0 = generate(g, portal_fraction=0.0, seed=seed)
                d0 = true_dist_to_goal(w0)
                hg, hf = geometric(g, w0.goal), flat_map(g, w0.goal)
                for c, d in d0.items():
                    assert hg(c) <= d + 1e-9 and hf(c) <= d + 1e-9


def test_portal_aware_astar_is_optimal():
    for g in GEOS:
        for seed in range(10):
            w = generate(g, portal_fraction=0.15, seed=seed)
            opt = astar(w.start, w.goal, w.successors, zero)
            pa = astar(w.start, w.goal, w.successors, portal_aware(g, w.goal, w.portals))
            assert pa.cost == opt.cost


def test_agent_trajectories_are_legal():
    for g in GEOS:
        for seed in range(4):
            w = generate(g, portal_fraction=0.1, seed=seed)
            for spec in AGENTS:
                r = run_agent(w, spec)
                for a, b in zip(r.trajectory, r.trajectory[1:]):
                    assert b in {n for _, n in w.successors(a)}
                assert r.success == (r.trajectory[-1] == w.goal)


def test_breadcrumb_overhead_on_reversible_floor():
    """No impossible doors: every new door costs forward + check back + forward."""
    for g in GEOS:
        for seed in range(4):
            w = generate(g, portal_fraction=0.0, seed=seed)
            opt = astar(w.start, w.goal, w.successors, zero).cost
            for spec in [a for a in AGENTS if a.kind == "breadcrumb"]:
                r = run_agent(w, spec)
                assert r.success and r.steps == 3 * opt and r.check_moves == 2 * opt
                assert r.breaks == 0 and r.reanchors == 0


def test_new_floors_symmetric_and_admissible():
    from impossible_nav.geometry import GabrielGeometry, HexGeometry
    for g in (HexGeometry(15, 15), GabrielGeometry(300, seed=1)):
        for i in range(g.n):
            for j in g.floor[i]:
                assert j < 0 or i in g.floor[j]
        w = generate(g, portal_fraction=0.0, seed=2)
        d = true_dist_to_goal(w)
        h = geometric(g, w.goal)
        assert all(h(c) <= dd + 1e-9 for c, dd in d.items())


def test_dstar_lite_optimal_without_impossible_doors():
    from impossible_nav.agents import BASELINE_AGENTS
    for g in GEOS[:1]:
        for seed in range(3):
            w = generate(g, portal_fraction=0.0, seed=seed)
            opt = astar(w.start, w.goal, w.successors, zero).cost
            r = run_agent(w, BASELINE_AGENTS[2])
            assert r.success and r.steps == opt


def test_baseline_trajectories_legal():
    from impossible_nav.agents import BASELINE_AGENTS
    for zs in (None, 0.25):
        w = generate(GEOS[0], portal_fraction=0.2, seed=5, zone_share=zs)
        for spec in BASELINE_AGENTS:
            r = run_agent(w, spec)
            for a, b in zip(r.trajectory, r.trajectory[1:]):
                assert b in {n for _, n in w.successors(a)}


def test_constellation_hops_admissible_and_waiting_bound():
    from impossible_nav.constellation import build
    from impossible_nav.dtn import earliest_arrival
    plan, _ = build("ring_road", 20, hours=4)
    EW, EF = earliest_arrival(plan, 1, True), earliest_arrival(plan, 1, False)
    hops = np.repeat(plan.hops[:, 1][:, None].astype(float), plan.horizon + 1, axis=1)
    fin = np.isfinite(EW)
    assert np.all(hops[fin] <= EW[fin] + 1e-9)          # physical hops admissible
    both = fin & np.isfinite(EF)
    assert np.all(EW[both] <= EF[both] + 1e-9)          # unplanned contacts only shorten delivery


def _ccsds_data():
    """CCSDS reference scenarios, or skip the test (data is not shipped with the project)."""
    from impossible_nav.paths import ccsds_data
    p = ccsds_data(required=False)
    if p is None:
        try:
            import pytest
            pytest.skip("CCSDS data not found (see impossible_nav/paths.py)")
        except ImportError:
            raise _Skip("CCSDS data not found")
    return p


class _Skip(Exception):
    pass


def test_ccsds_missed_contacts_keep_plan_admissible():
    """Real reference plans: actual contacts lie inside planned ones (doors that do not
    open), so the plan never overestimates the true delay; planned space contacts lie
    inside visibility (unplanned shortcut doors exist)."""
    import random as _r
    from impossible_nav.ccsds import containment, earliest_arrival, load_scenario, prepare
    scn = prepare(load_scenario(_ccsds_data() / "lunar-communication/v1.0"))
    assert containment(scn.actual, scn.planned)[0] == 1.0
    space = [c for c in scn.planned if not (c.start <= 0 and c.end >= scn.horizon)]
    assert containment(space, scn.visibility)[0] == 1.0
    rng = _r.Random(3)
    for _ in range(60):
        src, dst, _info = rng.choice(scn.flows)
        t0 = rng.uniform(0, 25 * 86400)
        assert earliest_arrival(scn._plan_idx, src, t0, dst) <= earliest_arrival(scn._act_idx, src, t0, dst) + 1e-9



def test_oneway_lemma_and_accounting():
    """Believed-shortest-path agent: each surprise adds delta <= r + b (triangle
    inequality in the updated model), and without exploration steps = Phi_0 + sum(delta)."""
    from impossible_nav.oneway import run_bsp
    for seed in range(6):
        w = generate(GridGeometry(20, 20), portal_fraction=0.15, portal_radius=4, seed=seed)
        r = run_bsp(w)
        for x in r["surprises"]:
            if "delta" in x and x["r_model"] < float("inf") and x["b_model"] < float("inf"):
                assert x["delta"] <= x["r_model"] + x["b_model"] + 1e-9
        if r["success"] and not r["explore_steps"]:
            assert r["steps"] == r["phi0"] + sum(x["delta"] for x in r["surprises"])

if __name__ == "__main__":
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]:
        try:
            fn()
            print("ok  ", name)
        except _Skip as e:
            print("skip", name, f"({e})")
