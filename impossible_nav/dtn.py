"""DTN testbed: impossible spaces in time.

Mapping to the impossible-space framework
    floor            the planned contact plan (what the router believes)
    impossible door  an unplanned one-way contact (opportunistic, not in the plan)
    distance         earliest delivery time from (node, time slot) to the destination
    heuristic        planned earliest delivery time, i.e. what plan-based routing
                     (CGR-style) predicts; exact on the plan, beta-scaled for slack

Search runs over the time-expanded graph: state (node u, slot t), moves
wait (u, t) -> (u, t+1) and transmit (u, t) -> (v, t+1) over a contact active
at t, every move costing one slot. An unplanned contact can only shorten
delivery, so the plan heuristic overestimates exactly where unplanned contacts
save more time than the slack (identity h - d_W = D - s, PART1.md).
"""

from __future__ import annotations

import heapq
import itertools
import math
import random
from collections import deque
from dataclasses import dataclass, field

import numpy as np

INF = float("inf")


@dataclass
class ContactPlan:
    n: int
    horizon: int
    links: list[tuple[int, int]]
    hops: np.ndarray  # static hop distance in the link graph
    planned: list[list[tuple[int, int]]]  # per slot: directed contacts (u, v)
    unplanned: list[list[tuple[int, int]]] = field(default_factory=list)

    def active(self, t: int, with_unplanned: bool):
        if with_unplanned:
            return self.planned[t] + self.unplanned[t]
        return self.planned[t]

    def contact_count(self, which="planned") -> int:
        src = self.planned if which == "planned" else self.unplanned
        return sum(len(x) for x in src)


def make_plan(n=30, mean_degree=4.0, horizon=240, seed=0) -> ContactPlan:
    """Random geometric link graph; each link has periodic bidirectional
    contact windows (period 20-60 slots, duration 2-6 slots, random phase)."""
    rng = random.Random(seed)
    while True:
        pts = [(rng.random(), rng.random()) for _ in range(n)]
        r = math.sqrt(mean_degree / (math.pi * n))
        links = [(i, j) for i in range(n) for j in range(i + 1, n)
                 if math.dist(pts[i], pts[j]) < r]
        hops = _hops(n, links)
        if np.all(hops >= 0):
            break
    planned = [[] for _ in range(horizon)]
    for u, v in links:
        period, dur, phase = rng.randint(20, 60), rng.randint(2, 6), rng.randint(0, 59)
        for start in range(phase % period, horizon, period):
            for t in range(start, min(start + dur, horizon)):
                planned[t] += [(u, v), (v, u)]
    return ContactPlan(n, horizon, links, hops, planned)


def _hops(n, links):
    adj = [[] for _ in range(n)]
    for u, v in links:
        adj[u].append(v)
        adj[v].append(u)
    out = np.full((n, n), -1)
    for s in range(n):
        out[s, s] = 0
        q = deque([s])
        while q:
            c = q.popleft()
            for x in adj[c]:
                if out[s, x] < 0:
                    out[s, x] = out[s, c] + 1
                    q.append(x)
    return out


def add_unplanned(plan: ContactPlan, fraction: float, reach: int | None, seed: int) -> ContactPlan:
    """Unplanned one-way contacts: count = fraction x number of planned
    directed contact windows (approximated by contact-slots / mean duration 4).
    Each goes u -> v with hop distance 1..reach (None = any), starts at a
    random slot and lasts 1-4 slots."""
    rng = random.Random(seed)
    k = round(fraction * plan.contact_count() / 4)
    un = [[] for _ in range(plan.horizon)]
    for _ in range(k):
        u = rng.randrange(plan.n)
        cand = [v for v in range(plan.n) if v != u and (reach is None or plan.hops[u, v] <= reach)]
        v = rng.choice(cand)
        start, dur = rng.randrange(plan.horizon), rng.randint(1, 4)
        for t in range(start, min(start + dur, plan.horizon)):
            un[t].append((u, v))
    return ContactPlan(plan.n, plan.horizon, plan.links, plan.hops, plan.planned, un)


def earliest_arrival(plan: ContactPlan, dst: int, with_unplanned: bool) -> np.ndarray:
    """E[u, t] = earliest delivery delay (slots) from (u, t) to dst; inf if not
    deliverable within the horizon. Backward DP over the time-expanded graph."""
    E = np.full((plan.n, plan.horizon + 1), INF)
    E[dst, :] = 0
    for t in range(plan.horizon - 1, -1, -1):
        col = E[:, t + 1] + 1
        for u, v in plan.active(t, with_unplanned):
            if E[v, t + 1] + 1 < col[u]:
                col[u] = E[v, t + 1] + 1
        col[dst] = 0
        E[:, t] = col
    return E


def out_index(plan: ContactPlan):
    """Per slot, per node: successors over planned + unplanned contacts (cached)."""
    idx = getattr(plan, "_out_idx", None)
    if idx is None:
        idx = []
        for t in range(plan.horizon):
            d: dict[int, list[int]] = {}
            for u, v in plan.active(t, True):
                d.setdefault(u, []).append(v)
            idx.append(d)
        plan._out_idx = idx
    return idx


def astar_time(plan: ContactPlan, src: int, t0: int, dst: int, h: np.ndarray):
    """A* over the true time-expanded graph (planned + unplanned contacts),
    with reopening. h[u, t] is the heuristic table. Returns (delay, expanded)."""
    tie = itertools.count()
    T = plan.horizon
    idx = out_index(plan)
    g = {(src, t0): 0}
    heap = [(h[src, t0], next(tie), 0, src, t0)]
    closed = set()
    expanded = 0
    while heap:
        _, _, gc, u, t = heapq.heappop(heap)
        if gc != g[(u, t)]:
            continue
        if u == dst:
            return gc, expanded
        closed.add((u, t))
        expanded += 1
        if t >= T:
            continue
        nxt = [u] + idx[t].get(u, [])
        for v in nxt:
            s = (v, t + 1)
            ng = gc + 1
            if ng < g.get(s, INF):
                closed.discard(s)
                g[s] = ng
                hv = h[v, t + 1]
                heapq.heappush(heap, (ng + (0.0 if math.isinf(hv) else hv), next(tie), ng, v, t + 1))
    return INF, expanded
