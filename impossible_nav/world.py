"""Impossible-space worlds on top of any floor geometry.

The floor (flat grid or hyperbolic tiling) is what the agent can see. On top
of it, a fraction of the moves are rewired: leaving cell c through edge k lands
you somewhere other than the neighbouring cell. Rewiring is one-way, so after
walking through a rewired doorway, turning around usually does NOT take you
back. That breaks the reversibility assumption most pathfinding relies on.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field

import numpy as np

Cell = int


@dataclass
class World:
    geometry: object
    blocked: set[int]
    start: int
    goal: int
    portals: dict[tuple[int, int], int] = field(default_factory=dict)

    @property
    def actions(self) -> range:
        return range(self.geometry.p)

    def free(self, c: int) -> bool:
        return c >= 0 and c not in self.blocked

    def floor_step(self, c: int, a: int) -> int:
        """Transition according to the visible floor plan."""
        n = int(self.geometry.floor[c, a])
        return n if self.free(n) else c  # wall or edge of the world: stay put

    def step(self, c: int, a: int) -> int:
        """True transition, including rewired (impossible) doorways."""
        return self.portals.get((c, a), self.floor_step(c, a))

    def successors(self, c: int):
        for a in self.actions:
            yield a, self.step(c, a)

    def back_edge(self, c: int, a: int, x: int) -> int:
        """The edge of x that 'faces back' after arriving from c via a.
        Normal move: the shared edge. Rewired arrival: by convention the edge
        opposite a, i.e. you keep facing the way you walked."""
        row = self.geometry.floor[x]
        hits = np.nonzero(row == c)[0]
        if int(self.geometry.floor[c, a]) == x and len(hits):
            return int(hits[0])
        return (a + self.geometry.p // 2) % self.geometry.p

    def free_cells(self) -> list[int]:
        return [c for c in range(self.geometry.n) if c not in self.blocked]

    def reachable(self, src: int, dst: int) -> bool:
        seen = {src}
        q = deque([src])
        while q:
            c = q.popleft()
            if c == dst:
                return True
            for _, n in self.successors(c):
                if n not in seen:
                    seen.add(n)
                    q.append(n)
        return False

    def irreversibility(self) -> float:
        """Fraction of real moves where stepping back does not return you."""
        total = broken = 0
        for c in self.free_cells():
            for a in self.actions:
                n = self.step(c, a)
                if n == c:
                    continue
                total += 1
                if self.step(n, self.back_edge(c, a, n)) != c:
                    broken += 1
        return broken / total if total else 0.0


def _ball(geometry, src: int, radius: int) -> list[int]:
    """Cells within `radius` floor steps of src, ignoring walls, sorted by id."""
    seen = {src}
    frontier = [src]
    for _ in range(radius):
        nxt = []
        for c in frontier:
            for nb in geometry.floor[c]:
                nb = int(nb)
                if nb >= 0 and nb not in seen:
                    seen.add(nb)
                    nxt.append(nb)
        frontier = nxt
    return sorted(seen)


def _floor_component(world: World, src: int) -> set[int]:
    """Cells connected to src by the floor plan (which is symmetric)."""
    seen = {src}
    q = deque([src])
    while q:
        c = q.popleft()
        for a in world.actions:
            n = world.floor_step(c, a)
            if n not in seen:
                seen.add(n)
                q.append(n)
    return seen


def generate(
    geometry,
    wall_density: float = 0.22,
    portal_fraction: float = 0.1,
    portal_radius: int | None = 6,
    seed: int = 0,
    max_tries: int = 200,
    fill_pockets: bool = True,
    zone_share: float | None = None,
) -> World:
    """Random impossible-space world with a guaranteed start->goal route.

    portal_fraction: share of real moves that get rewired.
    portal_radius:   rewired moves land within this many floor steps of the
                     source (local "overlapping rooms"). None = anywhere.
    fill_pockets:    turn free cells that the floor plan cannot connect to the
                     goal into walls, so every open room is part of one map.
                     Without this, a rewire can drop you into a sealed pocket,
                     and pocket counts differ a lot between geometries.
    zone_share:      if set, impossible doors are placed only in "zones" (balls of
                     radius 4 around random cells) covering about this share of
                     free cells; the total count is unchanged. Gives one-way doors a
                     learnable spatial structure. Walls are identical to the
                     unzoned world with the same seed.
    """
    rng = random.Random(seed)
    start, goal = geometry.default_start, geometry.default_goal

    for _ in range(max_tries):
        blocked = {c for c in range(geometry.n) if rng.random() < wall_density}
        blocked -= {start, goal}
        world = World(geometry, blocked, start, goal)
        if fill_pockets:
            conn = _floor_component(world, goal)
            if start not in conn:
                continue
            world.blocked |= {c for c in range(geometry.n) if c not in conn}
        free = world.free_cells()
        free_set = set(free)

        moves = [(c, a) for c in free for a in world.actions if world.floor_step(c, a) != c]
        k = round(portal_fraction * len(moves))
        if zone_share:
            zrng = random.Random(seed * 7919 + 1)
            zone: set[int] = set()
            while len(zone) < zone_share * len(free):
                zone |= {d for d in _ball(geometry, zrng.choice(free), 4) if d in free_set}
            world.zone = zone
            moves = [(c, a) for c, a in moves if c in zone]
            k = min(k, len(moves))
        for c, a in rng.sample(moves, k):
            normal = world.floor_step(c, a)
            if portal_radius is None:
                candidates = free
            else:
                candidates = [d for d in _ball(geometry, c, portal_radius) if d in free_set]
            candidates = [d for d in candidates if d not in (c, normal)]
            if candidates:
                world.portals[(c, a)] = rng.choice(candidates)

        if world.reachable(start, goal):
            return world

    raise RuntimeError("could not generate a solvable world; lower wall_density")
