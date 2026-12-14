"""Paired, finite-window shuttle replays. All times in minutes.

Riders board FIFO within each stop and stay aboard to the station. There
is no abandonment, immediate check-ins except in the delay scenario,
no added vans, and no change in diversion or willingness to travel.
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from math import isfinite
from statistics import fmean

import numpy as np


@dataclass(frozen=True)
class Dispatch:
    cap: int = 0       # maximum seats held on any leg
    age: float = 0.0   # minimum minutes already waiting at a later stop


@dataclass(frozen=True)
class Trial:
    arrivals: tuple     # per stop, sorted minutes since window opened
    visits: tuple       # chronological (time, run index, stop index)
    horizon: float
    headway: float
    offsets: tuple
    reporting_delay: float = 0.


def timetable(cycle, vans, offsets, horizon, phase):
    """Include vans already circulating when the observation window opens."""
    if not (cycle > 0 and vans >= 1 and horizon > 0 and 0 <= phase < 1
            and offsets and offsets[0] == 0 and offsets[-1] < cycle
            and all(a < b for a, b in zip(offsets, offsets[1:]))):
        raise ValueError("invalid shuttle schedule")
    gap = cycle / vans
    return tuple(sorted((t, k, j)
                        for k in range(-vans, int(horizon / gap) + 1)
                        for j, dt in enumerate(offsets)
                        if 0 <= (t := (k + phase) * gap + dt) <= horizon))


def irregular(cycle, vans, offsets, horizon, phase, rng):
    """Each van starts on an even schedule one lap before the observation.

    Every subsequent run starts on completion of that vehicle's last loop.
    Scale each lap by a uniform 0.8–1.2, preserving mean lap time, allowing
    bunching. The controller still expects the published timetable.
    """
    visits = []
    for vehicle in range(vans):
        t = (vehicle + phase) * cycle / vans - cycle
        run = vehicle - vans
        while t <= horizon:
            factor = rng.uniform(.8, 1.2)
            for i, dt in enumerate(offsets):
                when = t + factor * dt
                if 0 <= when <= horizon:
                    visits.append((when, run, i))
            run += vans
            t += factor * cycle
    return tuple(sorted(visits))


def sample(line, minutes, rng, scenario):
    """Same rider draws and vehicle phase for every policy within a trial."""
    if scenario not in {"scheduled", "pulse", "outage", "traffic", "irregular", "delay"}:
        raise ValueError("unknown scenario")
    cycle = line["cycle"]
    vans = line["vans"] - int(scenario == "outage")
    scale = 1.2 if scenario == "traffic" else 1.
    phase = rng.random()
    arrivals = []
    for mean in line["requests"]["08:00"]:
        if mean < 0 or not isfinite(mean):
            raise ValueError("invalid demand")
        u = rng.random(rng.poisson(mean))
        if scenario == "pulse":
            # Half of all requests in the middle quarter, same expected total.
            u = np.interp(u, [0, .25, .75, 1], [0, .375, .625, 1])
        arrivals.append(tuple(np.sort(u * minutes).tolist()))
    offsets = [scale * x for x in line["offsets"]]
    visits = timetable(cycle * scale, vans, offsets, minutes, phase)
    if scenario == "irregular":
        visits = irregular(cycle, vans, offsets, minutes, phase, rng)
    return Trial(tuple(arrivals), visits, minutes, cycle * scale / vans, tuple(offsets),
                 2. if scenario == "delay" else 0.)


def replay(trial, seats, policy, limit=10., *, waits=None):
    """Return [eligible, late, total requests, boarded] by stop.

    Only observe waits for riders with at least 'limit' minutes of follow-up.
    Include riders still in the queue, avoiding survivor bias. Exact ties board
    on time. Eligible is defined solely by arrival, before policy is applied.
    """
    if not (seats > 0 and 0 <= policy.cap <= seats and policy.age >= 0
            and 0 < limit < trial.horizon):
        raise ValueError("invalid seat rule or follow-up")
    offsets = trial.offsets
    n = len(trial.arrivals)
    boarded = [0] * n
    on_time = [0] * n
    eligible = [bisect_right(a, trial.horizon - limit) for a in trial.arrivals]
    remaining = {}
    for t, run, i in trial.visits:
        a = trial.arrivals[i]
        left = remaining.get(run, seats)
        ready = bisect_right(a, t, lo=boarded[i]) - boarded[i]
        if not left or not ready:
            continue
        # A hold expires at the next stop. Reassess against live queues.
        # Only protect stops reached before a following van's headway.
        # More distant queues will have another van reach them first.
        hold = 0
        if policy.cap and ready > left - policy.cap:
            for j in range(i + 1, n):
                if offsets[j] - offsets[i] >= trial.headway:
                    break
                cutoff = t - max(policy.age, trial.reporting_delay)
                waiting = bisect_right(trial.arrivals[j], cutoff, lo=boarded[j]) - boarded[j]
                hold = min(left, policy.cap, hold + waiting)
                if hold >= min(left, policy.cap):
                    break
        if hold:
            # Don't intentionally displace someone whose next scheduled
            # opportunity exceeds the target or falls outside service.
            next_visit = t + trial.headway
            urgent = (ready if next_visit > trial.horizon else
                      bisect_left(a, next_visit - limit, lo=boarded[i]) - boarded[i])
            hold = min(hold, max(0, left - urgent))
        count = min(ready, left - hold)
        last = boarded[i] + count
        for k in range(boarded[i], min(last, eligible[i])):
            on_time[i] += t - a[k] <= limit
        if waits is not None:
            waits.extend(t - a[k] for k in range(boarded[i], last))
        remaining[run] = left - count
        boarded[i] = last
    if waits is not None:
        for i, a in enumerate(trial.arrivals):
            waits.extend(trial.horizon - x for x in a[boarded[i]:])
    return np.array([(eligible[i], eligible[i] - on_time[i], len(a), boarded[i])
                     for i, a in enumerate(trial.arrivals)], dtype=int)


def rates(totals):
    eligible, late, requested, boarded = totals.T
    stops = np.divide(100 * late, eligible, out=np.zeros(len(late)), where=eligible > 0)
    return dict(requested=int(requested.sum()), boarded=int(boarded.sum()),
                eligible=int(eligible.sum()), late=int(late.sum()),
                over10_pct=float(100 * late.sum() / max(1, eligible.sum())),
                worst_pct=float(stops.max()), stops_pct=stops.tolist())


def choose(training, seats):
    """Minimize the worst stop's late fraction, subject to service floors."""
    candidates = [Dispatch()] + [Dispatch(k, age) for k in range(1, seats)
                                  for age in (0, 2, 4, 6)]
    best = None
    baseline = {}
    for rule in candidates:
        scores = []
        for case, trials in training.items():
            s = rates(sum(replay(t, seats, rule) for t in trials))
            if rule.cap == 0:
                baseline[case] = s
            base = baseline[case]
            if (s["boarded"] < base["boarded"] - .5 * len(trials)
                    or s["over10_pct"] > base["over10_pct"] + .5):
                break
            scores.append(s)
        else:
            rank = (fmean(s["worst_pct"] for s in scores),
                    fmean(s["over10_pct"] for s in scores), rule.cap, rule.age)
            if best is None or rank < best[0]:
                best = rank, rule
    return best[1]


def assess(trials, seats, rule):
    results = []
    for policy in (Dispatch(), rule):
        waits = []
        runs = np.stack([replay(t, seats, policy, waits=waits) for t in trials])
        summary = rates(runs.sum(axis=0))
        summary["observed_wait_mean"] = fmean(waits) if waits else None
        summary["observed_wait_p95"] = float(np.percentile(waits, 95)) if waits else None
        summary["boarded_mean"] = summary["boarded"] / len(runs)
        summary["waiting_mean"] = (summary["requested"] - summary["boarded"]) / len(runs)
        summary["stop_counts"] = runs.sum(axis=0).tolist()
        results.append((summary, runs[:, :, 1].sum(axis=1)))
    (base, x), (test, y) = results
    return dict(ordinary=base, protected=test, fewer_late_mean=fmean(x-y),
                fewer_late_day_pct=100 * float((x > y).mean()),
                more_late_day_pct=100 * float((x < y).mean()),
                fewer_late_p05_p95=np.percentile(x-y, [5, 95]).tolist())


def experiment(line, seats, minutes, train=150, test=500, seed=4217):
    if len(line["offsets"]) != len(line["requests"]["08:00"]) or min(train, test) <= 0:
        raise ValueError("invalid replay dimensions")
    training = {}
    for scenario in ("scheduled", "pulse", "traffic", "outage"):
        if scenario == "outage" and line["vans"] < 2:
            continue
        rng = np.random.default_rng(seed)
        training[scenario] = [sample(line, minutes, rng, scenario) for _ in range(train)]
    rule = choose(training, seats)
    cases = {}
    # Deliberately keep the final two failure modes out of policy selection.
    for scenario in (*training, "irregular", "delay"):
        rng = np.random.default_rng(seed + 1)
        trials = [sample(line, minutes, rng, scenario) for _ in range(test)]
        cases[scenario] = assess(trials, seats, rule)
    return dict(cap=rule.cap, age=rule.age, scenarios=cases)
