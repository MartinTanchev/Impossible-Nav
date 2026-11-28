# Study: degradation model, non-grid replication, lazy breadcrumbs

Scope: impossible spaces only (one-way rewired doors). Three questions:

1. Can A*'s degradation be **predicted** from door density p, door reach R and heuristic slack, on held-out worlds?
2. Do the earlier findings hold on a **non-grid floor** (random unit-disk graphs)?
3. Can breadcrumb verification be made **cheap** (lazy and risk-targeted checking)?

```bash
python study/run_degradation.py    # 1440 worlds, offline A*, resumable
python study/fit_degradation.py    # -> results_study/DEGRADATION.md, degradation_model.png
python study/run_online.py         # 450 worlds x 6 agents, resumable (rerun until "complete")
python study/analyze_online.py     # -> results_study/ONLINE.md, online.png
```

## Setup

| | Euclidean grid | unit-disk graph (UDG) |
|---|---|---|
| floor | square lattice, 4 doors per room | n points uniform in a square, edge if distance < r; mean degree 7.6, max 18 |
| sizes | 15x15, 25x25, 37x37, 51x51 | n = 625, 1369 |
| heuristic | Manhattan (exact on an empty floor) | Euclidean / r (never exact: ~0.6 of the true hop distance) |

Walls 22%, sealed pockets filled unless stated. Impossible doors: fraction p of moves
redirected one-way to a random open cell within R floor steps.

Definitions used below:
- tau = h(start) / d_F(start): heuristic tightness at the start. Relative slack sigma = 1 - beta * tau.
- L = d_F(start): floor route length.
- **z = sigma * L / (R - 1)**: "doors needed to break the heuristic". Each door shortens a route by
  at most R - 1 steps (Theorem 1 corollary, PART1.md), so z doors must chain before the
  shortening exceeds the slack sigma * L.

## 1. Degradation model

Data: 1440 worlds (4 grid sizes + 2 UDG sizes, R in {2,3,4,6,8}, p in {.05,.1,.2,.3}, 12 worlds
each), A* with reopening at 9 heuristic scales beta in [0.5, 1.5]. Unit of analysis: a cell =
mean over 12 worlds; 840 cells with sigma >= 0. Target: excess = mean(path/optimal) - 1.

Models (fitted by robust least squares on the excess):

| model | form |
|---|---|
| M1 | exp(a + b log p + c log(R-1) + d log L) (no slack) |
| M2 | M1 + k sigma |
| M3 | M1 - k z (mechanistic) |
| M4 | exp(a + b log p - k z) |

Held-out results:

| validation | M1 (no slack) R2 | M2 R2 | M3 R2 | M3 MAE |
|---|---|---|---|---|
| grids, leave one grid size out | 0.66 | **0.87** | 0.80 | 3.2 pp |
| grids, leave one reach R out | 0.60 | **0.82** | 0.81 | 3.0 pp |
| fit on grids, predict UDG | 0.46 | 0.56 | **0.59** | 4.6 pp |
| same, intercept recalibrated on one UDG reach | | | 0.59-0.72 | 2.9-5.4 pp |
| fit on UDG, predict grids | **0.60** | -1.62 | -5.26 | 12.6 pp |

M3 fitted on all grids: excess ~ p^0.54 (R-1)^1.04 L^0.72 exp(-0.16 z).

Design rule (z threshold):

| | z >= 8: mean excess | worst cell | z >= 12: mean | worst |
|---|---|---|---|---|
| grid | 1.07% | 18.3% (R=6, p=0.3) | 0.25% | 7.0% |
| UDG | 0.29% | 7.3% (R=3, p=0.3) | 0.03% | 0.8% |

Price of slack (nodes expanded / Dijkstra): sigma < 0.1 costs 0.11-0.15 but gives 14-24% excess;
sigma >= 0.5 costs 0.55-0.60 and gives 2-3% excess.

**Findings**
- Within a floor family the model is predictive across unseen sizes and reaches (R2 0.8-0.87).
- **Slack is the key variable**: adding it raises held-out R2 from ~0.6 to 0.8-0.87.
- Transfer across floor families is partial. Grid -> UDG keeps the ranking (rank corr 0.80-0.87)
  but underpredicts large UDG excess; one recalibrated constant gets R2 to ~0.7.
- UDG -> grid fails for the slack models: UDG's heuristic is never tight, so its data never
  covers low slack and the fit extrapolates badly. The model is only valid inside the slack
  range it was fitted on.
- The z rule works on average (z >= 8: ~1% or less) but **not in the worst case at high door
  density**, so a usable rule needs p as well as z.

## 2. Non-grid replication (online and offline, R = 6)

450 worlds: 2 floors (grid 37x37, UDG n=1369) x 5 densities; 30 worlds per cell with pockets
filled, 15 with pockets kept. Per run: 4 x cells steps and 300,000 node expansions
(compute budget added because some runs thrash, replanning thousands of times without progress).

| finding | grid | UDG | replicates? |
|---|---|---|---|
| A* geometric degrades offline (p=.05 -> .3) | 1.12 -> 1.34 | 1.07 -> 1.28 | yes |
| portal-aware expands ~Dijkstra | 93-97% | 96-98% | yes |
| assuming reversibility costs steps (paired, classic vs directed) | worse in 80/89 worlds, p = 2e-15 | 84/86, p = 1e-22 | yes |
| traps with pockets filled | 1 of 120 runs | 0 of 120 | yes, ~none |
| traps with pockets kept | up to 27% | up to 40% | yes |
| **budget failures (thrashing, not trapped)** at p = 0.3 | 17-37% | 20-30% | new, both floors |

New observation: at high irreversibility a large share of failures are not traps but
**thrashing**: the goal is still reachable, but the agent keeps replanning on a wrong model
until it runs out of steps or compute. This was hidden earlier because the trap stress test
dominated the discussion.

## 3. Breadcrumb check policies

| policy | when it checks the crumb behind | overhead (% of steps) | median extra steps/opt (paired) |
|---|---|---|---|
| eager (original) | after every untried door | 60-67% | +4.0 (grid), +5.5 (UDG) vs lazy |
| **lazy** | only when the plan walks back through it | **0-3%** | +0.00 vs portal-aware; worse in 46/53 (grid) and 42/47 (UDG) non-tied worlds |
| risk-targeted | only in rooms with <= 2 exits | 20-28% (grid), 5-9% (UDG) | +0.70 (grid), +0.19 (UDG) vs lazy |

Success, paired against portal-aware (p > 0 pooled): **no significant difference for any policy
on any floor** (all sign-test p >= 0.12). Traps, pockets kept, UDG: lazy and risk-targeted are
trapped less than portal-aware (0 vs 8 worlds, p = 0.008; 0 vs 7, p = 0.016), but their success
is identical; those runs fail by exhausting the budget instead. Failures are reclassified, not
prevented.

**Findings**
- Lazy checking removes the 3x overhead almost entirely (0-3%) and matches portal-aware's median
  cost. It is essentially the directed agent plus a retreat rule; it slightly loses in the
  worlds where the two differ, by a few retreat steps.
- What lazy gives up: it no longer maps the one-way structure as it goes; doors are verified only
  when actually retraced.
- Risk-targeted checking costs 5-28% and buys nothing measurable.
- No check policy changes success. Verification, eager or lazy, is not a navigation advantage in
  these worlds; its value, if any, is the verified return path itself (relevant for DTN
  acknowledgments), not reaching the goal.

## What this changes in the paper story

1. **Core result (strengthened):** degradation of A* in impossible spaces is predictable from
   p, R, slack and route length within a floor family (held-out R2 ~0.8-0.87), and slack is the
   variable that matters most.
2. **Honest limit:** the model transfers across floor families only in ranking, not in scale,
   and must not be extrapolated outside the slack range it was fitted on.
3. **Replication:** every qualitative finding holds on unit-disk graphs.
4. **Breadcrumbs:** cheap verification is possible (lazy, ~1x) but verification of any kind does
   not improve success; frame it as a cost of maintaining a verified return path.
5. **New open question:** thrashing (budget failures without traps) is a sizeable failure mode
   at high irreversibility, and the eager breadcrumb escaped it in at least one world. Whether
   some form of verification reduces thrashing systematically is untested (n too small here).

## Caveats

- Pockets-kept stress test has 15 worlds per cell; success differences there are underpowered.
- The compute budget (300k expansions) shapes the budget-failure counts; a larger budget would
  convert some failures into slow successes.
- One UDG instance per size (walls and doors vary, the point set does not).

---

# Round 2: thrashing, a tight-heuristic non-lattice floor, and a DTN testbed

```bash
python study/thrash/diagnose.py && python study/thrash/run.py && python study/thrash/analyze.py   # -> THRASH.md, thrash.png
python study/run_degradation.py && python study/fit_degradation.py   # now 3240 worlds, 4 floor families
python study/dtn/run.py && python study/dtn/analyze.py               # -> DTN.md, dtn.png
```

## 4. Thrashing: cause and fix

**Diagnosis** (portal-aware agent, pockets filled, p >= 0.2): thrashing runs start in the
same place as successful ones (same start distance, start in the goal's strongly connected
component in 71-94% of them) and get within 3-5 steps of the goal. But **91-93% of their moves
are exploration**: the agent's map wrongly says the goal is unreachable, and it then probes the
*nearest* untried door, wherever that is. Successful runs spend 25-44% of moves exploring.

**Fixes tested** (330 worlds, both floors, pockets filled and kept):
- *Goal-directed exploration*: probe the untried door minimising walk distance + heuristic at that door.
- *Learned pessimism*: untried doors cost 1 + 5 x the rewire rate observed so far.

| | budget failures, grid filled / kept | budget failures, UDG filled / kept | success gains, paired (p) |
|---|---|---|---|
| portal-aware (baseline) | 7/120, 3/45 | 16/120, 13/45 | |
| + goal-directed exploration | **0/120, 0/45** | **3/120**, 12/45 | 7/0 (0.016), 8/0 (0.008), 14/1 (0.001), 6/0 (0.031) |
| + pessimism | 7/120, 3/45 | 16/120, 14/45 | none significant |
| + both | 0/120, 0/45 | 3/120, 11/45 | same as goal-directed |

- Goal-directed exploration **significantly raises success on every floor and setting**, removes
  thrashing on grids completely and cuts it 16 -> 3 on unit-disk graphs.
- It also reduces traps under stress (grid, pockets kept, p = 0.3: 20% -> 7% trapped): undirected
  exploration wanders into sealed regions.
- **No step cost** where both succeed (paired median difference 0.00). Cell medians rise only
  because harder worlds now succeed (survivorship).
- Pessimism does nothing measurable. The problem was where the agent explores, not how much it
  trusts unknown doors.
- Remaining failures: unit-disk with sealed pockets kept (11-12 of 45), i.e. real traps plus a
  few thrashes in regions where every goal-near door leads away.

## 5. Why the model transfers poorly between floor types

New families: unit-disk graphs with the **exact floor-distance heuristic** (zero slack at beta = 1,
like a nav-mesh distance field; non-lattice) and a grid control with the same heuristic.
Both cover sigma 0-0.5, the same slack range as Manhattan grids. 3240 worlds, 1200 cells; dense
cells (p >= 0.2) now have 24 worlds.

| validation | per-move density p: R2 | per-room density (p x doors per room): R2 |
|---|---|---|
| grids, leave one size out | 0.88 | 0.88 |
| grid (Manhattan) -> grid (exact heuristic) | **0.90** | 0.90 |
| grid -> unit-disk (geometric heuristic) | 0.56 | **0.77** |
| grid -> unit-disk (exact heuristic) | 0.39 (rank corr 0.97) | **0.70** |
| leave one floor family out (all four) | 0.58 | **0.78** |
| unit-disk exact -> grid | -1.03 | 0.07 |

(Model M2: exp(a + b log density + c log(R-1) + d log L + k sigma).)

- **The model is heuristic-agnostic**: fitted on Manhattan grids it predicts grids with a
  completely different heuristic (R2 0.90). Slack is the right variable.
- **The transfer gap was not slack range** (my earlier guess, now refuted): with the exact heuristic
  unit-disk graphs cover the same slack range and still degraded about 2x more at equal features.
- **It was door density per room.** p is a share of *moves*; unit-disk rooms have 6.1 open doors
  vs 3.1 on grids, so the same p means twice the impossible doors per room. Counting doors per room
  raises cross-family R2 from ~0.4-0.6 to ~0.7-0.78.
- Still asymmetric: fitting on the smaller unit-disk-exact set does not predict grids (R2 0.07-0.2).

Updated design rule (z = sigma L / (R-1) >= 8), worst cell by density p:

| family | p = 0.05 | 0.1 | 0.2 | 0.3 |
|---|---|---|---|---|
| grid | 0.4% | 6.4% | 15.3% | 17.2% |
| unit-disk | 0.4% | 1.1% | 3.0% | 6.7% |
| unit-disk, exact h | 2.1% | 2.8% | 3.0% | 9.4% |
| grid, exact h | 0.4% | 0.5% | 2.6% | 6.2% |

The rule is safe (< ~3% worst case) only at low density; at high density no slack threshold of
this form guarantees small excess.

## 6. DTN testbed (first version)

`impossible_nav/dtn.py`. 30-node random link graph, periodic bidirectional contact windows
(period 20-60 slots, 2-6 slots long), 240-slot horizon. Routing = shortest delivery time in the
time-expanded graph (node, slot). Impossible doors = **unplanned one-way contacts** (density p =
unplanned windows per planned window, reach R hops). Heuristic = beta x **planned** earliest delivery
time, i.e. what plan-based (CGR-style) routing predicts. Control: hop count to destination.
240 plans x 5 queries = 1200 queries, 7 heuristics each.

- **Theorem 1 holds**: 7200 of 7200 A* runs within C* + delta.
- Unplanned contacts matter: they shorten delivery in 9-81% of queries, saving 2-53% of delivery time.

Delivery-time excess % (mean) and cost (nodes expanded / Dijkstra), plan heuristic:

| beta | worst cell excess | excess at p = 0.25, any reach | expanded / Dijkstra |
|---|---|---|---|
| 1.0 (plan as-is) | 41.2% | 30.6% | 0.40-0.44 |
| 0.5 | 34.5% | 14.2% | 0.45-0.48 |
| 0.25 | 17.0% | 1.1% | 0.54-0.62 |
| 0.1 | 2.4% | 0.3% | 0.72-0.81 |
| hop-count heuristic | 0.21% | 0.03% | 0.77-0.86 |

- **The plan heuristic is fast and fragile.** Trusting the plan saves ~60% of Dijkstra's work but
  routes up to 41% slower when unplanned contacts are dense and long-reaching.
- **Slack works, but far more is needed than on spatial floors.** On grids, sigma ~0.5 brought excess
  to ~2-3%; here beta has to drop to 0.1 (sigma 0.9) for the same.
- **Why the mapping partly breaks:** the reach corollary bounds shortening per door by R - 1 hops.
  In time, one unplanned contact can save a whole waiting period, so shortening is not bounded by hop
  reach. Reach still matters (Spearman 0.13-0.32 with excess) but does not bound it.
- **The crude hop-count bound is the robust choice** (<= 0.21% excess) at 77-86% of Dijkstra's cost,
  matching beta = 0.1 on cost with less excess.
- Practical reading for DTN: a plan-derived heuristic is worth its speed only when the plan is
  reliable; under opportunistic contacts, a loose physical/topological bound is the safer default.

## Updated paper story

1. **Predictive model** of A* degradation from slack, door density per room, reach and route length:
   held-out R2 0.85-0.90 within a floor family, 0.70-0.78 across families. Heuristic-agnostic.
2. **Thrashing** is the dominant online failure at high irreversibility, caused by undirected
   exploration; goal-directed exploration fixes it at no step cost (significant on all floors).
3. **Verification** (breadcrumbs) can be made cheap but does not improve success.
4. **DTN**: plan-based heuristics are the fragile tight end of the slack trade-off; temporal shortening
   is unbounded by hop reach, so the safe slack is much larger than on spatial floors.

## Caveats (round 2)

- DTN plans are synthetic (random geometric link graphs, periodic windows); no real constellation or
  ION contact plan yet. One plan per seed, 5 queries each.
- Hop-count is not formally admissible when unplanned contacts jump several hops in one slot; it was
  near-exact here only because time slack dwarfs hop counts. Not a guarantee.
- Goal-directed exploration and pessimism were tested with the portal-aware agent only.
- The per-room density correction was chosen after seeing the transfer failure; it needs a fresh
  floor family to confirm it is not overfitted to these two.
