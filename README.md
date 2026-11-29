# impossible-nav

[![tests](https://github.com/MartinTanchev/Impossible-Nav/actions/workflows/tests.yml/badge.svg)](https://github.com/MartinTanchev/Impossible-Nav/actions/workflows/tests.yml)

Heuristic search and online navigation in **impossible spaces** (worlds with secretly one-way doors),
on Euclidean and non-Euclidean floors, with an application to space networking: a satellite contact
plan is a map, and the contacts that really happen are the world.

![Five agents crossing an impossible space on a hyperbolic floor](results/hyperbolic/example_world.png)

*An impossible space on a non-Euclidean (hyperbolic {4,5}) floor: purple arrows are one-way doors that
lead somewhere other than the neighbouring room. Five agents walk from the dot on the left to the star;
the grey line is the true shortest route (14 steps). The A\* agents, which discover doors by walking
through them, take 35-43 steps; the cautious breadcrumb agents take 116. Illustrative world, chosen
where the classic agent does worst.*

## Key results

**1. A\* stays near-optimal as long as the heuristic's slack covers what the one-way doors shorten.**
With reopening, A\* never costs more than the optimum plus the largest such shortfall (right panel:
every run sits under the dashed bound). A looser heuristic is slower but harder to fool (left panel).

![Slack trade-off and the Theorem 1 bound](results_part1/tradeoff.png)

**2. Online cost has a closed form.** An agent that walks its believed shortest route and learns doors by
using them needs about `d_F / (1 - 1.54 p)` steps, where `d_F` is the floor-plan distance and `p` the share
of rewired doors. Fitted on grids, it carries over unchanged to unit-disk graphs. It covers runs where the
map never disconnects (at p = 0.3, 27-37% of runs had to explore and fall outside it).

![Closed-form online cost vs measured](results_study/oneway_formula.png)

**Start here:** [`RESEARCH_SUMMARY.md`](RESEARCH_SUMMARY.md): every result, what was corrected, open
questions, and the candidate paper. Prior work: [`NOVELTY.md`](NOVELTY.md).

## Layout

| path | what |
|---|---|
| `impossible_nav/geometry.py` | floors: square grid, hyperbolic {4,5} tiling, unit-disk, hex, Gabriel graphs |
| `impossible_nav/world.py` | impossible-space generator (one-way rewired doors, pocket filling, door density per room) |
| `impossible_nav/planners.py`, `part1.py` | Dijkstra and A* (with or without reopening), heuristics, slack / shortening / reach measurements (Theorem 1, Lemma 2) |
| `impossible_nav/agents.py`, `baselines.py` | online agents: classic, directed, portal-aware, breadcrumb, goal-directed frontier fix, learned reversibility, D* Lite |
| `impossible_nav/oneway.py` | believed-shortest-path agent with per-surprise accounting (one-way graph study) |
| `impossible_nav/dtn.py`, `constellation.py` | contact plans as impossible spaces in time: random and physics-based (two-body orbits), the waiting bound |
| `impossible_nav/ccsds.py` | CCSDS DTN Reference Scenarios: loader, time-dependent Dijkstra and A*, containment checks |
| `impossible_nav/paths.py` | where the CCSDS data is (argument, `$CCSDS_DATA`, or `../esa/ccsds-dtn-reference-scenarios`) |
| `part1/`, `study/` | experiment runners and analyses (one folder per study) |
| `tests/test_sanity.py` | 12 tests (1 skips without the CCSDS data) |
| `results*/` | generated tables (`*.md`), raw data (`*.jsonl`), figures |

## Run

```bash
pip install -r requirements.txt          # exact versions used: requirements-lock.txt (Python 3.13)
python -m pytest -q tests
git clone --depth 1 https://github.com/esa/ccsds-dtn-reference-scenarios ../esa/ccsds-dtn-reference-scenarios
./run_all.sh                             # everything; resumable, reuses cached results
```

Run Python that reads the downloaded CCSDS data with `python -I`.

## Where each result is

| result | document | data |
|---|---|---|
| grid vs hyperbolic floors, breadcrumb agents | [`EARLY_RESULTS.md`](EARLY_RESULTS.md), `results/RESULTS.md` | `results/` |
| Theorem 1, Lemma 2, slack trade-off | [`PART1.md`](PART1.md), `results_part1/PART1_RESULTS.md` | `results_part1/` |
| degradation model, unit-disk replication, lazy breadcrumbs | [`STUDY.md`](STUDY.md), `results_study/DEGRADATION.md`, `ONLINE.md` | `results_study/` |
| pre-registered transfer to new floors | [`PREREG.md`](PREREG.md) | `results_study/prereg_model.json` |
| thrashing and its fix; D* Lite and RL baselines | `results_study/THRASH.md`, `BASELINES.md` | |
| one-way graph study: per-surprise lemma, closed cost formula, dynamic version | `results_study/ONEWAY.md` | `results_study/oneway.jsonl` |
| space application: random and constellation plans | `results_study/DTN.md`, `DTN_CONSTELLATION.md` | |
| space application: CCSDS reference scenarios | `results_study/CCSDS.md` | `results_study/ccsds.jsonl` |

## Terminology

| term | meaning |
|---|---|
| impossible space | world with one-way doorways: leaving room c through door k lands somewhere other than the neighbour, and the door behind you usually does not lead back |
| Euclidean / non-Euclidean floor | square grid / hyperbolic {4,5} tiling (5 squares per corner); other floors: unit-disk, hex, Gabriel |
| slack s, shortening D | s = d_F - h (heuristic vs floor distance), D = d_F - d_W (floor vs true distance); A* with reopening costs at most C* + max(D - s)^+ |
| thrashing | an online agent oscillating between frontiers because it explores nearest-first |
| contact plan / actual / visibility | predicted link windows (the map) / windows that really happened / windows that were physically possible |
| missed contact, unplanned contact | a door that does not open (routes only get longer) / a shortcut door the map does not show |

## License

Code: MIT (see `LICENSE`). The CCSDS DTN Reference Scenarios are not included; they come from
[esa/ccsds-dtn-reference-scenarios](https://github.com/esa/ccsds-dtn-reference-scenarios) under their own terms.
