"""Every number the walking-cost model uses, in one place.

The cost formula itself is explained in graph.py. This file only holds the numbers,
so the +-25% robustness check can swap them all out in one go:

    p = Params()                      # the agreed baseline
    p.scaled(1.25)                    # every magnitude +25%
    p.perturbed(rng, spread=0.25)     # every magnitude moved by its own random 0.75-1.25

What gets perturbed: speeds, units, waits, the penalty cap, the S-curve (p_max,
beta, t0), the persona shares and the detour factor (real-world magnitudes we
could be wrong about). What stays fixed: the 1/3/5 persona levels (an ordinal
scale; scaling the unit already scales them), the category maps (phi, bands),
the time switches and time weights (they define the scenario, they are not
measurements) and the 15-minute access threshold (a reporting definition).
"""

import copy
from dataclasses import dataclass, field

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
        "wheelchair": ("fragmented_ramps", "stairs_blocked")})
    # (persona, time) pairs for which social grave danger (score 0-1) is a wall.
    grave_social_block: tuple = (("evening_female", "19:30"),)
    # Personas who may walk to a dock and ride the rest of the way.
    scooter_personas: tuple = ("captive", "choice")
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
    robustness_draws: int = 50               # demand draws: re-routed, costs fixed
    robustness_top_k: int = 20               # bundles per tier re-scored in each demand draw
    cost_draws: int = 1000                   # cost draws: no routing, demand fixed
    cost_spread: float = 0.25                # each cost draw: cost_egp x U(0.75, 1.25)

    # Technical constants (not perturbed).
    shade_fix_sigma: float = 0.9      # a shade fix makes an edge at least 90% shaded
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
        # A share can't leave 0-1, and a straight line is the shortest walk, so only
        # the detour's extra part (the 0.2 of 1.2) is scaled.
        p.share = {k: min(max(fn(v), 0.0), 1.0) for k, v in p.share.items()}
        p.logit["p_max"] = min(p.logit["p_max"], 1.0)
        p.detour_factor = 1 + fn(p.detour_factor - 1)
        return p

    def scaled(self, factor: float) -> "Params":
        return self._map_magnitudes(lambda v: v * factor)

    def perturbed(self, rng, spread: float = 0.25) -> "Params":
        """rng is a numpy Generator, e.g. np.random.default_rng(42)."""
        return self._map_magnitudes(lambda v: v * rng.uniform(1 - spread, 1 + spread))
