"""Floor geometries: a flat square grid and a hyperbolic {p,q} tiling.

Both expose the same interface, so worlds, planners and agents are geometry
agnostic:

    n               number of cells
    p               edges per cell (4 in both geometries, so agents see the
                    same local structure: 4 doors per room)
    floor[i, k]     cell reached by leaving cell i through edge k, or -1
    lb_to(targets)  for every cell, an admissible and consistent lower bound
                    on the number of steps to the nearest target
    flat_to(target) the "treat the map as flat" estimate a naive
                    implementation would use (admissible, maybe weak)
    xy(i), segment(i, j), draw_floor(ax, blocked)   plotting helpers
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

GRID_DELTA = [(0, -1), (1, 0), (0, 1), (-1, 0)]  # N, E, S, W


class GridGeometry:
    name = "flat grid"
    p = 4

    def __init__(self, width: int = 30, height: int = 30):
        self.width, self.height = width, height
        self.n = width * height
        ids = np.arange(self.n)
        self.xs, self.ys = ids // height, ids % height  # id = x * height + y
        self.floor = np.full((self.n, 4), -1, dtype=np.int64)
        for i in range(self.n):
            x, y = self.xs[i], self.ys[i]
            for k, (dx, dy) in enumerate(GRID_DELTA):
                nx, ny = x + dx, y + dy
                if 0 <= nx < width and 0 <= ny < height:
                    self.floor[i, k] = nx * height + ny
        self.default_start = 0
        self.default_goal = (width - 1) * height + (height - 1)

    def lb_to(self, targets) -> np.ndarray:
        t = np.asarray(list(targets), dtype=np.int64)
        out = np.full(self.n, np.inf)
        for s in range(0, len(t), 256):
            c = t[s : s + 256]
            d = np.abs(self.xs[:, None] - self.xs[c]) + np.abs(self.ys[:, None] - self.ys[c])
            out = np.minimum(out, d.min(axis=1))
        return out

    def flat_to(self, target: int) -> np.ndarray:
        return self.lb_to([target])  # Manhattan is already the flat metric

    def xy(self, i: int) -> tuple[float, float]:
        return float(self.xs[i]), float(self.ys[i])

    def segment(self, i: int, j: int, n: int = 2):
        (x0, y0), (x1, y1) = self.xy(i), self.xy(j)
        return np.array([x0, x1]), np.array([y0, y1])

    def shift(self, xs, ys, amount: float):
        """Offset plotted points so overlapping paths stay distinguishable."""
        return xs + amount, ys + amount

    def draw_floor(self, ax, blocked, bg, wall):
        import matplotlib.colors as mcolors

        grid = np.zeros((self.height, self.width))
        for i in blocked:
            grid[self.ys[i], self.xs[i]] = 1
        ax.imshow(grid, cmap=mcolors.ListedColormap([bg, wall]), origin="upper",
                  interpolation="nearest")
        ax.set_xlim(-0.5, self.width - 0.5)
        ax.set_ylim(self.height - 0.5, -0.5)
        ax.set_aspect("equal")

    marker_size = 1.0


# ---------------------------------------------------------------- hyperbolic


def _rot(t: float) -> np.ndarray:
    return np.array([[np.exp(1j * t / 2), 0], [0, np.exp(-1j * t / 2)]])


def _trans(d: float) -> np.ndarray:
    """Disk isometry translating the origin along the real axis by distance d."""
    return np.array([[math.cosh(d / 2), math.sinh(d / 2)],
                     [math.sinh(d / 2), math.cosh(d / 2)]], dtype=complex)


def _apply(m: np.ndarray, z):
    return (m[0, 0] * z + m[0, 1]) / (m[1, 0] * z + m[1, 1])


def hyperbolic_distance(z, w):
    """Distance in the Poincare disk (curvature -1). Broadcasts."""
    r = np.abs(z - w) / np.abs(1 - np.conj(z) * w)
    return 2 * np.arctanh(np.minimum(r, 1 - 1e-15))


def geodesic_points(a: complex, b: complex, n: int = 12) -> np.ndarray:
    """Points along the hyperbolic geodesic from a to b in the Poincare disk."""
    bb = (b - a) / (1 - np.conj(a) * b)          # move a to the origin
    w = np.linspace(0, 1, n) * bb               # geodesics through 0 are diameters
    return (w + a) / (1 + np.conj(a) * w)        # move back


class HyperbolicGeometry:
    """Regular {p,q} tiling of the hyperbolic plane, truncated after `layers`
    rings around a central tile. Default {4,5}: square rooms with 4 doors
    like the grid, but 5 rooms meet at every corner instead of 4, which gives
    constant negative curvature."""

    name = "hyperbolic {4,5}"

    def __init__(self, layers: int = 7, p: int = 4, q: int = 5):
        assert (p - 2) * (q - 2) > 4, "{p,q} must be hyperbolic"
        self.p, self.q, self.layers = p, q, layers
        r_in = math.acosh(math.cos(math.pi / q) / math.sin(math.pi / p))
        r_circ = math.acosh(1 / (math.tan(math.pi / p) * math.tan(math.pi / q)))
        self.d_step = 2 * r_in                    # distance between adjacent centres
        self.r_vertex = math.tanh(r_circ / 2)     # Euclidean radius of central tile's corners
        steps = [_rot(2 * math.pi * k / p) @ _trans(self.d_step) @ _rot(math.pi)
                 for k in range(p)]

        mats, centers, layer = [np.eye(2, dtype=complex)], [0j], [0]
        buckets: dict[tuple[int, int], list[int]] = {}

        def key(z):
            return round(z.real * 1e4), round(z.imag * 1e4)

        def find(z):
            kx, ky = key(z)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for i in buckets.get((kx + dx, ky + dy), ()):
                        if abs(centers[i] - z) < 1e-7:
                            return i
            return -1

        buckets.setdefault(key(0j), []).append(0)
        q_ = deque([0])
        while q_:
            i = q_.popleft()
            if layer[i] >= layers:
                continue
            for s in steps:
                m = mats[i] @ s
                z = _apply(m, 0)
                if find(z) < 0:
                    mats.append(m)
                    centers.append(z)
                    layer.append(layer[i] + 1)
                    buckets.setdefault(key(z), []).append(len(centers) - 1)
                    q_.append(len(centers) - 1)

        self.mats, self.z = mats, np.array(centers)
        self.layer = np.array(layer)
        self.n = len(centers)
        # each tile keeps its own local frame, so edge k means different
        # global directions on different tiles (holonomy)
        self.floor = np.full((self.n, p), -1, dtype=np.int64)
        for i in range(self.n):
            for k, s in enumerate(steps):
                self.floor[i, k] = find(_apply(mats[i] @ s, 0))

        a, b = np.nonzero(self.floor >= 0)
        self.e_max = float(np.max(np.abs(self.z[a] - self.z[self.floor[a, b]]))) * (1 + 1e-9)

        # start and goal: two outer-ring tiles as far apart as possible
        outer = np.nonzero(self.layer == layers)[0]
        self.default_start = int(outer[np.argmin(np.abs(np.angle(self.z[outer]) - math.pi))])
        dist = self._bfs(self.default_start)
        self.default_goal = int(outer[np.argmax(dist[outer])])

    def _bfs(self, src: int) -> np.ndarray:
        d = np.full(self.n, -1)
        d[src] = 0
        q_ = deque([src])
        while q_:
            c = q_.popleft()
            for nb in self.floor[c]:
                if nb >= 0 and d[nb] < 0:
                    d[nb] = d[c] + 1
                    q_.append(nb)
        return d

    def lb_to(self, targets) -> np.ndarray:
        """Hyperbolic distance / step length. Admissible and consistent by the
        triangle inequality, since every move covers exactly d_step."""
        t = np.asarray(list(targets), dtype=np.int64)
        out = np.full(self.n, np.inf)
        for s in range(0, len(t), 256):
            zt = self.z[t[s : s + 256]]
            d = hyperbolic_distance(self.z[:, None], zt[None, :]) / self.d_step
            out = np.minimum(out, d.min(axis=1))
        return np.maximum(out - 1e-9, 0)  # guard against float rounding

    def flat_to(self, target: int) -> np.ndarray:
        """Naive: Euclidean distance on the disk picture, divided by the
        largest on-screen step. Admissible, but the disk squashes distances
        near the rim, so it badly underestimates there."""
        return np.abs(self.z - self.z[target]) / self.e_max

    def xy(self, i: int) -> tuple[float, float]:
        return float(self.z[i].real), float(self.z[i].imag)

    def segment(self, i: int, j: int, n: int = 12):
        pts = geodesic_points(self.z[i], self.z[j], n)
        return pts.real, pts.imag

    def shift(self, xs, ys, amount: float):
        """Offset scaled by the local size of tiles on the disk picture."""
        scale = 0.3 * (1 - (xs ** 2 + ys ** 2))
        return xs + amount * scale, ys + amount * scale

    def tile_polygon(self, i: int) -> np.ndarray:
        corners = [
            _apply(self.mats[i], self.r_vertex * np.exp(1j * (2 * math.pi * k / self.p + math.pi / self.p)))
            for k in range(self.p)
        ]
        pts = [geodesic_points(corners[k], corners[(k + 1) % self.p], 8)[:-1] for k in range(self.p)]
        pts = np.concatenate(pts)
        return np.column_stack([pts.real, pts.imag])

    def draw_floor(self, ax, blocked, bg, wall):
        from matplotlib.collections import PolyCollection
        from matplotlib.patches import Circle

        polys = [self.tile_polygon(i) for i in range(self.n)]
        colors = [wall if i in blocked else bg for i in range(self.n)]
        ax.add_patch(Circle((0, 0), 1, facecolor="#e9e6df", edgecolor="#999", lw=0.8, zorder=0))
        ax.add_collection(PolyCollection(polys, facecolors=colors, edgecolors="#cfcac0",
                                         linewidths=0.3, zorder=0.5))
        ax.set_xlim(-1.02, 1.02)
        ax.set_ylim(1.02, -1.02)
        ax.set_aspect("equal")

    marker_size = 0.7


def ball_size(geometry, radius: int) -> float:
    """Mean number of cells within `radius` floor steps (ignoring walls)."""
    sizes = []
    for src in range(0, geometry.n, max(1, geometry.n // 200)):
        seen = {src}
        frontier = [src]
        for _ in range(radius):
            nxt = []
            for c in frontier:
                for nb in geometry.floor[c]:
                    if nb >= 0 and nb not in seen:
                        seen.add(int(nb))
                        nxt.append(int(nb))
            frontier = nxt
        sizes.append(len(seen))
    return float(np.mean(sizes))


# ---------------------------------------------------------------- unit-disk graph


class UnitDiskGeometry:
    """Random geometric (unit-disk) graph: n points uniform in a square,
    edges between points closer than r. Irregular degree, no lattice
    directions. Padded to a fixed number of door slots (-1 = no door).

    Heuristic: Euclidean distance / r. Admissible and consistent because one
    hop covers at most r. Unlike Manhattan on a grid it is never exact, so it
    has built-in slack; beta > 1 can remove it.
    """

    name = "unit-disk graph"
    marker_size = 0.8

    def __init__(self, n: int = 1369, mean_degree: float = 8.0, seed: int = 0):
        rng = np.random.default_rng(seed)
        side = math.sqrt(n)
        self.pts = rng.uniform(0, side, size=(n, 2))
        self.r = math.sqrt(mean_degree / math.pi)  # expected degree = pi r^2 (unit density)
        d = np.hypot(self.pts[:, None, 0] - self.pts[None, :, 0],
                     self.pts[:, None, 1] - self.pts[None, :, 1])
        adj = (d < self.r) & ~np.eye(n, dtype=bool)
        deg = adj.sum(1)
        self.p = int(deg.max())
        self.n = n
        self.floor = np.full((n, self.p), -1, dtype=np.int64)
        for i in range(n):
            nb = np.nonzero(adj[i])[0]
            # order doors by angle so "door k" is a stable local label
            ang = np.arctan2(self.pts[nb, 1] - self.pts[i, 1], self.pts[nb, 0] - self.pts[i, 0])
            nb = nb[np.argsort(ang)]
            self.floor[i, : len(nb)] = nb
        self.xs, self.ys = self.pts[:, 0], self.pts[:, 1]
        # start/goal: points nearest opposite corners
        self.default_start = int(np.argmin(np.hypot(self.xs, self.ys)))
        self.default_goal = int(np.argmin(np.hypot(self.xs - side, self.ys - side)))
        self.side = side

    def lb_to(self, targets) -> np.ndarray:
        t = np.asarray(list(targets), dtype=np.int64)
        out = np.full(self.n, np.inf)
        for s in range(0, len(t), 256):
            c = t[s : s + 256]
            dd = np.hypot(self.xs[:, None] - self.xs[c], self.ys[:, None] - self.ys[c])
            out = np.minimum(out, dd.min(axis=1))
        return np.maximum(out / self.r - 1e-9, 0)

    def flat_to(self, target: int) -> np.ndarray:
        return self.lb_to([target])

    def xy(self, i: int):
        return float(self.xs[i]), float(self.ys[i])

    def segment(self, i, j, n=2):
        return np.array([self.xs[i], self.xs[j]]), np.array([self.ys[i], self.ys[j]])

    def shift(self, xs, ys, amount):
        return xs + amount, ys + amount

    def draw_floor(self, ax, blocked, bg, wall):
        free = [i for i in range(self.n) if i not in blocked]
        for i in free:
            for j in self.floor[i]:
                if j > i and j not in blocked:
                    ax.plot([self.xs[i], self.xs[j]], [self.ys[i], self.ys[j]], color="#d8d3c8", lw=0.4, zorder=0)
        ax.scatter(self.xs[free], self.ys[free], s=3, color="#999", zorder=0.5)
        ax.set_xlim(0, self.side); ax.set_ylim(self.side, 0); ax.set_aspect("equal")


# ---------------------------------------------------------------- hex grid


HEX_DIRS = [(1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)]  # opposite of k is k+3


class HexGeometry:
    """Hexagonal tiling (axial coordinates) on a W x H rhombus-free 'offset'
    rectangle. 6 doors per room, lattice, hex distance is exact on an empty floor
    (zero slack at beta = 1, like Manhattan on the square grid)."""

    name = "hex grid"
    p = 6
    marker_size = 0.8

    def __init__(self, width: int = 37, height: int = 37):
        self.width, self.height = width, height
        cells = []
        for row in range(height):
            for col in range(width):
                q = col - (row - (row & 1)) // 2  # odd-r offset -> axial
                cells.append((q, row))
        self.n = len(cells)
        self.q = np.array([c[0] for c in cells])
        self.r = np.array([c[1] for c in cells])
        index = {c: i for i, c in enumerate(cells)}
        self.floor = np.full((self.n, 6), -1, dtype=np.int64)
        for i, (q, r) in enumerate(cells):
            for k, (dq, dr) in enumerate(HEX_DIRS):
                self.floor[i, k] = index.get((q + dq, r + dr), -1)
        self.default_start = 0
        self.default_goal = self.n - 1
        # plotting coordinates
        self.xs = np.sqrt(3) * (self.q + self.r / 2)
        self.ys = 1.5 * self.r

    def lb_to(self, targets) -> np.ndarray:
        t = np.asarray(list(targets), dtype=np.int64)
        out = np.full(self.n, np.inf)
        for s in range(0, len(t), 256):
            c = t[s : s + 256]
            dq = self.q[:, None] - self.q[c]
            dr = self.r[:, None] - self.r[c]
            d = (np.abs(dq) + np.abs(dr) + np.abs(dq + dr)) / 2
            out = np.minimum(out, d.min(axis=1))
        return out

    def flat_to(self, target: int) -> np.ndarray:
        return self.lb_to([target])

    def xy(self, i):
        return float(self.xs[i]), float(self.ys[i])

    def segment(self, i, j, n=2):
        return np.array([self.xs[i], self.xs[j]]), np.array([self.ys[i], self.ys[j]])

    def shift(self, xs, ys, amount):
        return xs + amount, ys + amount

    def draw_floor(self, ax, blocked, bg, wall):
        ax.scatter(self.xs, self.ys, s=6, c=[wall if i in blocked else "#ccc" for i in range(self.n)])
        ax.set_aspect("equal"); ax.invert_yaxis()


# ---------------------------------------------------------------- Gabriel graph


class GabrielGeometry:
    """Gabriel graph of n random points: planar, road-network-like (mean degree
    about 4), no lattice directions. Same doors per room as the square grid,
    but irregular. Heuristic: Euclidean distance / longest edge (loose)."""

    name = "Gabriel graph"
    marker_size = 0.8

    def __init__(self, n: int = 1369, seed: int = 0):
        from scipy.spatial import Delaunay

        rng = np.random.default_rng(seed)
        side = math.sqrt(n)
        self.pts = rng.uniform(0, side, size=(n, 2))
        tri = Delaunay(self.pts)
        edges = set()
        for s in tri.simplices:
            for a, b in ((s[0], s[1]), (s[1], s[2]), (s[0], s[2])):
                edges.add((min(a, b), max(a, b)))
        keep = []
        for a, b in edges:
            mid = (self.pts[a] + self.pts[b]) / 2
            rad2 = np.sum((self.pts[a] - self.pts[b]) ** 2) / 4
            d2 = np.sum((self.pts - mid) ** 2, axis=1)
            d2[[a, b]] = np.inf
            if np.all(d2 >= rad2):  # empty diametral circle
                keep.append((a, b))
        adj = [[] for _ in range(n)]
        for a, b in keep:
            adj[a].append(b); adj[b].append(a)
        self.n = n
        self.p = max(len(x) for x in adj)
        self.floor = np.full((n, self.p), -1, dtype=np.int64)
        for i, nb in enumerate(adj):
            nb = np.array(sorted(nb, key=lambda j: math.atan2(*(self.pts[j] - self.pts[i])[::-1])))
            self.floor[i, : len(nb)] = nb
        self.xs, self.ys = self.pts[:, 0], self.pts[:, 1]
        self.edge_max = max(np.linalg.norm(self.pts[a] - self.pts[b]) for a, b in keep)
        self.default_start = int(np.argmin(np.hypot(self.xs, self.ys)))
        self.default_goal = int(np.argmin(np.hypot(self.xs - side, self.ys - side)))
        self.side = side

    def lb_to(self, targets) -> np.ndarray:
        t = np.asarray(list(targets), dtype=np.int64)
        out = np.full(self.n, np.inf)
        for s in range(0, len(t), 256):
            c = t[s : s + 256]
            d = np.hypot(self.xs[:, None] - self.xs[c], self.ys[:, None] - self.ys[c])
            out = np.minimum(out, d.min(axis=1))
        return np.maximum(out / self.edge_max - 1e-9, 0)

    def flat_to(self, target):
        return self.lb_to([target])

    def xy(self, i):
        return float(self.xs[i]), float(self.ys[i])

    def segment(self, i, j, n=2):
        return np.array([self.xs[i], self.xs[j]]), np.array([self.ys[i], self.ys[j]])

    def shift(self, xs, ys, amount):
        return xs + amount, ys + amount

    def draw_floor(self, ax, blocked, bg, wall):
        ax.scatter(self.xs, self.ys, s=3, color="#999")
        ax.set_aspect("equal")
