# Novelty check: goal-directed exploration as the thrashing fix

## Closest prior work found

| work | what it does | overlap with ours |
|---|---|---|
| Mayran de Chamisso, Soulier, Aupetit, *Exploratory Digraph Navigation Using A\** (EDNA\*), IJCAI 2015 | Navigation in a partially known **directed** graph; unexplored edge destinations are unknown until traversed. Chooses which boundary vertex to visit by D(origin, X) + H(X, goal), plus a "shortcut risk" term. Proves EDNA\* reaches the goal if the true graph is strongly connected, in at most 1 + (e_max - e) navigation runs. With H = 0 it reduces to nearest-neighbour (nearest-frontier) exploration. | **High.** Our "goal-directed exploration" is EDNA\*'s frontier criterion. Our thrashing baseline (nearest untried door) is the H = 0 special case. The fix is not new. |
| Yamauchi, *A frontier-based approach for autonomous exploration*, CIRA 1997 | Nearest-frontier exploration for mapping. | Our baseline exploration rule. |
| Koenig and Likhachev, *D\* Lite*, AAAI 2002 | Incremental replanning under the free-space assumption (unknown terrain assumed traversable). | Our agents' floor-plan assumption is a free-space assumption; D\* Lite is now a baseline. |
| Sturtevant and Bulitko, *Reaching the Goal in Real-Time Heuristic Search: Scrubbing Behavior is Unavoidable* (SoCS); Sturtevant and Bulitko, *Scrubbing During Learning in Real-Time Heuristic Search*, JAIR 2016 | "Scrubbing": real-time agents revisit states repeatedly; with an inaccurate heuristic, travel to the goal grows as Omega((Delta h)^(d+1)), so revisits are forced. | Related phenomenon (repeated revisiting under a wrong estimate), different agent class (real-time, one-step lookahead vs full replanning). Our thrashing is closer to EDNA\*'s "stubbornness" remark than to scrubbing. |
| Grinsztajn et al., *There Is No Turning Back*, NeurIPS 2021 | Learns which actions are irreversible and uses it for exploration and control (episodic RL). | Motivates the reversibility-aware baseline. |

## Differences that remain ours

1. **The setting.** EDNA\* knows which edges are unexplored. In impossible spaces every door *looks* known (the floor plan), and the rewiring is hidden until used. That is a free-space-style assumption that is wrong in a structured way, not explicit uncertainty. EDNA\*'s strong-connectivity guarantee also does not apply: one-way doors break strong connectivity (traps).
2. **The diagnosis.** We identify thrashing as the dominant failure at high irreversibility (17-37% of runs), show it is an exploration-policy failure rather than a compute or replanning failure (D\* Lite with nearest-frontier fallback still thrashes, using about 30x less compute), and show that learned pessimism does not help.
3. **The measurement.** Paired, multi-floor evidence that switching only the frontier criterion from nearest to distance + heuristic removes thrashing at no step cost.

## How to state it in a paper

Do not claim the fix. Claim: "Under a floor-plan (free-space) assumption, nearest-frontier fallback causes thrashing in impossible spaces; EDNA\*'s goal-directed frontier criterion [de Chamisso et al. 2015] removes it, and incremental replanning (D\* Lite) does not." Cite EDNA\* as the source of the criterion and position our work as the empirical analysis of when and why it matters.

Not checked: the full text of follow-up work by the same authors (de Chamisso's 2016 thesis), which may already cover one-way or irreversible edges. Read it before submission.

Sources: [EDNA\* abstract (IJCAI)](https://www.ijcai.org/Abstract/15/232), [EDNA\* full text](https://object.cloud.sdsc.edu/v1/AUTH_da4962d3368042ac8337e2dfdd3e7bf3/ml-papers-txt/IJCAI/2015/exploratory_digraph_navigation_using_a__db68fa53.txt), [Scrubbing is unavoidable (paper)](https://webdocs.cs.ualberta.ca/~nathanst/papers/scrubbing.pdf), [Scrubbing during learning (JAIR)](https://jair.org/index.php/jair/article/view/11029), [D\* Lite (AAAI 2002)](https://cse-robotics.engr.tamu.edu/dshell/cs625/aaai02b.pdf), [Yamauchi 1997 (dblp)](https://dblp.dagstuhl.de/rec/conf/cira/Yamauchi97.html), [de Chamisso thesis (dblp)](https://dblp.org/rec/phd/hal/Chamisso16).
