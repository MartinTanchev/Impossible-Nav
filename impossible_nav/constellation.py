"""Physics-based LEO contact plans for the DTN testbed.

Circular Walker-delta orbits (two-body, no J2), rotating Earth, 60 s slots.
Two scenarios:

ring_road  No inter-satellite links: satellites carry bundles between ground
           stations (store-carry-forward). A ground-satellite contact exists
           when the satellite is above the station's elevation mask. The plan
           uses a conservative mask (planned_mask); links actually close at
           actual_mask = 5 deg. Unplanned contacts = the low-elevation margins of
           every pass plus whole low passes the plan does not list.

isl        Intra-plane neighbour ISLs always on (planned). Cross-plane ISLs are
           planned when range < planned_range_km; they actually work up to
           actual_range_km, so longer-range cross-plane contacts are unplanned.
           Ground contacts at 10 deg, fully planned.

"Physical hops" = hop distance in the graph of every node pair that ever has a
contact (planned or not), i.e. what a router can know from link physics without
the schedule. Every contact spans one physical hop, so physical hops are a lower
bound on delivery delay in slots: h_phys is admissible.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from .dtn import ContactPlan

MU = 398600.4418  # km^3/s^2
RE = 6371.0  # km
OMEGA_E = 7.2921159e-5  # rad/s

GROUND_STATIONS = [  # (name, lat, lon) in degrees
    ("Svalbard-ish", 60.0, 15.0), ("Fairbanks-ish", 58.0, -147.0), ("Wallops", 37.9, -75.5),
    ("Kourou", 5.2, -52.8), ("Santiago", -33.4, -70.7), ("Hartebeesthoek", -25.9, 27.7),
    ("Malindi", -3.0, 40.2), ("Bangalore", 13.0, 77.5), ("Perth", -31.8, 115.9),
    ("Tokyo", 35.7, 139.7), ("Hawaii", 21.3, -157.9), ("Skopje", 42.0, 21.4),
]


def walker(total: int, planes: int, phasing: int, alt_km: float, inc_deg: float, times: np.ndarray):
    """ECI positions (T, total, 3) for a Walker-delta constellation."""
    a = RE + alt_km
    n = math.sqrt(MU / a ** 3)
    per = total // planes
    inc = math.radians(inc_deg)
    pos = np.zeros((len(times), total, 3))
    plane_of = np.zeros(total, dtype=int)
    for j in range(planes):
        raan = 2 * math.pi * j / planes
        for k in range(per):
            s = j * per + k
            plane_of[s] = j
            u = 2 * math.pi * k / per + 2 * math.pi * phasing * j / total + n * times
            cu, su = np.cos(u), np.sin(u)
            pos[:, s, 0] = a * (math.cos(raan) * cu - math.sin(raan) * su * math.cos(inc))
            pos[:, s, 1] = a * (math.sin(raan) * cu + math.cos(raan) * su * math.cos(inc))
            pos[:, s, 2] = a * su * math.sin(inc)
    return pos, plane_of, per


def ground(times: np.ndarray, stations=GROUND_STATIONS):
    g = np.zeros((len(times), len(stations), 3))
    for i, (_, lat, lon) in enumerate(stations):
        la, lo = math.radians(lat), math.radians(lon)
        th = lo + OMEGA_E * times
        g[:, i, 0] = RE * math.cos(la) * np.cos(th)
        g[:, i, 1] = RE * math.cos(la) * np.sin(th)
        g[:, i, 2] = RE * math.sin(la)
    return g


def elevation(sat: np.ndarray, gs: np.ndarray) -> np.ndarray:
    """Elevation (deg) of every satellite from every station: (T, n_gs, n_sat)."""
    d = sat[:, None, :, :] - gs[:, :, None, :]
    up = gs / np.linalg.norm(gs, axis=-1, keepdims=True)
    s = np.einsum("tgsk,tgk->tgs", d, up) / np.linalg.norm(d, axis=-1)
    return np.degrees(np.arcsin(np.clip(s, -1, 1)))


def _hops_from_pairs(n, pairs):
    adj = [set() for _ in range(n)]
    for u, v in pairs:
        adj[u].add(v)
        adj[v].add(u)
    out = np.full((n, n), -1)
    for s in range(n):
        out[s, s] = 0
        q = deque([s])
        while q:
            c = q.popleft()
            for x in adj[c]:
                if out[s, x] < 0:
                    out[s, x] = out[s, c] + 1
                    q.append(x)
    return out


def build(scenario: str, knob: float, hours: float = 12.0, dt: float = 60.0, n_gs: int = 10):
    """Returns (ContactPlan, info). Node ids: ground stations 0..n_gs-1, then satellites.
    knob = planned elevation mask (deg) for ring_road, actual ISL range (km) for isl."""
    times = np.arange(0, hours * 3600, dt)
    T = len(times)
    gs_list = GROUND_STATIONS[:n_gs]
    if scenario == "ring_road":
        sat, plane_of, per = walker(16, 4, 1, 600, 60, times)
        planned_mask, actual_mask = knob, 5.0
    elif scenario == "isl":
        sat, plane_of, per = walker(40, 5, 1, 550, 53, times)
        planned_mask = actual_mask = 10.0
    else:
        raise ValueError(scenario)
    ns = sat.shape[1]
    n = n_gs + ns
    gpos = ground(times, gs_list)
    el = elevation(sat, gpos)  # (T, gs, sat)
    planned = [[] for _ in range(T)]
    unplanned = [[] for _ in range(T)]
    for t in range(T):
        for g_, s_ in zip(*np.nonzero(el[t] >= actual_mask)):
            u, v = int(g_), int(n_gs + s_)
            dst = planned if el[t, g_, s_] >= planned_mask else unplanned
            dst[t] += [(u, v), (v, u)]
    if scenario == "isl":
        planned_range, actual_range = 3000.0, knob
        for t in range(T):
            p = sat[t]
            dist = np.linalg.norm(p[:, None] - p[None], axis=-1)
            for a_ in range(ns):
                # intra-plane neighbours (ring)
                j, k = divmod(a_, per)
                b_ = j * per + (k + 1) % per
                planned[t] += [(n_gs + a_, n_gs + b_), (n_gs + b_, n_gs + a_)]
                for c_ in range(a_ + 1, ns):
                    if plane_of[c_] == plane_of[a_]:
                        continue
                    if dist[a_, c_] < planned_range:
                        planned[t] += [(n_gs + a_, n_gs + c_), (n_gs + c_, n_gs + a_)]
                    elif dist[a_, c_] < actual_range:
                        unplanned[t] += [(n_gs + a_, n_gs + c_), (n_gs + c_, n_gs + a_)]
    pairs = {(min(u, v), max(u, v)) for slot in planned + unplanned for u, v in slot}
    hops = _hops_from_pairs(n, pairs)
    plan = ContactPlan(n, T, sorted(pairs), hops, planned, unplanned)
    info = dict(scenario=scenario, knob=knob, nodes=n, ground=n_gs, sats=ns, slots=T,
                planned_contact_slots=sum(len(x) for x in planned),
                unplanned_contact_slots=sum(len(x) for x in unplanned))
    info["unplanned_ratio"] = info["unplanned_contact_slots"] / info["planned_contact_slots"]
    return plan, info
