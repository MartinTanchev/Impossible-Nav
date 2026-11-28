"""Fit and validate a model that predicts A* degradation in impossible spaces
from door density p, door reach R, heuristic slack and route length.

Unit of analysis: a cell (floor, R, p, beta) = mean over 12 worlds.
Target: excess = mean(path / optimal) - 1.
Slack: sigma = 1 - beta * tau, tau = h(start) / d_F(start) (relative slack at start).
Mechanistic feature: z = sigma * L / (R - 1)
  = how many impossible doors, each shortening the route by at most R - 1
    (Theorem 1 corollary), must chain to exceed the slack sigma * L.
Only cells with sigma >= 0 (heuristic admissible on the floor at the start) are used.
    python study/fit_degradation.py
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from study.run_degradation import BETAS  # noqa: E402

OUT = ROOT / "results_study"
rows = [json.loads(l) for l in (OUT / "degradation.jsonl").read_text().splitlines()]

# ------------------------------------------------------------- aggregate to cells
acc = defaultdict(list)
for r in rows:
    for b in BETAS:
        acc[(r["floor"], r["R"], r["p"], b)].append(r)
cells = []
for (floor, R, p, b), rs in acc.items():
    tau = np.mean([r["tau_floor_start"] for r in rs])
    sigma = 1 - b * tau
    L = np.mean([r["L"] for r in rs])
    ratios = np.array([r[f"b{b}|ratio"] for r in rs])
    cells.append(dict(floor=floor, family=rs[0]["family"], R=R, p=p, beta=b, tau=tau, sigma=sigma, L=L,
                      excess=float(ratios.mean() - 1), excess_se=float(ratios.std(ddof=1) / math.sqrt(len(rs))),
                      expanded_frac=float(np.mean([r[f"b{b}|expanded"] / r["dijkstra_expanded"] for r in rs])),
                      shortcut=float(np.mean([r["door_shortcut_share"] for r in rs])),
                      irr=float(np.mean([r["irreversibility"] for r in rs]))))
cells = [c for c in cells if c["sigma"] >= 0]


def feats(c):
    return np.array([math.log(c["p"]), math.log(c["R"] - 1), math.log(c["L"]),
                     c["sigma"] * c["L"] / (c["R"] - 1), c["sigma"]])


MODELS = {
    # name: (feature indices used inside the exponent, description)
    "M0 constant": ([], "mean excess of the training cells"),
    "M1 density+reach+length (no slack)": ([0, 1, 2], "exp(a + b log p + c log(R-1) + d log L)"),
    "M2 + relative slack": ([0, 1, 2, 4], "M1 + k * sigma"),
    "M3 + doors-to-break z (mechanistic)": ([0, 1, 2, 3], "M1 - k * sigma L/(R-1)"),
    "M4 p and z only": ([0, 3], "exp(a + b log p - k z)"),
}


def fit(model, train):
    idx, _ = MODELS[model]
    y = np.array([c["excess"] for c in train])
    if not idx:
        return ("const", float(y.mean()))
    X = np.array([feats(c)[idx] for c in train])

    def res(theta):
        return np.exp(theta[0] + X @ theta[1:]) - y

    th0 = np.zeros(1 + len(idx))
    th0[0] = math.log(max(y.mean(), 1e-3))
    sol = least_squares(res, th0, loss="soft_l1", f_scale=0.05, max_nfev=5000)
    return ("exp", sol.x)


def predict(model, params, test):
    kind, th = params
    if kind == "const":
        return np.full(len(test), th)
    idx, _ = MODELS[model]
    X = np.array([feats(c)[idx] for c in test])
    return np.exp(th[0] + X @ th[1:])


def score(y, yp):
    ss = np.sum((y - yp) ** 2)
    st = np.sum((y - y.mean()) ** 2)
    return {"R2": 1 - ss / st if st > 0 else float("nan"),
            "MAE_pp": float(np.mean(np.abs(y - yp)) * 100),
            "spearman": float(np.corrcoef(np.argsort(np.argsort(y)), np.argsort(np.argsort(yp)))[0, 1])}


grid = [c for c in cells if c["family"] == "grid"]
udg = [c for c in cells if c["family"] == "udg"]
udgx = [c for c in cells if c["family"] == "udg-exact"]
gridx = [c for c in cells if c["family"] == "grid-exact"]
FAMILIES = {"grid": grid, "udg": udg, "udg-exact": udgx, "grid-exact": gridx}
schemes = {}
# A: leave one grid size out
schemes["A. grids, leave one size out"] = [
    ([c for c in grid if c["floor"] != f], [c for c in grid if c["floor"] == f])
    for f in sorted({c["floor"] for c in grid})]
# B: leave one door reach out (grids)
schemes["B. grids, leave one reach R out"] = [
    ([c for c in grid if c["R"] != R], [c for c in grid if c["R"] == R]) for R in sorted({c["R"] for c in grid})]
# C: transfer grid -> unit-disk graph
schemes["C. fit on grids, predict unit-disk graphs"] = [(grid, udg)]
# D: transfer unit-disk -> grid
schemes["D. fit on unit-disk graphs, predict grids"] = [(udg, grid)]
if udgx:
    # E/F: the decisive pair. Same tight-heuristic slack range, different floor shape.
    schemes["E. fit on grids, predict unit-disk graphs with exact heuristic"] = [(grid, udgx)]
    schemes["F. fit on unit-disk (exact heuristic), predict grids"] = [(udgx, grid)]
if gridx:
    # G: same floor, different heuristic type
    schemes["G. fit on grids (Manhattan), predict grids (exact heuristic)"] = [(grid, gridx)]
if udgx and gridx:
    schemes["H. leave one family out (all four)"] = [
        ([c for c in cells if c["family"] != fam], FAMILIES[fam]) for fam in FAMILIES]

md = ["# Degradation model: results (generated by study/fit_degradation.py)", "",
      f"{len(rows)} worlds, {len(cells)} cells (floor x R x p x beta; 12 worlds each, 24 for p >= 0.2; sigma >= 0). "
      "Target: mean path/optimal - 1 for A* with reopening.", ""]
md += ["## Slack range covered by each family", "", "| family | cells | sigma min | sigma max | excess mean % |",
       "|---|---|---|---|---|"]
for fam, cs in FAMILIES.items():
    if cs:
        md.append(f"| {fam} | {len(cs)} | {min(c['sigma'] for c in cs):.2f} | {max(c['sigma'] for c in cs):.2f} | "
                  f"{100 * np.mean([c['excess'] for c in cs]):.2f} |")
md.append("")
summary = {}
for sname, folds in schemes.items():
    md += [f"## {sname}", "", "| model | held-out R2 | MAE (percentage points) | rank corr |", "|---|---|---|---|"]
    for m in MODELS:
        ys, yps = [], []
        for train, test in folds:
            params = fit(m, train)
            ys.append(np.array([c["excess"] for c in test]))
            yps.append(predict(m, params, test))
        sc = score(np.concatenate(ys), np.concatenate(yps))
        summary[(sname, m)] = sc
        md.append(f"| {m} | {sc['R2']:.3f} | {sc['MAE_pp']:.2f} | {sc['spearman']:.3f} |")
    md.append("")

# full fit on grids for reporting coefficients
for m in ["M3 + doors-to-break z (mechanistic)", "M4 p and z only"]:
    _, th = fit(m, grid)
    idx, desc = MODELS[m]
    names = ["log p", "log(R-1)", "log L", "z = sigma L/(R-1)", "sigma"]
    md += [f"**{m}, fitted on all grid cells:** intercept {th[0]:.2f}, "
           + ", ".join(f"{names[i]}: {v:+.3f}" for i, v in zip(idx, th[1:])), ""]

# simple threshold rule: excess < 1% when z >= z*
md += ["## Design rule check: excess vs doors-to-break z", "",
       "| z bin | grid cells | grid mean excess % | udg cells | udg mean excess % |", "|---|---|---|---|---|"]
bins = [(0, 0.5), (0.5, 1), (1, 2), (2, 4), (4, 8), (8, 1e9)]
for lo, hi in bins:
    row = [f"[{lo}, {hi if hi < 1e8 else 'inf'})"]
    for fam in (grid, udg):
        v = [c["excess"] for c in fam if lo <= feats(c)[3] < hi]
        row += [str(len(v)), f"{100 * np.mean(v):.2f}" if v else "-"]
    md.append("| " + " | ".join(row) + " |")
md.append("")

# tradeoff: cost of slack
md += ["## Price of slack (nodes expanded / Dijkstra, mean over cells)", "",
       "| family | sigma bin | expanded / Dijkstra | excess % |", "|---|---|---|---|"]
for fam_name, fam in (("grid", grid), ("udg", udg)):
    for lo, hi in [(0, 0.1), (0.1, 0.3), (0.3, 0.5), (0.5, 1.01)]:
        v = [c for c in fam if lo <= c["sigma"] < hi]
        if v:
            md.append(f"| {fam_name} | [{lo}, {hi}) | {np.mean([c['expanded_frac'] for c in v]):.2f} | "
                      f"{100 * np.mean([c['excess'] for c in v]):.2f} |")
md.append("")
# one-constant calibration: transfer the grid model's shape, refit only the intercept on one UDG reach
m3 = "M3 + doors-to-break z (mechanistic)"
_, th = fit(m3, grid)
md += ["## Transfer with one calibrated constant", "",
       "M3 fitted on grids; only its intercept is refitted on the unit-disk cells of one reach R, "
       "then evaluated on the other reaches.", "",
       "| calibration reach | held-out R2 | MAE (pp) | intercept shift |", "|---|---|---|---|"]
for R_cal in (2, 4, 8):
    cal = [c for c in udg if c["R"] == R_cal]
    test = [c for c in udg if c["R"] != R_cal]
    idx, _ = MODELS[m3]
    base = np.exp(np.array([feats(c)[idx] for c in cal]) @ th[1:])
    y = np.array([c["excess"] for c in cal])
    th2 = th.copy()
    th2[0] = math.log(np.sum(base * y) / np.sum(base * base))
    sc = score(np.array([c["excess"] for c in test]), predict(m3, ("exp", th2), test))
    md.append(f"| {R_cal} | {sc['R2']:.3f} | {sc['MAE_pp']:.2f} | {th2[0] - th[0]:+.2f} |")
md += ["", "## Worst case above a z threshold", "", "| family | z >= | cells | mean excess % | worst cell % |",
       "|---|---|---|---|---|"]
for fam_name, fam in FAMILIES.items():
    if not fam:
        continue
    for zt in (4, 8, 12):
        v = [c for c in fam if feats(c)[3] >= zt]
        worst = max(v, key=lambda c: c["excess"])
        md.append(f"| {fam_name} | {zt} | {len(v)} | {100 * np.mean([c['excess'] for c in v]):.2f} | "
                  f"{100 * worst['excess']:.2f} (R={worst['R']}, p={worst['p']}, beta={worst['beta']}) |")
md.append("")
md += ["## Rule with density: worst cell with z >= 8, by door density p", "",
       "| family | p = 0.05 | p = 0.1 | p = 0.2 | p = 0.3 |", "|---|---|---|---|---|"]
for fam_name, fam in FAMILIES.items():
    if not fam:
        continue
    cellsp = []
    for pp in (0.05, 0.1, 0.2, 0.3):
        v = [c["excess"] for c in fam if feats(c)[3] >= 8 and c["p"] == pp]
        cellsp.append(f"{100 * max(v):.1f}% (n={len(v)})" if v else "-")
    md.append(f"| {fam_name} | " + " | ".join(cellsp) + " |")
md.append("")
# per-room door density: p is a share of moves, so a floor with twice the
# doors per room has twice the impossible doors per room at the same p
from impossible_nav.world import generate as _gen  # noqa: E402
from study.run_degradation import FLOORS as _FL  # noqa: E402
doors_per_room = {}
for _name, (_fac, _fam, _h) in _FL.items():
    _g, _v = _fac(), []
    for _s in range(3):
        _w = _gen(_g, portal_fraction=0.0, seed=_s)
        _v += [sum(_w.floor_step(c, a) != c for a in _w.actions) for c in _w.free_cells()]
    doors_per_room[_name] = float(np.mean(_v))
_orig = feats


def feats_room(c):
    f = _orig(c).copy()
    f[0] = math.log(c["p"] * doors_per_room[c["floor"]])
    return f


md += ["## Per-room door density (p x open doors per room) instead of per-move p", "",
       "Open doors per room: " + ", ".join(f"{k} {v:.2f}" for k, v in doors_per_room.items()), "",
       "| validation | model | R2 per-move p | R2 per-room density | MAE per-move | MAE per-room |", "|---|---|---|---|---|---|"]
for sname in schemes:
    for m in ("M2 + relative slack", "M3 + doors-to-break z (mechanistic)"):
        res = []
        for fn in (_orig, feats_room):
            feats = fn  # noqa: F811  (fit/predict read the module-level name)
            globals()["feats"] = fn
            ys, yps = [], []
            for tr, te in schemes[sname]:
                prm = fit(m, tr)
                ys.append(np.array([c["excess"] for c in te])); yps.append(predict(m, prm, te))
            res.append(score(np.concatenate(ys), np.concatenate(yps)))
        globals()["feats"] = _orig
        md.append(f"| {sname} | {m[:2]} | {res[0]['R2']:.3f} | {res[1]['R2']:.3f} | {res[0]['MAE_pp']:.2f} | {res[1]['MAE_pp']:.2f} |")
md.append("")
(OUT / "DEGRADATION.md").write_text("\n".join(md))
print("\n".join(md))

# ------------------------------------------------------------- figures
fig, ax = plt.subplots(1, 3, figsize=(18, 5.2), dpi=130)
m = "M3 + doors-to-break z (mechanistic)"
for k, (sname, title) in enumerate([("A. grids, leave one size out", "held out: one grid size at a time"),
                                    ("C. fit on grids, predict unit-disk graphs", "fit on grids, predict unit-disk graphs")]):
    folds = schemes[sname]
    for train, test in folds:
        params = fit(m, train)
        yp = predict(m, params, test)
        y = np.array([c["excess"] for c in test])
        lab = test[0]["floor"] if k == 0 else "unit-disk graphs"
        ax[k].scatter(100 * y, 100 * yp, s=12, alpha=0.6, label=lab)
    lim = max(ax[k].get_xlim()[1], ax[k].get_ylim()[1])
    ax[k].plot([0, lim], [0, lim], "k--", lw=1)
    ax[k].set_xlabel("measured excess (%)"); ax[k].set_ylabel("predicted excess (%)")
    sc = summary[(sname, m)]
    ax[k].set_title(f"{title}\nR2 = {sc['R2']:.2f}, MAE = {sc['MAE_pp']:.1f} pp")
    ax[k].legend(fontsize=7); ax[k].grid(alpha=0.3)
for fam, col, lab in ((grid, "#3a86ff", "grids"), (udg, "#e76f51", "unit-disk graphs")):
    ax[2].scatter([feats(c)[3] for c in fam], [100 * c["excess"] for c in fam], s=10, alpha=0.5, color=col, label=lab)
ax[2].set_xscale("symlog", linthresh=0.5); ax[2].set_xlabel("doors-to-break z = sigma L / (R-1)")
ax[2].set_ylabel("excess (%)"); ax[2].set_title("Collapse onto one variable"); ax[2].legend(); ax[2].grid(alpha=0.3)
fig.tight_layout(); fig.savefig(OUT / "degradation_model.png", bbox_inches="tight"); plt.close(fig)
print("figure written")
