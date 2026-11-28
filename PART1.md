# Part 1: heuristic slack and robustness in impossible spaces

Question: why does A* with a geometric heuristic degrade much less in impossible
spaces on the non-Euclidean floor (path/optimal about 1.05) than on the Euclidean
grid (about 1.32)? Is it heuristic slack, or does curvature itself protect the search?

Everything here is reproducible:

```bash
python part1/run_sweep.py          # 1500 worlds, resumable (rerun until "complete")
python part1/diameter_control.py   # 150 worlds, equal-diameter control
python part1/lemma_checks.py       # Lemma 2: continuous, complete balls, direction bias
python part1/analyze.py            # -> results_part1/PART1_RESULTS.md + figures
```

## 1. Definitions

- Floor graph F (visible, reversible), world graph W (floor plus impossible doors), unit costs.
- d_F(u), d_W(u): distance from u to the goal in F and in W.
- h: heuristic admissible on the floor, h(u) <= d_F(u). Scaled version h_beta = beta * h.
- Slack s(u) = d_F(u) - h(u). Shortening D(u) = d_F(u) - d_W(u).
- Identity: **h(u) - d_W(u) = D(u) - s(u)**. The heuristic overestimates exactly where
  impossible doors shorten the distance by more than the slack.

## 2. Theorem 1 (worst case)

Let delta = max over nodes u reachable from the start of [h(u) - d_W(u)]^+.
A* **with reopening** returns a path of cost at most C* + delta.

*Proof.* Standard additive epsilon-admissibility argument. With reopening, while the
goal is not yet expanded there is an open node n on an optimal path with
g(n) = g*(n). When the goal is selected, g(goal) = f(goal) <= f(n) =
g*(n) + h(n) <= g*(n) + d_W(n) + delta = C* + delta. QED

*Corollary (door reach).* Let R_eff be the largest floor distance d_F(c, x) over all
impossible doors c -> x, and m(u) the fewest doors on any shortest W-path from u.
Then D(u) <= m(u) (R_eff - 1).

*Proof.* Replace each door on that path by a floor walk of length <= R_eff; the result
is a floor walk from u to the goal of length <= d_W(u) + m(u)(R_eff - 1). QED

So a node cannot be overestimated if s(u) >= m(u)(R_eff - 1).

*Without reopening* (the default in our planners) the argument fails; the relevant
known result bounds the quality loss by the inconsistency along optimal paths
(Valenzano, Sturtevant and Schaeffer, AAAI 2014).

**Status:** Theorem 1 is an application of known bounded-suboptimality results, not a
new result. It gives the right vocabulary (slack vs shortening vs chained doors).

## 3. Lemma 2 (direction dilution)

A jump of length r in a uniformly random direction, goal at distance D:

| | share of directions that make progress | mean change of distance |
|---|---|---|
| Euclidean plane | arccos(min(1, r/2D)) / pi, about 1/2 | about 0 |
| hyperbolic plane | arccos(min(1, tanh(r/2) coth D)) / pi | E[arccosh(cosh r cosh D - sinh r sinh D cos t)] - D |
| hyperbolic, D -> infinity | arccos(tanh(r/2)) / pi ~ (2/pi) e^(-r/2) | 2 log cosh(r/2) ~ r - 2 log 2 |

*Derivation.* Hyperbolic law of cosines gives cosh d' = cosh r cosh D - sinh r sinh D cos t;
d' < D iff cos t > tanh(r/2) coth D. As D -> infinity, d' - D tends to the Busemann change
log(cosh r - sinh r cos t); its mean follows from the mean of log(a - b cos t) over t,
which is log((a + sqrt(a^2 - b^2)) / 2) with a = cosh r, b = sinh r.

**Status:** classical hyperbolic geometry. Applying it to heuristic robustness in
impossible spaces is the potentially new part.

## 4. Experimental design

- Floors: Euclidean grid 37x37 (1369 cells), non-Euclidean {4,5} tiling with 7 rings
  (1377 tiles), equal-diameter control grid 11x11 (start-goal floor distance about 20,
  like the tiling). 22% walls, sealed pockets filled.
- Impossible doors: fraction p in {0.05, 0.1, 0.2, 0.3}, radius R in {2, 3, 4, 6, 8, unbounded}.
  30 worlds per cell, same seeds across radii (same walls; paired design).
- Heuristic: geometric (Manhattan / hyperbolic distance per step), scaled by
  beta in {0.2, ..., 1.5} at R = 6. A* with and without reopening for every run.
- Exact d_W, d_F, m(u) by reverse BFS; delta and the corollary checked on every node.
- Tightness tau = beta h(start) / d_F(start) (1 minus relative slack).
- Tests: Mann-Whitney U for floor comparisons, Spearman for slack vs suboptimality.

## 5. Results

Full tables: `results_part1/PART1_RESULTS.md`. Figures: `lemma2.png`, `radius.png`, `tradeoff.png`.

### Theorem 1 holds, and needs reopening

- With reopening: **0** of 6150 runs exceed C* + delta.
- Without reopening: **144** of 6150 runs (2.3%) exceed it.
- Corollary D(u) <= m(u)(R_eff - 1): **0** violations in 1,040,707 node checks.
- The bound is loose: measured excess averages 21% of delta on the Euclidean grid and
  7% on the non-Euclidean floor (82% of its runs with delta > 0 still find the optimum).

### Lemma 2 is exact, but our experiment worlds switch it off

- Continuous: Monte Carlo matches the formulas to within 0.0005 (progress share)
  and 0.001 (mean change) for r from 0.5 to 10.
- Tiling with complete balls (10 rings, 16,737 tiles): measured progress share matches
  the prediction within 0.008 (e.g. R = 4: 0.151 vs 0.149). Doors that beat a floor step:
  **5-7%** on the tiling vs **25-37%** on a Euclidean grid.
- In the 7-ring experiment worlds, **76-98%** of non-Euclidean doors jump toward the goal
  side (Euclidean: 50-51% for R <= 6, 63% unbounded; uniform would be 50%). Most tiles sit on the rim, so each
  ball is cut in half and only the inward, goal-facing part exists. There, the share of
  doors that beat a floor step is 21-39% vs 25-47% on the grid: similar, not diluted.

### Radius sweep (beta = 1)

- Euclidean suboptimality grows steadily with door reach, e.g. p = 0.3: 1.045 (R = 2),
  1.332 (R = 6), 2.107 (unbounded).
- Non-Euclidean: at most 1.019 up to R = 4, at most 1.056 at R = 8, 1.06-1.19 unbounded.

### Controls: what explains the difference

| control | result |
|---|---|
| equal relative slack (37x37 grid scaled to tau about 0.6) | non-Euclidean still better for p >= 0.1: 1.017-1.038 vs 1.100-1.201 (p <= 9e-7) |
| equal additive slack | non-Euclidean better at every p (p <= 2.5e-9) |
| equal slack **and** equal diameter (11x11 grid) | 1.012 vs 1.012, 1.017 vs 1.026, 1.013 vs 1.081, 1.038 vs 1.094; p = 0.76, 0.88, 0.015, 0.17; none significant after Bonferroni (0.0125) |
| slack vs suboptimality (Spearman, R = 6) | strong on the grid (rho = 0.74), weak on the tiling (rho = 0.24) |

Doors also shorten the start-goal route less on the non-Euclidean floor: optimal /
d_F(start) = 0.64-0.88 vs 0.44-0.70 on the equal-diameter grid and 0.36-0.66 on the
37x37 grid.

## 6. Conclusion

In these worlds, the non-Euclidean floor's robustness is explained by two effects,
both consequences of curvature:

1. **Slack.** The hyperbolic heuristic starts at about 0.6 of the true floor distance,
   so it absorbs shortenings that break the exact Manhattan heuristic.
2. **Short routes.** With the same number of cells, the hyperbolic floor has a
   logarithmic diameter (about 20 steps vs 72), so fewer impossible doors chain along a
   route and less shortening accumulates (Theorem 1 corollary).

Once both are matched, the remaining difference is small and not significant at
n = 30 per cell. The third channel, **direction dilution (Lemma 2)**, is real and exact
on complete balls of the tiling, but it is switched off in rim-dominated worlds, so its
effect on search has not been tested yet.

## 7. Next steps

1. **Rim-free test of Lemma 2 in search**: on the 10-ring tiling, put start and goal in
   rings <= 4 and allow door sources only where the whole radius-R ball exists. Doors are
   then direction-unbiased; compare against an equal-diameter, equal-slack grid.
   Feasible with the current code.
2. A closed hyperbolic surface, if (1) shows an effect worth confirming without any rim.
3. An expected-case bound: combine Theorem 1 with Lemma 2 to predict delta from p, R and
   curvature, and check it against the measured excess.
4. Larger n for the equal-diameter control (the p = 0.2 cell at p = 0.015 is borderline).
