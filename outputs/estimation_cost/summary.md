# Experiment 5: cost of online estimation

## Question

How much does AdaptiveAS lose by estimating sigma and k instead of being given them?

## Result

Oracle parameters (σ = 0.3, k = 0.65): mean 493, SD 70, Sharpe 7.01, 5th percentile 386.

- Online, prior = oracle: mean +43 [+36, +50], SD +5 [-2, +11], 5th percentile +32 [+18, +58] relative to oracle; Sharpe 7.12. Average estimates over the session: σ̂ = 0.263, k̂ = 0.782.
- Online, prior σ×2, k÷2: mean -60 [-67, -53], SD -7 [-12, -2], 5th percentile -56 [-71, -32] relative to oracle; Sharpe 6.83. Average estimates over the session: σ̂ = 0.343, k̂ = 0.715.
- Online, prior σ÷2, k×2: mean +86 [+78, +93], SD +7 [+0, +13], 5th percentile +59 [+48, +81] relative to oracle; Sharpe 7.48. Average estimates over the session: σ̂ = 0.231, k̂ = 0.839.

## PnL and estimates by variant

| Variant | Seeds | Mean PnL | 95% lo | 95% hi | SD | Sharpe | 5th pct | Mean σ̂ | Mean k̂ | Quoted half-spread | Units filled | Mean max |inventory| |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Oracle σ and k | 200 | 493 | 484 | 503 | 70.3 | 7.01 | 386 | 0.3 | 0.65 | 2.26 | 439 | 5.92 |
| Online, prior = oracle | 200 | 536 | 526 | 547 | 75.3 | 7.12 | 418 | 0.263 | 0.782 | 1.99 | 552 | 7.29 |
| Online, prior σ×2, k÷2 | 200 | 433 | 424 | 442 | 63.4 | 6.83 | 331 | 0.343 | 0.715 | 2.35 | 458 | 6.79 |
| Online, prior σ÷2, k×2 | 200 | 579 | 568 | 590 | 77.4 | 7.48 | 445 | 0.231 | 0.839 | 1.84 | 614 | 7.52 |

## Against the oracle version (paired)

| Variant | Δ mean | lo | hi | Seeds req. (mean) | Δ SD | Seeds req. (SD) | Δ 5th pct | Seeds req. (5th pct) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Online, prior = oracle | 42.9 | 35.7 | 50 | 11.4 | 5.01 | 732 | 31.6 | 182 |
| Online, prior σ×2, k÷2 | -60.1 | -66.7 | -53.5 | 4.98 | -6.91 | 265 | -55.5 | 50.1 |
| Online, prior σ÷2, k×2 | 85.6 | 78.2 | 93 | 3.03 | 7.02 | 335 | 58.6 | 37.7 |

## Sample size

Each configuration was run on the same 200 seeds, so differences are paired. `seeds_required` is the number of seeds at which the observed difference would be detected at the 5% level with 80% power, given the observed spread of per-seed differences. A value above the number of seeds used means that difference is not established by this run.

- `mean_seeds_required`: 3 of 3 comparisons need no more than the 200 seeds used (median requirement 5, largest 11).
- `std_seeds_required`: 0 of 3 comparisons need no more than the 200 seeds used (median requirement 335, largest 732).
- `p5_seeds_required`: 3 of 3 comparisons need no more than the 200 seeds used (median requirement 50, largest 182).

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 0 to 199 (200). Sessions simulated: 800. Runtime: 17.1 s.
