"""Freeze the grid-fitted degradation model BEFORE the fresh floors are run.
Writes results_study/prereg_model.json and PREREG.md (with a UTC timestamp and
the SHA-256 of the data the model was fitted on)."""
from __future__ import annotations
import contextlib, hashlib, io, json, math, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
with contextlib.redirect_stdout(io.StringIO()):
    import study.fit_degradation as F

grid = [c for c in F.cells if c["family"] == "grid"]
dpr = F.doors_per_room
models = {}
for density in ("per_move", "per_room"):
    def feats(c, density=density):
        f = F._orig(c).copy()
        if density == "per_room":
            f[0] = math.log(c["p"] * dpr[c["floor"]])
        return f
    F.feats = feats
    for m in ("M2 + relative slack", "M3 + doors-to-break z (mechanistic)"):
        kind, th = F.fit(m, grid)
        models[f"{density}|{m[:2]}"] = {"indices": F.MODELS[m][0], "theta": [float(x) for x in th]}
F.feats = F._orig
data = (ROOT / "results_study/degradation.jsonl").read_bytes()
stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
out = {"frozen_utc": stamp, "fitted_on": "grid family only (grid15/25/37/51), all R, p, beta with sigma>=0",
       "training_cells": len(grid), "data_sha256": hashlib.sha256(data).hexdigest(),
       "doors_per_room_grid": {k: v for k, v in dpr.items() if k.startswith("grid")}, "models": models}
(ROOT / "results_study/prereg_model.json").write_text(json.dumps(out, indent=1))
md = f"""# Pre-registration: per-room door density on fresh floors

Frozen: {stamp} (UTC), before any world on the new floors was generated.
Model: fitted on {len(grid)} grid cells only; coefficients in `results_study/prereg_model.json`
(training data SHA-256 {out['data_sha256'][:16]}...). No refitting on the new floors.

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
"""
(ROOT / "PREREG.md").write_text(md)
print(md)
for k, v in models.items():
    print(k, [round(x, 3) for x in v["theta"]])
