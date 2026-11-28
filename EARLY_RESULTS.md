# Early results: grid vs hyperbolic floors, breadcrumb agents (phase 1)

This was the original README. It documents `run_demo.py` and `results/`. Later work: see README.md and RESEARCH_SUMMARY.md.

Pathfinding and exploration in **impossible spaces** on **Euclidean** and
**non-Euclidean** floors.

Part 1 (heuristic slack and robustness, Theorem 1 and Lemma 2): see [`PART1.md`](PART1.md).
Degradation model, unit-disk replication, lazy breadcrumbs: see [`STUDY.md`](STUDY.md).
**Start here:** [`RESEARCH_SUMMARY.md`](RESEARCH_SUMMARY.md) (everything so far and the potential paper result).

## Terminology

| term | meaning in this project |
|---|---|
| **impossible space** | a world with one-way doorways: leaving room c through door k lands you somewhere other than the neighbouring room, and walking back through the door behind you usually does not return you |
| **irreversibility** | share of moves in an impossible space where stepping back does not return you |
| **Euclidean floor** | a flat square grid (`GridGeometry`, labelled "flat grid" in figures) |
| **non-Euclidean floor** | a hyperbolic {4,5} tiling (`HyperbolicGeometry`, labelled "hyperbolic {4,5}"): square rooms with 4 doors like the grid, but 5 rooms meet at every corner instead of 4. It is one specific non-Euclidean geometry; claims here are tested only for it |
| **trap** | a region of an impossible space from which the goal is unreachable |
| **breadcrumb trail** | a chain of rooms from an anchor to the agent, every link verified two-way |

## Run

```bash
pip install -r requirements.txt
python run_demo.py                     # main experiment -> results/ (resumable; rerun if interrupted)
python run_demo.py --keep-pockets --no-examples --out results_pockets   # confound check
python analysis.py                     # paired statistics -> results/analysis.txt
python tests/test_sanity.py            # or: python -m pytest tests
```

Flags: `--quick`, `--worlds N`, `--layers N` (non-Euclidean rings), `--radius N`
(rewire distance, `-1` = anywhere). Finished worlds are cached in
`results/*/cache.jsonl`; newly added agents are computed only for the missing columns.

| output | content |
|---|---|
| `results/RESULTS.md` | all tables, generated |
| `results/comparison.png` | Euclidean vs non-Euclidean, headline metrics |
| `results/breadcrumb.png` | breadcrumb agents vs the other agents, both floors |
| `results/{flat,hyperbolic}/sweep.png` | full sweep per floor |
| `results/{flat,hyperbolic}/example_world.png`, `agents.gif` | one world, five agents |
| `results/{flat,hyperbolic}/sweep.csv` | raw per-world data |
| `results/analysis.txt` | paired tests, trap diagnostics |

## Methodology

### Floors (matched cell count)

| | Euclidean grid | non-Euclidean {4,5} tiling |
|---|---|---|
| cells | 37 x 37 = 1369 | 7 rings = 1377 tiles |
| doors per room / rooms per corner | 4 / 4 | 4 / 5 |
| start / goal | opposite corners | two outer-ring tiles, maximally far apart |
| optimal path without impossible doors | 72.3 steps | 20.8 steps |
| cells within 6 steps (mean) | 75 | 87 |

The tiling is built in the Poincare disk with Mobius transformations (step
length `2 * arccosh(cos(pi/5) / sin(pi/4)) = 1.061`). Each tile keeps its own
local frame, so "door k" points in different global directions on different
tiles. Tests verify symmetric adjacency and 5 squares at every interior corner.

### Worlds

1. Walls with probability 0.22.
2. Sealed pockets filled: open cells the floor plan cannot connect to the goal become
   walls (22% walls on the Euclidean grid, 40% on the non-Euclidean tiling, whose
   outer ring holds 57% of tiles at 1.58 neighbours on average).
3. Impossible doors: a fraction f in {0, .02, .05, .10, .15, .20, .30} of moves is
   redirected one-way to a random open cell within 6 steps (irreversibility 0% to ~51%).
4. Regenerated until the goal is reachable from the start.
5. 40 worlds per fraction per floor (560 worlds), plus the same 560 with pockets kept.

### Heuristics and offline planners

| heuristic | Euclidean | non-Euclidean |
|---|---|---|
| geometric | Manhattan | hyperbolic distance / step length |
| flat-map | Manhattan | Euclidean distance on the disk picture / largest on-screen step |
| portal-aware | `min(L(c,g), L(c, nearest entry) + 1 + min over exits L(exit, g))`, L = geometric | same |

Offline planners know the true graph: Dijkstra and A* (closed set, no reopening)
with each heuristic. Portal-aware is admissible and consistent in impossible
spaces (proof in `planners.py`, tested on both floors).

### Online agents

All agents see the floor plan and discover impossible doors only by walking
through them. Step budget: 4 x cells.

| agent | idea |
|---|---|
| classic | A*, geometric heuristic, **assumes** the door behind you leads back |
| directed | A*, geometric heuristic, no reversibility assumption |
| portal-aware | A*, portal-aware heuristic over discovered impossible doors |
| breadcrumb (λ=0) | breadcrumb trail, below |
| breadcrumb risk-averse (λ=3) | same, planning cost 1 + 3 per untried door |

**Breadcrumb trail algorithm.** The agent keeps a trail of crumbs from an anchor
to its position; every link is verified two-way.

1. Plan toward the goal with A* (portal-aware heuristic; cost 1 per known door,
   1 + λ per untried door).
2. Known doors are deterministic, so they are taken without checks.
3. Through an untried door c -> x: check whether the last crumb is still behind by
   stepping back through the facing-back door of x.
   - lands on c: the crumb is behind; step forward again and extend the trail;
   - lands elsewhere: the trail is broken; walk backwards, over known doors only, to the
     nearest crumb still reachable and cut the trail there (**rejoin**); if no crumb is
     reachable, the current room becomes the new anchor (**re-anchor**).
4. If the goal looks unreachable, walk over known doors to the nearest untried door and probe it
   the same way.

On a floor without impossible doors this costs exactly 3x the optimal path
(forward, check back, forward), which the tests verify.

### Statistics

Means with 95% normal CIs over worlds; online steps/optimal as medians over
successful runs (heavy-tailed). Agent comparisons are paired over identical
worlds: sign test on step differences, McNemar-style sign test on trap outcomes.

## Results

### Offline planners

| irreversibility | Euclidean: A* geometric len/opt | non-Euclidean: A* geometric len/opt | non-Euclidean: A* flat-map len/opt |
|---|---|---|---|
| 0% | 1.000 | 1.000 | 1.000 |
| ~10% | 1.126 | 1.023 | 1.002 |
| ~19% | 1.244 | 1.051 | 1.002 |
| ~36% | 1.294 | 1.034 | 1.008 |
| ~51% | 1.323 | 1.050 | 1.002 |

| nodes expanded | Euclidean: Dijkstra / geometric / portal-aware | non-Euclidean: Dijkstra / flat-map / geometric / portal-aware |
|---|---|---|
| 0% | 1060 / 633 / 633 | 578 / 385 / 123 / 123 |
| ~10% | 1049 / 137 / 982 | 524 / 341 / 98 / 222 |
| ~51% | 1024 / 54 / 998 | 458 / 261 / 68 / 309 |

1. **Tighter heuristics are more fragile in impossible spaces.** Manhattan is exact on an empty
   Euclidean grid, so impossible doors make it overestimate: paths up to 32% longer than
   optimal. The non-Euclidean geometric heuristic starts at 0.61 of the true distance and
   stays within ~5%; the looser flat-map heuristic within 0.8%.
2. **Hyperbolic distance is a strong non-Euclidean heuristic**: 4.7x fewer expansions than
   Dijkstra without impossible doors (flat-map: 1.5x).
3. **The safe portal-aware heuristic collapses less on the non-Euclidean floor**: ~33-67% of
   Dijkstra's expansions vs ~93-97% on the Euclidean grid.

### Online agents

Median steps / optimal (successful runs) and mean surprises, pockets filled:

| irreversibility | Euclidean: classic / directed / portal-aware / crumb λ0 / crumb λ3 | non-Euclidean: same order |
|---|---|---|
| 0% | 1.00 / 1.00 / 1.00 / 3.00 / 3.00 | 1.00 / 1.00 / 1.00 / 3.00 / 3.00 |
| ~10% | 1.64 / 1.62 / 1.62 / 4.70 / 4.73 | 1.40 / 1.40 / 1.40 / 4.55 / 4.07 |
| ~51% | 5.87 / 4.80 / 4.90 / 13.05 / 11.88 | 6.36 / 6.33 / 6.33 / 20.75 / 18.31 |
| surprises at ~51% | 229 / 140 / 136 / 121 / 98 | 96 / 73 / 73 / 81 / 79 |

Traps (portal-aware agent; max over fractions): Euclidean 2.5% filled / 25% pockets kept;
non-Euclidean 10% filled / 72.5% pockets kept.

4. **Traps are mostly one-way doors into already-sealed areas.** Filling pockets removes nearly all
   Euclidean traps. The remaining 10 non-Euclidean traps are 2-25-cell regions in rings 5-7
   (floor degree 1.3-2.1): rim cul-de-sacs, most likely a truncation artifact.
5. **Assuming reversibility costs steps.** Paired over identical worlds, classic is worse than
   directed in 30-32 of ~40 Euclidean worlds (p <= 0.0007, median +0.14 to +1.09 optimal
   lengths) and 20-28 of ~40 non-Euclidean worlds (p <= 0.0006, +0.03 to +0.15).

### Breadcrumb trail

| | Euclidean | non-Euclidean |
|---|---|---|
| overhead (check + retreat moves, % of steps) | 57-67% | 59-67% |
| breaks / rejoins / re-anchors per run at ~51% (λ=0) | 119 / 51 / 109 | 84 / 37 / 82 |
| trapped vs portal-aware, paired, pockets filled (λ=0) | 0 vs 0 worlds | 2 vs 5 worlds (p = 0.45) |
| trapped vs portal-aware, paired, pockets kept (λ=0) | 13 vs 10 worlds (p = 0.68) | **31 vs 9 worlds (p = 0.0007)** |
| budget failures (of 280) λ=0 / λ=3 | 5 / 4 | 0 / 0 |

6. **It does what it promises.** The agent never acts on a false belief about the way back,
   which cuts surprises vs classic (Euclidean ~51%: 121 vs 229) and records every one-way
   crossing as a re-anchor, i.e. a map of the impossible space's one-way structure.
7. **It costs about 3x the steps.** Checking takes ~60% of all moves, so median steps are
   2.6-4.8x those of the directed agents, and 4-5 of 280 Euclidean runs hit the step budget.
8. **It does not avoid traps, and checking can cause them.** The check itself walks through a
   second untried door. With sealed pockets present on the non-Euclidean floor, the breadcrumb
   agent gets trapped in 31 worlds where portal-aware does not, versus 9 the other way
   (p = 0.0007). Detecting an impossible door requires using it.
9. **Risk aversion helps a little.** λ=3 lowers median steps by ~9-12% and surprises by up to
   ~19% at high irreversibility; no significant change in traps.

### Caveats

- The non-Euclidean floor is a truncated disk; most tiles lie on the rim, and after pocket
  filling it has ~830 open cells vs ~1070 on the Euclidean grid.
- Rewire radius is matched in steps and roughly in ball volume, but covers a larger share
  of the non-Euclidean world's short diameter.
- Example worlds are the seeds (0-59) where classic does worst relative to portal-aware among
  runs short enough to animate; they illustrate failure modes and are not typical.

## Next steps

- **Lazy breadcrumbs**: check a door only when the plan may need to come back through it,
  instead of after every step; should recover most of the 3x overhead.
- **Look-back sensor**: let the agent see where the door behind it leads without walking
  through it, and measure how much of the trap exposure disappears.
- **Closed non-Euclidean surface** (quotient of the tiling by a surface group) to remove the rim.
- Bound A*'s suboptimality in impossible spaces as a function of heuristic slack.
- Time-varying impossible spaces from DTN contact plans; there the full-trail re-check matters.
