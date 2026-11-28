"""A* and heuristics for directed (possibly irreversible) graphs on any geometry."""

from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass
from typing import Callable, Iterable

import numpy as np

Successors = Callable[[int], Iterable[tuple[int, int]]]
Heuristic = Callable[[int], float]


@dataclass
class SearchResult:
    actions: list[int] | None
    cells: list[int] | None
    expanded: int

    @property
    def cost(self) -> float:
        return len(self.actions) if self.actions is not None else float("inf")


def astar(start: int, goal: int, successors: Successors, h: Heuristic,
          cost: Callable[[int, int, int], float] | None = None) -> SearchResult:
    """Graph-search A* with unit costs and a closed set (no reopening).

    Optimal with a consistent heuristic. With an inadmissible one (e.g. a
    geometric distance in a world with shortcuts) it can return suboptimal
    paths; that is exactly what the experiments measure.
    """
    tie = itertools.count()
    g = {start: 0}
    parent: dict[int, tuple[int | None, int | None]] = {start: (None, None)}
    heap = [(h(start), next(tie), start)]
    closed: set[int] = set()
    expanded = 0

    while heap:
        _, _, c = heapq.heappop(heap)
        if c in closed:
            continue
        if c == goal:
            actions, cells = [], [c]
            while parent[c][0] is not None:
                p, a = parent[c]
                actions.append(a)
                cells.append(p)
                c = p
            return SearchResult(actions[::-1], cells[::-1], expanded)
        closed.add(c)
        expanded += 1
        for a, n in successors(c):
            if n == c or n in closed:
                continue
            ng = g[c] + (1 if cost is None else cost(c, a, n))
            if ng < g.get(n, float("inf")):
                g[n] = ng
                parent[n] = (c, a)
                heapq.heappush(heap, (ng + h(n), next(tie), n))

    return SearchResult(None, None, expanded)


def _from_table(table: np.ndarray) -> Heuristic:
    return lambda c: float(table[c])


def zero(_: int) -> float:
    return 0.0


def geometric(geometry, goal: int) -> Heuristic:
    """Distance in the true geometry of the floor (Manhattan on the grid,
    hyperbolic distance / step length on the tiling). Admissible on the plain
    floor, NOT admissible once rewires create shortcuts."""
    return _from_table(geometry.lb_to([goal]))


def flat_map(geometry, goal: int) -> Heuristic:
    """What you get by treating the map picture as flat Euclidean space."""
    return _from_table(geometry.flat_to(goal))


def portal_aware(geometry, goal: int, portals: dict[tuple[int, int], int]) -> Heuristic:
    """Admissible and consistent heuristic for floors with one-way rewires.

    Let L(u, v) be the geometric lower bound on floor steps. Any path either
    uses no rewire (cost >= L(c, goal)) or uses at least one: walk to the first
    rewire entry (>= L to the nearest entry), pay 1 to take it, and after the
    last rewire exit walk to the goal (>= L from the best exit). The min of
    both cases never overestimates. It is consistent because both terms change
    by at most 1 per floor move, and across a rewire c -> x we have
    h(c) <= 1 + min_exit <= 1 + h(x).
    """
    to_goal = geometry.lb_to([goal])
    if not portals:
        return _from_table(to_goal)
    entries = sorted({k[0] for k in portals})
    exits = sorted(set(portals.values()))
    min_exit = float(to_goal[exits].min())
    table = np.minimum(to_goal, geometry.lb_to(entries) + 1 + min_exit)
    return _from_table(table)
