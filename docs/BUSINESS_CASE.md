> **GIW26 archive.** These figures predate the revised feeder model. See the [WFEO review](WFEO.md) for current scenario results.

# WASL business case (budget tier EGP 5,000,000)

Generated from `wasl_results.json`. Method and every number's source: `src/wasl/business.py`.

## 1. What the fixes really cost (bottom-up)

| Fix | In the candidates file | Recipe low | **Recipe base** | Recipe high | Base / file |
|---|---:|---:|---:|---:|---:|
| X-01 (crossing) | 4,099,000 | 1,925,814 | **4,098,798** | 8,352,498 | 1.0x |
| X-02 (crossing) | 4,093,000 | 1,921,656 | **4,092,792** | 8,343,720 | 1.0x |
| X-03 (crossing) | 4,078,000 | 1,911,558 | **4,078,206** | 8,322,402 | 1.0x |
| X-04 (crossing) | 4,089,000 | 1,918,686 | **4,088,502** | 8,337,450 | 1.0x |
| X-05 (crossing) | 4,084,000 | 1,915,716 | **4,084,212** | 8,331,180 | 1.0x |
| X-06 (crossing) | 4,103,000 | 1,928,784 | **4,103,088** | 8,358,768 | 1.0x |
| X-07 (crossing) | 4,101,000 | 1,927,002 | **4,100,514** | 8,355,006 | 1.0x |
| X-08 (crossing) | 4,087,000 | 1,917,498 | **4,086,786** | 8,334,942 | 1.0x |
| X-09 (crossing) | 4,093,000 | 1,921,656 | **4,092,792** | 8,343,720 | 1.0x |
| SH-01-1 (shade) | 1,399,000 | 843,480 | **1,399,200** | 2,468,400 | 1.0x |
| SH-01-2 (shade) | 1,399,000 | 843,480 | **1,399,200** | 2,468,400 | 1.0x |
| SH-01-3 (shade) | 1,399,000 | 843,480 | **1,399,200** | 2,468,400 | 1.0x |
| SW-01-1 (sidewalk) | 622,000 | 386,628 | **622,116** | 1,065,768 | 1.0x |
| SW-01-2 (sidewalk) | 550,000 | 342,804 | **550,308** | 952,248 | 1.0x |
| SW-01-3 (sidewalk) | 550,000 | 342,804 | **550,308** | 952,248 | 1.0x |
| SH-02-1 (shade) | 1,505,000 | 906,840 | **1,504,800** | 2,653,200 | 1.0x |
| SH-02-2 (shade) | 1,505,000 | 906,840 | **1,504,800** | 2,653,200 | 1.0x |
| SH-02-3 (shade) | 1,505,000 | 906,840 | **1,504,800** | 2,653,200 | 1.0x |
| SW-02-1 (sidewalk) | 648,000 | 403,392 | **648,384** | 1,109,856 | 1.0x |
| SW-02-2 (sidewalk) | 577,000 | 359,568 | **576,576** | 996,336 | 1.0x |
| SW-02-3 (sidewalk) | 577,000 | 359,568 | **576,576** | 996,336 | 1.0x |
| SH-03-1 (shade) | 1,452,000 | 875,160 | **1,452,000** | 2,560,800 | 1.0x |
| SH-03-2 (shade) | 1,452,000 | 875,160 | **1,452,000** | 2,560,800 | 1.0x |
| SH-03-3 (shade) | 1,452,000 | 875,160 | **1,452,000** | 2,560,800 | 1.0x |
| SW-03-1 (sidewalk) | 635,000 | 395,010 | **635,250** | 1,087,812 | 1.0x |
| SW-03-2 (sidewalk) | 563,000 | 351,186 | **563,442** | 974,292 | 1.0x |
| SW-03-3 (sidewalk) | 563,000 | 351,186 | **563,442** | 974,292 | 1.0x |
| SH-04-1 (shade) | 1,703,000 | 1,026,960 | **1,702,800** | 3,003,000 | 1.0x |
| SH-04-2 (shade) | 1,703,000 | 1,026,960 | **1,702,800** | 3,003,000 | 1.0x |
| SW-04-1 (sidewalk) | 686,000 | 427,350 | **686,070** | 1,173,612 | 1.0x |
| SW-04-2 (sidewalk) | 614,000 | 383,526 | **614,262** | 1,060,092 | 1.0x |
| SH-05-1 (shade) | 1,729,000 | 1,042,800 | **1,729,200** | 3,049,200 | 1.0x |
| SH-05-2 (shade) | 1,729,000 | 1,042,800 | **1,729,200** | 3,049,200 | 1.0x |
| SW-05-1 (sidewalk) | 698,000 | 435,138 | **698,346** | 1,194,468 | 1.0x |
| SW-05-2 (sidewalk) | 627,000 | 391,314 | **626,538** | 1,080,948 | 1.0x |
| SH-06-1 (shade) | 1,756,000 | 1,058,640 | **1,755,600** | 3,095,400 | 1.0x |
| SH-06-2 (shade) | 1,756,000 | 1,058,640 | **1,755,600** | 3,095,400 | 1.0x |
| SH-07-1 (shade) | 1,254,000 | 756,360 | **1,254,000** | 2,211,000 | 1.0x |
| SH-07-2 (shade) | 1,254,000 | 756,360 | **1,254,000** | 2,211,000 | 1.0x |
| SH-07-3 (shade) | 1,254,000 | 756,360 | **1,254,000** | 2,211,000 | 1.0x |
| SW-07-1 (sidewalk) | 518,000 | 323,070 | **518,430** | 883,212 | 1.0x |
| SW-07-2 (sidewalk) | 447,000 | 279,246 | **446,622** | 769,692 | 1.0x |
| SW-07-3 (sidewalk) | 447,000 | 279,246 | **446,622** | 769,692 | 1.0x |
| SH-08-1 (shade) | 1,287,000 | 776,160 | **1,287,000** | 2,270,400 | 1.0x |
| SH-08-2 (shade) | 1,287,000 | 776,160 | **1,287,000** | 2,270,400 | 1.0x |
| SH-08-3 (shade) | 1,287,000 | 776,160 | **1,287,000** | 2,270,400 | 1.0x |
| SW-08-1 (sidewalk) | 591,000 | 367,158 | **591,426** | 1,013,628 | 1.0x |
| SW-08-2 (sidewalk) | 520,000 | 323,334 | **519,618** | 900,108 | 1.0x |
| SW-08-3 (sidewalk) | 520,000 | 323,334 | **519,618** | 900,108 | 1.0x |
| M-01 (micromobility) | 663,000 | 436,128 | **663,432** | 1,136,520 | 1.0x |
| M-02 (micromobility) | 924,000 | 609,576 | **923,604** | 1,570,140 | 1.0x |
| M-03 (micromobility) | 901,000 | 594,528 | **901,032** | 1,532,520 | 1.0x |
| M-04 (micromobility) | 1,034,000 | 683,232 | **1,034,088** | 1,754,280 | 1.0x |
| M-05 (micromobility) | 956,000 | 630,960 | **955,680** | 1,623,600 | 1.0x |
| M-06 (micromobility) | 1,318,000 | 872,520 | **1,318,020** | 2,227,500 | 1.0x |
| M-09 (micromobility) | 1,161,000 | 767,976 | **1,161,204** | 1,966,140 | 1.0x |
| M-10 (micromobility) | 877,000 | 578,688 | **877,272** | 1,492,920 | 1.0x |
| M-11 (micromobility) | 646,000 | 424,248 | **645,612** | 1,106,820 | 1.0x |
| ADA-01-1 (sidewalk) | 493,000 | 306,900 | **493,020** | 840,312 | 1.0x |
| ADA-01-2 (sidewalk) | 421,000 | 263,076 | **421,212** | 726,792 | 1.0x |
| ADA-02-1 (sidewalk) | 239,000 | 147,510 | **238,590** | 402,732 | 1.0x |
| ADA-03-1 (sidewalk) | 415,000 | 259,182 | **415,074** | 716,364 | 1.0x |
| ADA-03-2 (sidewalk) | 487,000 | 303,006 | **486,882** | 829,884 | 1.0x |
| ADA-04-1 (sidewalk) | 320,000 | 199,320 | **320,100** | 540,672 | 1.0x |
| ADA-05-1 (sidewalk) | 327,000 | 203,808 | **327,096** | 552,288 | 1.0x |
| EV-01 (shuttle) | 1,905,000 | 387,552 | **605,088** | 1,008,480 | 0.32x |
| EV-02 (shuttle) | 1,877,000 | 368,544 | **576,576** | 960,960 | 0.31x |
| EV-03 (shuttle) | 1,881,000 | 371,712 | **581,328** | 968,880 | 0.31x |
| EV-04 (shuttle) | 1,828,000 | 336,072 | **527,868** | 879,780 | 0.29x |

Recipes (bill of quantities per fix):

- **crossing / jaywalk_arterial**: Two-stage signalised refuge crossing of both carriageways (HAWK on each), 4 m zebra, 3 x 8 m refuge, 4 ADA ramps, tactile, 2 solar lights, delineated 2 m scooter strip.
- **shade / tree_canopy**: 150 m shade corridor: 60 m of PV canopy at the exposed station approach, 25 trees on the rest, 4 solar lights.
- **sidewalk / bollard_level_ramps**: 300 m sidewalk spine: bollards every 2 m along the curb, 8 garage ramps levelled as raised tables, 20% of the paving relaid.
- **micromobility / lts_safe_hub**: Dock site for a 15-unit operator dock + 250 m protected connector (delineators every 2.5 m) + signage.
- **lighting / safe_night_spine**: 250 m Safe Night Spine: solar LED poles every 25 m, 2 solar SOS/CCTV beacons, 1 active micro-kiosk pad.
- **sidewalk / ada_curb_kit**: 120 m ADA Step-Free Choke-Point Kit: 1:12 curb ramps, tactile paving, bollards, audible units, shaded rest bench.
- **shuttle / accessible_ev_feeder**: Accessible low-floor EV neighborhood shuttle hub: shaded ADA boarding bay + protected corridor markings + wayfinding.

## 2. Ten-year cost-benefit, WASL bundle vs naive

Real discount rate 10%, life 10 years, upkeep per year crossing 5%, shade 4%, sidewalk 2%, micromobility 3%, gate 3%, lighting 4%, shuttle 15% of capital.

| | WASL (recipe costs) | Naive (recipe costs) | WASL (file costs) |
|---|---:|---:|---:|
| Fixes | M-05 + ADA-02-1 + EV-01 + EV-03 | M-11 + ADA-03-1 + EV-01 + EV-03 | M-05 + ADA-02-1 + EV-01 + EV-03 |
| Capital cost (EGP) | 2,380,686 | 2,247,102 | 4,981,000 |
| Upkeep / year | 2,811,405 | 2,805,632 | 3,201,360 |
| Unlocked daily riders | 819 | 817 | 819 |
| Fare money / year (operator) | 4,258,280 | 4,250,480 | 4,258,280 |
| Car costs avoided / year (riders) | 6,750,401 | 6,735,128 | 6,750,401 |
| CO2 avoided (t / year) | 430 | 429 | 430 |
| CO2 value / year (society) | 1,194,631 | 1,191,929 | 1,194,631 |
| of which car switchers' fares (transfer, counted once) | 1,264,120 | 1,261,260 | 1,264,120 |
| Social benefit / year | 10,939,192 | 10,916,277 | 10,939,192 |
| Operator payback (years, discounted) | 1.89 | 1.78 | 6.70 |
| Operator NPV | 6,509,737 | 6,630,862 | 1,513,316 |
| Social benefit-cost ratio | 3.42 | 3.44 | 2.73 |
| Social NPV | 47,561,050 | 47,589,299 | 42,564,629 |
| EGP per unlocked daily rider | 2,907 | 2,749 | 6,083 |

For scale: the two monorail lines cost about EGP 408,750 per design daily rider (USD 4.5 bn / 600,000 riders). WASL's bundle costs EGP 2,907 per rider it adds.

## 3. Safety, as a break-even

Value of a statistical life (iRAP: 70 x GDP per capita) = EGP 11,773,090. The WASL bundle pays for itself on safety alone if it prevents **0.259 deaths a year** (one every 3.86 years) or **1.04 serious injuries a year**. The engine counts jaywalking exposure, not crashes, so this is a threshold for a road-safety authority to judge, not a claim.

## 4. Sensitivity (WASL bundle)

| Case | Result |
|---|---|
| unit_costs_low | capex 1,537,734, social_bcr 3.66, operator_payback_years 1.12 |
| unit_costs_high | capex 4,003,692, social_bcr 3.03, operator_payback_years 3.85 |
| capex_-25pct | capex 1,785,514, social_bcr 3.59, operator_payback_years 1.34 |
| capex_+25pct | capex 2,975,858, social_bcr 3.27, operator_payback_years 2.53 |
| riders_-25pct | social_bcr 2.56, operator_payback_years – |
| riders_+25pct | social_bcr 4.27, operator_payback_years 1.05 |
| worst_case_capex+25_riders-25 | capex 2,975,858, social_bcr 2.45, operator_payback_years – |
| discount_6pct | social_npv 57,440,538, social_bcr 3.49 |
| discount_14pct | social_npv 40,014,794, social_bcr 3.35 |

## 5. Who pays

- **crossing**: NUCA (New Cairo City Authority) + National Authority for Tunnels (monorail operator): fare money is theirs; adjacent commercial hubs co-fund the signal
- **shade**: Compound developers and universities (GUC / GIU) along the spine as sponsored shade; canopy fascia carries the sponsor's name
- **sidewalk**: NUCA street works budget; frontage owners whose garage ramps get levelled
- **micromobility**: Scooter operators (Rabbit, Baddel) pay the dock and fleet; the city only provides the site and the protected connector
- **gate**: The compound's owners' association: a station-side gate raises their units' value; NUCA approves
- **lighting**: NUCA street-lighting budget + licensed kiosk operator / nearby commercial & compound co-sponsorship
- **shuttle**: Compound HOAs & developers (same model as Rehab / Madinaty internal EV shuttles) + NUCA accessible boarding bay

## 6. Sources and assumptions

- `egp_per_usd` = 54.5: Arab Finance / NBE quotes, Nov 2026: USD 53.4-55.0 (Ahram: record 56.3 on 27 Oct 2026)
- `fuel_92_egp_per_l` = 22.25: Ministry of Petroleum price, frozen to Dec 2026 (Ahram Online, Rio Times 7 Nov 2026)
- `car_l_per_100km` = 8.0: ASSUMED: typical Cairo compact sedan in urban traffic
- `car_nonfuel_share` = 0.5: ASSUMED: tyres, oil, maintenance add ~50% on top of fuel per km
- `gdp_per_capita_usd` = 3,086.0: World Bank via theglobaleconomy.com, 2025 (USD 3,339 in 2024)
- `vsl_gdp_multiple` = 70.0: iRAP crash-costing rule of thumb: VSL = 70 x GDP per capita (60-80 for sensitivity)
- `serious_injury_vsl_share` = 0.25: iRAP rule of thumb: a serious injury costs ~25% of a VSL
- `social_cost_co2_usd_t` = 51.0: US Interagency Working Group interim SCC, 2021 (conservative; World Bank shadow price 2026 is higher)
- `monorail_capex_usd` = 4,500,000,000.0: Reported cost of East + West Nile monorails (Al-Monitor / Malay Mail, May 2026; Al Jazeera gives USD 2.8 bn)
- `monorail_daily_riders_design` = 600,000: Design ridership of both lines when complete (Cairo Governorate / press)
- `monorail_stations` = 35: 22 East Nile + 13 West Nile stations
- Unit prices: see `UNIT_COSTS` in `src/wasl/business.py`; the ones marked PLANNING ESTIMATE need a local contractor quote before any tender.
