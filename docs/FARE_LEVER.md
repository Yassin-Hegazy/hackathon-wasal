# The fare lever next to WASL (Narges station)

Generated from `web/data/wasl_results.json` (2026-12-05T17:25:48+00:00) by `scripts/10_fare_lever.py`.

The monorail's best-known barrier is its fare. WASL does not change the fare. This puts the two levers side by side, using published fare elasticities (ASSUMED: Paulley et al. 2006, *Transport Policy* 13(4): metro about -0.3 in the short run, about -0.6 in the long run).

Today: about **975** daily riders around Narges at **EGP 10** a trip (half the cheapest ticket, the subscription price). WASL at EGP 5M (M-05, ADA-02-1, EV-01, EV-03) adds **819** riders for a one-off EGP 4.98M, and those riders bring **EGP 4.26M** of fares a year.

| Elasticity | Fare cut | Riders added by the cut alone | Fares lost a year (this station only) | Lost fares per added rider, a year | WASL + the cut, riders added |
|---|---|---|---|---|---|
| -0.3 | 25% (EGP 7.5) | 88 | EGP 924,370 | EGP 10,522 | 981 |
| -0.3 | 50% (EGP 5) | 225 | EGP 1,948,249 | EGP 8,648 | 1,234 |
| -0.6 | 25% (EGP 7.5) | 184 | EGP 550,877 | EGP 3,000 | 1,157 |
| -0.6 | 50% (EGP 5) | 503 | EGP 1,227,155 | EGP 2,442 | 1,744 |

**How to read it.** A fare cut adds riders but costs fares every year, and on the real line it costs them at every station, not just this one. WASL's fixes are paid once and bring fares in. The two stack: the riders WASL brings within reach also respond to a cheaper fare.

**Limits.** The elasticities come from UK and European studies, not Cairo. A fare cut also draws riders from further away than our 1-2 km catchment, which this per-station view doesn't count.
