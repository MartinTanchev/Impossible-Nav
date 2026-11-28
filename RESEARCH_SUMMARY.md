# Pathfinding in Impossible Spaces: Research Summary

Status as of 17 November 2026. Scope: impossible spaces, with satellite contact plans as the
application (the online failure-handling work, wait vs reroute and the live ION test, was moved
to a separate DTN project). Everything below was run in the `impossible-nav` project; each
number traces to a generated table (file names in brackets) and can be reproduced with the
commands at the end.

## 1. One-paragraph status

We study heuristic search and online navigation in **impossible spaces**: worlds where some
doors are secretly rewired one-way, so turning around does not take you back. The main
findings are: (1) A\*'s loss of optimality is governed by heuristic **slack** versus the
**shortening** that one-way doors create, and it can be **predicted** on unseen floors from
slack, door density per room, door reach and route length (held-out R2 0.86 to 0.90 within a
floor family, 0.70 to 0.82 across families, confirmed in a pre-registered test); (2) the dominant
online failure at high irreversibility is **thrashing**, caused by nearest-frontier exploration,
and the goal-directed frontier criterion of EDNA\* removes it, while incremental replanning
(D\* Lite) and learned reversibility estimates do not; (3) on physics-based satellite contact
plans, the plan-derived routing heuristic is the fragile, tight end of the same trade-off:
fast where the network is connected, up to 7x slower delivery where it is waiting-dominated;
(4) on the CCSDS DTN Reference Scenarios (LEO, lunar, Mars), real missed contacts are doors that do
not open: they only lengthen routes, so the plan stays admissible and plan-guided search stays optimal;
unused visible passes are the shortcut doors: they would save 72-91% of the delay of the bundles they
help, a shortening so large that only near-zero slack keeps a plan-guided search optimal.

## 2. Terminology

| term | meaning here |
|---|---|
| impossible space | a world where leaving room c through door k can land you somewhere other than the neighbouring room, one-way |
| floor | the visible map (grid, hex grid, unit-disk graph, Gabriel graph, hyperbolic tiling, or a contact plan) |
| impossible door | a rewired one-way move; in DTN, an unplanned one-way contact |
| irreversibility | share of moves where stepping back does not return you |
| slack s(u) | d_F(u) - h(u): how much the heuristic underestimates on the plain floor; relative slack sigma = 1 - beta * h(start) / d_F(start) |
| shortening D(u) | d_F(u) - d_W(u): how much impossible doors cut the true distance |
| door reach R | how far a rewired door can throw you (floor steps) |
| trap | a region from which the goal is unreachable |
| thrashing | failure without a trap: the goal stays reachable but the agent runs out of budget replanning and exploring |
| non-Euclidean floor | the hyperbolic {4,5} tiling (parked, see section 4.1) |

## 3. What we did, in order

| phase | what | outcome | write-up |
|---|---|---|---|
| 0. Prototype | Grid impossible spaces, A\* variants, online agents, animations | A\* loses optimality; agents get trapped | README.md |
| 0b. Two geometries | Hyperbolic {4,5} tiling vs matched grid; first statistics | Hyperbolic floor looked far more robust | README.md, results/RESULTS.md |
| 0c. Corrections | Pocket confound, paired tests | "Every failure is a trap" was wrong (sealed pockets); reversibility assumption does cost steps | results/analysis.txt |
| 0d. Breadcrumbs | Verified-return-trail agent | Costs ~3x, cannot prevent traps, can add exposure | README.md |
| 1. Theory | Slack vs shortening identity, Theorem 1, reach corollary, Lemma 2 (direction dilution) | Theory holds; hyperbolic robustness = slack + short routes; Lemma 2 switched off by rim | PART1.md |
| 1b. Scope | Dropped non-Euclidean as a pillar | Impossible spaces only | |
| 2. Study | Degradation model, unit-disk replication, lazy breadcrumbs | Model predictive within floors; transfer partial; lazy breadcrumbs cheap but useless for success | STUDY.md |
| 3. Round 2 | Thrashing diagnosis and fix, exact-heuristic floors, random DTN testbed | Goal-directed exploration fixes thrashing; transfer gap = door density per room; plan heuristic fragile | STUDY.md, THRASH.md, DTN.md |
| 4. Round 3 | Pre-registered fresh floors, novelty check, D\* Lite and learned baselines, constellation DTN | Pre-registration supported; fix is EDNA\*'s criterion (prior art); baselines do not remove thrashing; constellation results | PREREG.md, NOVELTY.md, BASELINES.md, DTN_CONSTELLATION.md |
| 5. Real contact plans | CCSDS DTN Reference Scenarios: planned vs actual vs visibility contacts | Missed contacts keep the plan admissible; unused visibility breaks plan-guided search | CCSDS.md |
| 6. Scope cut | Online wait-vs-reroute policies, volume replay and live ION test moved out | They do not follow from the impossible-spaces theory | separate DTN project |
| 7. One-way graph study | Believed-shortest-path agent with per-surprise accounting, 480 worlds | Per-surprise lemma holds; no k^2 growth on random worlds; closed formula steps ~= d_F / (1 - 1.54 p) transfers grid -> unit-disk; online update beats the naive estimate | ONEWAY.md |

## 4. Methods

### 4.1 Floors

| floor | cells | doors per room (open, after 22% walls) | heuristic | role |
|---|---|---|---|---|
| square grid | 15x15 to 51x51 | 3.0 to 3.1 | Manhattan (exact on empty floor) | main |
| square grid, exact h | 37x37 | 3.1 | precomputed floor distance | heuristic-type control |
| unit-disk graph | n = 625, 1369 | 6.1 | Euclidean / r (never exact) | non-lattice replication |
| unit-disk graph, exact h | n = 625, 1369 | 6.1 | floor distance | slack-range control |
| hex grid | 25x25, 37x37 | 4.5 to 4.6 | hex distance (exact) | pre-registered fresh floor |
| Gabriel graph, exact h | n = 625, 1369 | 3.0 to 3.1 | floor distance | pre-registered negative control |
| hyperbolic {4,5} | 7 rings, 1377 tiles | rim-dominated | hyperbolic distance | parked |

Worlds: walls with probability 0.22; wall-sealed pockets filled unless stated (stress test keeps
them); a fraction p of moves rewired one-way to a random open cell within R floor steps; worlds
regenerated until the goal is reachable. "Zoned" worlds put the same number of impossible doors
only inside zones covering ~25% of free cells.

### 4.2 Planners and agents

- **Offline**: Dijkstra; A\* with reopening (and without, for the reopening check) using beta-scaled
  heuristics; portal-aware heuristic `min(L(c,g), L(c, nearest entry) + 1 + min exit L(exit, g))`,
  admissible and consistent (proved, tested).
- **Online** (doors discovered only by walking through them; budget 4 x cells steps and 300,000
  node expansions):

| agent | idea |
|---|---|
| classic | A\*, assumes the door behind you leads back |
| directed / portal-aware | A\* on the learned directed model; portal-aware heuristic over known rewires |
| + goal-directed exploration | when the goal looks unreachable, probe the untried door minimising walk + heuristic (EDNA\*'s criterion) instead of the nearest |
| + pessimism | untried doors cost 1 + 5 x observed rewire rate |
| breadcrumbs (eager, lazy, risk-targeted) | keep a verified two-way trail; differ in when they check |
| D\* Lite (+ goal explore) | incremental backward search over the model, h = 0 |
| reversibility-aware (learned) | local Beta-prior estimate of one-way rate from nearby tried doors; penalises risky doors and frontiers |

### 4.3 DTN testbeds

- **Random contact plans**: 30-node random geometric link graphs, periodic windows, 240 slots;
  unplanned one-way contacts injected at density p and hop reach R.
- **Physics-based constellations** (`impossible_nav/constellation.py`): circular Walker-delta orbits,
  rotating Earth, 60 s slots, 12 h, 10 ground stations.
  - *Ring road*: 16 satellites, 600 km, no ISLs; the plan uses a conservative elevation mask
    (10, 20, 30 deg), links actually close at 5 deg. Unplanned contacts are real low-elevation
    pass margins and whole low passes.
  - *ISL*: 40 satellites, 550 km, intra-plane ISLs planned; cross-plane ISLs planned below 3000 km,
    actually usable to 4000 / 5000 / 6000 km.
- **CCSDS DTN Reference Scenarios** ([esa/ccsds-dtn-reference-scenarios](https://github.com/esa/ccsds-dtn-reference-scenarios),
  v1.0, CC-BY-4.0): LEO (5 nodes, 1 satellite), lunar (14 nodes, gateway and relays), Mars (12 nodes,
  three orbiters, light time up to 20 min), 30 days each. Each ships *visibility* (physically possible),
  *planned* (the contact plan) and *actual* (plan after a lost / burst / late-start error model)
  contacts. Continuous-time contact-graph routing, single small bundle, no volume limits; 7500
  bundles on the scenarios' own traffic flows, created uniformly over the first 25 days.
- Search over the time-expanded graph (node, slot). Heuristics: beta x planned earliest delivery
  E_F (CGR-style); hops + beta x (E_F - hops) (slack on waiting only); physical hops (admissible).

### 4.4 Statistics

Means with 95% CIs over worlds; medians for heavy-tailed online step ratios (successful runs).
Agent comparisons paired over identical worlds (sign tests). Model validation strictly held-out
(leave-one-size, leave-one-reach, leave-one-family, and a frozen pre-registered model). All seeds
fixed; reruns byte-identical.

## 5. Results

### 5.1 Theory (PART1.md)

| claim | evidence |
|---|---|
| Identity h - d_W = D - s: the heuristic overestimates exactly where shortening exceeds slack | algebraic |
| Theorem 1: A\* with reopening returns cost <= C\* + max[h - d_W]^+ | 0 violations in 6150 runs; without reopening 144 violations (2.3%) |
| Reach corollary: D(u) <= m(u)(R_eff - 1) | 0 violations in 1,040,707 node checks |
| The bound is loose | measured excess averages 21% of delta (grid), 7% (hyperbolic) |
| Lemma 2: random jumps rarely help in hyperbolic space | Monte Carlo within 0.0005 of formula; on complete tiling balls 5-7% of doors beat a floor step vs 25-37% on grids |
| But rim-dominated hyperbolic worlds switch Lemma 2 off | 76-98% of doors point toward the goal |
| Hyperbolic robustness explained by slack + short routes | difference vanishes (not significant after Bonferroni) with slack and route length matched |

Theorem 1 is an application of known bounded-suboptimality results; the contribution is the
slack-vs-shortening vocabulary and its checks.

### 5.2 Offline degradation is predictable (STUDY.md, DEGRADATION.md, PREREG.md)

Data: 4680 worlds (3240 for model building, 1440 fresh), cells = floor x R x p x beta, 12 to 24
worlds each. Best model (M2):

`excess ~ exp(a + b log(p x doors per room) + c log(R - 1) + d log L + k sigma)`

Fitted on grids: b = +0.55, c = +1.38, d = +0.48, k = -2.28.

| validation | R2 |
|---|---|
| grids, leave one size out | 0.88 |
| grids, leave one reach out | 0.86 |
| grid (Manhattan) -> grid (exact heuristic) | 0.90 |
| without slack (M1), leave one size out | 0.69 |
| grid -> unit-disk, per-move density | 0.56 |
| grid -> unit-disk, per-room density | 0.77 |
| grid -> unit-disk with exact heuristic, per-move / per-room | 0.39 / 0.70 |
| leave one family out (4 families), per-move / per-room | 0.58 / 0.78 |
| **pre-registered**: frozen grid model -> hex, per-move / per-room | **0.65 / 0.80** |
| **pre-registered**: frozen grid model -> Gabriel (control), per-move / per-room | **0.82 / 0.82** |

Findings:
1. **Slack is the key variable** (R2 0.69 -> 0.88 when added), and the model is heuristic-agnostic.
2. **Density must be counted per room, not per move**: same p on a floor with twice the doors per
   room means twice the impossible doors per room. This was found post hoc, then confirmed in a
   pre-registration: all three hypotheses supported (hex improves 0.65 -> 0.80; the Gabriel control,
   with grid-like doors per room, is unchanged 0.822 vs 0.824; uncorrected model underpredicts hex).
3. The correction is incomplete: corrected predictions still underpredict hex by 2.5 points on average.
4. Practical rule: if slack needs about 8 chained doors to be beaten (z = sigma L/(R-1) >= 8), mean
   excess is ~1% or less, but the worst cell reaches 17% at p = 0.3 on grids; the rule is only safe
   (worst <= ~2%) at low door density.
5. Price of slack (grids): sigma < 0.1 costs 0.16 of Dijkstra's expansions with 13% excess;
   sigma >= 0.5 costs 0.60 with 2% excess.

### 5.3 Online navigation (STUDY.md, ONLINE.md, THRASH.md, BASELINES.md)

**Traps.** Almost all traps come from wall-sealed pockets (with pockets kept: up to 27% of runs on
grids, 40% on unit-disk graphs; filled: ~0). No online algorithm can avoid traps in general.

**Assuming reversibility costs steps.** Classic vs directed, same worlds: worse in 80 of 89 grid
worlds (p = 2e-15) and 84 of 86 unit-disk worlds (p = 1e-22).

**Thrashing is the main failure at high irreversibility** (17-37% of runs at ~51% irreversibility).
Thrashing runs start like successful ones and get within 3-5 steps of the goal, but 91-93% of their
moves are exploration (25-44% in successful runs): the model wrongly says the goal is unreachable
and the agent probes the nearest untried door, wherever it is.

| intervention | budget failures (grid filled / UDG filled) | success vs baseline (paired) | step cost |
|---|---|---|---|
| portal-aware baseline | 7/120, 16/120 | | |
| + goal-directed exploration | **0/120, 3/120** | significant on every floor and setting (p = 0.001 to 0.031) | none (median 0.00) |
| + learned pessimism | 7/120, 16/120 | none | none |
| D\* Lite (nearest exploration) | still thrashes: 20% and 10% budget failures on UDG at p = 0.2 / 0.3 | 5/0 vs baseline (p = 0.06) | 2-5x fewer expansions |
| D\* Lite + goal-directed exploration | 0% budget failures on random worlds | = portal-aware + goal (no significant difference) | **2-4x fewer expansions** |
| reversibility-aware (learned) | 0-20% | no significant difference on random or zoned worlds | 1.3-2.3x more expansions |

So thrashing is an **exploration-policy** failure: incremental replanning removes compute cost but
not thrashing; learned risk estimates do not help even when one-way doors cluster; changing only
the frontier criterion fixes it. Best combination measured: D\* Lite + goal-directed exploration.

**Breadcrumbs (verified return paths).** Eager checking costs 60-67% of steps; lazy checking 0-3%.
No checking policy changes success (all p >= 0.12). Value is the verified return path itself, not
reaching the goal.

### 5.4 DTN (DTN.md, DTN_CONSTELLATION.md)

| check | result |
|---|---|
| Theorem 1 on time-expanded graphs | 7200/7200 runs (random plans), 2880/2880 (constellations) |
| Physical hops admissible | 360/360 constellation queries |
| Waiting bound: D(u,t) <= E_F(u,t) - hops(u) at every state | 360/360 queries |

The **waiting bound** is the time-domain analogue of the reach corollary: unplanned contacts can
save at most the plan's delay above the physical minimum, which is waiting plus detour, not hop
reach. Empirically, the saving rises with this "plan slack" (Spearman 0.72, p = 3e-58).

| scenario | plan delay -> true optimum (median slots) | saving of plan delay | plan heuristic (beta = 1): excess / work vs Dijkstra | beta = 0.25 | physical hops |
|---|---|---|---|---|---|
| ring road, mask 10 deg | 138 -> 75 | 30% | 11.9% / 0.40 | 2.4% / 0.65 | 0.0% / 0.96 |
| ring road, mask 20 deg | 186 -> 78 | 45% | 33.7% / 0.47 | 7.7% / 0.67 | 0.0% / 0.97 |
| ring road, mask 30 deg | 206 -> 73 | 53% | 71.7% / 1.06 | 12.0% / 0.95 | 0.0% / 0.96 |
| ISL, range 4000-6000 km | 7 -> 6 | 5-9% | 0.2-0.4% / 0.16-0.18 | 0.0% / 0.51-0.54 | 0.0% / 0.63-0.64 |

Pooled ring road, beta = 1: mean excess 39%, worst query 7.1x the optimum (+613%).

Findings:
1. **Two regimes.** Waiting-dominated networks (ring road): trusting the plan is dangerous, and
   becomes worse as the plan grows more conservative. Well-connected networks (ISL): the plan
   heuristic is nearly exact and saves 82-84% of Dijkstra's work.
2. **Physical hops are the safe default** in waiting-dominated networks (0% excess at 0.96 of
   Dijkstra's work) but give up most of the speed.
3. **Applying slack only to waiting gives no gain**: in the ring road waiting is ~98% of planned delay,
   so both slack families coincide; in the ISL case they trace the same trade-off curve.
4. Random-plan testbed agreed: plan heuristic up to 41% excess, hop count <= 0.21%.

### 5.5 Real reference contact plans: CCSDS scenarios (CCSDS.md)

In impossible-space terms: the plan is the map, a missed contact is a door that does not open, a
visible but unplanned pass is a shortcut door the map does not show.

**Missed contacts keep the plan optimistic.** In all three scenarios, 100.0000% of actual contact time
lies inside planned contacts on the same link: the error model only drops, shortens or splits. So
E_plan <= E_actual at every state (checked on all 7500 bundles), the plan heuristic is admissible, and
plan-guided A\* stays optimal offline (Theorem 1 with delta = 0). The errors still cost: 2-6% of bundles
are delayed, by a median of 3.1 h (Mars), 5.3 h (LEO) and 57.8 h (lunar).

**Unused visibility is the impossible-door direction, and it is large.** Visible passes the plan leaves
unused (shared stations, mission constraints) would help 79% of LEO bundles, 48% of lunar and 79% of
Mars bundles. Among those helped, the saving is 87%, 72% and 91% of the planned delay, using 87-99% of
the waiting above light time (waiting bound held on all 7500). A\* searching all visible passes guided
by the plan:

| scenario | beta = 1 (trust plan): misrouted / mean extra / worst extra | beta = 0.25 |
|---|---|---|
| LEO | 0% (tiny graph, one route shape) | 0% |
| lunar | 11% / 21.8 min / 15.2 h | 7% / 3.8 min / 5.5 h |
| Mars | 19% / 34.3 min / 7.9 h | 6% / 1.2 min / 2.1 h |

When the shortening is most of the plan delay, only beta near 0 is safe: the waiting bound predicts
exactly this. Opportunistic routing over visibility needs a schedule-free (light-time or hop) heuristic,
not the plan.

### 5.6 Online cost with a map wrong only at one-way doors (ONEWAY.md)

Agent: always walk the shortest route in the believed map (floor plan, with every door already walked
through replaced by what it really did); explore goal-directed only when the map says the goal is
unreachable. Phi = believed distance to goal. Each surprise (a door not where the map says) adds
delta = Phi_after - Phi_before + 1 to the walk, so without exploration **steps = d_F + sum of deltas**
exactly.

1. **Per-surprise lemma: delta <= r + b**, with r the way back from the landing cell to the door and b the
   bypass of the lost edge, both in the updated map. 0 violations in 6773 surprises. The generator's
   reach R is not the right quantity: with walls, the way back can be much longer (up to 54 steps at R = 8),
   and delta > R + 3 in 2-7% of surprises.
2. **No sign of a k^2 term on random worlds.** Already-known one-way doors lengthen the way back in only
   1.5-13% of surprises, and the cost of a surprise does not grow with the number of known doors (mean
   delta 1.3-2.7 at every count). A k^2 lower bound, if it exists, needs an adversarial construction.
3. **The average cost of a surprise is about 2 steps and looks reach-independent** (median 2 at every R).
   Section 5.7 explains where it comes from; the reach-independence is two opposing effects cancelling.
4. **Closed formula: steps ~= d_F / (1 - q x mean delta)**, with q = 0.90 p and mean delta = 1.71 fitted on
   grids, i.e. **steps ~= d_F / (1 - 1.54 p)**. Applied unchanged to unit-disk graphs it matches the median
   at every p (1.08 / 1.18 / 1.44 / 1.86 predicted vs 1.06 / 1.21 / 1.39 / 1.84 measured); per-run error
   6-20%. It covers runs where the map never disconnects; at p = 0.3, 27-37% of runs had to explore and
   fall outside it.
5. **Dynamic version:** predicting the remaining walk as Phi_t / (1 - q_t x 1.71), with q_t the surprise
   rate seen so far, cuts the median error from 24-25% (naive Phi_t) to 17-20% over the first half of a
   run. Also estimating mean delta online makes it worse (too noisy).
6. **Competitive ratio against the true shortest route is unbounded in practice** (up to 92x on unit-disk
   graphs): unknown shortcut doors near the start make d_W tiny and no online agent can know about them.
   Against the floor distance it stays near the formula.

### 5.7 Why a surprise costs about 2 steps (ONEWAY.md section 5)

Exact split: **delta = 1 + jump + model**. The 1 is the step that went nowhere useful; jump = how much
farther from the goal (on the old map) the landing cell is than where the agent stood; model = how much
the landing cell's believed distance rises because the door's normal edge is now known to be gone.

1. **Baseline is 1, not 2.** On a wall-free grid with random tie-breaking, the floor-only prediction gives
   1.00-1.14 and the agent measures 1.00-1.11 at R = 2, 3, 6 (two noisy cells at R = 4 and 8: 1.34, 1.50).
   Landing spots are as often ahead as behind, so on an open floor a surprise costs one wasted step.
2. **Walls add about 0.4-0.8 steps**, through both terms: landing cells off the route sit behind walls (jump),
   and losing the door's edge forces detours for landing cells whose way back ran through it (model).
3. **Reach-independence is a cancellation.** The jump term grows with reach (near the goal and the floor's
   edge, landing spots are mostly behind you: grid 0.27 -> 0.43 from R = 3 to 8), the model term shrinks
   with reach (a short jump usually lands right behind the lost door: 0.67 at R = 2 -> 0.19 at R = 8).
4. **Walking habits matter.** A fixed tie-break makes the agent hug the floor's edges, where landing spots
   are biased backwards: wall-free grid 1.38-1.82 with fixed ties vs 1.00-1.50 with random ties.
5. **Floor-only prediction** (computed from the map before moving): within 0.1-0.4 of the measured value
   on walled grids, but it overpredicts on unit-disk graphs at large reach (3.18 vs 1.94 at R = 8). The
   landing model itself is right (expected jump at the agent's actual positions matches the realized jump:
   0.50 vs 0.49 on walled grids); what the floor-only version gets wrong is where the agent actually is when
   surprised. So the formula is explained in structure but not yet parameter-free.
6. **Surprise rate**: q = p x (share of steps through untried doors), and that share is 1 - 0.4 p to within about 0.01
   on every floor (0.98, 0.95, 0.92, 0.89 at p = 0.05 to 0.3). With mean delta = 1 on an open floor this
   gives steps ~= d_F / (1 - p(1 - 0.4 p)).

## 6. What we got wrong and corrected

| earlier claim | correction | how found |
|---|---|---|
| Every online failure is a trap | Traps were mostly wall-sealed pockets | pocket-filling confound run |
| Assuming reversibility does not matter | It costs steps consistently | paired instead of unpaired comparison |
| Breadcrumbs cut surprises sharply | Only vs the classic agent | direct comparison |
| Lemma 2 explains hyperbolic robustness | Slack + short routes do; Lemma 2 off in rim worlds | equal-slack, equal-diameter controls |
| Transfer gap is a slack-range problem | It is door density per room | exact-heuristic families, then pre-registration |
| Goal-directed exploration is our fix | It is EDNA\*'s frontier criterion (IJCAI 2015) | literature check |
| Hop count is not admissible in DTN | Physical hops (over all physically possible links) are admissible | constellation testbed, tests |
| Percent excess is a fair DTN metric | Misleading when optimal delays are seconds (lunar); report absolute extra delay | CCSDS slack test |
| Constellation queries reproducible | Seeds used Python's randomised string hash | fixed, reruns byte-identical |
| Shipped actual files follow the documented error rates | LEO's shipped file loses 3.5% of contacts vs the documented 1% | containment check against the plan |
| The online wait-vs-reroute results belong to this paper | They do not follow from the theory (floors never had doors that open late); moved to a separate DTN project | scope review |

## 7. Prior work and what is ours (NOVELTY.md)

- **EDNA\*** (Mayran de Chamisso, Soulier, Aupetit, IJCAI 2015): navigation in partially known
  digraphs, frontier choice by distance + heuristic, reduces to nearest-frontier with H = 0. Our
  thrashing fix is this criterion. EDNA\*'s guarantee assumes a strongly connected true graph, which
  impossible spaces violate (traps), and EDNA\* knows which edges are unexplored, while in impossible
  spaces every door looks known.
- **Frontier exploration** (Yamauchi 1997), **D\* Lite** (Koenig and Likhachev 2002, free-space
  assumption), **scrubbing** in real-time search (Sturtevant and Bulitko), **reversibility-aware RL**
  (Grinsztajn et al. 2021), **directed-graph exploration** (Deng and Papadimitriou; Fleischer and Trippen),
  **bounded suboptimality without reopening** (Valenzano, Sturtevant and Schaeffer 2014).
- **Ours**: the slack-vs-shortening decomposition and its checks; a validated predictive model with
  the per-room density correction (pre-registered); the identification of thrashing as an
  exploration-policy failure under a floor-plan assumption, with D\* Lite and learned-risk negative
  results; the DTN waiting bound and the two-regime result on physics-based contact plans.
- Not yet checked: de Chamisso's 2016 thesis (may cover one-way edges).

## 8. Potential result

### Working title

*Slack, Doors and Frontiers: When Heuristic Search Breaks in Impossible Spaces, with an
Application to Delay-Tolerant Routing*

### Draft abstract

Heuristic search assumes that the map it plans on is the world it moves in. In impossible spaces,
some moves are secretly one-way and lead elsewhere, so the map is wrong in a structured way. We
show that the resulting loss of optimality of A\* is governed by a single trade-off: a node is
overestimated exactly where one-way doors shorten the route by more than the heuristic's slack.
From this decomposition we build a model that predicts A\*'s excess path cost from heuristic slack,
impossible-door density per room, door reach and route length. Validated on held-out floor sizes,
door reaches and heuristic types, the model reaches R2 0.86 to 0.90 within a floor family and
0.70 to 0.82 across families, including a pre-registered test on two floor types never used in
model design. For online navigation we identify thrashing, not trapping, as the dominant failure
at high irreversibility, and show that it is caused by nearest-frontier exploration: switching to
a goal-directed frontier criterion removes it at no step cost, while incremental replanning (D\* Lite)
and learned reversibility estimates do not. Finally, we map delay-tolerant routing onto the same
framework, with unplanned contacts as one-way doors and missed contacts as doors that do not open.
We derive a waiting bound on how much unplanned contacts can save. On the CCSDS DTN Reference
Scenarios (LEO, lunar, Mars), missed contacts only lengthen routes, so the plan heuristic stays
admissible and plan-guided search stays optimal. Unused visible passes, by contrast, shorten affected deliveries by 72-91%, so plan-guided search misroutes up to
19% of bundles, by up to 15 hours, unless its slack is near total.

### Claimed contributions and their evidence status

| contribution | status |
|---|---|
| Slack-vs-shortening decomposition with bounds and reach / waiting corollaries | supported (proofs plus ~1M node checks); built on known theory |
| Predictive degradation model with per-room density | supported, including a pre-registered test; correction still slightly underpredicts |
| Thrashing as the dominant online failure, caused by exploration policy | supported on 2 floors, 4 interventions, paired tests |
| EDNA\*-style frontier choice removes thrashing; D\* Lite and learned risk do not | supported; criterion is prior art, the analysis is ours |
| DTN two-regime result and waiting bound | supported on synthetic physics-based plans and the CCSDS reference scenarios |
| Missed contacts keep plan heuristics admissible | supported on CCSDS LEO, lunar, Mars (7500 bundles, all realizations) |
| Unplanned contacts follow the slack trade-off (misrouting unless slack is near total) | supported on CCSDS lunar and Mars (450 A\* queries) |

### Paper outline (and where each piece already exists)

1. Introduction: impossible spaces, VR and DTN motivation.
2. Model and theory: identity, Theorem 1, reach corollary, waiting corollary (PART1.md, section 5.4).
3. Offline: degradation model, transfer, pre-registration (DEGRADATION.md, PREREG.md, `degradation_model.png`).
4. Online: traps, reversibility, thrashing, fix, baselines (ONLINE.md, THRASH.md, BASELINES.md, `thrash.png`).
5. DTN: random and constellation testbeds, then the CCSDS reference scenarios (DTN.md, DTN_CONSTELLATION.md, CCSDS.md, `ccsds.png`).
6. Related work (NOVELTY.md). 7. Limitations. 8. Conclusion.

Appendix candidates: non-Euclidean floors and Lemma 2 (PART1.md), breadcrumb verification (STUDY.md).

Venue fit: heuristic-search venues (e.g. SoCS) for sections 2-4; a DTN or space-networking venue
for an extended section 5 with real contact plans.

## 9. Threats to validity

- Floors are synthetic; no real game, VR or robot map yet.
- Impossible doors are random (or zoned) rather than designed; real impossible spaces are structured.
- Synthetic DTN plans are two-body orbits without link budgets. The CCSDS scenarios fix this for
  geometry and errors, but routing is volume-free (single small bundle), and the shipped actual
  contacts are one realization of an error model that is harsher than real missions.
- Compute and step budgets shape budget-failure counts.
- The per-room correction is supported on 2 fresh families, both with exact heuristics at low slack.
- Pocket-kept stress tests use 15 worlds per cell (underpowered for success differences).
- D\* Lite uses h = 0; a guided incremental variant could change its compute numbers (not its thrashing).

## 10. Open questions and conjectures

**Ours, from the data (testable next):**

1. **Derived predictor (conjecture).** The fitted model should follow from Theorem 1: excess appears only
   when a chain of impossible doors beats the slack, so expected excess should fall roughly exponentially
   in z = sigma L / (R - 1) (the number of chained doors needed), with a rate set by the per-room door
   density. If true, the fitted coefficients become derived ones. Supported indirectly (mean excess about
   1% or less once z >= 8); not derived.
2. **Why per-room density is still short (open).** The corrected model still underpredicts hex floors by
   2.5 points. Candidate: door *directions* (hex rooms offer more goal-ward exits), not only door counts.
3. **A thrashing bound (conjecture).** With goal-directed frontier choice, the number of wasted
   exploration steps is bounded by a function of the impossible doors near the optimal route, while
   nearest-frontier has no such bound. Empirically thrashing vanished (0/120 on grids); no proof.
   Section 5.6 bounds the cost while the believed map stays connected (steps = d_F + sum of deltas,
   delta <= r + b); the open part is the disconnected regime, where the agent must explore.
3b. **Mean surprise cost (partly resolved, section 5.7).** It splits exactly into 1 + jump + model; on open
   floors it is 1. Open: predicting where the agent is when surprised (the floor-only version overpredicts on
   unit-disk graphs), which would make the formula parameter-free.
4. **Structured impossible spaces (open).** All doors here are random or zoned. Do designed layouts
   (VR overlapping rooms, game portals) obey the same model, or does structure (doors placed to be
   unnoticed) break it?
5. **Lemma 2 on a closed hyperbolic surface (open).** Direction dilution is exact on complete balls but
   switched off by the rim of a truncated disk. On a closed surface (no rim) it should hold everywhere.

**From the literature (standing):**

6. **Exploring unknown directed graphs** (Deng and Papadimitriou 1990; Albers and Henzinger 2000;
   Fleischer and Trippen 2005): the cost of exploring a strongly connected digraph grows with its
   deficiency d (edges needed to make it Eulerian). Lower bound Omega(d^2 m) (Koutsoupias); best upper bound
   polynomial in d (Fleischer and Trippen, as far as we know O(d^8 m)). The gap is open. Impossible spaces
   differ in two ways the theory does not cover: the agent has a mostly correct map (the floor plan), and the
   true graph need not be strongly connected (traps). **Open: competitive bounds for goal-reaching with a
   map that is wrong only at one-way doors**, as a function of door density and reach. This is where a
   theory paper could come from.
7. **Undirected exploration**: whether a constant competitive ratio is possible in general remains open
   (Birx, Disser et al. 2021).
8. **VR impossible spaces** (Suma et al. 2012 onwards): work has focused on human detection thresholds
   (rooms can overlap up to 56% before users notice) and spatial perception; algorithmic navigation in
   such layouts (for NPCs or assistive guidance) is largely untouched, which is our angle.

## 11. Next steps (in priority order)

1. Read de Chamisso's thesis and any EDNA\* follow-ups for one-way edges before claiming the setting difference.
2. Derived predictor (conjecture 1): it would turn the model from fitted to explained.
3. A structured impossible-space family (designed VR layouts or level geometry), conjecture 4.
4. Competitive analysis for goal-reaching with a one-way-wrong map (item 6), if aiming at theory:
   section 5.6 gives the connected-map case (per-surprise lemma); next is an adversarial construction
   for the k^2 question and the disconnected (exploration) regime.
5. Closed hyperbolic surface for Lemma 2 (appendix only).

## 12. Reproduction

```bash
pip install -r requirements.txt     # exact versions: requirements-lock.txt
python -m pytest -q tests           # 11 tests; 1 skips without the CCSDS data
git clone --depth 1 https://github.com/esa/ccsds-dtn-reference-scenarios ../esa/ccsds-dtn-reference-scenarios
./run_all.sh                        # every study in order; resumable, reuses cached .jsonl results
```

`run_all.sh` lists the individual commands. The pre-registration is not re-frozen; re-scoring it is idempotent.

## 13. References

- F. Mayran de Chamisso, L. Soulier, M. Aupetit. Exploratory Digraph Navigation Using A\*. IJCAI 2015. [abstract](https://www.ijcai.org/Abstract/15/232), [text](https://object.cloud.sdsc.edu/v1/AUTH_da4962d3368042ac8337e2dfdd3e7bf3/ml-papers-txt/IJCAI/2015/exploratory_digraph_navigation_using_a__db68fa53.txt)
- B. Yamauchi. A frontier-based approach for autonomous exploration. CIRA 1997. [dblp](https://dblp.dagstuhl.de/rec/conf/cira/Yamauchi97.html)
- S. Koenig, M. Likhachev. D\* Lite. AAAI 2002. [pdf](https://cse-robotics.engr.tamu.edu/dshell/cs625/aaai02b.pdf)
- N. Sturtevant, V. Bulitko. Reaching the Goal in Real-Time Heuristic Search: Scrubbing Behavior is Unavoidable. SoCS. [pdf](https://webdocs.cs.ualberta.ca/~nathanst/papers/scrubbing.pdf); Scrubbing During Learning in Real-Time Heuristic Search, JAIR 2016. [link](https://jair.org/index.php/jair/article/view/11029)
- N. Grinsztajn et al. There Is No Turning Back: A Self-Supervised Approach for Reversibility-Aware Reinforcement Learning. NeurIPS 2021.
- R. Valenzano, N. Sturtevant, J. Schaeffer. Worst-case solution quality analysis when not re-expanding nodes in best-first search. AAAI 2014.
- X. Deng, C. Papadimitriou. Exploring an unknown graph. FOCS 1990. R. Fleischer, G. Trippen. Exploring an unknown graph efficiently. ESA 2005.
- M. Bender et al. The power of a pebble: exploring and mapping directed graphs. STOC 1998.
- CCSDS. DTN Reference Scenarios v1.0 (LEO, Lunar, Mars), CC-BY-4.0, 2026. [GitHub](https://github.com/esa/ccsds-dtn-reference-scenarios)
- S. Albers, M. R. Henzinger. Exploring unknown environments. SIAM J. Computing 29(4), 2000.
- J. Birx, Y. Disser, A. V. Hopp, C. Karousatou. An improved lower bound for competitive graph exploration. TCS 868, 2021.
- E. Suma, Z. Lipps, S. Finkelstein, D. Krum, M. Bolas. Impossible Spaces: Maximizing Natural Walking in Virtual Environments with Self-Overlapping Architecture. IEEE TVCG 2012.
- F. Mayran de Chamisso. PhD thesis, 2016. [dblp](https://dblp.org/rec/phd/hal/Chamisso16)
