"""Lemma 2 checks.
A) continuous Monte Carlo vs closed forms (Euclidean vs hyperbolic plane)
B) discrete tiling WITHOUT truncation effects: sources whose whole radius-R
   floor ball exists (large 10-ring tiling), destinations uniform in the ball
C) direction bias of impossible doors in the actual (truncated) experiment worlds
Writes results_part1/lemma.json.      python part1/lemma_checks.py"""

from __future__ import annotations

import json
import math
import sys
from collections import deque
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from impossible_nav.experiments import world_seed
from impossible_nav.geometry import GridGeometry, HyperbolicGeometry, hyperbolic_distance
from impossible_nav.world import _ball, generate

OUT = Path(__file__).resolve().parents[1] / "results_part1"
rng = np.random.default_rng(0)


def continuous():
    theta = rng.uniform(0, 2 * np.pi, 400_000)
    rows = []
    for r in [0.5, 1, 2, 3, 4, 6, 8, 10]:
        b = np.log(np.cosh(r) - np.sinh(r) * np.cos(theta))  # Busemann change
        row = {"r": r,
               "busemann_progress_mc": float((b < 0).mean()),
               "busemann_progress_formula": math.acos(math.tanh(r / 2)) / math.pi,
               "busemann_progress_asymptotic": 2 / math.pi * math.exp(-r / 2),
               "busemann_mean_mc": float(b.mean()),
               "busemann_mean_formula": 2 * math.log(math.cosh(r / 2)),
               "euclid_progress_mc": float((np.cos(theta) > 0).mean())}
        for D in (5, 10, 20):
            ch = math.cosh(r) * math.cosh(D) - math.sinh(r) * math.sinh(D) * np.cos(theta)
            row[f"finiteD{D}_progress_mc"] = float((np.arccosh(ch) < D).mean())
            row[f"finiteD{D}_progress_formula"] = math.acos(
                min(1.0, math.tanh(r / 2) / math.tanh(D))) / math.pi
        rows.append(row)
    # uniform over a ball of radius R (area density sinh(rho) vs rho)
    balls = []
    for R in [1, 2, 4, 6, 8]:
        u = rng.uniform(0, 1, 400_000)
        rho_h = np.arccosh(1 + u * (math.cosh(R) - 1))
        rho_e = R * np.sqrt(u)
        th = rng.uniform(0, 2 * np.pi, 400_000)
        bh = np.log(np.cosh(rho_h) - np.sinh(rho_h) * np.cos(th))
        balls.append({"R": R, "hyp_progress": float((bh < 0).mean()),
                      "hyp_mean_change": float(bh.mean()),
                      "euclid_progress": float((np.cos(th) > 0).mean())})
    return rows, balls


def bfs_all(geo, src):
    d = np.full(geo.n, -1)
    d[src] = 0
    q = deque([src])
    while q:
        c = q.popleft()
        for x in geo.floor[c]:
            if x >= 0 and d[x] < 0:
                d[x] = d[c] + 1
                q.append(x)
    return d


def untruncated():
    """Sources with complete radius-R balls; goal far away on the rim."""
    out = []
    specs = [("non_euclidean", HyperbolicGeometry(10)), ("euclidean", GridGeometry(121, 121))]
    for name, geo in specs:
        if name == "non_euclidean":
            goal = geo.default_goal
            depth = geo.layers
            layer = geo.layer
        else:
            goal = geo.default_goal  # far corner
            cx = cy = 60
            layer = np.maximum(np.abs(geo.xs - cx), np.abs(geo.ys - cy))
            depth = 60
        dg = bfs_all(geo, goal)
        for R in (1, 2, 3, 4, 5):
            srcs = np.nonzero(layer <= depth - R)[0]
            if name == "euclidean":
                srcs = srcs[(np.abs(geo.xs[srcs] - 60) + np.abs(geo.ys[srcs] - 60)) <= 20]
            srcs = rng.choice(srcs, size=min(400, len(srcs)), replace=False)
            prog_g = prog_m = shortcut = 0
            pred = []
            total = 0
            for c in srcs:
                ball = [x for x in _ball(geo, int(c), R) if x != c]
                if name == "non_euclidean":
                    D = hyperbolic_distance(geo.z[c], geo.z[goal])
                    Dx = hyperbolic_distance(geo.z[ball], geo.z[goal])
                    r = hyperbolic_distance(geo.z[c], geo.z[ball])
                    arg = np.tanh(r / 2) / np.tanh(D)
                else:
                    D = math.hypot(geo.xs[c] - geo.xs[goal], geo.ys[c] - geo.ys[goal])
                    Dx = np.hypot(geo.xs[ball] - geo.xs[goal], geo.ys[ball] - geo.ys[goal])
                    r = np.hypot(geo.xs[ball] - geo.xs[c], geo.ys[ball] - geo.ys[c])
                    arg = r / (2 * D)
                pred.extend(np.arccos(np.minimum(1, arg)) / np.pi)
                prog_m += int(np.sum(Dx < D))
                prog_g += int(np.sum(dg[ball] < dg[c]))
                shortcut += int(np.sum(dg[ball] < dg[c] - 1))
                total += len(ball)
            out.append({"floor": name, "R": R, "tiles_in_world": geo.n,
                        "metric_progress": prog_m / total, "metric_progress_pred": float(np.mean(pred)),
                        "graph_progress": prog_g / total, "graph_shortcut": shortcut / total})
    return out


def direction_bias():
    """Share of doors jumping into the half-plane facing the goal, measured in
    the tangent space at the door's source. Uniform directions give 0.5."""
    out = []
    for name, geo in (("euclidean", GridGeometry(37, 37)), ("non_euclidean", HyperbolicGeometry(7))):
        for R in (2, 4, 6, None):
            fwd = tot = 0
            for i in range(10):
                w = generate(geo, portal_fraction=0.2, portal_radius=R, seed=world_seed(0.2, i))
                src = np.array([c for (c, _a) in w.portals])
                dst = np.array(list(w.portals.values()))
                if name == "euclidean":
                    vx = geo.xs[dst] - geo.xs[src]; vy = geo.ys[dst] - geo.ys[src]
                    gx = geo.xs[w.goal] - geo.xs[src]; gy = geo.ys[w.goal] - geo.ys[src]
                    cos = vx * gx + vy * gy
                else:
                    c = geo.z[src]
                    phi = lambda z: (z - c) / (1 - np.conj(c) * z)
                    cos = np.cos(np.angle(phi(geo.z[dst]) / phi(np.full_like(c, geo.z[w.goal]))))
                fwd += int(np.sum(cos > 0))
                tot += len(src)
            out.append({"floor": name, "R": R, "forward_share": fwd / tot})
    return out


if __name__ == "__main__":
    cont, balls = continuous()
    res = {"continuous": cont, "ball": balls, "untruncated": untruncated(),
           "direction_bias": direction_bias()}
    (OUT / "lemma.json").write_text(json.dumps(res, indent=1))
    for k in ("continuous", "ball", "untruncated", "direction_bias"):
        print(f"== {k}")
        for r in res[k]:
            print({a: (round(b, 4) if isinstance(b, float) else b) for a, b in r.items()})
