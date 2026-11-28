"""Sweep the amount of impossibility and measure planner / agent behaviour."""

from __future__ import annotations

import csv
import json
import math
import multiprocessing as mp
import os
from collections import defaultdict
from pathlib import Path

from .agents import AGENTS, run_agent
from .planners import astar, flat_map, geometric, portal_aware, zero
from .world import generate

FRACTIONS = (0.0, 0.02, 0.05, 0.1, 0.15, 0.2, 0.3)


def evaluate_world(world, agents=None, offline: bool = True) -> dict:
    """Offline (full knowledge) and online (learn-as-you-go) metrics."""
    geo, s, g = world.geometry, world.start, world.goal
    opt = astar(s, g, world.successors, zero)
    row = {"optimal_len": opt.cost}
    if offline:
        h_geo = geometric(geo, g)
        runs = {
            "flat": astar(s, g, world.successors, flat_map(geo, g)),
            "geo": astar(s, g, world.successors, h_geo),
            "portal": astar(s, g, world.successors, portal_aware(geo, g, world.portals)),
        }
        row.update({
            "irreversibility": world.irreversibility(),
            "wall_fraction": len(world.blocked) / geo.n,
            "dijkstra_expanded": opt.expanded,
            "geo_h_start_over_opt": h_geo(s) / opt.cost,  # heuristic tightness at start
        })
        for k, r in runs.items():
            row[f"astar_{k}_ratio"] = r.cost / opt.cost
            row[f"astar_{k}_expanded"] = r.expanded
    for spec in agents or AGENTS:
        r = run_agent(world, spec)
        row[f"{spec.name}|success"] = float(r.success)
        row[f"{spec.name}|trapped"] = float(r.trapped)
        row[f"{spec.name}|step_ratio"] = r.steps / opt.cost if r.success else math.nan
        row[f"{spec.name}|surprises"] = r.surprises
        row[f"{spec.name}|expanded"] = r.expanded
        if spec.kind == "breadcrumb":
            row[f"{spec.name}|overhead_share"] = (r.check_moves + r.retreat_moves) / max(r.steps, 1)
            row[f"{spec.name}|breaks"] = r.breaks
            row[f"{spec.name}|rejoins"] = r.rejoins
            row[f"{spec.name}|reanchors"] = r.reanchors
    return row


def world_seed(p: float, i: int) -> int:
    return 10_000 * int(p * 1000) + i


_JOB = {}  # set before forking workers, inherited by them


def _world(p, i):
    return generate(_JOB["geometry"], wall_density=_JOB["wall_density"], portal_fraction=p,
                    portal_radius=_JOB["portal_radius"], seed=world_seed(p, i),
                    fill_pockets=_JOB["fill_pockets"])


def _work(args):
    p, i, base = args
    if base is None:  # new world: everything
        row = evaluate_world(_world(p, i))
        row["portal_fraction"] = p
        row["seed_index"] = i
        return row
    missing = [a for a in AGENTS if f"{a.name}|success" not in base]
    row = dict(base)
    row.update(evaluate_world(_world(p, i), agents=missing, offline=False))
    return row


def sweep(geometry, fractions=FRACTIONS, worlds_per_point: int = 40,
          portal_radius: int | None = 6, wall_density: float = 0.22,
          fill_pockets: bool = True, out_csv: Path | None = None,
          cache: Path | None = None, verbose: bool = True) -> dict:
    """Returns {fraction: {metric: (mean, 95% CI half-width, median)}}.

    Worlds run in parallel. With `cache` (a .jsonl path), finished worlds are
    appended as they complete, so an interrupted sweep resumes where it stopped.
    """
    done: dict[tuple[float, int], dict] = {}
    if cache and cache.exists():
        for line in cache.read_text().splitlines():
            r = json.loads(line)
            done[(r["portal_fraction"], r["seed_index"])] = r
    agent_keys = [f"{a.name}|success" for a in AGENTS]
    todo = []
    for p in fractions:
        for i in range(worlds_per_point):
            base = done.get((p, i))
            if base is None:
                todo.append((p, i, None))
            elif any(k not in base for k in agent_keys):  # agents added since caching
                todo.append((p, i, base))

    _JOB.update(geometry=geometry, wall_density=wall_density, portal_radius=portal_radius,
                fill_pockets=fill_pockets)
    if todo:
        with mp.get_context("fork").Pool(os.cpu_count()) as pool:
            for k, row in enumerate(pool.imap_unordered(_work, todo), 1):
                done[(row["portal_fraction"], row["seed_index"])] = row
                if cache:
                    with open(cache, "a") as f:
                        f.write(json.dumps(row) + "\n")
                if verbose and k % 20 == 0:
                    print(f"  [{geometry.name}] {k}/{len(todo)} worlds")

    raw: dict[float, list[dict]] = defaultdict(list)
    for p in fractions:
        raw[p] = [done[(p, i)] for i in range(worlds_per_point)]

    if out_csv:
        rows = [r for p in fractions for r in raw[p]]
        with open(out_csv, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    summary = {}
    for p, rows in raw.items():
        stats = {}
        for key in rows[0]:
            vals = sorted(r[key] for r in rows
                          if not (isinstance(r[key], float) and math.isnan(r[key])))
            if not vals:
                stats[key] = (math.nan, 0.0, math.nan)
                continue
            m = sum(vals) / len(vals)
            sd = math.sqrt(sum((v - m) ** 2 for v in vals) / max(len(vals) - 1, 1))
            mid = len(vals) // 2
            med = vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2
            stats[key] = (m, 1.96 * sd / math.sqrt(len(vals)), med)
        summary[p] = stats
    return summary
