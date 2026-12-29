# Experiment 2: risk-aversion frontier

## Question

What mean-versus-risk frontier does gamma trace, and where does the fixed-spread baseline sit?

## Result

Fixed-spread baseline (half-spread 2): mean 673, SD 549, Sharpe 1.23.

- InventorySkew: best Sharpe 6.04 at γ = 0.001 (mean 502, SD 83). Against the baseline on the same seeds: mean -171 [-245, -97], SD -466 [-542, -382].
- AvellanedaStoikov: best Sharpe 6.80 at γ = 0.001 (mean 527, SD 77). Against the baseline on the same seeds: mean -146 [-221, -72], SD -471 [-551, -392].
- AdaptiveAS (oracle): best Sharpe 7.01 at γ = 0.001 (mean 493, SD 70). Against the baseline on the same seeds: mean -180 [-255, -105], SD -478 [-557, -402].

## Frontier points

| Strategy | Swept | Value | Seeds | Mean PnL | 95% lo | 95% hi | SD | Sharpe | 5th pct |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| InventorySkew | gamma | 0 | 200 | 673 | 597 | 749 | 549 | 1.23 | -304 |
| AvellanedaStoikov | gamma | 0 | 200 | 673 | 597 | 749 | 549 | 1.23 | -304 |
| AdaptiveAS (oracle) | gamma | 0 | 200 | 610 | 585 | 634 | 176 | 3.47 | 341 |
| InventorySkew | gamma | 1e-05 | 200 | 587 | 571 | 604 | 119 | 4.93 | 400 |
| AvellanedaStoikov | gamma | 1e-05 | 200 | 714 | 678 | 751 | 262 | 2.73 | 313 |
| AdaptiveAS (oracle) | gamma | 1e-05 | 200 | 625 | 603 | 646 | 153 | 4.08 | 373 |
| InventorySkew | gamma | 3e-05 | 200 | 587 | 571 | 604 | 119 | 4.93 | 400 |
| AvellanedaStoikov | gamma | 3e-05 | 200 | 683 | 660 | 706 | 166 | 4.11 | 419 |
| AdaptiveAS (oracle) | gamma | 3e-05 | 200 | 627 | 610 | 644 | 121 | 5.17 | 418 |
| InventorySkew | gamma | 0.0001 | 200 | 586 | 570 | 602 | 118 | 4.97 | 395 |
| AvellanedaStoikov | gamma | 0.0001 | 200 | 661 | 644 | 678 | 121 | 5.48 | 483 |
| AdaptiveAS (oracle) | gamma | 0.0001 | 200 | 624 | 611 | 638 | 99.1 | 6.3 | 474 |
| InventorySkew | gamma | 0.0003 | 200 | 561 | 546 | 575 | 105 | 5.32 | 397 |
| AvellanedaStoikov | gamma | 0.0003 | 200 | 626 | 613 | 639 | 95.1 | 6.58 | 480 |
| AdaptiveAS (oracle) | gamma | 0.0003 | 200 | 592 | 580 | 604 | 85.2 | 6.95 | 465 |
| InventorySkew | gamma | 0.001 | 200 | 502 | 491 | 514 | 83.1 | 6.04 | 367 |
| AvellanedaStoikov | gamma | 0.001 | 200 | 527 | 516 | 538 | 77.4 | 6.8 | 405 |
| AdaptiveAS (oracle) | gamma | 0.001 | 200 | 493 | 484 | 503 | 70.3 | 7.01 | 386 |
| InventorySkew | gamma | 0.003 | 200 | 270 | 262 | 278 | 57.2 | 4.72 | 183 |
| AvellanedaStoikov | gamma | 0.003 | 200 | 299 | 292 | 307 | 55.5 | 5.4 | 217 |
| AdaptiveAS (oracle) | gamma | 0.003 | 200 | 267 | 260 | 274 | 50.4 | 5.3 | 179 |
| InventorySkew | gamma | 0.01 | 200 | -61.4 | -68.6 | -54.2 | 52.3 | -1.17 | -149 |
| AvellanedaStoikov | gamma | 0.01 | 200 | 79.6 | 74.8 | 84.4 | 34.8 | 2.29 | 32.9 |
| AdaptiveAS (oracle) | gamma | 0.01 | 200 | 50 | 46 | 54 | 28.7 | 1.74 | 11 |
| FixedSpread | half_spread | 1 | 200 | 639 | 508 | 770 | 946 | 0.675 | -1,205 |
| FixedSpread | half_spread | 1.5 | 200 | 733 | 635 | 832 | 710 | 1.03 | -450 |
| FixedSpread | half_spread | 2 | 200 | 673 | 597 | 749 | 549 | 1.23 | -304 |
| FixedSpread | half_spread | 3 | 200 | 403 | 358 | 447 | 322 | 1.25 | -134 |
| FixedSpread | half_spread | 4 | 200 | 243 | 215 | 271 | 202 | 1.2 | -64.9 |
| FixedSpread | half_spread | 6 | 200 | 72.2 | 57.6 | 86.8 | 105 | 0.686 | -48.9 |

## Each point against the fixed-spread baseline (paired)

| Strategy | γ | Δ mean | lo | hi | Seeds req. (mean) | Δ SD | SD lo | SD hi | Seeds req. (SD) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| InventorySkew | 0 | 0 | 0 | 0 | ∞ | 0 | 0 | 0 | ∞ |
| AvellanedaStoikov | 0 | 0 | 0 | 0 | ∞ | 0 | 0 | 0 | ∞ |
| AdaptiveAS (oracle) | 0 | -63.6 | -127 | -0.0577 | 408 | -373 | -444 | -296 | 16.1 |
| InventorySkew | 1e-05 | -86.2 | -158 | -14.8 | 280 | -430 | -502 | -350 | 13.7 |
| AvellanedaStoikov | 1e-05 | 41.1 | -14.9 | 97.1 | 759 | -287 | -352 | -224 | 20.7 |
| AdaptiveAS (oracle) | 1e-05 | -48.7 | -116 | 18.4 | 777 | -396 | -469 | -319 | 14.6 |
| InventorySkew | 3e-05 | -86.2 | -158 | -14.8 | 280 | -430 | -499 | -353 | 12.3 |
| AvellanedaStoikov | 3e-05 | 9.91 | -59.7 | 79.5 | 20,163 | -382 | -458 | -307 | 15.7 |
| AdaptiveAS (oracle) | 3e-05 | -46.4 | -119 | 25.8 | 989 | -427 | -497 | -348 | 12.9 |
| InventorySkew | 0.0001 | -87.4 | -159 | -15.7 | 275 | -431 | -507 | -357 | 12.8 |
| AvellanedaStoikov | 0.0001 | -12.4 | -84.8 | 60 | 13,924 | -428 | -504 | -350 | 13.1 |
| AdaptiveAS (oracle) | 0.0001 | -49 | -123 | 24.8 | 926 | -450 | -526 | -371 | 12.1 |
| InventorySkew | 0.0003 | -113 | -186 | -39.8 | 171 | -443 | -518 | -364 | 12.2 |
| AvellanedaStoikov | 0.0003 | -47.5 | -121 | 26.5 | 992 | -454 | -536 | -376 | 12.8 |
| AdaptiveAS (oracle) | 0.0003 | -81.4 | -156 | -6.76 | 344 | -464 | -538 | -382 | 11.5 |
| InventorySkew | 0.001 | -171 | -245 | -96.9 | 76.6 | -466 | -542 | -382 | 11.8 |
| AvellanedaStoikov | 0.001 | -146 | -221 | -71.7 | 106 | -471 | -551 | -392 | 11.6 |
| AdaptiveAS (oracle) | 0.001 | -180 | -255 | -105 | 71.1 | -478 | -557 | -402 | 10.8 |
| InventorySkew | 0.003 | -403 | -479 | -328 | 14.4 | -492 | -570 | -409 | 10.9 |
| AvellanedaStoikov | 0.003 | -374 | -449 | -299 | 16.5 | -493 | -569 | -411 | 10.4 |
| AdaptiveAS (oracle) | 0.003 | -406 | -482 | -331 | 14 | -498 | -578 | -417 | 10.2 |
| InventorySkew | 0.01 | -735 | -811 | -658 | 4.42 | -496 | -571 | -420 | 9.8 |
| AvellanedaStoikov | 0.01 | -594 | -669 | -518 | 6.64 | -514 | -591 | -434 | 9.6 |
| AdaptiveAS (oracle) | 0.01 | -623 | -699 | -547 | 6.08 | -520 | -601 | -442 | 9.46 |

## Sample size

Each configuration was run on the same 200 seeds, so differences are paired. `seeds_required` is the number of seeds at which the observed difference would be detected at the 5% level with 80% power, given the observed spread of per-seed differences. A value above the number of seeds used means that difference is not established by this run.

- `mean_seeds_required`: 10 of 22 comparisons need no more than the 200 seeds used (median requirement 278, largest 20,163).
- `std_seeds_required`: 22 of 22 comparisons need no more than the 200 seeds used (median requirement 12, largest 21).

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 0 to 199 (200). Sessions simulated: 6,000. Runtime: 104.6 s.
