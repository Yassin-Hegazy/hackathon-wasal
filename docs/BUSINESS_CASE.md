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
| SH-01 (shade) | 2,363,000 | 1,429,560 | **2,362,800** | 4,210,800 | 1.0x |
| SW-01 (sidewalk) | 1,575,000 | 982,806 | **1,575,222** | 2,720,652 | 1.0x |
| SH-02 (shade) | 2,389,000 | 1,445,400 | **2,389,200** | 4,263,600 | 1.0x |
| SW-02 (sidewalk) | 1,730,000 | 1,078,704 | **1,729,728** | 2,989,008 | 1.0x |
| SH-03 (shade) | 2,376,000 | 1,437,480 | **2,376,000** | 4,237,200 | 1.0x |
| SW-03 (sidewalk) | 1,679,000 | 1,046,364 | **1,678,908** | 2,903,208 | 1.0x |
| SH-04 (shade) | 2,178,000 | 1,316,040 | **2,178,000** | 3,867,600 | 1.0x |
| SW-04 (sidewalk) | 1,295,000 | 806,652 | **1,294,524** | 2,238,984 | 1.0x |
| SH-05 (shade) | 2,191,000 | 1,323,960 | **2,191,200** | 3,894,000 | 1.0x |
| SW-05 (sidewalk) | 1,319,000 | 822,228 | **1,319,076** | 2,280,696 | 1.0x |
| SH-06 (shade) | 2,191,000 | 1,323,960 | **2,191,200** | 3,894,000 | 1.0x |
| SH-07 (shade) | 2,270,000 | 1,372,800 | **2,270,400** | 4,039,200 | 1.0x |
| SW-07 (sidewalk) | 1,395,000 | 870,738 | **1,395,306** | 2,409,396 | 1.0x |
| SH-08 (shade) | 2,277,000 | 1,376,760 | **2,277,000** | 4,052,400 | 1.0x |
| SW-08 (sidewalk) | 1,487,000 | 926,508 | **1,486,716** | 2,571,096 | 1.0x |
| M-01 (micromobility) | 663,000 | 436,128 | **663,432** | 1,136,520 | 1.0x |
| M-02 (micromobility) | 924,000 | 609,576 | **923,604** | 1,570,140 | 1.0x |
| M-03 (micromobility) | 901,000 | 594,528 | **901,032** | 1,532,520 | 1.0x |
| M-04 (micromobility) | 1,034,000 | 683,232 | **1,034,088** | 1,754,280 | 1.0x |
| M-05 (micromobility) | 956,000 | 630,960 | **955,680** | 1,623,600 | 1.0x |
| M-06 (micromobility) | 1,318,000 | 872,520 | **1,318,020** | 2,227,500 | 1.0x |
| M-09 (micromobility) | 1,161,000 | 767,976 | **1,161,204** | 1,966,140 | 1.0x |
| M-10 (micromobility) | 877,000 | 578,688 | **877,272** | 1,492,920 | 1.0x |
| M-11 (micromobility) | 646,000 | 424,248 | **645,612** | 1,106,820 | 1.0x |

Recipes (bill of quantities per fix):

- **crossing / jaywalk_arterial**: Two-stage signalised refuge crossing of both carriageways (HAWK on each), 4 m zebra, 3 x 8 m refuge, 4 ADA ramps, tactile, 2 solar lights, delineated 2 m scooter strip.
- **shade / tree_canopy**: 150 m shade corridor: 60 m of PV canopy at the exposed station approach, 25 trees on the rest, 4 solar lights.
- **sidewalk / bollard_level_ramps**: 300 m sidewalk spine: bollards every 2 m along the curb, 8 garage ramps levelled as raised tables, 20% of the paving relaid.
- **micromobility / lts_safe_hub**: Dock site for a 15-unit operator dock + 250 m protected connector (delineators every 2.5 m) + signage.

## 2. Ten-year cost-benefit, WASL bundle vs naive

Real discount rate 10%, life 10 years, upkeep per year crossing 5%, shade 4%, sidewalk 2%, micromobility 3%, gate 3% of capital.

| | WASL (recipe costs) | Naive (recipe costs) | WASL (file costs) |
|---|---:|---:|---:|
| Fixes | M-01 + M-02 + M-04 + M-05 + M-11 | M-01 + M-02 + M-04 + M-05 + M-11 | M-01 + M-02 + M-04 + M-05 + M-11 |
| Capital cost (EGP) | 4,222,416 | 4,222,416 | 4,223,000 |
| Upkeep / year | 126,672 | 126,672 | 126,690 |
| Unlocked daily riders | 861 | 861 | 861 |
| Fare money / year (operator) | 4,477,720 | 4,477,720 | 4,477,720 |
| Car costs avoided / year (riders) | 7,886,667 | 7,886,667 | 7,886,667 |
| CO2 avoided (t / year) | 502 | 502 | 502 |
| CO2 value / year (society) | 1,395,719 | 1,395,719 | 1,395,719 |
| of which car switchers' fares (transfer, counted once) | 1,476,904 | 1,476,904 | 1,476,904 |
| Social benefit / year | 12,283,202 | 12,283,202 | 12,283,202 |
| Operator payback (years, discounted) | 1.07 | 1.07 | 1.07 |
| Operator NPV | 22,512,887 | 22,512,887 | 22,512,196 |
| Social benefit-cost ratio | 15.09 | 15.09 | 15.09 |
| Social NPV | 70,474,195 | 70,474,195 | 70,473,503 |
| EGP per unlocked daily rider | 4,904 | 4,904 | 4,904 |

For scale: the two monorail lines cost about EGP 408,750 per design daily rider (USD 4.5 bn / 600,000 riders). WASL's bundle costs EGP 4,904 per rider it adds.

## 3. Safety, as a break-even

Value of a statistical life (iRAP: 70 x GDP per capita) = EGP 11,773,090. The WASL bundle pays for itself on safety alone if it prevents **0.047 deaths a year** (one every 21.28 years) or **0.19 serious injuries a year**. The engine counts jaywalking exposure, not crashes, so this is a threshold for a road-safety authority to judge, not a claim.

## 4. Sensitivity (WASL bundle)

| Case | Result |
|---|---|
| unit_costs_low | capex 2,784,144, social_bcr 22.89, operator_payback_years 0.70 |
| unit_costs_high | capex 7,191,360, social_bcr 8.86, operator_payback_years 1.94 |
| capex_-25pct | capex 3,166,812, social_bcr 20.12, operator_payback_years 0.79 |
| capex_+25pct | capex 5,278,020, social_bcr 12.07, operator_payback_years 1.38 |
| riders_-25pct | social_bcr 11.32, operator_payback_years 1.48 |
| riders_+25pct | social_bcr 18.87, operator_payback_years 0.85 |
| worst_case_capex+25_riders-25 | capex 5,278,020, social_bcr 9.06, operator_payback_years 1.90 |
| discount_6pct | social_npv 85,250,699, social_bcr 17.54 |
| discount_14pct | social_npv 59,187,448, social_bcr 13.12 |

## 5. Who pays

- **crossing**: NUCA (New Cairo City Authority) + National Authority for Tunnels (monorail operator): fare money is theirs; adjacent commercial hubs co-fund the signal
- **shade**: Compound developers and universities (GUC / GIU) along the spine as sponsored shade; canopy fascia carries the sponsor's name
- **sidewalk**: NUCA street works budget; frontage owners whose garage ramps get levelled
- **micromobility**: Scooter operators (Rabbit, Baddel) pay the dock and fleet; the city only provides the site and the protected connector
- **gate**: The compound's owners' association: a station-side gate raises their units' value; NUCA approves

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
