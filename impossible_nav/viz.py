"""Figures: example worlds with agent trajectories, sweep plots, GIFs, and a
flat-vs-hyperbolic comparison."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import animation
from matplotlib.lines import Line2D

from .agents import AGENTS

COLORS = ["#d1495b", "#edae49", "#00798c", "#2b9348", "#6d597a"]
GEO_COLORS = {"flat grid": "#3a86ff", "hyperbolic {4,5}": "#8338ec"}
BG, WALL, PORTAL = "#f7f5f0", "#2b2d42", "#7b2cbf"


def _draw_world(ax, world, portal_alpha: float = 0.35):
    geo = world.geometry
    geo.draw_floor(ax, world.blocked, BG, WALL)
    for (c, a), d in world.portals.items():
        x0, y0 = geo.xy(c)
        nb = int(geo.floor[c, a])
        if nb >= 0:
            x1, y1 = geo.xy(nb)
            x0, y0 = x0 + 0.35 * (x1 - x0), y0 + 0.35 * (y1 - y0)
        ax.annotate("", xy=geo.xy(d), xytext=(x0, y0),
                    arrowprops=dict(arrowstyle="-|>", color=PORTAL, lw=0.6, alpha=portal_alpha,
                                    shrinkA=0, shrinkB=2, mutation_scale=7,
                                    connectionstyle="arc3,rad=0.25"))
    ms = 11 * geo.marker_size
    ax.plot(*geo.xy(world.start), marker="o", ms=ms, color="#2a9d8f", mec="white", mew=1.5, zorder=5)
    ax.plot(*geo.xy(world.goal), marker="*", ms=ms * 1.5, color="#e9c46a", mec="black", mew=0.8,
            zorder=5)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(geo.name == "flat grid")


def _draw_path(ax, geo, traj, color, offset=0.0, lw=2.0, alpha=0.9, zorder=2):
    for i, j in zip(traj, traj[1:]):
        if i == j:
            continue
        jump = j not in geo.floor[i]
        xs, ys = geo.segment(i, j, 2 if jump else 12)
        xs, ys = geo.shift(np.asarray(xs, float), np.asarray(ys, float), offset)
        ax.plot(xs, ys, color=color, lw=max(lw / 2, 1.0) if jump else lw,
                ls=":" if jump else "-", alpha=alpha, solid_capstyle="round", zorder=zorder)


def plot_world(world, runs, optimal_cells, path, title=""):
    geo = world.geometry
    fig, ax = plt.subplots(figsize=(9, 9), dpi=130)
    _draw_world(ax, world)
    _draw_path(ax, geo, optimal_cells, "black", lw=5, alpha=0.15, zorder=1)
    for i, r in enumerate(runs):
        _draw_path(ax, geo, r.trajectory, COLORS[i], offset=(i - (len(runs) - 1) / 2) * 0.13)
    handles = [Line2D([], [], color="black", lw=5, alpha=0.2,
                      label=f"Optimal (full knowledge): {len(optimal_cells) - 1} steps")]
    handles += [Line2D([], [], color=COLORS[i], lw=2,
                       label=f"{r.agent}: {r.steps} steps, {r.surprises} surprises")
                for i, r in enumerate(runs)]
    handles += [Line2D([], [], color=PORTAL, lw=1, alpha=0.6, label="One-way rewired doorway"),
                Line2D([], [], color="gray", lw=1, ls=":", label="Agent went through a rewire")]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=2,
              frameon=False, fontsize=9)
    ax.set_title(title, fontsize=13, pad=10)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def _series(summary, key, stat=0):
    ps = sorted(summary)
    m = np.array([summary[p][key][stat] for p in ps], dtype=float)
    e = np.array([summary[p][key][1] for p in ps], dtype=float)
    x = np.array([summary[p]["irreversibility"][0] for p in ps]) * 100
    return x, m, e


def plot_sweep(summary, path, geometry_name: str):
    fig, axes = plt.subplots(2, 3, figsize=(17, 9.5), dpi=130)
    fig.suptitle(f"{geometry_name}: A* as space becomes less reversible "
                 "(mean and 95% CI over random worlds)", fontsize=14)

    def online(ax, metric, scale=1.0, stat=0):
        for i, spec in enumerate(AGENTS):
            x, m, e = _series(summary, f"{spec.name}|{metric}", stat)
            ax.errorbar(x, m * scale, yerr=None if stat == 2 else e * scale, marker="o",
                        color=COLORS[i], label=spec.name, capsize=3)
        ax.legend(fontsize=8)

    offline = [("astar_geo", "A* geometric", COLORS[0]),
               ("astar_portal", "A* portal-aware", COLORS[2])]
    if geometry_name != "flat grid":  # on the grid, flat-map == geometric
        offline.insert(0, ("astar_flat", "A* flat-map", "#6c757d"))

    ax = axes[0, 0]
    for key, label, c in offline:
        x, m, e = _series(summary, f"{key}_ratio")
        ax.errorbar(x, m, yerr=e, marker="o", color=c, label=label, capsize=3)
    ax.axhline(1, color="gray", ls="--", lw=1)
    ax.set_title("Full knowledge: path length / optimal")
    ax.set_ylabel("ratio (1 = optimal)")
    ax.legend()

    ax = axes[0, 1]
    x, m, e = _series(summary, "dijkstra_expanded")
    ax.errorbar(x, m, yerr=e, marker="o", color="black", alpha=0.5, label="Dijkstra", capsize=3)
    for key, label, c in offline:
        x, m, e = _series(summary, f"{key}_expanded")
        ax.errorbar(x, m, yerr=e, marker="o", color=c, label=label, capsize=3)
    ax.set_title("Full knowledge: nodes expanded")
    ax.set_ylabel("nodes")
    ax.legend()

    ax = axes[0, 2]
    online(ax, "success", 100)
    ax.set_title("Online: reached goal (%)")
    ax.set_ylabel("%")
    ax.set_ylim(-3, 103)

    ax = axes[1, 0]
    online(ax, "step_ratio", stat=2)
    ax.axhline(1, color="gray", ls="--", lw=1)
    ax.set_title("Online: median steps / optimal (successful runs)")
    ax.set_ylabel("ratio")

    ax = axes[1, 1]
    online(ax, "surprises")
    ax.set_title("Online: surprises (model was wrong)")
    ax.set_ylabel("count")

    ax = axes[1, 2]
    online(ax, "trapped", 100)
    ax.set_title("Online: trapped, goal no longer reachable (%)")
    ax.set_ylabel("%")
    ax.set_ylim(-3, 103)

    for ax in axes.flat:
        ax.set_xlabel("irreversible moves (%)")
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def plot_comparison(summaries: dict, sizes: dict, path):
    """Side-by-side flat vs hyperbolic on the headline metrics."""
    fig, axes = plt.subplots(1, 4, figsize=(20, 4.8), dpi=130)
    fig.suptitle("Flat grid vs hyperbolic tiling (matched cell count, same wall density and "
                 "rewire rules)", fontsize=14)
    portal_agent = AGENTS[2].name
    for name, s in summaries.items():
        c = GEO_COLORS.get(name, "black")
        x, m, e = _series(s, "astar_geo_ratio")
        axes[0].errorbar(x, m, yerr=e, marker="o", color=c, label=name, capsize=3)
        _, wall, _ = _series(s, "wall_fraction")
        free = sizes[name] * (1 - wall)
        for key, ls, lab in [("dijkstra_expanded", ":", "Dijkstra"),
                             ("astar_geo_expanded", "-", "A* geometric"),
                             ("astar_portal_expanded", "--", "A* portal-aware")]:
            x, m, _ = _series(s, key)
            axes[1].plot(x, 100 * m / free, marker="o", ls=ls, color=c,
                         label=f"{name}: {lab}")
        x, m, e = _series(s, f"{portal_agent}|trapped")
        axes[2].errorbar(x, 100 * m, yerr=100 * e, marker="o", color=c, label=name, capsize=3)
        x, m, _ = _series(s, f"{portal_agent}|step_ratio", 2)
        axes[3].plot(x, m, marker="o", color=c, label=name)
    axes[0].axhline(1, color="gray", ls="--", lw=1)
    axes[0].set_title("A* geometric heuristic: path / optimal")
    axes[1].set_title("Nodes expanded (% of open cells)")
    axes[2].set_title("Portal-aware agent: trapped (%)")
    axes[3].axhline(1, color="gray", ls="--", lw=1)
    axes[3].set_title("Portal-aware agent: median steps / optimal")
    for ax in axes:
        ax.set_xlabel("irreversible moves (%)")
        ax.grid(alpha=0.3)
        if ax is not axes[1]:
            ax.legend(fontsize=7)
    axes[1].legend(fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2,
                   frameon=False)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def animate(world, runs, path, fps=12, max_frames=130):
    geo = world.geometry
    n = max(len(r.trajectory) for r in runs)
    stride = max(1, -(-n // max_frames))
    ticks = list(range(0, n, stride)) + [n - 1]
    cols = min(3, len(runs))
    rows = -(-len(runs) // cols)
    fig, grid = plt.subplots(rows, cols, figsize=(5.2 * cols, 5.8 * rows), dpi=66, squeeze=False)
    axes = list(grid.flat)
    for ax in axes[len(runs):]:
        ax.axis("off")
    axes = axes[: len(runs)]
    markers, texts, drawn = [], [], [0] * len(runs)
    for ax, r, c in zip(axes, runs, COLORS):
        _draw_world(ax, world, portal_alpha=0.18)
        ax.set_title(r.agent, fontsize=11)
        (m,) = ax.plot([], [], marker="o", ms=10 * geo.marker_size, color=c, mec="black", zorder=6)
        markers.append(m)
        texts.append(ax.text(0.02, -0.04, "", transform=ax.transAxes, fontsize=10, va="top"))
    fig.tight_layout()

    def frame(i):
        for j, (ax, r, c) in enumerate(zip(axes, runs, COLORS)):
            k = min(i, len(r.trajectory) - 1)
            if k > drawn[j]:
                _draw_path(ax, geo, r.trajectory[drawn[j] : k + 1], c, lw=2.2)
                drawn[j] = k
            markers[j].set_data([geo.xy(r.trajectory[k])[0]], [geo.xy(r.trajectory[k])[1]])
            hit = any(r.surprise_flags[max(0, k - stride + 1) : k + 1])
            markers[j].set_markerfacecolor("white" if hit else c)
            markers[j].set_markersize((15 if hit else 10) * geo.marker_size)
            done = ""
            if k == len(r.trajectory) - 1:
                done = " (reached goal)" if r.success else " (trapped)" if r.trapped else ""
            texts[j].set_text(f"step {k}   surprises {sum(r.surprise_flags[: k + 1])}{done}")
        return markers + texts

    frames = ticks + [n - 1] * (fps * 2)
    anim = animation.FuncAnimation(fig, frame, frames=frames, interval=1000 / fps,
                                   init_func=lambda: markers + texts)
    anim.save(path, writer=animation.PillowWriter(fps=fps))
    plt.close(fig)


def plot_breadcrumb(summaries: dict, path):
    """Breadcrumb agents vs the earlier agents, both geometries."""
    names = list(summaries)
    fig, axes = plt.subplots(len(names), 4, figsize=(20, 4.6 * len(names)), dpi=130,
                             squeeze=False)
    fig.suptitle("Breadcrumb-trail agents in impossible spaces "
                 "(flat vs non-Euclidean floor, mean and 95% CI)", fontsize=14)
    crumbs = [a for a in AGENTS if a.kind == "breadcrumb"]
    for row, name in zip(axes, names):
        s = summaries[name]
        for i, spec in enumerate(AGENTS):
            c = COLORS[i]
            for ax, metric, scale, stat in [(row[0], "success", 100, 0),
                                            (row[1], "step_ratio", 1, 2),
                                            (row[2], "surprises", 1, 0)]:
                x, m, e = _series(s, f"{spec.name}|{metric}", stat)
                ax.errorbar(x, m * scale, yerr=None if stat == 2 else e * scale, marker="o",
                            color=c, label=spec.name, capsize=3)
        for spec in crumbs:
            i = AGENTS.index(spec)
            x, m, e = _series(s, f"{spec.name}|overhead_share")
            row[3].errorbar(x, 100 * m, yerr=100 * e, marker="o", color=COLORS[i],
                            label=spec.name, capsize=3)
        row[0].set_title(f"{name}: reached goal (%)")
        row[0].set_ylim(-3, 103)
        row[1].set_title(f"{name}: median steps / optimal")
        row[1].axhline(1, color="gray", ls="--", lw=1)
        row[2].set_title(f"{name}: surprises")
        row[3].set_title(f"{name}: breadcrumb overhead (% of steps)")
        row[3].set_ylim(0, 100)
        for ax in row:
            ax.set_xlabel("irreversible moves (%)")
            ax.grid(alpha=0.3)
            ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
