"""Part 1: heuristic slack vs robustness in impossible spaces.

Notation (see PART1.md):
    d_F(u)  floor distance to goal (walls included, no impossible doors)
    d_W(u)  true distance to goal in the impossible space
    h(u)    geometric heuristic, admissible on the floor: h <= d_F
    s(u)  = d_F(u) - h(u)     slack
    D(u)  = d_F(u) - d_W(u)   shortening caused by impossible doors
    h(u) - d_W(u) = D(u) - s(u)

Theorem 1: A* with reopening returns cost <= C* + max_u [beta*h(u) - d_W(u)]^+.
Lemma 2: a random jump of length r makes progress toward a distant goal with
probability 1/2 (Euclidean) vs (1/pi) arccos(tanh(r/2) coth D) (hyperbolic).
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections import deque

import numpy as np

from .geometry import GridGeometry, hyperbolic_distance
from .world import World

INF = float("inf")


# ------------------------------------------------------------- distances


def dist_to_goal(world: World, step) -> np.ndarray:
    """Exact BFS distance to the goal for every cell under transition `step`
    (world.step for d_W, world.floor_step for d_F). -1 = cannot reach goal."""
    n = world.geometry.n
    rev: list[list[int]] = [[] for _ in range(n)]
    for c in world.free_cells():
        for a in world.actions:
            x = step(c, a)
            if x != c:
                rev[x].append(c)
    d = np.full(n, -1, dtype=np.int64)
    d[world.goal] = 0
    q = deque([world.goal])
    while q:
        c = q.popleft()
        for p in rev[c]:
            if d[p] < 0:
                d[p] = d[c] + 1
                q.append(p)
    return d


def reachable_from(world: World, src: int) -> np.ndarray:
    seen = np.zeros(world.geometry.n, dtype=bool)
    seen[src] = True
    q = deque([src])
    while q:
        c = q.popleft()
        for _, x in world.successors(c):
            if not seen[x]:
                seen[x] = True
                q.append(x)
    return seen


def min_doors_on_shortest(world: World, d_w: np.ndarray) -> np.ndarray:
    """m(u): fewest impossible doors on any shortest W-path from u to goal."""
    n = world.geometry.n
    m = np.full(n, -1, dtype=np.int64)
    order = sorted((c for c in range(n) if d_w[c] >= 0), key=lambda c: d_w[c])
    for u in order:
        if u == world.goal:
            m[u] = 0
            continue
        best = None
        for a in world.actions:
            x = world.step(u, a)
            if x != u and d_w[x] == d_w[u] - 1:
                v = m[x] + ((u, a) in world.portals)
                best = v if best is None else min(best, v)
        m[u] = best
    return m


def floor_dist_between(world: World, src: int, dst: int) -> int:
    """BFS on the floor from src until dst (early stop)."""
    if src == dst:
        return 0
    seen = {src}
    q = deque([(src, 0)])
    while q:
        c, d = q.popleft()
        for a in world.actions:
            x = world.floor_step(c, a)
            if x == dst:
                return d + 1
            if x not in seen:
                seen.add(x)
                q.append((x, d + 1))
    return -1


# ------------------------------------------------------------- A*


def astar_cost(start, goal, successors, h, reopen: bool):
    """Unit-cost A*. reopen=False matches planners.astar (closed set, no
    reopening); reopen=True re-expands closed nodes whose g improves, which
    is what the bounded-suboptimality proof needs."""
    tie = itertools.count()
    g = {start: 0}
    heap = [(h(start), next(tie), 0, start)]
    closed: set[int] = set()
    expanded = 0
    while heap:
        _, _, gc, c = heapq.heappop(heap)
        if c in closed or gc != g[c]:
            continue
        if c == goal:
            return gc, expanded
        closed.add(c)
        expanded += 1
        for _, x in successors(c):
            if x == c:
                continue
            ng = gc + 1
            if ng < g.get(x, INF):
                if x in closed:
                    if not reopen:
                        continue
                    closed.discard(x)
                g[x] = ng
                heapq.heappush(heap, (ng + h(x), next(tie), ng, x))
    return INF, expanded


# ------------------------------------------------------------- doors (Lemma 2)


def _progress_prediction(geo, r: np.ndarray, D: np.ndarray):
    """Per door: probability of progress and expected change of distance to a
    goal at distance D after a jump of length r in a uniformly random
    direction (exact, finite D). Units: step lengths."""
    theta = np.linspace(0, 2 * np.pi, 257)[:-1]
    if isinstance(geo, GridGeometry):
        p = np.arccos(np.minimum(1.0, r / np.maximum(2 * D, 1e-12))) / np.pi
        new = np.sqrt(D[:, None] ** 2 + r[:, None] ** 2
                      - 2 * r[:, None] * D[:, None] * np.cos(theta))
        change = (new - D[:, None]).mean(axis=1)
    else:
        rr, DD = r * geo.d_step, D * geo.d_step
        arg = np.tanh(rr / 2) / np.maximum(np.tanh(DD), 1e-12)
        p = np.arccos(np.minimum(1.0, arg)) / np.pi
        ch = (np.cosh(rr)[:, None] * np.cosh(DD)[:, None]
              - np.sinh(rr)[:, None] * np.sinh(DD)[:, None] * np.cos(theta))
        new = np.arccosh(np.maximum(ch, 1.0))
        change = ((new - DD[:, None]) / geo.d_step).mean(axis=1)
    return p, change


def metric(geo, i, j):
    """Continuous distance between cell centres, in step units."""
    if isinstance(geo, GridGeometry):
        return np.hypot(geo.xs[i] - geo.xs[j], geo.ys[i] - geo.ys[j]).astype(float)
    return hyperbolic_distance(geo.z[i], geo.z[j]) / geo.d_step


def door_stats(world: World, d_f: np.ndarray) -> dict:
    geo, g = world.geometry, world.goal
    if not world.portals:
        return {}
    src = np.array([c for (c, _a) in world.portals])
    dst = np.array(list(world.portals.values()))
    D = metric(geo, src, np.full_like(src, g))
    Dx = metric(geo, dst, np.full_like(dst, g))
    r = metric(geo, src, dst)
    keep = D > 0
    p_pred, ch_pred = _progress_prediction(geo, r[keep], D[keep])
    df_c, df_x = d_f[src].astype(float), d_f[dst].astype(float)
    ok = (df_c >= 0) & (df_x >= 0)
    return {
        "doors": int(len(src)),
        "jump_mean": float(r.mean()),
        "metric_progress": float((Dx[keep] < D[keep]).mean()),
        "metric_progress_pred": float(p_pred.mean()),
        "metric_change": float((Dx[keep] - D[keep]).mean()),
        "metric_change_pred": float(ch_pred.mean()),
        # what matters to A*: does the door beat walking one floor step?
        "floor_progress": float((df_x[ok] < df_c[ok]).mean()),
        "floor_shortcut": float((df_x[ok] < df_c[ok] - 1).mean()),
        "floor_saving_mean": float(np.maximum(df_c[ok] - 1 - df_x[ok], 0).mean()),
    }


# ------------------------------------------------------------- evaluation

BETAS = (0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.25, 1.5)


def evaluate(world: World, betas=(1.0,), bound_check: bool = False) -> dict:
    geo, s, g = world.geometry, world.start, world.goal
    d_w = dist_to_goal(world, world.step)
    d_f = dist_to_goal(world, world.floor_step)
    h = geo.lb_to([g])
    rel = reachable_from(world, s) & (d_w >= 0)
    c_star = int(d_w[s])
    nz = rel & (d_f > 0)
    row = {
        "irreversibility": world.irreversibility(),
        "opt": c_star,
        "d_floor_start": int(d_f[s]),
        "tau_start": float(h[s] / d_f[s]),
        "tau_mean": float(np.mean(h[nz] / d_f[nz])),
        "slack_start": float(d_f[s] - h[s]),
        "shortening_max": float(np.max((d_f - d_w)[rel & (d_f >= 0)])),
    }
    _, dij_exp = astar_cost(s, g, world.successors, lambda c: 0.0, reopen=False)
    row["dijkstra_expanded"] = dij_exp
    for b in betas:
        hb = b * h
        delta = float(np.max(np.maximum(hb[rel] - d_w[rel], 0.0)))
        row[f"b{b}|delta"] = delta
        row[f"b{b}|tau_start"] = float(hb[s] / d_f[s])
        for reopen in (False, True):
            cost, exp = astar_cost(s, g, world.successors, lambda c, hb=hb: float(hb[c]), reopen)
            tag = f"b{b}|{'reopen' if reopen else 'noreopen'}"
            row[f"{tag}|ratio"] = cost / c_star
            row[f"{tag}|excess"] = cost - c_star
            row[f"{tag}|expanded"] = exp
            row[f"{tag}|violates"] = float(cost - c_star > delta + 1e-9)
    if not isinstance(geo, GridGeometry):
        hf = geo.flat_to(g)
        cost, exp = astar_cost(s, g, world.successors, lambda c: float(hf[c]), False)
        row["flat|ratio"], row["flat|expanded"] = cost / c_star, exp
    row.update(door_stats(world, d_f))
    if bound_check and world.portals:
        # Delta(u) <= m(u) * (R_eff - 1), R_eff = max floor distance of a door
        r_eff = max(floor_dist_between(world, c, x) for (c, _a), x in world.portals.items())
        m = min_doors_on_shortest(world, d_w)
        ok = rel & (d_f >= 0)
        lhs = (d_f - d_w)[ok]
        rhs = m[ok] * (r_eff - 1)
        row["R_eff"] = r_eff
        row["bound_violations"] = int(np.sum(lhs > rhs))
        row["bound_nodes"] = int(ok.sum())
        row["m_max"] = int(m[ok].max())
    return row
