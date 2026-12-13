"""Publish the designed network: web/data/wasl_results.json and everything the page needs around it.

    python scripts/20_network_design.py designs 1 2 3 5 7.5 10   # search (slow): data/processed/designs/<account>_<B>.json
    python scripts/20_network_design.py old                      # the same budgets with the old site list (slow)
    python scripts/20_network_design.py publish [--worlds 50]     # score, compare, stress-test, write web/data

Rules: docs/DESIGN_RULES.md. Every published rider number comes from the full engine (wasl.demand.evaluate).
"""
import importlib.util, json, math, sys, time, warnings
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from wasl import design as D                                                   # noqa: E402
from wasl.business import OM_SHARE                                             # noqa: E402
from wasl.demand import assign_buildings, evaluate                            # noqa: E402
from wasl.graph import CostModel                                               # noqa: E402
from wasl.metrics import metric_ranges                                         # noqa: E402
from wasl.optimizer import Optimizer, OptimizerResult, cost_retention          # noqa: E402
from wasl.params import REAL_SCOOTER_WILLING, Params                           # noqa: E402

DATA, WEB, OUT = REPO / "data" / "processed", REPO / "web" / "data", REPO / "data" / "processed" / "designs"
OSM = REPO / "data" / "raw" / "narges.osm"
TIERS = (1_000_000, 2_000_000, 3_000_000, 5_000_000, 7_500_000, 10_000_000)
SUBMITTED = ["M-05", "ADA-02-1", "EV-01", "EV-03"]                             # the 5 December plan at EGP 5M
_GROUNDS = []
AM_SHARE = 0.57                                                                # morning share of a dock's daily riders


def GROUNDS():
    if not _GROUNDS:
        _GROUNDS.extend(D.private_grounds(OSM))
    return _GROUNDS


def load_run03():
    spec = importlib.util.spec_from_file_location("run03", REPO / "scripts" / "03_run_optimization.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def params(**kw):
    return Params(budget_tiers=TIERS, headline_budget=5_000_000, scooter_willing=REAL_SCOOTER_WILLING,
                  scooter_footways=False, robustness_top_k=10, **kw)


def world(p, spacing=50.0):
    run = load_run03()
    net, b, cands, st = run.load_inputs(DATA, p, False)
    cm, a = CostModel(net, p, []), assign_buildings(net, b, p)
    return run, net, b, cands, st, cm, a, D.FastWorld(cm, a, spacing_m=spacing, grounds=GROUNDS())


def designs(budgets, full):
    p = params()
    _, net, _, _, _, _, a, w = world(p)
    L = D.LineDesigner(w, D.DriveNet(OSM, net.xy[net.station], grounds=GROUNDS()))
    J = D.JointDesigner(w, L, vans=tuple(range(1, 7)) if max(budgets) > 4 else (1, 2, 3, 4), seeds=14, max_stops=6,
                        log=lambda *x: print("   ", *x, flush=True))
    OUT.mkdir(parents=True, exist_ok=True)
    for B in budgets:
        docks, lines, _ = J.design(B * 1e6, full=full, rounds=3)
        new = D.to_candidates(w, docks, lines, L, full=full, tag=f"{B:g}".replace(".", ""))
        e = evaluate(CostModel(net, p, new), a, [c["id"] for c in new])
        name = f"{'full' if full else 'operator'}_{B:g}.json"
        (OUT / name).write_text(json.dumps(dict(budget_egp=int(B * 1e6), full=full, riders=e.unlocked, candidates=new)))
        print(name, f"+{e.unlocked:.1f}", "docks", len(docks), "lines", [(x.vans, x.peak, len(x.stops)) for x in lines], flush=True)


def old_list(run, p, net, b, a, w, L, cands_raw):
    """The audited site list, with the two checks it never had: legal streets for vans, scooters on the bill."""
    cands = deepcopy(cands_raw)
    free = CostModel(net, p, [c for c in cands if c["category"] == "micromobility"])
    for c in cands:
        if c["category"] == "shuttle":
            hubs = [int(np.argmin(np.linalg.norm(net.xy[w.stops] - np.array(D._UTM.transform(*q)), axis=1)))
                    for q in c["hub_coords_wgs84"]]
            hubs = [h for h in dict.fromkeys(hubs) if h in L.pos]
            loops = [ln for s in range(L.ns) if (ln := L.line(hubs, s, 2, False)) is not None]
            ln = min(loops, key=lambda q: q.cycle_min)
            spec = D.to_candidates(w, [], [ln], L, full=True)[0]
            c.update(hub_coords_wgs84=spec["hub_coords_wgs84"], service=spec["service"], coords_wgs84=[])
            c.pop("connector_wgs84", None)
            c["legal_loop_km"], c["legal_cycle_min"] = round(ln.cycle_m / 1000, 1), round(ln.cycle_min, 1)
            if ln.cycle_min > 40:
                c.update(audit_pass=False, cost_egp=None)
                c["audit_evidence"] = (f"REJECTED 2026-12-14: on legal one-way streets this loop is {ln.cycle_m / 1000:.1f} km and "
                                       f"takes {ln.cycle_min:.0f} minutes. " + c.get("audit_evidence", ""))
        elif c["category"] == "micromobility" and c.get("audit_pass"):
            riders = evaluate(free, a, [c["id"]]).scooter_riders
            units = max(5, math.ceil(riders * AM_SHARE / D.TRIPS_PER_SCOOTER_PEAK))
            service = units * D.SCOOTER_EGP_YEAR
            c.update(units=units, first_year_service_egp=service, cost_egp=round(c["cost_egp"] + service))
    return cands


def old(draw=True):
    p = params()
    run, net, b, raw, st, _, a, w = world(p)
    L = D.LineDesigner(w, D.DriveNet(OSM, net.xy[net.station], grounds=GROUNDS()))
    cands = run.modular_candidates(old_list(run, p, net, b, a, w, L, raw), st)
    opt = Optimizer(CostModel(net, p, cands), a, cands, p)
    t0 = time.time()
    winners, _, _ = opt.search()
    out = dict(candidates=cands, best={}, naive={})
    for t in TIERS:
        for name, ids in (("best", winners[t]), ("naive", opt.naive(t))):
            out[name][str(t)] = dict(ids=opt.sorted(ids), cost_egp=opt.bundle_cost(ids), riders=opt.score(ids).unlocked)
        print(t, out["best"][str(t)], out["naive"][str(t)], f"{time.time() - t0:.0f}s", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "old_list.json").write_text(json.dumps(out))


class Fixed(Optimizer):
    """An optimizer whose picks are given: it only scores and reports."""
    plans = None

    def naive(self, budget):
        return self.plans["naive"][budget]


def publish(n_worlds=50):
    p, t0 = params(), time.time()
    run, net, b, raw, st, _, a, w = world(p)
    oldl = json.loads((OUT / "old_list.json").read_text())
    full = {t: json.loads((OUT / f"full_{t / 1e6:g}.json").read_text()) for t in TIERS}
    oper = {t: json.loads((OUT / f"operator_{t / 1e6:g}.json").read_text()) for t in TIERS
            if (OUT / f"operator_{t / 1e6:g}.json").exists()}
    for t in TIERS:                                                            # scripts/23_satellite_check.py, 2026-12-14
        for c in full[t]["candidates"]:
            c["satellite_checked"] = c["category"] == "shuttle"
            c["audit_evidence"] = (
                "Whole loop and every stop checked on Esri satellite images (2026-12-14): public streets, legal directions. "
                "Not checked on site: kerb space, turning room, step-free access." if c["category"] == "shuttle" else
                "Desk design from the network optimizer (2026-12-14). Position not settled and not checked on site.")
    cands = oldl["candidates"] + [c for t in TIERS for c in full[t]["candidates"]]
    extra = [dict(c, id="OP-" + c["id"]) for t in oper for c in oper[t]["candidates"]]
    model = CostModel(net, p, cands + extra)
    if model.snap_failures:
        sys.exit(f"snap failures: {model.snap_failures}")
    opt = Fixed(model, a, cands + extra, p)
    win = {t: frozenset(c["id"] for c in full[t]["candidates"]) for t in TIERS}
    best_old = {t: frozenset(oldl["best"][str(t)]["ids"]) for t in TIERS}
    opt.plans = dict(naive={t: frozenset(oldl["naive"][str(t)]["ids"]) for t in TIERS})
    base = opt.score(())
    budgets = [opt.tier(t, win[t]) for t in TIERS]
    print("scored", f"{time.time() - t0:.0f}s", flush=True)

    # ---- the same plans in worlds where every behaviour number is up to 25% off
    plans = {t: dict(new=win[t], naive=opt.plans["naive"][t], best_old=best_old[t],
                     **({"operator": frozenset("OP-" + c["id"] for c in oper[t]["candidates"])} if t in oper else {})) for t in TIERS}
    rng, worlds = np.random.default_rng(0), {t: {k: [] for k in plans[t]} for t in TIERS}
    used = sorted({i for t in TIERS for s in plans[t].values() for i in s})
    keep = [c for c in cands + extra if c["id"] in used]
    for k in range(n_worlds):
        pd = p.perturbed(rng)
        m, ad = CostModel(net, pd, keep), assign_buildings(net, b, pd)
        seen = {}
        for t in TIERS:
            for name, ids in plans[t].items():
                if ids not in seen:
                    seen[ids] = evaluate(m, ad, sorted(ids)).unlocked
                worlds[t][name].append(round(seen[ids], 1))
        if k % 10 == 9:
            print("world", k + 1, f"{time.time() - t0:.0f}s", flush=True)
    stress = {}
    for t in TIERS:
        new = np.array(worlds[t]["new"])
        stress[str(t)] = dict(
            **{f"{n}_p5": round(float(np.percentile(v, 5)), 1) for n, v in worlds[t].items()},
            **{f"{n}_p50": round(float(np.percentile(v, 50)), 1) for n, v in worlds[t].items()},
            **{f"{n}_p95": round(float(np.percentile(v, 95)), 1) for n, v in worlds[t].items()},
            beats_naive_pct=round(100 * float(np.mean(new > np.array(worlds[t]["naive"]))), 1),
            beats_best_old_pct=round(100 * float(np.mean(new > np.array(worlds[t]["best_old"]))), 1), draws=worlds[t])

    # ---- who would ride a scooter, what a scooter costs
    willing = []
    for share in (0.18, 0.35, 0.60):
        m = CostModel(net, replace(p, scooter_willing=share), keep)
        willing.append(dict(share=share, plans={str(t): {n: round(evaluate(m, a, sorted(s)).unlocked, 1) for n, s in plans[t].items()}
                                                for t in (2_000_000, 5_000_000)}))

    # ---- how the headline number changed: the submitted plan, checked step by step
    sub_old = [c for c in raw if c["id"] in ("M-05", "EV-01", "EV-03", "ADA-02")]
    modular = run.modular_candidates(sub_old, st)
    audited = evaluate(CostModel(net, p, modular), a, SUBMITTED).unlocked
    legal = [dict(c, audit_pass=True, cost_egp=c.get("cost_egp") or 1) for c in cands if c["id"] in SUBMITTED]
    history = dict(submitted=818.9, seats_and_waiting=round(audited, 1),
                   legal_streets=round(evaluate(CostModel(net, p, legal), a, SUBMITTED).unlocked, 1),
                   best_old_list=round(opt.score(best_old[5_000_000]).unlocked, 1),
                   redesigned=round(opt.score(win[5_000_000]).unlocked, 1),
                   loops=[dict(id=c["id"], legal_loop_km=c["legal_loop_km"], legal_cycle_min=c["legal_cycle_min"])
                          for c in cands if c["id"] in SUBMITTED and "legal_loop_km" in c])
    old_loops = [dict(id=c["id"], path=c["service"]["path"], stops=c["hub_coords_wgs84"], loop_km=c["legal_loop_km"],
                      cycle_min=c["legal_cycle_min"], vans=2) for c in cands if c["id"] in SUBMITTED and "legal_loop_km" in c]
    print("history", history, flush=True)

    # ---- the pilot: the best line per pound of the EGP 2M plan, on its own (a first, smaller version of the loop)
    head = [c for c in full[2_000_000]["candidates"] if c["category"] == "shuttle"]
    alone = {c["id"]: opt.score([c["id"]]) for c in head}
    best = max(head, key=lambda c: alone[c["id"]].unlocked / c["cost_egp"])
    s = alone[best["id"]]
    pilot = dict(id=best["id"], name="Loop " + "ABCDEFG"[[c["id"] for c in head].index(best["id"])], title=best["title"],
                 vans=best["service"]["vans"], peak_only=best["service"]["peak_only"], stops=best["n_stops"], loop_km=round(best["length_m"] / 1000, 1),
                 every_min=round(model.services[best["id"]].cycle_min / best["service"]["vans"], 1),
                 build_egp=best["cost_egp"] - best["first_year_service_egp"], running_egp_year=best["first_year_service_egp"],
                 three_months_egp=round(best["cost_egp"] - 0.75 * best["first_year_service_egp"]),
                 riders=round(s.unlocked, 1), go_riders=math.ceil(s.unlocked / 2), months=3,
                 fares_egp_year=round(s.unlocked * p.metrics["trips_per_rider_per_day"] * p.metrics["fare_egp_per_trip"] * p.metrics["working_days_per_year"]),
                 access_15m_pct={k: round(v, 1) for k, v in s.access_15m_pct.items()}, site_checked=False)
    print("pilot", pilot, flush=True)

    # ---- one record per tier for the page
    detail = {}
    for t in TIERS:
        e = evaluate(model, a, sorted(win[t]))
        mine = [c for c in full[t]["candidates"]]
        service = sum(c.get("first_year_service_egp", 0) for c in mine)
        capital = sum(c["cost_egp"] for c in mine) - service
        upkeep = sum((c["cost_egp"] - c.get("first_year_service_egp", 0)) * OM_SHARE.get(c["category"], .03) for c in mine)
        fares = e.unlocked * p.metrics["trips_per_rider_per_day"] * p.metrics["fare_egp_per_trip"] * p.metrics["working_days_per_year"]
        trips = e.unlocked * p.metrics["trips_per_rider_per_day"] * p.metrics["working_days_per_year"]
        yearly = service + upkeep
        detail[str(t)] = dict(
            lines=[dict(id=c["id"], title=c["title"], vans=c["service"]["vans"], peak_only=c["service"]["peak_only"],
                        stops=c["hub_coords_wgs84"], path=c["service"]["path"], loop_km=round(c["length_m"] / 1000, 2),
                        cycle_min=round(model.services[c["id"]].cycle_min, 1),
                        every_min=round(model.services[c["id"]].cycle_min / c["service"]["vans"], 1),
                        wait_min=round(model.services[c["id"]].wait_min, 1),
                        stop_minutes=[round(x, 1) for x in model.services[c["id"]].minutes],
                        seats_per_hour=round(model.services[c["id"]].seats_per_hour, 1),
                        loads=e.shuttle_loads.get(c["id"]), cost_egp=c["cost_egp"],
                        service_egp=c["first_year_service_egp"]) for c in mine if c["category"] == "shuttle"],
            lines_only_riders=round(opt.score([c["id"] for c in mine if c["category"] == "shuttle"]).unlocked, 1),
            docks=sum(c["category"] == "micromobility" for c in mine), scooters=sum(c.get("units", 0) for c in mine),
            lane_m=sum(c["length_m"] for c in mine if c["category"] == "lane"),
            capital_egp=round(capital), running_egp_year=round(yearly), fares_egp_year=round(fares),
            fares_cover_pct=round(100 * fares / yearly, 1) if yearly else None,
            egp_per_new_trip=round((yearly + capital / 10) / trips, 2) if trips else None,
            riders_by_time={k: round(v - opt_base, 1) for (k, v), opt_base in
                            zip(e.riders_by_time.items(), evaluate(model, a).riders_by_time.values())},
            best_old=dict(ids=oldl["best"][str(t)]["ids"], riders=round(opt.score(best_old[t]).unlocked, 1),
                          cost_egp=round(oldl["best"][str(t)]["cost_egp"])),
            operator=(dict(riders=round(opt.score(plans[t]["operator"]).unlocked, 1), docks=sum(c["category"] == "micromobility" for c in oper[t]["candidates"]),
                           scooters=sum(c.get("units", 0) for c in oper[t]["candidates"]),
                           lane_m=sum(c["length_m"] for c in oper[t]["candidates"] if c["category"] == "lane"),
                           lines=sum(c["category"] == "shuttle" for c in oper[t]["candidates"]),
                           cost_egp=sum(c["cost_egp"] for c in oper[t]["candidates"]),
                           access_15m_pct={k: round(v, 1) for k, v in opt.score(plans[t]["operator"]).access_15m_pct.items()})
                      if t in oper else None))

    result = OptimizerResult(
        search_path="network_design", n_feasible=None, n_evaluated=len(opt.cache),
        assumptions=dict(gamma_eq=p.gamma_eq, gamma_safe=p.gamma_safe, note="assumed weights, not measured"),
        baseline=dict(riders=base.riders, access_15m_pct=base.access_15m_pct, jaywalk_exposure=base.exposure,
                      jaywalks_per_trip=base.jaywalks_per_trip),
        corridor_ranking=[], budgets=budgets, synergy_trio=opt.synergy_trio(win),
        robustness=dict(
            demand_retention=dict(n_draws=n_worlds, perturbation="every behaviour number +-25%, plans and costs fixed",
                                  tiers={t: dict(exact_retention_pct=0.0, mean_jaccard=0.0, wasl_ge_naive_pct=stress[str(t)]["beats_naive_pct"])
                                         for t in TIERS}),
            cost_retention=cost_retention(opt, win, 200, 0)),
        gamma_sensitivity={}, winners=win)
    out = run.build_results(result, p, st, b, cands, False, time.time() - t0, 1000, 0, [], [], run.shade_summary(net, p))
    out["meta"].update(scenario="monorail", modular=True, account="everything on the bill")
    out["assumptions"].update(
        scooter_running=dict(value=D.SCOOTER_EGP_YEAR, source="ASSUMED EGP a year per scooter: EGP 30k over 3 years plus charging, repairs and rebalancing"),
        scooter_turns=dict(value=D.TRIPS_PER_SCOOTER_PEAK, source="ASSUMED inbound trips per scooter in the 2-hour morning peak"),
        van_running=dict(value=D.VAN_EGP_YEAR, source="Team estimate: EGP 1.3M a year for two leased 8-seat EV vans with two driver shifts"),
        van_running_peak=dict(value=D.VAN_PEAK_EGP_YEAR, source="Same estimate with one driver shift and half the energy"),
        van_routes=dict(value="OpenStreetMap one-way streets", source="Loops follow legal directions; turning space and kerb access need a site check"))
    out["design"] = dict(tiers=detail, stress=stress, willing=willing, history=history, old_loops=old_loops, pilot=pilot,
                         rules="docs/DESIGN_RULES.md", n_worlds=n_worlds)
    stamp = out["meta"]["generated_at"]

    class Search:
        winners = win
    run.write_showcase_layers(net, b, cands, p, st, {"monorail": Search}, WEB, stamp)
    run.write_map_layers(net, p, WEB / "streets.geojson", DATA)
    (WEB / "wasl_results.json").write_text(json.dumps(out, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print("published", f"{time.time() - t0:.0f}s")
    for t in budgets:
        d = detail[str(int(t.budget_egp))]
        print(f"EGP {t.budget_egp / 1e6:g}M +{t.wasl_unlocked_riders:.0f} (one at a time +{t.naive_unlocked_riders:.0f}, best old list +{d['best_old']['riders']:.0f}) "
              f"cost {t.wasl_cost_egp:,.0f} lines {[(x['vans'], x['every_min']) for x in d['lines']]} docks {d['docks']} fares cover {d['fares_cover_pct']}% "
              f"EGP/new trip {d['egp_per_new_trip']} beats {stress[str(int(t.budget_egp))]['beats_naive_pct']}% access {t.access_15m_pct}")


if __name__ == "__main__":
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "designs":
        is_full = "--operator" not in rest
        designs([float(x) for x in rest if not x.startswith("--")], is_full)
    elif cmd == "old":
        old()
    else:
        publish(int(rest[rest.index("--worlds") + 1]) if "--worlds" in rest else 50)
