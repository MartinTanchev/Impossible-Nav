"""D* Lite (Koenig and Likhachev, 2002) as an online baseline for impossible spaces.

The agent's model (floor plan plus doors it has walked through) is a directed
graph. D* Lite keeps a backward shortest-path tree to the goal over that model
and, when walking through a door reveals a different target, repairs only the
vertices whose distance changes, instead of replanning from scratch.

Heuristic: h = 0 (incremental backward Dijkstra). A goal-to-start geometric
heuristic is not admissible on the model once rewired doors are known, and D*
Lite's key-modifier trick needs a consistent heuristic between successive start
positions, so h = 0 is the correct choice here. It keeps D* Lite optimal on the
model; its advantage over replanning A* is reuse across replans, not guidance.

When the model says the goal is unreachable (g(start) = inf), the agent falls
back to the same exploration as the other agents (nearest untried door, or the
goal-directed variant).
"""

from __future__ import annotations

import heapq
import itertools
from collections import defaultdict, deque

from .agents import MAX_EXPANSIONS, Model, Run, explore_plan
from .planners import geometric
from .world import World

INF = float("inf")


class DStarLite:
    def __init__(self, model: Model, world: World, goal: int):
        self.m, self.w, self.goal = model, world, goal
        n = world.geometry.n
        self.g = [INF] * n
        self.rhs = [INF] * n
        self.rhs[goal] = 0.0
        self.pred = [defaultdict(int) for _ in range(n)]
        for c in world.free_cells():
            for a in world.actions:
                x = model.step(c, a)
                if x != c:
                    self.pred[x][c] += 1
        self.heap: list = []
        self.key: dict[int, float] = {}
        self.tie = itertools.count()
        self.expanded = 0
        self._push(goal)

    def _push(self, u):
        k = min(self.g[u], self.rhs[u])
        self.key[u] = k
        heapq.heappush(self.heap, (k, next(self.tie), u))

    def update_vertex(self, u):
        if u != self.goal:
            best = INF
            for a in self.w.actions:
                x = self.m.step(u, a)
                if x != u and 1.0 + self.g[x] < best:
                    best = 1.0 + self.g[x]
            self.rhs[u] = best
        if self.g[u] != self.rhs[u]:
            self._push(u)
        else:
            self.key.pop(u, None)

    def compute(self, start, limit=INF):
        while self.heap and self.expanded < limit:
            k, _, u = self.heap[0]
            if self.key.get(u) != k:
                heapq.heappop(self.heap)  # stale entry
                continue
            if not (k < min(self.g[start], self.rhs[start]) or self.rhs[start] != self.g[start]):
                break
            heapq.heappop(self.heap)
            del self.key[u]
            self.expanded += 1
            if self.g[u] > self.rhs[u]:
                self.g[u] = self.rhs[u]
                for p in list(self.pred[u]):
                    self.update_vertex(p)
            else:
                self.g[u] = INF
                self.update_vertex(u)
                for p in list(self.pred[u]):
                    self.update_vertex(p)

    def edge_changed(self, c, old, new):
        if old != c:
            self.pred[old][c] -= 1
            if self.pred[old][c] <= 0:
                del self.pred[old][c]
        if new != c:
            self.pred[new][c] += 1
        self.update_vertex(c)

    def best_action(self, pos):
        best, act = INF, None
        for a in self.w.actions:
            x = self.m.step(pos, a)
            if x != pos and 1.0 + self.g[x] < best:
                best, act = 1.0 + self.g[x], a
        return act


def run_dstar(world: World, spec, budget: int | None = None) -> Run:
    budget = budget or 4 * world.geometry.n
    geo, goal = world.geometry, world.goal
    model = Model(world, assume_reversible=False)
    ds = DStarLite(model, world, goal)
    pos = world.start
    traj, flags = [pos], [False]
    steps = surprises = replans = explore_moves = explore_exp = 0
    plan: deque | None = None  # exploration probe in progress
    geo_h = geometric(geo, goal) if spec.explore == "goal" else None

    def total():
        return ds.expanded + explore_exp

    ds.compute(pos, MAX_EXPANSIONS)
    replans += 1
    while pos != goal and steps < budget and total() < MAX_EXPANSIONS:
        if plan:
            a = plan.popleft()
            explore_moves += 1
        else:
            plan = None
            if ds.g[pos] == INF:
                actions, n = explore_plan(model, world, pos, geo_h)
                explore_exp += n
                if actions is None:
                    break  # every reachable door tried: genuinely stuck
                plan = deque(actions)
                a = plan.popleft()
                explore_moves += 1
            else:
                a = ds.best_action(pos)
        predicted = model.step(pos, a)
        actual = world.step(pos, a)
        model.observe(pos, a, actual)
        steps += 1
        surprised = actual != predicted
        if surprised:
            surprises += 1
            ds.edge_changed(pos, predicted, actual)
            plan = None
        pos = actual
        traj.append(pos)
        flags.append(surprised)
        if not plan:
            before = ds.expanded
            ds.compute(pos, MAX_EXPANSIONS - explore_exp)
            replans += ds.expanded > before
    success = pos == goal
    trapped = not success and not world.reachable(pos, goal)
    return Run(spec.name, success, steps, surprises, replans, total(), traj, flags, trapped,
               explore_moves)
