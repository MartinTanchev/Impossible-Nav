"""CCSDS DTN Reference Scenarios (esa/ccsds-dtn-reference-scenarios, CC-BY-4.0).

Each scenario provides, per directed link, three contact lists:
  visibility       physically possible contacts (flight dynamics)
  planned          the contact plan (a subset of visibility: shared ground stations,
                   mission constraints); what Bundle Protocol routes on
  actual           planned contacts after the scenario's error model: lost,
                   shortened (late start / early end) or split by burst errors

Routing model: single small bundle, no data-volume limits (as in volume-free
CGR). A contact (u, v, start, end, delay) can carry the bundle if it departs
u at some time dep with start <= dep <= end; it arrives at v at dep + delay.
Contact-end -1 means "until the end of the scenario" (terrestrial links).

Impossible-space reading: the plan is the map, the actual contacts are the world.
Missed contacts are doors that do not open (routes only get longer, so the plan
heuristic stays admissible); visible but unplanned passes are shortcut doors the
map does not show (the plan heuristic overestimates there).
Oracle: earliest arrival on the actual (or visibility) contacts.
"""

from __future__ import annotations

import csv
import heapq
import json
from dataclasses import dataclass
from pathlib import Path

INF = float("inf")


@dataclass(frozen=True)
class Contact:
    src: str
    dst: str
    start: float
    end: float
    delay: float


def load_contacts(path: Path, horizon: float) -> list[Contact]:
    out = []
    with open(path, newline="") as f:
        rows = csv.reader(f)
        next(rows)  # header
        for r in rows:
            if len(r) < 6 or not r[0].strip():
                continue
            end = float(r[3])
            out.append(Contact(r[0].strip(), r[1].strip(), float(r[2]), horizon if end < 0 else end, float(r[5])))
    return out


@dataclass
class Scenario:
    name: str
    nodes: list[str]
    node_ids: dict[str, str]  # label -> ipn node number (as string)
    horizon: float
    visibility: list[Contact]
    planned: list[Contact]
    actual: list[Contact]
    flows: list[tuple[str, str, str]]  # (src label, dst label, info)


def load_scenario(folder: Path, horizon: float = 30 * 86400.0) -> Scenario:
    nodes = json.loads((folder / "nodes.json").read_text())
    labels = [n["node_label"] for n in nodes]
    num = {n["node_label"]: n["node_id"].split(":")[1].split(".")[0] for n in nodes}
    by_num = {v: k for k, v in num.items()}
    flows = []
    for t in json.loads((folder / "traffic.json").read_text()):
        s = by_num.get(t["src"].split(":")[1].split(".")[0])
        d = by_num.get(t["dst"].split(":")[1].split(".")[0])
        if s and d and s != d and (s, d) not in [(a, b) for a, b, _ in flows]:
            flows.append((s, d, t.get("info", "")))
    vis = load_contacts(folder / "visibility.csv", horizon)
    pla = load_contacts(folder / "planned_contacts.csv", horizon)
    act = load_contacts(folder / "actual_contacts.csv", horizon)
    return Scenario(folder.parent.name, labels, num, horizon, vis, pla, act, flows)


def by_source(contacts):
    idx: dict[str, list[Contact]] = {}
    for c in contacts:
        idx.setdefault(c.src, []).append(c)
    for v in idx.values():
        v.sort(key=lambda c: c.start)
    return idx


def earliest_arrival(index, src, t0, dst, excluded=frozenset(), want_route=False):
    """Time-dependent Dijkstra over nodes (FIFO). Returns arrival time at dst
    (INF if unreachable) and, optionally, the list of contacts used."""
    arr = {src: t0}
    via: dict[str, tuple[str, Contact]] = {}
    heap = [(t0, src)]
    done = set()
    while heap:
        t, u = heapq.heappop(heap)
        if u in done:
            continue
        done.add(u)
        if u == dst:
            break
        for c in index.get(u, ()):
            if c.end < t or c in excluded:
                continue
            dep = max(t, c.start)
            a = dep + c.delay
            if a < arr.get(c.dst, INF):
                arr[c.dst] = a
                via[c.dst] = (u, c)
                heapq.heappush(heap, (a, c.dst))
    at = arr.get(dst, INF)
    if not want_route:
        return at
    if at == INF:
        return at, None
    route, v = [], dst
    while v != src:
        u, c = via[v]
        route.append(c)
        v = u
    return at, route[::-1]


def td_astar(index, src, t0, dst, h):
    """Time-dependent A* over nodes with reopening. h(node, t) is a heuristic on the
    remaining delay. Returns (arrival, pops)."""
    tie = 0
    arr = {src: t0}
    heap = [(t0 + h(src, t0), 0, t0, src)]
    pops = 0
    while heap:
        _, _, t, u = heapq.heappop(heap)
        if t != arr.get(u):
            continue
        pops += 1
        if u == dst:
            return t, pops
        for c in index.get(u, ()):
            if c.end < t:
                continue
            a = max(t, c.start) + c.delay
            if a < arr.get(c.dst, INF):
                arr[c.dst] = a
                tie += 1
                heapq.heappush(heap, (a + h(c.dst, a), tie, a, c.dst))
    return INF, pops


def prepare(scn: Scenario):
    scn._plan_idx = by_source(scn.planned)
    scn._act_idx = by_source(scn.actual)
    scn._vis_idx = by_source(scn.visibility)
    return scn


def containment(inner: list[Contact], outer: list[Contact], tol=1e-6):
    """Share of `inner` contact-time covered by `outer` contacts on the same link."""
    by_link: dict[tuple[str, str], list[Contact]] = {}
    for c in outer:
        by_link.setdefault((c.src, c.dst), []).append(c)
    total = covered = 0.0
    uncovered = []
    for c in inner:
        dur = c.end - c.start
        total += dur
        cov = 0.0
        for o in by_link.get((c.src, c.dst), ()):
            lo, hi = max(c.start, o.start), min(c.end, o.end)
            if hi > lo:
                cov += hi - lo
        cov = min(cov, dur)
        covered += cov
        if dur - cov > tol:
            uncovered.append((c, dur - cov))
    return (covered / total if total else 1.0), uncovered
