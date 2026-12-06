# Methodology and results

## Data and model
Narges Monorail Station pilot, 30.025453 N, 31.459884 E; 1,550 m study radius; EPSG:32636 projected metres. 7,255 mapped building footprints, estimated building heights, 5,928 estimated commuters (residents × 0.33, team assumption). Population allocation is not a census or ridership survey.
The corrected graph contains 8,806 nodes and 16,016 directed edges; four station approach coordinates snap to graph nodes. This does not certify step-free access. Demand assignments use nearest graph nodes where compound membership is missing.
The engine computes persona-sensitive perceived travel costs and building-only shadows at 08:00, 13:30 and 19:30; tree and viaduct shadows are missing. Heat, social, sidewalk, dog and crossing weights are model assumptions. The complete numerical assumptions and source descriptions are in the original results JSON, not independently validated literature citations.

## Primary portfolio (shadow-aware)
Baseline daily predicted riders: 153.0. All 8,192 subsets of 13 hypothetical candidates evaluated. Full robustness: 50 demand, 1,000 cost and 1,000 metric draws, as recorded in batch logs.

| Budget EGP | Spending EGP | Additional daily riders | Naive additional riders |
|---:|---:|---:|---:|
| 150,000 | 120,000 | 6.9 | 6.9 |
| 300,000 | 290,000 | 11.2 | 11.2 |
| 500,000 | 490,000 | 12.8 | 12.8 |
| 750,000 | 690,000 | 13.5 | 13.5 |
| 1,000,000 | 910,000 | 13.8 | 13.8 |
| 1,500,000 | 1,300,000 | 13.8 | 13.8 |

## Combined scenario
Baseline: 154.1 modeled daily riders. Includes hypothetical J-03 restoration and wheelchair sidewalk repairs. Separate repair costs are omitted from portfolio expenditure. Reduced robustness draws; do not imply the primary full robustness applies to the combined scenario.

## Limits
No physical approval for original 39 candidates; no verified compound membership or gate coverage; no verified overpasses in the inventory; five unverified safety polygons; station step-free access unverified. Absence from inventory does not prove absence on the ground. J-01/J-02 vehicular interfaces are not enabled as safe pedestrian routes. Construction costs are estimates, not quotations. The digital twin uses older building-level accessibility coloring alongside newer aggregate outputs; distinguish these layers. The model does not establish causal or observed impact. WASL and naive optimization tie on the tested portfolios.
