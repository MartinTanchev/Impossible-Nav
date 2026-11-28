"""Online goal-reaching with a map that is wrong only at one-way doors.

Agent ("believed-shortest-path", BSP): keeps a model M_t = floor plan, with every
door it has walked through replaced by what it really did. Phi_t = distance from
its position to the goal in M_t (exact, by reverse BFS). It always takes a door
that M_t says lowers Phi by 1. If M_t says the goal is unreachable (Phi = inf) it
explores: walks to the untried door minimising walk + floor heuristic (EDNA*'s
criterion) and tries it.

Accounting identity (no exploration): every step through a door that behaves as
believed lowers Phi by exactly 1, and the model only changes at a surprise. So

    steps = Phi_0 + sum_i delta_i,   delta_i = Phi_after(y) - Phi_before(x) + 1

over surprises i (door x -> believed x', really y). Lemma (triangle inequality):

    delta_i <= r_i + b_i,   r_i = d_{M'}(y, x),   b_i = d_{M'}(x, x')

where M' is the model after the surprise (it no longer has the edge x -> x').
Every quantity is recorded per surprise so the lemma and its floor-only version
(r, b measured on the walled floor without rewires) can be checked.
"""
from __future__ import annotations

from collections import deque

import numpy as np

from .agents import Model, explore_plan
from .planners import geometric

INF = float("inf")


def _reverse_bfs(model, world, goal):
    """Phi: distance to goal in the model, for every cell (INF if unreachable)."""
    n = world.geometry.n
    rev = [[] for _ in range(n)]
    for c in world.free_cells():
        for a in world.actions:
            x = model.step(c, a)
            if x != c:
                rev[x].append(c)
    dist = np.full(n, INF)
    dist[goal] = 0
    q = deque([goal])
    while q:
        v = q.popleft()
        for u in rev[v]:
            if dist[u] == INF:
                dist[u] = dist[v] + 1
                q.append(u)
    return dist


def _bfs(succ, src, dst, actions, limit=10_000):
    """Forward BFS distance src -> dst with successor function succ(c, a)."""
    if src == dst:
        return 0
    seen = {src}
    q = deque([(src, 0)])
    while q:
        c, d = q.popleft()
        if d >= limit:
            break
        for a in actions:
            x = succ(c, a)
            if x == c or x in seen:
                continue
            if x == dst:
                return d + 1
            seen.add(x)
            q.append((x, d + 1))
    return INF


def floor_delta_prediction(world, radius):
    """Expected cost of one surprise, from the floor plan alone (what the agent knows
    before it moves): along the agent's initial route, a rewired door from x lands
    uniformly on the generator's candidates (cells within `radius` steps of x, walls
    ignored, minus x and the normal neighbour x'), and costs d_F(y) - d_F(x').
    Returns (mean over route cells of that expectation, its linear part, its
    off-route part); see study/oneway/derive.py."""
    from .part1 import dist_to_goal
    from .world import _ball
    geo, goal = world.geometry, world.goal
    d_f = dist_to_goal(world, world.floor_step)
    h = geometric(geo, goal)
    free = set(world.free_cells())
    pos = world.start
    vals, lin = [], []
    while pos != goal:
        a = next(a for a in world.actions
                 if world.floor_step(pos, a) != pos and d_f[world.floor_step(pos, a)] == d_f[pos] - 1)
        nxt = world.floor_step(pos, a)
        cand = [y for y in _ball(geo, pos, radius) if y in free and y not in (pos, nxt)]
        if cand:
            vals.append(float(np.mean([d_f[y] for y in cand])) - d_f[nxt])
            lin.append(float(np.mean([h(y) for y in cand])) - h(nxt))
        pos = nxt
    m, l = float(np.mean(vals)), float(np.mean(lin))
    return m, l, m - l


def surprise_cost_from_floor(world, radius, samples=60, seed=0):
    """Predicted mean cost of a surprise, delta = 1 + jump + model, from the floor
    plan alone. Positions: one level of floor distance drawn uniformly, then a cell
    on a shortest start-goal floor route at that level (where the agent walks); its
    next cell x' on such a route. A rewired door from x lands uniformly on the
    generator's candidates C (cells within `radius` steps, walls ignored, minus x, x').
      jump  = mean_C d_F(y) - d_F(x)
      model = mean_C [d_{F minus x->x'}(y) - d_F(y)]   (the lost edge forces detours)
    Ignores the effect of one-way doors already known (measured: small)."""
    import random as _random
    from .part1 import dist_to_goal
    from .world import _ball
    geo, goal, start = world.geometry, world.goal, world.start
    free = set(world.free_cells())
    d_f = dist_to_goal(world, world.floor_step)
    d_s = dist_to_goal(type(world)(geo, world.blocked, goal, start), world.floor_step)  # floor is symmetric
    L = int(d_f[start])
    levels: dict[int, list[int]] = {}
    for c in free:
        if d_f[c] >= 1 and d_s[c] >= 0 and d_s[c] + d_f[c] == L:
            levels.setdefault(int(d_f[c]), []).append(c)
    rng = _random.Random(seed)
    jumps, models = [], []
    for _ in range(samples):
        lv = rng.randint(1, L)
        x = rng.choice(sorted(levels[lv]))
        nxt = [world.floor_step(x, a) for a in world.actions
               if world.floor_step(x, a) != x and d_f[world.floor_step(x, a)] == lv - 1]
        xp = rng.choice(nxt)
        cand = [y for y in _ball(geo, x, radius) if y in free and y not in (x, xp)]
        if not cand:
            continue
        jumps.append(float(np.mean([d_f[y] for y in cand])) - d_f[x])
        cut = lambda c, a, x=x, xp=xp: c if (c == x and world.floor_step(c, a) == xp) else world.floor_step(c, a)
        d_cut = dist_to_goal(world, cut)
        models.append(float(np.mean([(d_cut[y] if d_cut[y] >= 0 else d_f[y]) - d_f[y] for y in cand])))
    j, m = float(np.mean(jumps)), float(np.mean(models))
    return 1.0 + j + m, j, m


def run_bsp(world, budget=None, explore="goal", radius=None, tie_seed=None):
    geo = world.geometry
    budget = budget or 4 * geo.n
    goal = world.goal
    model = Model(world, assume_reversible=False)
    h = geometric(geo, goal) if explore == "goal" else None
    phi = _reverse_bfs(model, world, goal)
    pos = world.start
    phi0 = phi[pos]
    steps = explore_steps = 0
    surprises = []  # per-surprise records
    trace = []  # (step, phi, surprises so far, sum of finite deltas so far, n finite deltas)
    plan = None
    sum_delta = 0.0
    n_delta = 0
    known_rewired = 0
    untried_steps = 0
    import random as _random
    tie_rng = None if tie_seed is None else _random.Random(tie_seed)  # None: first action (deterministic)
    if radius is not None:  # diagnostics: expected jump over the generator's candidates
        from .part1 import dist_to_goal
        from .world import _ball
        free = set(world.free_cells())
        d_f = dist_to_goal(world, world.floor_step)
    while pos != goal and steps < budget:
        trace.append((steps, float(phi[pos]), len(surprises), sum_delta, n_delta))
        if phi[pos] < INF:
            plan = None
            down = [a for a in world.actions
                    if model.step(pos, a) != pos and phi[model.step(pos, a)] == phi[pos] - 1]
            a = down[0] if tie_rng is None else tie_rng.choice(down)
            exploring = False
        else:
            if not plan:
                acts, _ = explore_plan(model, world, pos, h)
                if acts is None:
                    break
                plan = deque(acts)
            a = plan.popleft()
            exploring = True
        predicted = model.step(pos, a)
        actual = world.step(pos, a)
        untried_steps += (pos, a) not in model.known
        model.observe(pos, a, actual)
        steps += 1
        explore_steps += exploring
        if actual != predicted:
            x, xp, y = pos, predicted, actual
            phi_before = phi[x]
            phi_old_y = phi[y]
            if radius is not None and phi_before < INF:
                cand = [c for c in _ball(geo, x, radius) if c in free and c not in (x, xp)]
                ph = [phi[c] for c in cand if phi[c] < INF]
                exp_jump_phi = float(np.mean(ph)) - phi_before if ph else None
                exp_jump_floor = float(np.mean([d_f[c] for c in cand])) - d_f[x]
            phi = _reverse_bfs(model, world, goal)
            rec = dict(step=steps, k_known=known_rewired, exploring=exploring,
                       phi_before=phi_before, phi_after=float(phi[y]))
            known_rewired += 1
            if phi_before < INF and phi[y] < INF:
                d = phi[y] - phi_before + 1
                rec["delta"] = float(d)
                if phi_old_y < INF:
                    rec["jump"] = float(phi_old_y - phi_before)  # Phi(y) - Phi(x), old map
                    rec["model"] = float(phi[y] - phi_old_y)  # change at y from the map update
                    if radius is not None:
                        rec["exp_jump_phi"] = exp_jump_phi
                        rec["exp_jump_floor"] = exp_jump_floor
                        rec["phi_minus_df_x"] = float(phi_before - d_f[x])
                sum_delta += d
                n_delta += 1
            acts = world.actions
            rec["r_model"] = _bfs(model.step, y, x, acts)
            rec["b_model"] = _bfs(model.step, x, xp, acts)
            floor_wo = lambda c, a, x=x, xp=xp: c if (c == x and world.floor_step(c, a) == xp) else world.floor_step(c, a)
            rec["r_floor"] = _bfs(world.floor_step, y, x, acts)
            rec["b_floor"] = _bfs(floor_wo, x, xp, acts)
            surprises.append(rec)
            plan = None
        pos = actual
    return dict(success=pos == goal, steps=steps, phi0=float(phi0), explore_steps=explore_steps,
                untried_steps=untried_steps,
                surprises=surprises, trace=trace)
