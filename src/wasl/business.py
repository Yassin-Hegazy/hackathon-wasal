"""The business case: what each fix really costs in Cairo, who pays, and what society gets back.

metrics.py answers "how fast does the monorail's fare money repay the bundle". This module adds what a funder
asks next:

1. A bottom-up cost for each fix from a bill of quantities x UNIT_COSTS, with low / base / high unit prices:
   the site's own measured bill when it has one (real Narges sites), else the generic recipe for its type. Every unit price says where it comes from; the ones that are planning estimates say so. The
   recipe cost is compared with the candidate's cost_egp, so an under-priced site shows up before a judge
   finds it.
2. A 10-year cost-benefit analysis per bundle, two views. Operator: fare money from the new riders (gross; the
   monorail runs well under capacity, so an extra rider costs it almost nothing). Society: car running costs
   avoided by riders who leave their cars, plus the fares of the other new riders (what the trip is worth to them,
   at least), plus CO2 at a social cost of carbon; a car switcher's fare is a transfer and is not counted twice.
   Both minus the capital cost and yearly upkeep. NPV, benefit-cost ratio and discounted payback, at a real
   discount rate.
3. Road safety as a break-even, not a claim: how many deaths (or serious injuries) the bundle would have to
   prevent per year to pay for itself on safety alone, valued with iRAP's rule of thumb (value of a statistical
   life = 70 x GDP per capita). The model counts jaywalking exposure, not crashes, so it can't say more.
4. Who pays for which fix (B2B buyers), from the fix's category.

All money in EGP at 2026 prices. Plain numbers; no routing.
"""

import math
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from pyproj import Transformer

# --- Facts with a source --------------------------------------------------------------------------------------------
FACTS = {
    "egp_per_usd": dict(value=54.5, source="Arab Finance / NBE quotes, Nov 2026: USD 53.4-55.0 (Ahram: record 56.3 on "
                                           "27 Oct 2026)"),
    "fuel_92_egp_per_l": dict(value=22.25, source="Ministry of Petroleum price, frozen to Dec 2026 (Ahram Online, "
                                                  "Rio Times 7 Nov 2026)"),
    "car_l_per_100km": dict(value=8.0, source="ASSUMED: typical Cairo compact sedan in urban traffic"),
    "car_nonfuel_share": dict(value=0.5, source="ASSUMED: tyres, oil, maintenance add ~50% on top of fuel per km"),
    "gdp_per_capita_usd": dict(value=3086.0, source="World Bank via theglobaleconomy.com, 2025 (USD 3,339 in 2024)"),
    "vsl_gdp_multiple": dict(value=70.0, source="iRAP crash-costing rule of thumb: VSL = 70 x GDP per capita "
                                                "(60-80 for sensitivity)"),
    "serious_injury_vsl_share": dict(value=0.25, source="iRAP rule of thumb: a serious injury costs ~25% of a VSL"),
    "social_cost_co2_usd_t": dict(value=51.0, source="US Interagency Working Group interim SCC, 2021 (conservative; "
                                                     "World Bank shadow price 2026 is higher)"),
    "monorail_capex_usd": dict(value=4.5e9, source="Reported cost of East + West Nile monorails (Al-Monitor / Malay "
                                                   "Mail, May 2026; Al Jazeera gives USD 2.8 bn)"),
    "monorail_daily_riders_design": dict(value=600_000, source="Design ridership of both lines when complete "
                                                               "(Cairo Governorate / press)"),
    "monorail_stations": dict(value=35, source="22 East Nile + 13 West Nile stations"),
}


def fact(name):
    return FACTS[name]["value"]


# --- Unit prices (EGP, 2026, supplied and installed) -----------------------------------------------------------------
# (low, base, high, unit, source). Planning estimates are marked; replace them with local quotes when available.
_USD = FACTS["egp_per_usd"]["value"]
UNIT_COSTS = {
    "ped_signal_set": (250_000, 600_000, 1_300_000, "per carriageway",
                       "Pedestrian hybrid beacon (HAWK): FHWA PEDSAFE median USD 57,680 per beacon (range 21k-129k) in "
                       "the US; here imported LED heads + controller + poles (~USD 6-20k at EGP 54.5 plus 30% duties) "
                       "with local installation. PLANNING ESTIMATE"),
    "zebra_thermoplastic_m2": (450, 650, 950, "m2", "Thermoplastic road marking incl. surface prep. PLANNING ESTIMATE"),
    "refuge_island_m2": (2_000, 3_000, 5_000, "m2", "Raised concrete median refuge: curbs, fill, paving. PLANNING ESTIMATE"),
    "ada_ramp": (15_000, 25_000, 40_000, "each", "Cast-in-place 1:12 curb ramp with tactile strip. PLANNING ESTIMATE"),
    "tactile_m2": (800, 1_100, 1_500, "m2", "Tactile warning paving. PLANNING ESTIMATE"),
    "solar_led_pole": (25_000, 40_000, 70_000, "each",
                       "6-8 m solar LED street light with battery; panels traded at EGP 5.65-8 per W in Nov 2025 "
                       "(attaqa.net); pole, lamp and battery dominate. PLANNING ESTIMATE"),
    "delineator_post": (600, 900, 1_500, "each", "Flexible delineator post, installed. PLANNING ESTIMATE"),
    "steel_bollard": (2_500, 4_000, 7_000, "each", "Fixed steel anti-parking bollard, cored and grouted. PLANNING ESTIMATE"),
    "raised_driveway_crossing": (30_000, 50_000, 90_000, "each",
                                 "Level sidewalk carried across a garage ramp as a raised table. PLANNING ESTIMATE"),
    "interlock_paving_m2": (450, 650, 900, "m2", "Interlock pavers on sand/base course, repair of broken sidewalk. "
                                                 "PLANNING ESTIMATE"),
    "solar_canopy_m": (12_000, 20_000, 35_000, "linear m (3 m wide)",
                       "Steel tensile/PV shade canopy over the walkway, with LED strip. PLANNING ESTIMATE"),
    "shade_tree": (3_000, 5_000, 10_000, "each", "Drought-tolerant tree, tree pit, drip line, 3 years of care. "
                                                "PLANNING ESTIMATE"),
    "dock_site_prep": (50_000, 80_000, 150_000, "each",
                       "Dock pad, signage and power for a 15-unit dock; the scooters and dock hardware are the "
                       "operator's (Rabbit / Baddel) capital, not the city's. PLANNING ESTIMATE"),
    "signage": (5_000, 8_000, 15_000, "each", "Wayfinding sign, installed. PLANNING ESTIMATE"),
    "wall_opening_gate": (120_000, 250_000, 500_000, "each",
                          "Pedestrian opening in a compound wall: cut + lintel, steel turnstile gate with card reader, "
                          "small canopy. PLANNING ESTIMATE"),
    "emergency_beacon": (35_000, 55_000, 90_000, "each",
                         "Solar SOS / CCTV visibility beacon pole on isolated night corridors. PLANNING ESTIMATE"),
    "micro_kiosk_pad": (45_000, 75_000, 120_000, "each",
                        "Serviced concrete pad + power stub for a licensed coffee/security kiosk ('eyes on the street'). PLANNING ESTIMATE"),
    "audible_ped_unit": (18_000, 30_000, 50_000, "each",
                         "Audible/vibro-tactile pedestrian crossing push-button unit for visually impaired commuters. PLANNING ESTIMATE"),
    "rest_bench_shade": (25_000, 40_000, 65_000, "each",
                         "Shaded accessible rest bench with wheelchair companion space along hot corridors. PLANNING ESTIMATE"),
    "ev_shuttle_bay": (120_000, 190_000, 300_000, "each",
                       "Shaded level-boarding accessible EV shuttle bay + ADA ramp + charging bollard (EV pod leased by HOA/operator). PLANNING ESTIMATE"),
}
SOFT_COST = dict(design_engineering=0.12, contingency=0.20)   # on the hard cost; NCHRP PHB estimates use 10-50% + 20%


class SharedConnectorCosts:
    """Charge one set of delineators where two planned connectors use the same street segment."""

    def __init__(self, candidates):
        paths = {}
        for c in candidates:
            if c.get("category") != "micromobility" or not c.get("bill", {}).get("delineator_post"):
                continue
            coords = [tuple(round(value, 7) for value in point) for point in c.get("connector_wgs84", ())]
            paths[c["id"]] = {tuple(sorted((a, b))) for a, b in zip(coords, coords[1:]) if a != b}
        counts = Counter(segment for segments in paths.values() for segment in segments)
        common = {segment for segment, count in counts.items() if count > 1}
        transform = Transformer.from_crs(4326, 32636, always_xy=True).transform if common else None
        self.length = {segment: math.dist(*(transform(*point) for point in segment)) for segment in common}
        self.paths = {cid: segments & common for cid, segments in paths.items() if segments & common}

    def savings(self, ids, level="base"):
        """Allocate each overlapping segment to the first selected dock that uses it."""
        rate = UNIT_COSTS["delineator_post"][{"low": 0, "base": 1, "high": 2}[level]]
        rate *= (1 + sum(SOFT_COST.values())) / 2.5
        seen, savings = set(), {}
        for cid in ids:
            segments = self.paths.get(cid)
            if segments:
                savings[cid] = rate * sum(self.length[segment] for segment in sorted(seen & segments))
                seen.update(segments)
        return savings

# --- Bills of quantities, one per fix type (South 90th: two carriageways ~18 m each, median ~8 m) -------------------
RECIPES = {
    ("crossing", "jaywalk_arterial"): dict(
        spec="Two-stage signalised refuge crossing of both carriageways (HAWK on each), 4 m zebra, 3 x 8 m refuge, "
             "4 ADA ramps, tactile, 2 solar lights, delineated 2 m scooter strip",
        items={"ped_signal_set": 2, "zebra_thermoplastic_m2": 2 * 18 * 4, "refuge_island_m2": 3 * 8, "ada_ramp": 4,
               "tactile_m2": 16, "solar_led_pole": 2, "delineator_post": 20}),
    ("shade", "tree_canopy"): dict(
        spec="150 m shade corridor: 60 m of PV canopy at the exposed station approach, 25 trees on the rest, "
             "4 solar lights",
        items={"solar_canopy_m": 60, "shade_tree": 25, "solar_led_pole": 4}),
    ("sidewalk", "bollard_level_ramps"): dict(
        spec="300 m sidewalk spine: bollards every 2 m along the curb, 8 garage ramps levelled as raised tables, "
             "20% of the paving relaid",
        items={"steel_bollard": 150, "raised_driveway_crossing": 8, "interlock_paving_m2": 300 * 3 * 0.2}),
    ("micromobility", "lts_safe_hub"): dict(
        spec="Dock site for a 15-unit operator dock + 250 m protected connector (delineators every 2.5 m) + signage",
        items={"dock_site_prep": 1, "delineator_post": 100, "signage": 4}),
    ("lighting", "safe_night_spine"): dict(
        spec="250 m Safe Night Spine: solar LED poles every 25 m, 2 solar SOS/CCTV beacons, 1 active micro-kiosk pad",
        items={"solar_led_pole": 10, "emergency_beacon": 2, "micro_kiosk_pad": 1}),
    ("sidewalk", "ada_curb_kit"): dict(
        spec="120 m ADA Step-Free Choke-Point Kit: 1:12 curb ramps, tactile paving, bollards, audible units, shaded rest bench",
        items={"ada_ramp": 4, "tactile_m2": 20, "steel_bollard": 35, "raised_driveway_crossing": 2,
               "interlock_paving_m2": 100, "audible_ped_unit": 2, "rest_bench_shade": 1}),
    ("shuttle", "accessible_ev_feeder"): dict(
        spec="Accessible low-floor EV neighborhood shuttle hub: shaded ADA boarding bay + protected corridor markings + wayfinding",
        items={"ev_shuttle_bay": 1, "delineator_post": 120, "signage": 6, "solar_led_pole": 2}),
}
# Upkeep per year, as a share of capital cost (signals, lights and EV feeder lease need the most)
OM_SHARE = {"lane": 0.03, "crossing": 0.05, "shade": 0.04, "sidewalk": 0.02, "micromobility": 0.03, "gate": 0.03,
            "lighting": 0.04, "shuttle": 0.15}
# ASSUMED yearly cost of RUNNING one shuttle loop (the capex above is only the bay): 2 leased 8-seat EV vans
# (~EGP 25k/month each), 4 drivers for two shifts (~EGP 12k/month each), energy and upkeep (~EGP 124k/yr).
SHUTTLE_SERVICE_OPEX_EGP = 2 * 25_000 * 12 + 4 * 12_000 * 12 + 124_000        # = 1.3 M a year per loop
LIFE_YEARS = 10
REAL_DISCOUNT = 0.10       # ASSUMED real social discount rate for Egypt (sensitivity 6-14%)

# Who buys each fix (the B2B side of the pitch)
BUYERS = {
    "crossing": "NUCA (New Cairo City Authority) + National Authority for Tunnels (monorail operator): fare money is "
                "theirs; adjacent commercial hubs co-fund the signal",
    "shade": "Compound developers and universities (GUC / GIU) along the spine as sponsored shade; canopy fascia "
             "carries the sponsor's name",
    "sidewalk": "NUCA street works budget; frontage owners whose garage ramps get levelled",
    "micromobility": "Scooter operators (Rabbit, Baddel) pay the dock and fleet; the city only provides the site and "
                     "the protected connector",
    "gate": "The compound's owners' association: a station-side gate raises their units' value; NUCA approves",
    "lighting": "NUCA street-lighting budget + licensed kiosk operator / nearby commercial & compound co-sponsorship",
    "shuttle": "Compound HOAs & developers (same model as Rehab / Madinaty internal EV shuttles) + NUCA accessible boarding bay",
}


@dataclass
class Bundle:
    ids: list
    cost_egp: float            # the optimizer's cost (sum of candidates' cost_egp)
    riders: float              # unlocked daily riders
    choice_riders: float
    categories: list = field(default_factory=list)   # category of each id, same order


def recipe_cost(category: str, subtype: str, level: str = "base") -> dict:
    """Bottom-up cost of one fix: hard cost from the recipe, then design and contingency."""
    r = RECIPES.get((category, subtype))
    if r is None:
        return None
    col = {"low": 0, "base": 1, "high": 2}[level]
    lines = {k: q * UNIT_COSTS[k][col] for k, q in r["items"].items()}
    hard = sum(lines.values())
    total = hard * (1 + SOFT_COST["design_engineering"] + SOFT_COST["contingency"])
    return dict(spec=r["spec"], hard=hard, total=total, lines=lines)


def bill_cost(items: dict, level: str = "base") -> dict:
    """Cost of a bill of quantities {unit_cost_key: quantity}: hard cost, then design and contingency."""
    col = {"low": 0, "base": 1, "high": 2}[level]
    lines = {k: q * UNIT_COSTS[k][col] for k, q in items.items()}
    hard = sum(lines.values())
    return dict(hard=hard, total=hard * (1 + SOFT_COST["design_engineering"] + SOFT_COST["contingency"]),
                lines=lines)


def bottom_up(c: dict, level: str = "base") -> dict:
    """A candidate's bottom-up cost: its own measured bill (real sites, from 02_corridor_sweep) when it has one,
    else the generic recipe for its type."""
    if c.get("bill"):
        out = bill_cost(c["bill"], level)
        out["spec"] = c.get("civil_spec", "")
        return out
    return recipe_cost(c["category"], c.get("subtype"), level)


def site_items(category: str, length_m: float = 0.0, width_m: float = 0.0) -> tuple:
    """(spec, items) for one real site, scaled from its measured geometry (scripts/02_corridor_sweep.py).

    crossing   width_m = curb to curb along the crossing line: zebra 4 m wide over the whole width, a HAWK set
               per 20 m of road crossed (min 2), a 3 x 8 m refuge per extra stage, 4 ramps per stage pair.
    shade      length_m of corridor: canopy over the first 40% (max 60 m, the exposed station end), a tree every
               6 m on the rest, a solar light every 40 m.
    sidewalk   length_m of spine: bollard every 2 m, a garage ramp levelled every 40 m (villa plots ~20 m wide,
               one ramp per two plots), 20% of a 3 m sidewalk relaid.
    micromobility  length_m of protected connector: delineator every 2.5 m, dock site, 4 signs.
    gate       a pedestrian opening in a compound wall: wall cut + lintel, steel turnstile gate with card reader,
               paving to the street, 2 solar lights.
    """
    if category == "crossing":
        stages = max(2, math.ceil(width_m / 20.0))
        items = {"ped_signal_set": stages, "zebra_thermoplastic_m2": round(width_m * 4), "refuge_island_m2": 24 * (stages - 1),
                 "ada_ramp": 2 * stages, "tactile_m2": 4 * stages, "solar_led_pole": 2, "delineator_post": 20}
        spec = (f"{stages}-stage signalised crossing over {width_m:.0f} m curb to curb: HAWK on each stage, 4 m zebra, "
                f"{stages - 1} refuge island(s), ramps + tactile at every curb, 2 solar lights, delineated scooter strip")
    elif category == "shade":
        canopy = min(60.0, 0.4 * length_m)
        items = {"solar_canopy_m": round(canopy), "shade_tree": math.ceil((length_m - canopy) / 6),
                 "solar_led_pole": max(1, math.ceil(length_m / 40))}
        spec = f"{length_m:.0f} m shade corridor: {canopy:.0f} m PV canopy at the station end, trees every 6 m on the rest"
    elif category == "sidewalk":
        items = {"steel_bollard": math.ceil(length_m / 2), "raised_driveway_crossing": max(1, round(length_m / 40)),
                 "interlock_paving_m2": round(length_m * 3 * 0.2)}
        spec = f"{length_m:.0f} m sidewalk spine: bollards every 2 m, garage ramps levelled every ~40 m, 20% repaved"
    elif category == "micromobility":
        items = {"dock_site_prep": 1, "delineator_post": math.ceil(length_m / 2.5), "signage": 4}
        spec = f"Dock site for a 15-unit operator dock + {length_m:.0f} m protected connector (delineators every 2.5 m)"
    elif category == "gate":
        items = {"wall_opening_gate": 1, "interlock_paving_m2": 30, "solar_led_pole": 2}
        spec = "Pedestrian gate in the compound wall: opening + steel turnstile with resident card reader, paving, 2 lights"
    elif category == "lighting":
        n_poles = max(4, math.ceil(length_m / 35.0))
        n_beacons = max(1, math.ceil(length_m / 180.0))
        items = {"solar_led_pole": n_poles, "emergency_beacon": n_beacons, "micro_kiosk_pad": 1}
        spec = (f"{length_m:.0f} m Safe Night Spine: {n_poles} solar LED poles (every 35 m), "
                f"{n_beacons} SOS/CCTV beacon(s), 1 active kiosk pad ('eyes on the street')")
    elif category == "ada_curb_kit":
        n_ramps = max(2, math.ceil(length_m / 35.0) * 2)
        n_bol = max(12, math.ceil(length_m / 3.0))
        n_drv = max(1, round(length_m / 45.0))
        items = {"ada_ramp": n_ramps, "tactile_m2": max(12, round(length_m * 0.25)), "steel_bollard": n_bol,
                 "raised_driveway_crossing": n_drv, "interlock_paving_m2": max(40, round(length_m * 2.5 * 0.35)),
                 "audible_ped_unit": 2, "rest_bench_shade": max(1, round(length_m / 150.0))}
        spec = (f"{length_m:.0f} m ADA Step-Free Choke-Point Kit: {n_ramps} 1:12 curb ramps, tactile guide strip, "
                f"audible crossing units, anti-parking bollards, levelled driveways + shaded rest bench")
    elif category == "shuttle":
        # Shared-corridor route markings on key pinch points (30% of route length needs physical delineators)
        n_del = max(40, math.ceil(length_m * 0.25 / 3.0))
        items = {"ev_shuttle_bay": 1, "delineator_post": n_del, "signage": 6, "solar_led_pole": 2}
        spec = (f"Accessible low-floor EV shuttle feeder bay + {length_m:.0f} m LTS 1-2 quiet-street loop "
                f"(wheelchair ramp, shaded lit shelter, 5-min peak headway)")
    else:
        return None, None
    return spec, items


def site_cost(category: str, length_m: float = 0.0, width_m: float = 0.0, level: str = "base") -> dict:
    """Bottom-up cost of one real site (site_items x UNIT_COSTS, then design + contingency)."""
    spec, items = site_items(category, length_m, width_m)
    if items is None:
        return None
    return dict(spec=spec, items=items, **bill_cost(items, level))


def cost_check(candidates: list) -> list:
    """For each approved candidate: its cost_egp next to the recipe's low / base / high cost."""
    out = []
    for c in candidates:
        if not c.get("audit_pass"):
            continue
        rc = {lv: bottom_up(c, lv) for lv in ("low", "base", "high")}
        if rc["base"] is None:
            out.append(dict(id=c["id"], category=c["category"], cost_egp=c.get("cost_egp"), recipe=None))
            continue
        base = rc["base"]["total"]
        out.append(dict(id=c["id"], category=c["category"], subtype=c.get("subtype"), cost_egp=c.get("cost_egp"),
                        recipe_low=round(rc["low"]["total"]), recipe_base=round(base),
                        recipe_high=round(rc["high"]["total"]), spec=rc["base"]["spec"],
                        ratio_recipe_to_file=round(base / c["cost_egp"], 2) if c.get("cost_egp") else None))
    return out


def annual_benefits(riders: float, choice_riders: float, m: dict) -> dict:
    """Yearly benefits in EGP (m = Params.metrics, the team's fare / car / CO2 numbers)."""
    days = m["working_days_per_year"]
    trips = m["trips_per_rider_per_day"]
    fare = riders * trips * m["fare_egp_per_trip"] * days
    cars = choice_riders * m["car_shift_share"]
    car_km = cars * trips * m["car_trip_km_one_way"] * days
    voc_per_km = fact("fuel_92_egp_per_l") * fact("car_l_per_100km") / 100 * (1 + fact("car_nonfuel_share"))
    co2_t = car_km * m["car_gco2_per_km"] / 1e6
    return dict(fare=fare, fare_from_car_switchers=cars * trips * m["fare_egp_per_trip"] * days,
                car_costs_avoided=car_km * voc_per_km,
                co2_value=co2_t * fact("social_cost_co2_usd_t") * fact("egp_per_usd"),
                co2_t=co2_t, voc_egp_per_km=voc_per_km)


def annual_costs(candidate, price, recipe=False):
    """Return capital and annual expenses. First-year funding is a budget
    reservation. The corresponding service is expensed annually starting in year one.
    A bill of quantities already excludes that reservation.
    """
    reserved = float(candidate.get("first_year_service_egp", 0))
    service = reserved or (SHUTTLE_SERVICE_OPEX_EGP if candidate.get("category") == "shuttle" else 0)
    capital = price if recipe else price - reserved
    if np.any(capital < 0):
        raise ValueError("First-year service exceeds the funded price")
    return capital, service + capital * OM_SHARE.get(candidate.get("category"), 0.03)


def discounted_years(capital, net, years=None, rate=None):
    """Interpolate within the first break-even year. Infinity means no recovery."""
    years = LIFE_YEARS if years is None else years
    rate = REAL_DISCOUNT if rate is None else rate
    remaining = np.asarray(capital, float)
    result = np.full(np.broadcast(remaining, net).shape, np.inf)
    for year in range(1, years + 1):
        step = np.asarray(net) / (1 + rate)**year
        crossing = (step > 0) & (remaining <= step) & np.isinf(result)
        fraction = np.divide(remaining, step, out=np.zeros_like(result), where=crossing)
        result = np.where(crossing, year - 1 + fraction, result)
        remaining = remaining - step
    return result


def cba(capex: float, om_per_year: float, benefits_per_year: float, years: int = None,
        rate: float = None) -> dict:
    """NPV, benefit-cost ratio and discounted payback (years) for a flat yearly benefit.
    years / rate default to LIFE_YEARS / REAL_DISCOUNT as they are at call time (so a sensitivity run can move them)."""
    years = LIFE_YEARS if years is None else years
    rate = REAL_DISCOUNT if rate is None else rate
    disc = [(1 + rate) ** -t for t in range(1, years + 1)]
    pv_b = benefits_per_year * sum(disc)
    pv_c = capex + om_per_year * sum(disc)
    value = float(discounted_years(capex, benefits_per_year - om_per_year, years, rate))
    payback = value if math.isfinite(value) else None
    return dict(npv=pv_b - pv_c, bcr=pv_b / pv_c if pv_c else None, discounted_payback_years=payback)


def vsl_egp() -> float:
    return fact("gdp_per_capita_usd") * fact("vsl_gdp_multiple") * fact("egp_per_usd")


def bundle_case(bundle: Bundle, candidates: list, m: dict, use_recipe: bool = True) -> dict:
    """The full business case for one bundle (recipe costs by default; the file's cost_egp otherwise)."""
    by_id = {c["id"]: c for c in candidates}
    savings = SharedConnectorCosts(by_id[i] for i in bundle.ids).savings(bundle.ids)
    capex, om, lines = 0.0, 0.0, []
    for i in bundle.ids:
        c = by_id[i]
        rc = bottom_up(c) if use_recipe else None
        cost = (rc["total"] if rc else float(c["cost_egp"])) - savings.get(i, 0.0)
        cost, annual = annual_costs(c, cost, recipe=bool(rc))
        capex += cost
        om += annual
        lines.append(dict(id=i, category=c["category"], capex=round(cost), buyer=BUYERS.get(c["category"])))
    b = annual_benefits(bundle.riders, bundle.choice_riders, m)
    operator = cba(capex, om, b["fare"])
    # Society: a car switcher's fare is a transfer (rider -> operator), so their gain is the car cost avoided, counted
    # once. For every other new rider the fare is the lower bound of what the trip is worth to them.
    b["social_total"] = b["fare"] - b["fare_from_car_switchers"] + b["car_costs_avoided"] + b["co2_value"]
    social = cba(capex, om, b["social_total"])
    annual_net_cost = capex / LIFE_YEARS + om       # straight-line, undiscounted, for the break-even
    v = vsl_egp()
    # Capital efficiency vs. building transit: monorail cost per design daily rider
    monorail_per_rider = fact("monorail_capex_usd") * fact("egp_per_usd") / fact("monorail_daily_riders_design")
    return dict(
        ids=bundle.ids, lines=lines, capex=round(capex), om_per_year=round(om),
        shared_connector_savings_egp=round(sum(savings.values())),
        riders=bundle.riders, choice_riders=bundle.choice_riders,
        benefits_per_year={k: round(v_) for k, v_ in b.items() if k not in ("co2_t", "voc_egp_per_km")},
        co2_t_per_year=round(b["co2_t"], 1),
        operator_view=dict(npv=round(operator["npv"]), bcr=_r(operator["bcr"]),
                           payback_years=_r(operator["discounted_payback_years"])),
        social_view=dict(npv=round(social["npv"]), bcr=_r(social["bcr"]),
                         payback_years=_r(social["discounted_payback_years"])),
        egp_per_daily_rider=round(capex / bundle.riders) if bundle.riders > 0 else None,
        monorail_egp_per_daily_rider=round(monorail_per_rider),
        safety_break_even=dict(
            vsl_egp=round(v),
            deaths_per_year=_r(annual_net_cost / v, 3),
            serious_injuries_per_year=_r(annual_net_cost / (v * fact("serious_injury_vsl_share")), 2)),
    )


def _r(x, n=2):
    return None if x is None else round(float(x), n)
