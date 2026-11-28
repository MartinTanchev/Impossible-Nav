"""Online agents: they see the floor plan but only discover rewired doorways
by walking through them.

All agents plan on an internal model, execute the plan, and replan when an
observation contradicts the model. They differ in two assumptions:

  reversible  After walking c -a-> x, also believe that stepping back out of x
              leads to c. This is what "just backtrack" logic in DFS, maze
              solvers and most game AI implicitly assumes.
  heuristic   geometric (admissible only on the plain floor) or portal-aware
              (admissible given the rewires discovered so far).
"""

from __future__ import annotations

from collections import deque

import numpy as np
from dataclasses import dataclass, field

from .planners import astar, geometric, portal_aware
from .world import World


# Compute budget per online run (node expansions across all replans). Runs that
# thrash, replanning thousands of times without progress, stop here and count
# as budget failures, like runs that exhaust the step budget.
MAX_EXPANSIONS = 300_000


class Model:
    def __init__(self, world: World, assume_reversible: bool):
        self._w = world  # only the floor plan is used, never the true rewires
        self.assume_reversible = assume_reversible
        self.known: dict[tuple[int, int], int] = {}
        self.inferred: dict[tuple[int, int], int] = {}

    def step(self, c: int, a: int) -> int:
        key = (c, a)
        if key in self.known:
            return self.known[key]
        if key in self.inferred:
            return self.inferred[key]
        return self._w.floor_step(c, a)

    def successors(self, c: int):
        for a in self._w.actions:
            yield a, self.step(c, a)

    def observe(self, c: int, a: int, x: int) -> None:
        self.known[(c, a)] = x
        self.inferred.pop((c, a), None)
        if self.assume_reversible and x != c:
            back = (x, self._w.back_edge(c, a, x))
            if back not in self.known:
                self.inferred[back] = c

    def portals(self) -> dict[tuple[int, int], int]:
        out = {}
        for d in (self.inferred, self.known):
            for (c, a), x in d.items():
                if x != self._w.floor_step(c, a):
                    out[(c, a)] = x
        return out

    def plan_reaches(self, pos: int, plan: deque, goal: int) -> bool:
        c = pos
        for a in plan:
            c = self.step(c, a)
        return c == goal


@dataclass
class AgentSpec:
    name: str
    assume_reversible: bool
    heuristic: str  # "geometric" | "portal_aware"
    kind: str = "replan"  # "replan" | "breadcrumb"
    risk: float = 0.0  # breadcrumb only: extra planning cost per untried door
    check: str = "eager"  # breadcrumb only: "eager" | "lazy" | "risky"
    explore: str = "nearest"  # "nearest" untried door | "goal": min(walk + heuristic at the door)
    pessimism: float = 0.0  # untried door costs 1 + pessimism * observed rewire rate


AGENTS = [
    AgentSpec("A* + reversible (classic)", True, "geometric"),
    AgentSpec("A* directed", False, "geometric"),
    AgentSpec("Portal-aware directed", False, "portal_aware"),
    AgentSpec("Breadcrumb (λ=0)", False, "portal_aware", "breadcrumb", 0.0),
    AgentSpec("Breadcrumb risk-averse (λ=3)", False, "portal_aware", "breadcrumb", 3.0),
]

# Check policies for the breadcrumb trail (used by study/run_online.py):
#   eager  check the crumb behind after every untried door (original)
#   lazy   never check proactively; a crumb is tested only when the plan walks
#          back through it, and a failed retrace triggers the retreat logic
#   risky  check only when the room just entered has <= 2 open floor exits
#          (cul-de-sacs, where traps live)
# Fixes for thrashing (study/thrash): portal-aware agent + goal-directed
# exploration and/or learned pessimism about untried doors.
THRASH_VARIANTS = [
    AgentSpec("PA + goal-directed explore", False, "portal_aware", explore="goal"),
    AgentSpec("PA + pessimism (k=5)", False, "portal_aware", pessimism=5.0),
    AgentSpec("PA + both", False, "portal_aware", explore="goal", pessimism=5.0),
]

# Baselines (study/baselines): incremental replanning and a learned
# reversibility-aware agent, against the portal-aware agent and its fix.
BASELINE_AGENTS = [
    AgentSpec("Portal-aware", False, "portal_aware"),
    AgentSpec("Portal-aware + goal explore", False, "portal_aware", explore="goal"),
    AgentSpec("D* Lite", False, "zero", kind="dstar"),
    AgentSpec("D* Lite + goal explore", False, "zero", kind="dstar", explore="goal"),
    AgentSpec("Reversibility-aware (learned)", False, "portal_aware", kind="ra",
              explore="goal", pessimism=5.0),
]

BREADCRUMB_VARIANTS = [
    AgentSpec("Breadcrumb eager", False, "portal_aware", "breadcrumb", 0.0, "eager"),
    AgentSpec("Breadcrumb lazy", False, "portal_aware", "breadcrumb", 0.0, "lazy"),
    AgentSpec("Breadcrumb risk-targeted", False, "portal_aware", "breadcrumb", 0.0, "risky"),
]


@dataclass
class Run:
    agent: str
    success: bool
    steps: int
    surprises: int
    replans: int
    expanded: int
    trajectory: list[int] = field(default_factory=list)
    surprise_flags: list[bool] = field(default_factory=list)
    trapped: bool = False  # ended somewhere the goal is truly unreachable from
    explore_moves: int = 0
    # breadcrumb agents only
    check_moves: int = 0  # steps spent stepping back to test a crumb and forward again
    retreat_moves: int = 0  # steps spent walking back to the trail after a failed check
    breaks: int = 0  # checks that failed (crumb not behind)
    rejoins: int = 0  # failed checks where the agent found its way back to the trail
    reanchors: int = 0  # times the trail had to restart from the current cell


def explore_plan(model: Model, world: World, pos: int, h=None) -> tuple[list[int] | None, int]:
    """Model says the goal is unreachable: probe an untried open door, since
    the real world may hide a rewired doorway there.
    h=None: the nearest such door (BFS order).
    h given: the door minimising walk distance + h(door's cell), i.e. a
    frontier door that is both cheap to reach and close to the goal."""
    parent: dict[int, tuple[int, int] | None] = {pos: None}
    dist = {pos: 0}
    q = deque([pos])
    expanded = 0
    best = None  # (score, cell, action)
    while q:
        c = q.popleft()
        if best is not None and dist[c] >= best[0]:
            break  # h >= 0, so no farther cell can beat the best score
        expanded += 1
        for a in world.actions:
            if (c, a) not in model.known and world.floor_step(c, a) != c:
                score = dist[c] + (h(c) if h is not None else 0.0)
                if best is None or score < best[0]:
                    best = (score, c, a)
                if h is None:
                    break
        if h is None and best is not None:
            break
        for a, n in model.successors(c):
            if n not in parent:
                parent[n] = (c, a)
                dist[n] = dist[c] + 1
                q.append(n)
    if best is None:
        return None, expanded
    _, c, a = best
    actions = [a]
    while parent[c] is not None:
        c, pa = parent[c]
        actions.append(pa)
    return actions[::-1], expanded


def _local_neighbours(geo, radius=3.0):
    """Cells within geometric distance `radius` of each cell (cached on the floor)."""
    cache = getattr(geo, "_nbr_cache", None)
    if cache is None or cache[0] != radius:
        nbr = [np.nonzero(geo.lb_to([c]) <= radius)[0] for c in range(geo.n)]
        geo._nbr_cache = cache = (radius, nbr)
    return cache[1]


def run_agent(world: World, spec: AgentSpec, budget: int | None = None) -> Run:
    if spec.kind == "breadcrumb":
        return run_breadcrumb(world, spec, budget)
    if spec.kind == "dstar":
        from .baselines import run_dstar
        return run_dstar(world, spec, budget)
    budget = budget or 4 * world.geometry.n
    geo = world.geometry
    model = Model(world, spec.assume_reversible)
    pos, goal = world.start, world.goal
    traj, flags = [pos], [False]
    plan: deque | None = None
    steps = surprises = replans = expanded = explore_moves = 0
    exploring = False
    goal_unreachable_in_model = False  # stays valid until the model changes
    geo_h = geometric(geo, goal)
    # reversibility-aware agent ("ra"): learned local estimate of P(door is one-way)
    # from doors tried nearby, Beta(1, 4) prior (mean 0.2)
    if spec.kind == "ra":
        nbr = _local_neighbours(geo)
        tried_n = np.zeros(geo.n)
        rewired_n = np.zeros(geo.n)
        phat = lambda c: (rewired_n[c] + 1.0) / (tried_n[c] + 5.0)

    while pos != goal and steps < budget and expanded < MAX_EXPANSIONS:
        if plan is None or (not exploring and not model.plan_reaches(pos, plan, goal)):
            exploring = False
            res = None
            if not goal_unreachable_in_model:
                if spec.heuristic == "portal_aware":
                    h = portal_aware(geo, goal, model.portals())
                else:
                    h = geo_h
                cost = None
                if spec.kind == "ra":
                    lam = spec.pessimism
                    cost = lambda c, a, n: 1.0 if (c, a) in model.known else 1.0 + lam * phat(c)
                elif spec.pessimism > 0:
                    tried = [(k, x) for k, x in model.known.items() if x != k[0]]
                    rate = (sum(x != world.floor_step(*k) for k, x in tried) + 1) / (len(tried) + 2)
                    pen = 1.0 + spec.pessimism * rate
                    cost = lambda c, a, n, pen=pen: 1.0 if (c, a) in model.known else pen
                res = astar(pos, goal, model.successors, h, cost=cost)
                replans += 1
                expanded += res.expanded
            if res is None or res.actions is None:
                goal_unreachable_in_model = True
                if spec.kind == "ra":
                    ex_h = lambda c: geo_h(c) + spec.pessimism * phat(c)
                else:
                    ex_h = geo_h if spec.explore == "goal" else None
                actions, n = explore_plan(model, world, pos, ex_h)
                expanded += n
                if actions is None:
                    break  # every reachable move tried: genuinely stuck
                exploring = True
                plan = deque(actions)
            else:
                plan = deque(res.actions)

        a = plan.popleft()
        explore_moves += exploring
        predicted = model.step(pos, a)
        actual = world.step(pos, a)
        first_try = (pos, a) not in model.known
        model.observe(pos, a, actual)
        if spec.kind == "ra" and first_try and actual != pos:
            near = nbr[pos]
            tried_n[near] += 1
            rewired_n[near] += actual != world.floor_step(pos, a)
        steps += 1
        surprised = actual != predicted
        if surprised:
            surprises += 1
            plan = None
            goal_unreachable_in_model = False
        pos = actual
        traj.append(pos)
        flags.append(surprised)
        if exploring and not plan:
            plan = None  # exploration probe done; try planning to goal again

    success = pos == goal
    trapped = not success and not world.reachable(pos, goal)
    return Run(spec.name, success, steps, surprises, replans, expanded, traj, flags,
               trapped, explore_moves)


def run_breadcrumb(world: World, spec: AgentSpec, budget: int | None = None) -> Run:
    """Breadcrumb-trail agent for impossible spaces.

    The agent keeps a trail of crumbs from an anchor to its position; every
    link on the trail is verified two-way. Moving through an untried door c -> x:
      1. check the crumb: step back through the facing-back door of x
         (or use it if already known),
      2. if that lands on c, the crumb is still behind: step forward again
         and extend the trail,
      3. if not, the trail is broken: walk backwards, over known moves only,
         to the most recent crumb still reachable and cut the trail there;
         if no crumb is reachable, the current cell becomes the new anchor.
    Known doors are deterministic, so they are never re-checked. Planning uses
    A* with the portal-aware heuristic and cost 1 per known door, 1 + risk
    per untried door. When the model says the goal is unreachable, the agent
    walks (known moves only) to the nearest untried door and probes it.
    """
    budget = budget or 4 * world.geometry.n
    geo, goal = world.geometry, world.goal
    model = Model(world, assume_reversible=False)
    st = dict(pos=world.start, steps=0, surprises=0, replans=0, expanded=0,
              check=0, retreat=0, breaks=0, rejoins=0, reanchors=0)
    traj, flags = [world.start], [False]
    trail = [world.start]
    h_cache: dict = {"key": None, "h": None}

    def heuristic():
        portals = model.portals()
        if h_cache["key"] != len(portals):  # known rewires only ever grow
            h_cache["key"], h_cache["h"] = len(portals), portal_aware(geo, goal, portals)
        return h_cache["h"]

    def cost(c, a, n):
        return 1.0 if (c, a) in model.known else 1.0 + spec.risk

    def move(a, bucket=None):
        c = st["pos"]
        predicted = model.step(c, a)
        actual = world.step(c, a)
        model.observe(c, a, actual)
        st["steps"] += 1
        surprised = actual != predicted
        st["surprises"] += surprised
        if bucket:
            st[bucket] += 1
        st["pos"] = actual
        traj.append(actual)
        flags.append(surprised)
        return actual

    def two_way(c, x):
        return any(model.known.get((x, b)) == c for b in world.actions)

    def extend_trail(c, x, verified):
        nonlocal trail
        if x in trail:
            del trail[trail.index(x) + 1:]  # walked back along the crumbs
        elif verified or spec.check != "eager":
            trail.append(x)  # non-eager policies keep unverified links
        else:
            trail = [x]
            st["reanchors"] += 1

    def known_path(src, targets):
        """BFS over known (hence safe) transitions to the nearest target."""
        parent = {src: None}
        q = deque([src])
        while q:
            c = q.popleft()
            st["expanded"] += 1
            if targets(c):
                acts = []
                while parent[c] is not None:
                    c, a = parent[c]
                    acts.append(a)
                return acts[::-1]
            for a in world.actions:
                n = model.known.get((c, a))
                if n is not None and n != c and n not in parent:
                    parent[n] = (c, a)
                    q.append(n)
        return None

    def walk_known(actions, bucket=None):
        for a in actions:
            c = st["pos"]
            x = move(a, bucket)
            extend_trail(c, x, two_way(c, x))

    def recover():
        """Crumb missing: walk backwards (known moves only) to the nearest
        crumb still reachable and cut the trail there; else re-anchor."""
        nonlocal trail
        st["breaks"] += 1
        order = {c: i for i, c in enumerate(trail)}
        path = known_path(st["pos"], lambda c: c in order)
        if path is not None:
            for a in path:
                move(a, "retreat")
            trail = trail[: order[st["pos"]] + 1]
            st["rejoins"] += 1
        else:
            trail = [st["pos"]]
            st["reanchors"] += 1

    def untried_move(a):
        """Take an untried door, then check the crumb behind."""
        c = st["pos"]
        predicted = model.step(c, a)
        x = move(a)
        if x == c:
            return
        exits = sum(world.floor_step(x, e) != x for e in world.actions)
        if spec.check == "lazy" or (spec.check == "risky" and exits > 2):
            if x != predicted and predicted in trail and predicted != c:
                recover()  # a retrace along the trail failed: crumb is gone
            else:
                extend_trail(c, x, False)
            return
        b = world.back_edge(c, a, x)
        known_back = model.known.get((x, b))
        if known_back is not None:
            if known_back == c:
                extend_trail(c, x, True)
                return
            recover()
            return
        y = move(b, "check")
        if y == c:
            move(a, "check")  # known now, deterministic: back on x
            extend_trail(c, x, True)
            return
        recover()

    plan: deque | None = None
    while st["pos"] != goal and st["steps"] < budget and st["expanded"] < MAX_EXPANSIONS:
        pos = st["pos"]
        if plan is None or not model.plan_reaches(pos, plan, goal):
            res = astar(pos, goal, model.successors, heuristic(), cost=cost)
            st["replans"] += 1
            st["expanded"] += res.expanded
            if res.actions is None:
                # explore: nearest cell (via known moves) with an untried open door
                def has_untried(c):
                    return any((c, a) not in model.known and world.floor_step(c, a) != c
                               for a in world.actions)
                path = known_path(pos, has_untried)
                if path is None:
                    break  # every reachable door tried: genuinely stuck
                walk_known(path)
                c = st["pos"]
                a = next(a for a in world.actions
                         if (c, a) not in model.known and world.floor_step(c, a) != c)
                untried_move(a)
                plan = None
                continue
            plan = deque(res.actions)

        a = plan.popleft()
        if (pos, a) in model.known:
            walk_known([a])
        else:
            untried_move(a)

    pos = st["pos"]
    success = pos == goal
    trapped = not success and not world.reachable(pos, goal)
    return Run(spec.name, success, st["steps"], st["surprises"], st["replans"], st["expanded"],
               traj, flags, trapped, 0, st["check"], st["retreat"], st["breaks"],
               st["rejoins"], st["reanchors"])
