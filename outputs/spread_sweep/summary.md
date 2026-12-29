# Experiment 1: FixedSpread half-spread sweep

## Question

Is PnL non-monotonic in the quoted spread, and what breaks at each end?

## Result

Mean PnL peaks at a half-spread of 1.5 ticks (733) and falls on both sides: 300 at 0.5 ticks and 2 at 14 ticks.

- Too tight (0.5): 1688 units filled per session; informed fills cost -713 and inventory carry -69, against 1083 earned from uninformed fills. Per unit, an informed fill is worth -1.46 ticks against the latent price at the moment of the fill, and -0.51 ticks against the mid 100 steps later.
- Too wide (14): 0.1 units filled per session; each fill is profitable but there are too few of them.

## PnL by half-spread

| Half-spread | Seeds | Mean PnL | 95% lo | 95% hi | SD | Sharpe | 5th pct |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 | 200 | 300 | 137 | 464 | 1,177 | 0.255 | -1,721 |
| 1 | 200 | 639 | 508 | 770 | 946 | 0.675 | -1,205 |
| 1.5 | 200 | 733 | 635 | 832 | 710 | 1.03 | -450 |
| 2 | 200 | 673 | 597 | 749 | 549 | 1.23 | -304 |
| 2.5 | 200 | 513 | 458 | 567 | 396 | 1.29 | -89.8 |
| 3 | 200 | 403 | 358 | 447 | 322 | 1.25 | -134 |
| 4 | 200 | 243 | 215 | 271 | 202 | 1.2 | -64.9 |
| 5 | 200 | 130 | 108 | 152 | 156 | 0.834 | -50.7 |
| 6 | 200 | 72.2 | 57.6 | 86.8 | 105 | 0.686 | -48.9 |
| 8 | 200 | 18.3 | 12.2 | 24.3 | 43.7 | 0.419 | -31.4 |
| 10 | 200 | 5.98 | 2.26 | 9.71 | 26.9 | 0.223 | -0.525 |
| 14 | 200 | 1.71 | -0.285 | 3.7 | 14.4 | 0.119 | 0 |

## The two failure modes

| Half-spread | Quoted half-spread | Units filled | Informed share of fills | Effective half-spread | Markout@100 uninformed | Markout@100 informed | Latent edge, informed | Edge: uninformed | Edge: informed | Inventory carry | Mean PnL | SD | Mean max |inventory| |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.5 | 0.721 | 1,688 | 0.29 | 0.672 | 0.673 | -0.505 | -1.46 | 1,083 | -713 | -68.8 | 300 | 1,177 | 74.3 |
| 1 | 1.26 | 1,073 | 0.292 | 1.16 | 1.11 | -0.139 | -0.837 | 1,005 | -262 | -104 | 639 | 946 | 56.5 |
| 1.5 | 1.73 | 665 | 0.295 | 1.65 | 1.56 | 0.23 | -0.322 | 840 | -63.1 | -44.2 | 733 | 710 | 41.7 |
| 2 | 2.26 | 402 | 0.294 | 2.14 | 2.03 | 0.626 | 0.224 | 656 | 26.4 | -9.16 | 673 | 549 | 30.8 |
| 2.5 | 2.74 | 244 | 0.295 | 2.63 | 2.41 | 0.961 | 0.649 | 476 | 46.7 | -9.98 | 513 | 396 | 23.8 |
| 3 | 3.26 | 152 | 0.298 | 3.13 | 2.88 | 1.37 | 1.14 | 350 | 51.6 | 0.987 | 403 | 322 | 18.8 |
| 4 | 4.26 | 61.4 | 0.298 | 4.12 | 3.73 | 2.07 | 2.05 | 185 | 37.5 | 20.6 | 243 | 202 | 12.5 |
| 5 | 5.26 | 25.8 | 0.296 | 5.11 | 4.57 | 2.84 | 2.89 | 95.4 | 22.1 | 12.5 | 130 | 156 | 8.21 |
| 6 | 6.26 | 11.5 | 0.294 | 6.09 | 5.42 | 3.8 | 3.8 | 51.1 | 12.8 | 8.28 | 72.2 | 105 | 5.23 |
| 8 | 8.26 | 2.35 | 0.311 | 7.96 | 7.18 | 5.86 | 5.5 | 13.2 | 4.01 | 1.12 | 18.3 | 43.7 | 1.65 |
| 10 | 10.3 | 0.635 | 0.291 | 9.94 | 8.8 | 7.88 | 7.22 | 4.42 | 1.33 | 0.23 | 5.98 | 26.9 | 0.495 |
| 14 | 14.3 | 0.08 | 0.25 | 13.9 | 13.2 | 14.8 | 10.8 | 0.842 | 0.215 | 0.649 | 1.71 | 14.4 | 0.08 |

## Best half-spread against each other one (paired, mean PnL)

| Half-spread | PnL of best − PnL of this | 95% lo | 95% hi | Seeds required |
| ---: | ---: | ---: | ---: | ---: |
| 0.5 | 433 | 298 | 567 | 39.4 |
| 1 | 94.2 | 6.34 | 182 | 355 |
| 2 | 59.8 | -6.17 | 126 | 497 |
| 2.5 | 220 | 142 | 299 | 51.6 |
| 3 | 330 | 242 | 419 | 29.5 |
| 4 | 490 | 397 | 582 | 14.6 |
| 5 | 603 | 508 | 698 | 10.1 |
| 6 | 661 | 563 | 758 | 8.9 |
| 8 | 715 | 617 | 813 | 7.65 |
| 10 | 727 | 629 | 825 | 7.48 |
| 14 | 731 | 633 | 830 | 7.41 |

The best half-spread is chosen on the same seeds it is compared on, which flatters it slightly against its close neighbours; the comparisons against the tight and wide ends are far outside that effect.

## Sample size

Each configuration was run on the same 200 seeds, so differences are paired. `seeds_required` is the number of seeds at which the observed difference would be detected at the 5% level with 80% power, given the observed spread of per-seed differences. A value above the number of seeds used means that difference is not established by this run.

- `mean_seeds_required`: 9 of 11 comparisons need no more than the 200 seeds used (median requirement 15, largest 497).

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 0 to 199 (200). Sessions simulated: 2,400. Runtime: 40.0 s.
