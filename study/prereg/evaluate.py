"""Score the frozen (pre-registered) grid model on the fresh floors. No refitting.
Appends results to PREREG.md."""
from __future__ import annotations
import contextlib, io, json, math, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
with contextlib.redirect_stdout(io.StringIO()):
    import study.fit_degradation as F

frozen = json.loads((ROOT / "results_study/prereg_model.json").read_text())
dpr = F.doors_per_room


def feats(c, density):
    f = F._orig(c).copy()
    if density == "per_room":
        f[0] = math.log(c["p"] * dpr[c["floor"]])
    return f


def predict(c, key):
    m = frozen["models"][key]
    th = np.array(m["theta"])
    return float(np.exp(th[0] + feats(c, key.split("|")[0])[m["indices"]] @ th[1:]))


fams = {"hex": [c for c in F.cells if c["family"] == "hex"],
        "gabriel-exact": [c for c in F.cells if c["family"] == "gabriel-exact"]}
lines = ["", "---", "", "## Results (scored after the run, frozen model, no refitting)", "",
         "Doors per room measured: " + ", ".join(f"{k} {dpr[k]:.2f}" for k in ("hex25", "hex37", "gab625x", "gab1369x", "grid37")), "",
         "| floor family | cells | model | R2 per-move | R2 per-room | MAE per-move (pp) | MAE per-room (pp) | mean residual per-move (pp) | mean residual per-room (pp) |",
         "|---|---|---|---|---|---|---|---|---|"]
res = {}
for fam, cs in fams.items():
    y = np.array([c["excess"] for c in cs])
    for m in ("M2", "M3"):
        row = {}
        for dens in ("per_move", "per_room"):
            yp = np.array([predict(c, f"{dens}|{m}") for c in cs])
            sc = F.score(y, yp)
            row[dens] = dict(R2=sc["R2"], MAE=sc["MAE_pp"], resid=float(np.mean(y - yp) * 100))
        res[(fam, m)] = row
        lines.append(f"| {fam} | {len(cs)} | {m} | {row['per_move']['R2']:.3f} | {row['per_room']['R2']:.3f} | "
                     f"{row['per_move']['MAE']:.2f} | {row['per_room']['MAE']:.2f} | {row['per_move']['resid']:+.2f} | "
                     f"{row['per_room']['resid']:+.2f} |")

def verdict(ok):
    return "**supported**" if ok else "**not supported**"

h = res
h1 = all(h[("hex", m)]["per_room"]["R2"] >= 0.6 and h[("hex", m)]["per_room"]["R2"] > h[("hex", m)]["per_move"]["R2"]
         and h[("hex", m)]["per_room"]["MAE"] < h[("hex", m)]["per_move"]["MAE"] for m in ("M2", "M3"))
h2 = all(abs(h[("gabriel-exact", m)]["per_room"]["R2"] - h[("gabriel-exact", m)]["per_move"]["R2"]) < 0.1
         and min(h[("gabriel-exact", m)]["per_room"]["R2"], h[("gabriel-exact", m)]["per_move"]["R2"]) >= 0.6
         for m in ("M2", "M3"))
h3 = all(h[("hex", m)]["per_move"]["resid"] > 0 for m in ("M2", "M3"))
lines += ["", f"- H1 (hex: per-room R2 >= 0.6 and beats per-move on R2 and MAE): {verdict(h1)}",
          f"- H2 (Gabriel control: |R2 difference| < 0.1 and both R2 >= 0.6): {verdict(h2)}",
          f"- H3 (per-move underpredicts hex, mean residual > 0): {verdict(h3)}", ""]
txt = (ROOT / "PREREG.md").read_text()
if "## Results (scored after the run" in txt:
    txt = txt[: txt.index("\n---\n\n## Results")]
(ROOT / "PREREG.md").write_text(txt + "\n".join(lines))
print("\n".join(lines))
# extra diagnostics (not pre-registered): slack range and rank correlation
for fam, cs in fams.items():
    print(fam, "sigma range %.2f-%.2f" % (min(c["sigma"] for c in cs), max(c["sigma"] for c in cs)),
          "mean excess %.2f%%" % (100 * np.mean([c["excess"] for c in cs])),
          "rank corr per-room M2 %.3f" % F.score(np.array([c["excess"] for c in cs]),
                                             np.array([predict(c, "per_room|M2") for c in cs]))["spearman"])
