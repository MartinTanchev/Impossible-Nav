"""Run everything for both geometries: example worlds, animations, sweeps,
comparison figure, and results/RESULTS.md with the tables.

    python run_demo.py            # full run (40 worlds per point, a few minutes)
    python run_demo.py --quick    # 10 worlds per point
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from impossible_nav.agents import AGENTS, run_agent
from impossible_nav.experiments import FRACTIONS, sweep
from impossible_nav.geometry import GridGeometry, HyperbolicGeometry, ball_size
from impossible_nav.planners import astar, zero
from impossible_nav.viz import (animate, plot_breadcrumb, plot_comparison, plot_sweep,
                                plot_world)
from impossible_nav.world import generate

SHORT = ["classic", "directed", "portal-aware", "crumb λ=0", "crumb λ=3"]


def pick_example(geometry, fraction, radius, seeds, max_steps=400):
    """Seed (from a fixed range) where the classic agent is hurt most relative
    to the portal-aware one, among runs short enough to animate. Illustrates
    the failure mode; NOT a typical case. The sweeps report averages."""
    best = None
    for seed in seeds:
        w = generate(geometry, portal_fraction=fraction, portal_radius=radius, seed=seed)
        runs = [run_agent(w, s) for s in AGENTS]
        if not all(r.success for r in runs) or max(r.steps for r in runs) > max_steps:
            continue
        gap = runs[0].steps - runs[2].steps
        if best is None or gap > best[0]:
            best = (gap, seed, w, runs)
    return best


def example(geometry, radius, out: Path, label: str):
    if (out / "agents.gif").exists() and (out / "example_world.png").exists():
        return  # already rendered (lets an interrupted run resume quickly)
    _, seed, world, runs = pick_example(geometry, 0.08, radius, range(60))
    opt = astar(world.start, world.goal, world.successors, zero)
    irr = world.irreversibility() * 100
    plot_world(world, runs, opt.cells, out / "example_world.png",
               title=f"{label}, {irr:.0f}% of moves irreversible (seed {seed})")
    animate(world, runs, out / "agents.gif")
    print(f"  example {label}: optimal={opt.cost:.0f} "
          + ", ".join(f"{s}={r.steps}" for s, r in zip(SHORT, runs)))


def fmt(v, spec):
    return "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else format(v, spec)


def tables(name, s, has_flat):
    lines = [f"### {name}", "",
             "**Offline (full knowledge of the true graph)**", ""]
    head = "| irreversible | A* geometric len/opt |"
    head += " A* flat-map len/opt |" if has_flat else ""
    head += " expanded: Dijkstra |" + (" flat-map |" if has_flat else "") + " geometric | portal-aware |"
    lines += [head, "|" + "---|" * (head.count("|") - 1)]
    for p in sorted(s):
        r = s[p]
        row = f"| {r['irreversibility'][0]*100:.1f}% | {r['astar_geo_ratio'][0]:.3f} |"
        row += f" {r['astar_flat_ratio'][0]:.3f} |" if has_flat else ""
        row += f" {r['dijkstra_expanded'][0]:.0f} |"
        row += f" {r['astar_flat_expanded'][0]:.0f} |" if has_flat else ""
        row += f" {r['astar_geo_expanded'][0]:.0f} | {r['astar_portal_expanded'][0]:.0f} |"
        lines.append(row)
    lines += ["", "**Online (agents discover rewires by walking through them)**", "",
              f"Agent order in each cell: {' / '.join(SHORT)}.", "",
              "| irreversible | success % | trapped % | median steps/opt | mean surprises |",
              "|---|---|---|---|---|"]
    for p in sorted(s):
        r = s[p]
        g = lambda m, st=0, sc=1.0, f=".0f": " / ".join(
            fmt(r[f"{a.name}|{m}"][st] * sc, f) for a in AGENTS)
        lines.append(f"| {r['irreversibility'][0]*100:.1f}% | {g('success', sc=100)} | "
                     f"{g('trapped', sc=100)} | {g('step_ratio', st=2, f='.2f')} | "
                     f"{g('surprises', f='.1f')} |")
    crumbs = [a for a in AGENTS if a.kind == "breadcrumb"]
    lines += ["", "**Breadcrumb agents** (overhead = check + retreat moves as % of steps; "
              "per-run means)", "",
              "| irreversible | " + " | ".join(f"{a.name}: overhead % / breaks / rejoins / re-anchors"
                                            for a in crumbs) + " |",
              "|---|" + "---|" * len(crumbs)]
    for p in sorted(s):
        r = s[p]
        cells = [f"{r[f'{a.name}|overhead_share'][0]*100:.0f} / {r[f'{a.name}|breaks'][0]:.1f} / "
                 f"{r[f'{a.name}|rejoins'][0]:.1f} / {r[f'{a.name}|reanchors'][0]:.1f}"
                 for a in crumbs]
        lines.append(f"| {r['irreversibility'][0]*100:.1f}% | " + " | ".join(cells) + " |")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--layers", type=int, default=7, help="hyperbolic rings (7 -> 1377 tiles)")
    ap.add_argument("--radius", type=int, default=6, help="max rewire distance in steps; -1 = anywhere")
    ap.add_argument("--out", default="results")
    ap.add_argument("--keep-pockets", action="store_true",
                    help="do not fill wall-sealed pockets (confound check)")
    ap.add_argument("--no-examples", action="store_true")
    ap.add_argument("--worlds", type=int, default=None, help="worlds per point (default 40)")
    args = ap.parse_args()
    out = Path(args.out)
    radius = None if args.radius < 0 else args.radius
    worlds = args.worlds or (10 if args.quick else 40)

    hyp = HyperbolicGeometry(args.layers)
    side = round(math.sqrt(hyp.n))
    grid = GridGeometry(side, side)  # matched cell count
    geos = {"flat grid": grid, "hyperbolic {4,5}": hyp}
    dirs = {"flat grid": out / "flat", "hyperbolic {4,5}": out / "hyperbolic"}
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)

    print("1/3 examples + animations")
    if not args.no_examples:
        example(GridGeometry(20, 20), radius, dirs["flat grid"], "20x20 flat grid")
        example(HyperbolicGeometry(6), radius, dirs["hyperbolic {4,5}"],
                "hyperbolic {4,5}, 6 rings (597 tiles)")

    print("2/3 sweeps")
    summaries = {}
    for name, g in geos.items():
        summaries[name] = sweep(g, worlds_per_point=worlds, portal_radius=radius,
                                fill_pockets=not args.keep_pockets,
                                out_csv=dirs[name] / "sweep.csv",
                                cache=dirs[name] / "cache.jsonl")
        plot_sweep(summaries[name], dirs[name] / "sweep.png", name)

    print("3/3 comparison + tables")
    plot_comparison(summaries, {n: g.n for n, g in geos.items()}, out / "comparison.png")
    plot_breadcrumb(summaries, out / "breadcrumb.png")
    info = []
    for name, g in geos.items():
        s0 = summaries[name][0.0]
        info.append(f"| {name} | {g.n} | {s0['wall_fraction'][0]*100:.0f}% | "
                    f"{s0['optimal_len'][0]:.1f} | "
                    f"{ball_size(g, radius) if radius else g.n:.0f} | "
                    f"{s0['geo_h_start_over_opt'][0]:.2f} |")
    md = ["# Results", "",
          f"{worlds} random worlds per point, 22% walls, rewire radius "
          f"{radius if radius is not None else 'unbounded'} steps, portal fractions {list(FRACTIONS)}, "
          f"sealed pockets {'kept' if args.keep_pockets else 'filled'}.", "",
          "| geometry | cells | walls after filling | optimal path at 0% (mean) |"
          " cells within rewire radius (mean) | geometric h(start)/optimal at 0% |",
          "|---|---|---|---|---|---|", *info, ""]
    for name in geos:
        md += tables(name, summaries[name], has_flat=name != "flat grid") + [""]
    (out / "RESULTS.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
