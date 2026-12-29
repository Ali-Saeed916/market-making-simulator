# Experiment 4: jump-risk stress test

## Question

Does inventory skewing protect the tail when the latent price jumps?

## Result

5th-percentile PnL with one jump per session (400 seeds; jump at least 25 ticks, Pareto tail exponent 3):

- FixedSpread: -789 [-1156, -481] with the jump, -224 without.
- InventorySkew: 332 [325, 354] with the jump, 372 without.
- AvellanedaStoikov: 359 [344, 383] with the jump, 410 without.
- AdaptiveAS (oracle): 343 [325, 357] with the jump, 388 without.

- AdaptiveAS (oracle) minus FixedSpread, 5th percentile, same seeds: +1132 [+823, +1504]; seeds required 97.
- AvellanedaStoikov minus FixedSpread, 5th percentile, same seeds: +1148 [+844, +1599]; seeds required 102.
- InventorySkew minus FixedSpread, 5th percentile, same seeds: +1121 [+816, +1502]; seeds required 97.

## PnL by regime and strategy

| Regime | Strategy | Seeds | Mean PnL | 95% lo | 95% hi | SD | Sharpe | 5th pct | 5th pct lo | 5th pct hi |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| no jump | FixedSpread | 400 | 684 | 631 | 736 | 537 | 1.27 | -224 | -348 | -28.9 |
| no jump | InventorySkew | 400 | 510 | 501 | 518 | 86.8 | 5.88 | 372 | 362 | 385 |
| no jump | AvellanedaStoikov | 400 | 531 | 523 | 539 | 78.1 | 6.79 | 410 | 381 | 417 |
| no jump | AdaptiveAS (oracle) | 400 | 497 | 490 | 504 | 70.9 | 7.01 | 388 | 374 | 396 |
| jump | FixedSpread | 400 | 561 | 468 | 654 | 950 | 0.591 | -789 | -1,156 | -481 |
| jump | InventorySkew | 400 | 486 | 476 | 495 | 95.6 | 5.08 | 332 | 325 | 354 |
| jump | AvellanedaStoikov | 400 | 502 | 493 | 510 | 85.7 | 5.85 | 359 | 344 | 383 |
| jump | AdaptiveAS (oracle) | 400 | 468 | 460 | 475 | 78.2 | 5.98 | 343 | 325 | 357 |

## Why: the position carried into the jump

| Strategy | Mean |inventory| before jump | Share caught wrong way | Share flat | Mean cost of jump | 5th pct cost of jump | Worst cost of jump | Corr(inventory × jump, cost) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| FixedSpread | 13.6 | 0.542 | 0.0175 | -123 | -1,326 | -7,913 | 0.96 |
| InventorySkew | 0.938 | 0.357 | 0.302 | -24.2 | -126 | -502 | 0.271 |
| AvellanedaStoikov | 0.845 | 0.31 | 0.405 | -29.2 | -110 | -412 | 0.204 |
| AdaptiveAS (oracle) | 0.845 | 0.31 | 0.405 | -29.1 | -111 | -404 | 0.211 |

The cost of the jump is PnL with the jump minus PnL without it on the same seed. Exposure is the inventory held just before the jump times the jump size.

## Against FixedSpread with the jump (paired)

| Strategy | Δ 5th pct | lo | hi | Seeds req. (5th pct) | Δ mean | Seeds req. (mean) | Δ SD | Seeds req. (SD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AdaptiveAS (oracle) | 1,132 | 823 | 1,504 | 97 | -93.3 | 793 | -872 | 30.1 |
| AvellanedaStoikov | 1,148 | 844 | 1,599 | 102 | -59.2 | 1,964 | -864 | 31 |
| InventorySkew | 1,121 | 816 | 1,502 | 96.6 | -75.4 | 1,199 | -854 | 30.1 |

## Sample size

Each configuration was run on the same 400 seeds, so differences are paired. `seeds_required` is the number of seeds at which the observed difference would be detected at the 5% level with 80% power, given the observed spread of per-seed differences. A value above the number of seeds used means that difference is not established by this run.

- `p5_seeds_required`: 3 of 3 comparisons need no more than the 400 seeds used (median requirement 97, largest 102).
- `mean_seeds_required`: 0 of 3 comparisons need no more than the 400 seeds used (median requirement 1,199, largest 1,964).
- `std_seeds_required`: 3 of 3 comparisons need no more than the 400 seeds used (median requirement 30, largest 31).

A 5th percentile of 400 sessions rests on about 20 observations, which is why this experiment uses 2 times the seeds of the others.

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 0 to 399 (400). Sessions simulated: 3,200. Runtime: 54.1 s.
