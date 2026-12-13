"""Every number the walking-cost model uses, in one place.

The cost formula itself is explained in graph.py. This file only holds the numbers,
so the +-25% robustness check can swap them all out in one go:

    p = Params()                      # the agreed baseline
    p.scaled(1.25)                    # every magnitude +25%
    p.perturbed(rng, spread=0.25)     # every magnitude moved by its own random 0.75-1.25

What gets perturbed: speeds, units, waits, the penalty cap, the S-curve (p_max,
beta, t0), the persona shares, the detour factor and the money/car/CO2 numbers
(real-world magnitudes we could be wrong about). What stays fixed: the 1/3/5 persona
levels (an ordinal scale; scaling the unit already scales them), the category maps
(phi, bands), the time switches and time weights (they define the scenario, they are
not measurements), the 15-minute access threshold (a reporting definition) and the
calendar numbers: trips per rider per day and working days (CALENDAR_METRICS).
"""

import copy
from dataclasses import dataclass, field

# Counts of trips and days: definitions of the scenario, not uncertain magnitudes.
CALENDAR_METRICS = ("trips_per_rider_per_day", "working_days_per_month",
                    "working_days_per_year")
# Share of captive/choice commuters who would use a shared e-scooter at all (see
# ASSUMPTIONS["scooter_willing"]). Used for the real Narges runs.
REAL_SCOOTER_WILLING = 0.35
PERSONAS = ("captive", "choice", "wheelchair", "evening_female", "scooter")
TIMES = ("08:00", "13:30", "19:30")
BLOCK = "BLOCK"   # level meaning "this persona can't use such an edge at all"


def _levels():
    # Rows from the agreed table. 0 = not applied, 1/3/5 = low/med/high.
    return {
        "captive":        dict(heat=3, sidewalk=1, social=1, dogs=3, crossing=0),
        "choice":         dict(heat=3, sidewalk=1, social=1, dogs=3, crossing=BLOCK),
        "wheelchair":     dict(heat=5, sidewalk=5, social=3, dogs=5, crossing=BLOCK),
        "evening_female": dict(heat=3, sidewalk=1, social=5, dogs=5, crossing=5),
        "scooter":        dict(heat=1, sidewalk=0, social=1, dogs=5, crossing=BLOCK),
    }


@dataclass
class Params:
    # Speeds in meters per minute (4.5 / 3.1 / 14 km/h).
    speed: dict = field(default_factory=lambda: {
        "standard": 75.0, "wheelchair": 51.67, "scooter": 233.3})
    # Which speed each persona moves at.
    speed_class: dict = field(default_factory=lambda: {
        "captive": "standard", "choice": "standard", "evening_female": "standard",
        "wheelchair": "wheelchair", "scooter": "scooter"})

    # Weight of one level step. Actual weight = level x unit.
    # heat/sidewalk/social/dogs are unitless (they multiply walking time);
    # crossing is in minutes added per jaywalk link (BLOCK = never jaywalks).
    unit: dict = field(default_factory=lambda: {
        "heat": 0.2, "sidewalk": 0.1, "social": 0.2, "dogs": 0.1, "crossing": 2.0})
    levels: dict = field(default_factory=_levels)

    # Time switches: heat only bites at 13:30; social/dog fear is half-strength by day.
    heat_on: dict = field(default_factory=lambda: {"08:00": 0.0, "13:30": 1.0, "19:30": 0.0})
    night: dict = field(default_factory=lambda: {"08:00": 0.5, "13:30": 0.5, "19:30": 1.0})

    # How bad each sidewalk is (phi), 0 = perfect.
    phi: dict = field(default_factory=lambda: {
        "continuous": 0.0, "arterial_exposed": 0.5,
        "fragmented_ramps": 1.0, "stairs_blocked": 1.0})
    # Safety score bands: (lowest score in band, penalty value). Scores run 0-10.
    bands: tuple = ((8, 0.0), (5, 1 / 3), (2, 2 / 3), (0, 1.0))
    score_start: int = 10

    penalty_cap: float = 2.5          # P is capped so one edge costs at most 3.5x its walk time
    # Fixed waits in minutes.
    wait: dict = field(default_factory=lambda: {
        "signalized": 0.4,            # average wait at a HAWK signal
        "jaywalk_gap": 1.5,           # waiting for a gap in 80 km/h traffic
        "scooter_unlock": 1.5})       # on the dock transfer link only

    # Hard blocks (edge removed from that persona's network).
    # Persona -> sidewalk qualities it cannot use (stairs edges are blocked too).
    sidewalk_block: dict = field(default_factory=lambda: {
        "wheelchair": ("stairs_blocked",)})
    # (persona, time) pairs for which social grave danger (score 0-1) is a wall.
    grave_social_block: tuple = (("evening_female", "19:30"),)
    # Personas who may walk to a dock and ride the rest of the way.
    scooter_personas: tuple = ("captive", "choice")
    # Of those, the share who would use a shared e-scooter at all. 1.0 = everyone
    # whose scooter route is faster takes it (the synthetic tests, and the model
    # before 2026-12-05). Real Narges runs use REAL_SCOOTER_WILLING.
    scooter_willing: float = 1.0
    # False = scooters may not use footways and paths unless a fix pays for a lane there (the network design runs).
    scooter_footways: bool = True
    # Personas whose jaywalk links we count (crash-risk tally). Only captive riders
    # jaywalk at all without a penalty, and counting costs time, so only them.
    jaywalk_count_personas: tuple = ("captive",)
    # The (persona, time) routings demand.py needs per bundle: 8 Dijkstras.
    route_runs: tuple = (("captive", "08:00"), ("captive", "13:30"), ("captive", "19:30"),
                         ("choice", "08:00"), ("choice", "13:30"), ("choice", "19:30"),
                         ("wheelchair", "13:30"), ("evening_female", "19:30"))

    # --- Demand (demand.py) ---------------------------------------------------
    # Walking from a building's door to its node: straight line x this detour factor.
    detour_factor: float = 1.2
    # Who the commuters are. Only the independent shares live here; demand.py
    # derives the rest (standard = 1 - wheelchair, choice = 1 - captive), so they
    # still add up to 1 after the +-25% perturbation.
    share: dict = field(default_factory=lambda: {
        "wheelchair": 0.10,           # of all commuters (wheelchair users and the elderly)
        "captive": 0.40,              # of standard commuters (no car); the rest are choice
        "evening_female": 0.23})      # of standard commuters at 19:30 (women's share of
                                      # Egypt's workforce, CAPMAS): they walk as evening_female
    # S-curve: P(T) = p_max / (1 + exp(beta * (T - t0))), T in perceived minutes.
    logit: dict = field(default_factory=lambda: {"p_max": 0.5, "beta": 0.3, "t0": 11.8})
    # How much each time slot counts in the daily total (a scenario choice: not perturbed).
    time_weight: dict = field(default_factory=lambda: {
        "08:00": 0.5, "13:30": 0.2, "19:30": 0.3})
    access_minutes: float = 15.0      # "within 15 minutes" (a reporting definition: fixed)

    # --- Optimizer (optimizer.py) -----------------------------------------------
    # J = unlocked riders + gamma_eq x (unlocked wheelchair + evening_female riders)
    #     + gamma_safe x (jaywalk exposure removed). ASSUMPTIONS, not measurements:
    # they are reported as such, and the gamma sensitivity check re-picks the
    # winners with both at 0 and both doubled. Not perturbed.
    gamma_eq: float = 1.0
    gamma_safe: float = 0.5
    budget_tiers: tuple = (150_000, 300_000, 500_000, 750_000, 1_000_000, 1_500_000)  # EGP
    headline_budget: int = 750_000
    min_crossing_spacing_m: float = 200.0    # no two new crossings closer than this
    max_exhaustive: int = 20_000             # more feasible bundles -> local search instead
    tier_exhaustive: int = 3_000             # in local search: a tier this small is still searched exhaustively
    single_starts: int = 3                   # best stand-alone fixes also used as local-search starts
    terrain: bool = False                    # street grades from Copernicus GLO-30 (wasl.terrain); off = as before
    grade_ok: float = 0.05                   # wheelchair: no slope penalty up to 5 % (walkway limit)
    grade_block: float = 0.10                # wheelchair: closed above 10 % (ramp max 8.33 % + DEM margin)
    grade_wheel_k: float = 8.0               # wheelchair time x (1 + k (grade - grade_ok)) above grade_ok
    min_grade_run: float = 40.0              # metres: shortest run a grade is measured over (30 m DEM)
    canopy: bool = False                     # tree + viaduct shade (wasl.canopy) on top of buildings; off = as before
    tree_height_m: float = 6.0               # WorldCover tree-cover pixels cast shade as 6 m canopy blocks
    viaduct_deck_m: tuple = (10.0, 13.0)     # monorail deck underside / top above the street (m)
    viaduct_halfwidth_m: float = 1.5         # half-width of each OSM track line: guideway beam + walkway (m)
    robustness_draws: int = 50               # demand draws: re-routed, costs fixed
    robustness_top_k: int = 20               # bundles per tier re-scored in each demand draw
    cost_draws: int = 1000                   # cost draws: no routing, demand fixed
    cost_spread: float = 0.25                # each cost draw: cost_egp x U(0.75, 1.25)
    metric_draws: int = 1000                 # metrics range draws: no routing, riders fixed
    metric_spread: float = 0.25              # fare, car share, km, gCO2, fix costs x U(0.75, 1.25)
    # The budget curve's knee (metrics.knee): the last tier before an extra 100k EGP
    # buys less than this share of the steepest step's riders. A reporting definition.
    knee_fraction: float = 0.25

    # --- Money, cars and CO2 (metrics.py). Perturbed +-25%, except the calendar
    # numbers in CALENDAR_METRICS (trips per day, working days). ------------------
    # Marginal monorail emissions are taken as 0: the trains run anyway.
    metrics: dict = field(default_factory=lambda: {
        # Assumed yield at half the EGP 20 minimum. Subscription discounts reach 50% off
        # (Ministry of Transport, 2026).
        "fare_egp_per_trip": 10.0,
        "fare_egp_per_trip_upper": 20.0,     # the full single ticket, as an upper case
        "trips_per_rider_per_day": 2.0,      # there and back
        "working_days_per_month": 22.0,
        "working_days_per_year": 260.0,
        "car_shift_share": 0.55,             # team TOD parameter table, assumption
        # Conservative; the crowdsourced Numbeo Cairo car commute average is 29.7 km.
        "car_trip_km_one_way": 20.0,
        "car_gco2_per_km": 170.0})           # EU JRC in-use fleet estimate (166 petrol / 170 diesel)

    # --- Building shadows (shadows.py). Not perturbed. ------------------------------
    use_shadows: bool = True          # False: every street unshaded (the old behavior)
    shadow_date: str = "2026-07-15"   # a hot summer day; times are Cairo local time
    max_shadow_m: float = 300.0       # a low sun doesn't make kilometre-long shadows
    # Half the width of the strip people walk in along each street type, in meters:
    # shade counts on the sidewalks, not just the centerline.
    shade_halfwidth_m: dict = field(default_factory=lambda: {
        "trunk": 15.0, "primary": 15.0, "secondary": 12.0, "tertiary": 8.0,
        "residential": 5.0, "service": 5.0, "footway": 2.0, "path": 2.0, "default": 5.0})

    # Technical constants (not perturbed).
    shade_fix_sigma: float = 0.9      # a shade fix makes an edge at least 90% shaded
    lighting_fix_social: int = 8      # assumed: lit links feel like 8/10 after dark (same as the lighting scenario)
    lighting_fix_dogs: int = 8        # lit active frontage deters stray-dog packs (score >= 8)
    shuttle_speed_m_per_min: float = 250.0  # 15 km/h accessible low-floor EV neighborhood feeder
    shuttle_vans: int = 2
    shuttle_seats: int = 8
    shuttle_dwell_min: float = 20 / 60
    shuttle_hours: dict = field(default_factory=lambda: {"08:00": 2., "13:30": 4., "19:30": 3.})
    fragmented_penalty: float = 1.5
    snap_tol_m: float = 15.0
    station_warn_m: float = 100.0
    epsilon: float = 1e-6             # zero-weight edges vanish from sparse matrices

    def speed_of(self, persona: str) -> float:
        return self.speed[self.speed_class[persona]]

    def weight(self, persona: str, factor: str):
        """level x unit, or BLOCK."""
        level = self.levels[persona][factor]
        return BLOCK if level == BLOCK else level * self.unit[factor]

    # --- +-25% robustness ----------------------------------------------------
    def _map_magnitudes(self, fn) -> "Params":
        """Copy of self with fn(value) applied to every perturbable magnitude."""
        p = copy.deepcopy(self)
        for group in (p.speed, p.unit, p.wait, p.logit):
            for k in group:
                group[k] = fn(group[k])
        p.penalty_cap = fn(p.penalty_cap)
        p.shuttle_speed_m_per_min = fn(p.shuttle_speed_m_per_min)
        p.shuttle_dwell_min = fn(p.shuttle_dwell_min)
        p.fragmented_penalty = fn(p.fragmented_penalty)
        if p.scooter_willing < 1:             # 1.0 means "no willingness share": nothing to perturb
            p.scooter_willing = min(max(fn(p.scooter_willing), 0.0), 1.0)
        # A share can't leave 0-1, and a straight line is the shortest walk, so only
        # the detour's extra part (the 0.2 of 1.2) is scaled.
        p.share = {k: min(max(fn(v), 0.0), 1.0) for k, v in p.share.items()}
        p.metrics = {k: v if k in CALENDAR_METRICS else fn(v) for k, v in p.metrics.items()}
        p.metrics["car_shift_share"] = min(p.metrics["car_shift_share"], 1.0)
        p.logit["p_max"] = min(p.logit["p_max"], 1.0)
        p.detour_factor = 1 + fn(p.detour_factor - 1)
        return p

    def scaled(self, factor: float) -> "Params":
        return self._map_magnitudes(lambda v: v * factor)

    def perturbed(self, rng, spread: float = 0.25) -> "Params":
        """rng is a numpy Generator, e.g. np.random.default_rng(42)."""
        return self._map_magnitudes(lambda v: v * rng.uniform(1 - spread, 1 + spread))


# --- Where every assumed number comes from (written into wasl_results.json) ----
# Key = a Params field, or "field.key" for one entry of a dict field.
COMMUTER_SHARE = 0.33       # used by Teammate 1 to make est_commuters (Contract A)
SOURCES = {
    "commuter_share": "Contract A: est_commuters = residents x 0.33 (team assumption)",
    "speed": "HCM pedestrian design speeds (4.5 km/h standard, 3.1 km/h elderly/wheelchair); "
             "14 km/h e-scooter on LTS 1-2 streets (Mekuria/Mineta LTS framework)",
    "levels": "Team persona table: how much each persona minds heat, sidewalks, social "
              "danger, dogs and jaywalking (1/3/5 = low/medium/high, BLOCK = never)",
    "unit": "Team walking-cost scheme: weight = level x unit (heat level 3 = +60% unshaded, "
            "in line with hot-arid shade literature); crossing unit in minutes",
    "heat_on": "Team scenario: heat penalty only at 13:30 (Cairo midday sun)",
    "night": "Team scenario: social and dog fear at half strength by day, full at 19:30",
    "phi": "Team sidewalk scheme: 0 continuous, 0.5 exposed to an arterial, 1 ramps/stairs",
    "bands": "Team safety/dog band scheme: score 8-10 safe (0), 5-7 risk (1/3), "
             "2-4 danger (2/3), 0-1 grave danger (1)",
    "score_start": "Team safety scheme: every street starts at 10 and loses each zone's deduction",
    "penalty_cap": "Team assumption: a street never feels worse than 3.5x its walking time",
    "wait": "Team assumptions: 0.4 min average HAWK signal wait, 1.5 min waiting for a gap "
            "in 80 km/h traffic, 1.5 min to unlock a scooter",
    "sidewalk_block": "Stairs remain inaccessible. Inferred ramp fragmentation adds time.",
    "grave_social_block": "Team rule: a woman walking at 19:30 avoids grave social danger",
    "scooter_personas": "Team rule: only captive and choice riders may scoot",
    "scooter_willing": "ASSUMED 35%, from US pilot surveys of shared e-scooter users: 34% (San Francisco) "
                       "and 18% (Arlington, VA) used them to reach transit; >60% of LA/DC respondents put off "
                       "by the last mile had considered e-scooters. No Cairo survey found; scenarios 18% / 60% / 100%",
    "shade_fix_sigma": "Team assumption: a shade fix leaves an edge at least 90% shaded at 13:30",
    "shadow_date": "Team scenario: building shadows on a hot July day (Cairo local time, "
                   "UTC+3), sun position from pvlib",
    "max_shadow_m": "Team assumption: shadows are capped at 300 m when the sun is low",
    "shade_halfwidth_m": "Team assumption: the half-width of the walking strip shaded along "
                         "each street type (sidewalks on both sides of the carriageway)",
    "detour_factor": "Team assumption: door-to-street walks are 1.2x the straight line",
    "share.wheelchair": "Team TOD parameter table, assumption (wheelchair users and elderly)",
    "share.captive": "Team TOD parameter table, assumption (no car); the rest are choice riders",
    "share.evening_female": "CAPMAS: women's share of Egypt's workforce (0.23)",
    "logit.p_max": "Team assumption: at most half of commuters ride however short the walk",
    "logit.beta": "Team assumption: S-curve steepness per perceived minute",
    "logit.t0": "TOD rapid-transit catchment threshold 11.5-12.0 generalized min "
                "(Calthorpe / ITDP TOD Standard)",
    "time_weight": "Team scenario: share of daily trips at 08:00 / 13:30 / 19:30",
    "access_minutes": "Reporting definition: the 15-minute access threshold",
    "knee_fraction": "Reporting definition: the budget curve's knee is the last tier before "
                     "an extra 100k EGP buys under 25% of the steepest step's riders",
    "gamma_eq": "ASSUMED objective weight on wheelchair + evening_female riders "
                "(see gamma_sensitivity)",
    "gamma_safe": "ASSUMED objective weight on jaywalk exposure removed (see gamma_sensitivity)",
    "min_crossing_spacing_m": "Team engineering rule: no two new crossings within 200 m",
    "cost_spread": "Robustness: each cost_egp drawn from x U(0.75, 1.25)",
    "metric_spread": "Metrics ranges: fare, car shift share, car trip km, gCO2/km and each "
                     "selected fix's cost_egp drawn from x U(0.75, 1.25)",
    "metrics.fare_egp_per_trip": "Assumed yield at half the EGP 20 minimum. Subscription discounts reach "
                                 "50% off (Ministry of Transport, 2026)",
    "metrics.fare_egp_per_trip_upper": "Minimum single fare for context, excluded from payback",
    "metrics.trips_per_rider_per_day": "Team assumption: there and back",
    "metrics.working_days_per_month": "Team assumption",
    "metrics.working_days_per_year": "Team assumption",
    "metrics.car_shift_share": "Team TOD parameter table, assumption (conservative New Cairo "
                               "car/ride-hailing shift)",
    "metrics.car_trip_km_one_way": "Conservative; the crowdsourced Numbeo Cairo car commute "
                                   "average is 29.7 km",
    "metrics.car_gco2_per_km": "EU JRC in-use fleet estimate (166 petrol / 170 diesel)",
    "monorail_marginal_gco2": "ASSUMED 0: the trains run on the same timetable either way",
    "lighting_fix_social": "ASSUMED planning effect, not measured: lit links score 8/10 after dark; recorded severe blocks are kept",
    "lighting_fix_dogs": "Not used: lighting is not assumed to change the stray-dog score",
    "shuttle_speed_m_per_min": "Accessible low-floor EV neighborhood shuttle (15 km/h on LTS 1-3 local streets, akin to Rehab/Madinaty feeders)",
    "shuttle_vans": "Assumed vans per independently funded line",
    "shuttle_seats": "Assumed usable passenger places per vehicle",
    "shuttle_dwell_min": "Assumed dwell per pickup and station stop, in minutes",
    "shuttle_hours": "Assumed inbound hours per demand period, uniformly distributed arrivals",
    "fragmented_penalty": "Extra wheelchair time in multiples of free-flow walk time on inferred ramp gaps",
    "grade_ok": "ASSUMED 5 %: the usual maximum running slope of an accessible walkway (ADA 2010 sec. 403.3, "
                "UK Inclusive Mobility); steeper needs ramp detailing",
    "grade_block": "ASSUMED 10 %: ramps max out at 8.33 % (1:12, ADA sec. 405.2); the margin absorbs the 30 m "
                   "surface model's error, so only clearly steep streets are closed",
    "grade_wheel_k": "ASSUMED: +8 % wheelchair time per extra percent of grade above 5 % (manual-wheelchair "
                     "effort rises steeply with slope; a team planning value, not fitted)",
    "min_grade_run": "Setting from the data: a 30 m DEM cannot resolve a slope over less than about 40 m",
    "tree_height_m": "ASSUMED 6 m: typical height of Cairo street trees (ficus, casuarina, 5-8 m); canopy from "
                     "ESA WorldCover 2021 (10 m, class 'tree cover')",
    "viaduct_deck_m": "ASSUMED 10-13 m: deck underside and top of the elevated Cairo monorail through Narges "
                      "(read off the dashcam footage against 3 m storeys; not surveyed)",
    "viaduct_halfwidth_m": "ASSUMED 1.5 m either side of each OSM track line (OSM maps the two tracks ~9-10 m "
                           "apart): a guideway beam plus its walkway; the gap between the tracks lets sun through",
    "known_limitations": "Model scope: what the robustness checks and the parameters don't cover",
}
# Params fields that are settings or plumbing, not assumptions about the world.
NOT_ASSUMED = ("scooter_footways", "use_shadows", "speed_class", "jaywalk_count_personas", "route_runs", "budget_tiers",
               "headline_budget", "max_exhaustive", "tier_exhaustive", "single_starts", "terrain", "canopy", "robustness_draws", "robustness_top_k",
               "cost_draws", "metric_draws", "snap_tol_m", "station_warn_m", "epsilon")


def known_limitations(p: "Params") -> list:
    """What the numbers can't tell you, in plain sentences (listed with the assumptions)."""
    return [
        "Cost robustness only re-picks among bundles that fit the top budget at base "
        "prices (the ones the search scored): a bundle that would only fit once costs "
        "fall is never considered.",
        f"Demand robustness re-scores a shortlist (the top {p.robustness_top_k} bundles "
        f"per tier) in each draw. Showcase runs also repeat the bounded search, which may miss better plans.",
        "Behavioral parameters (S-curve, persona shares and sensitivities, time weights) "
        "come from the literature and team assumptions; they are not calibrated to "
        "observed Narges ridership.",
        "Only buildings cast shade: street trees and the monorail viaduct are not "
        "modeled. This errs toward more heat, so today's walks look worse than they "
        "are; where trees or the viaduct already shade a street, a shade fix is worth "
        "less than the model says.",
    ]


def assumptions(p: "Params") -> dict:
    """{name: {"value", "source"}} for every assumed number, with p's values."""
    extra = {"commuter_share": COMMUTER_SHARE, "monorail_marginal_gco2": 0.0,
             "known_limitations": known_limitations(p)}
    out = {}
    for key, source in SOURCES.items():
        name, _, sub = key.partition(".")
        value = extra[name] if name in extra else getattr(p, name)
        out[key] = dict(value=value[sub] if sub else value, source=source)
    return out
