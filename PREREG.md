# Pre-registration: per-room door density on fresh floors

Frozen: 2026-11-10T23:03:17+00:00 (UTC), before any world on the new floors was generated.
Model: fitted on 480 grid cells only; coefficients in `results_study/prereg_model.json`
(training data SHA-256 00cb50b82a7c7343...). No refitting on the new floors.

## New floors (never used in fitting or model design)

| floor | type | doors per room | heuristic | why |
|---|---|---|---|---|
| hex25, hex37 | hexagonal lattice, 625 / 1369 cells | ~4.6 (vs 3.1 grid) | hex distance (exact on empty floor) | more doors per room, lattice like the grid: per-room density should matter |
| gab625x, gab1369x | Gabriel graph of random points (planar, road-like) | ~3.0 (same as grid) | exact floor distance | same doors per room, no lattice: negative control |

Doors per room is measured exactly as before: mean open doors per free cell on 3 seeds at p = 0.

## Hypotheses

- **H1 (hex).** The frozen per-room model predicts hex cells with held-out R2 >= 0.6 for both M2 and M3,
  and with higher R2 and lower MAE than the frozen per-move model.
- **H2 (Gabriel, control).** On Gabriel cells the per-room and per-move models differ in R2 by less
  than 0.1 (doors per room are almost equal to the grid's, so the correction should change little),
  and both reach R2 >= 0.6.
- **H3 (direction).** Without the correction, the per-move model underpredicts hex excess
  (mean residual measured - predicted > 0), as it did for unit-disk graphs.

Any hypothesis that fails is reported as failed.

---

## Results (scored after the run, frozen model, no refitting)

Doors per room measured: hex25 4.48, hex37 4.55, gab625x 3.03, gab1369x 3.13, grid37 3.07

| floor family | cells | model | R2 per-move | R2 per-room | MAE per-move (pp) | MAE per-room (pp) | mean residual per-move (pp) | mean residual per-room (pp) |
|---|---|---|---|---|---|---|---|---|
| hex | 240 | M2 | 0.652 | 0.801 | 5.50 | 4.24 | +4.40 | +2.54 |
| hex | 240 | M3 | 0.645 | 0.793 | 5.20 | 4.15 | +4.22 | +2.31 |
| gabriel-exact | 240 | M2 | 0.822 | 0.824 | 3.26 | 3.24 | +1.52 | +1.47 |
| gabriel-exact | 240 | M3 | 0.789 | 0.791 | 3.46 | 3.45 | +1.40 | +1.35 |

- H1 (hex: per-room R2 >= 0.6 and beats per-move on R2 and MAE): **supported**
- H2 (Gabriel control: |R2 difference| < 0.1 and both R2 >= 0.6): **supported**
- H3 (per-move underpredicts hex, mean residual > 0): **supported**
