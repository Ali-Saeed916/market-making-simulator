# Experiment 3: informed-flow sweep

## Question

How does each strategy degrade as the informed fraction rises, and when does market making stop paying?

## Where market making stops paying

- Informed trader always trades: the best fixed half-spread stays profitable on held-out seeds at every φ tested, up to φ = 1 (mean 384, 95% CI [245, 523], half-spread 2).
- Informed trader trades only at a profit: the best fixed half-spread stays profitable on held-out seeds at every φ tested, up to φ = 1 (mean 23, 95% CI [5, 42], half-spread 3).

## PnL by strategy and informed fraction

| Informed trader | Strategy | φ | Seeds | Mean PnL | 95% lo | 95% hi | SD | Sharpe | 5th pct |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| always trades | FixedSpread | 0 | 200 | 1e+03 | 902 | 1,097 | 703 | 1.42 | 60.6 |
| always trades | FixedSpread | 0.15 | 200 | 778 | 697 | 858 | 581 | 1.34 | -79.7 |
| always trades | FixedSpread | 0.3 | 200 | 673 | 597 | 749 | 549 | 1.23 | -304 |
| always trades | FixedSpread | 0.45 | 200 | 574 | 499 | 649 | 544 | 1.06 | -225 |
| always trades | FixedSpread | 0.6 | 200 | 503 | 423 | 583 | 580 | 0.867 | -445 |
| always trades | FixedSpread | 0.75 | 200 | 453 | 360 | 545 | 667 | 0.679 | -505 |
| always trades | FixedSpread | 0.9 | 200 | 432 | 343 | 521 | 639 | 0.676 | -665 |
| always trades | FixedSpread | 1 | 200 | 408 | 310 | 506 | 707 | 0.577 | -946 |
| trades only at a profit | FixedSpread | 0 | 200 | 1e+03 | 902 | 1,097 | 703 | 1.42 | 60.6 |
| trades only at a profit | FixedSpread | 0.15 | 200 | 678 | 602 | 754 | 548 | 1.24 | -2.1 |
| trades only at a profit | FixedSpread | 0.3 | 200 | 434 | 362 | 506 | 518 | 0.838 | -234 |
| trades only at a profit | FixedSpread | 0.45 | 200 | 270 | 215 | 325 | 395 | 0.684 | -308 |
| trades only at a profit | FixedSpread | 0.6 | 200 | 132 | 87.8 | 176 | 318 | 0.414 | -561 |
| trades only at a profit | FixedSpread | 0.75 | 200 | 60.5 | 24.5 | 96.5 | 260 | 0.233 | -363 |
| trades only at a profit | FixedSpread | 0.9 | 200 | 31.4 | -0.77 | 63.6 | 232 | 0.135 | -451 |
| trades only at a profit | FixedSpread | 1 | 200 | 1.9 | -27.6 | 31.4 | 213 | 0.00893 | -438 |
| always trades | InventorySkew | 0 | 200 | 586 | 573 | 599 | 96.8 | 6.05 | 433 |
| always trades | AvellanedaStoikov | 0 | 200 | 605 | 592 | 619 | 97 | 6.24 | 454 |
| always trades | AdaptiveAS (oracle) | 0 | 200 | 552 | 541 | 563 | 77 | 7.17 | 420 |
| always trades | InventorySkew | 0.15 | 200 | 539 | 527 | 551 | 87.9 | 6.13 | 395 |
| always trades | AvellanedaStoikov | 0.15 | 200 | 559 | 548 | 571 | 83.5 | 6.7 | 424 |
| always trades | AdaptiveAS (oracle) | 0.15 | 200 | 522 | 512 | 532 | 72.6 | 7.18 | 409 |
| always trades | InventorySkew | 0.3 | 200 | 502 | 491 | 514 | 83.1 | 6.04 | 367 |
| always trades | AvellanedaStoikov | 0.3 | 200 | 527 | 516 | 538 | 77.4 | 6.8 | 405 |
| always trades | AdaptiveAS (oracle) | 0.3 | 200 | 493 | 484 | 503 | 70.3 | 7.01 | 386 |
| always trades | InventorySkew | 0.45 | 200 | 486 | 475 | 497 | 81.2 | 5.99 | 357 |
| always trades | AvellanedaStoikov | 0.45 | 200 | 498 | 487 | 510 | 81 | 6.16 | 362 |
| always trades | AdaptiveAS (oracle) | 0.45 | 200 | 471 | 461 | 481 | 70.7 | 6.66 | 348 |
| always trades | InventorySkew | 0.6 | 200 | 467 | 455 | 478 | 85 | 5.49 | 340 |
| always trades | AvellanedaStoikov | 0.6 | 200 | 476 | 465 | 487 | 77.8 | 6.12 | 352 |
| always trades | AdaptiveAS (oracle) | 0.6 | 200 | 452 | 443 | 462 | 69.9 | 6.47 | 344 |
| always trades | InventorySkew | 0.75 | 200 | 455 | 444 | 467 | 84.6 | 5.38 | 321 |
| always trades | AvellanedaStoikov | 0.75 | 200 | 466 | 454 | 477 | 82.5 | 5.65 | 328 |
| always trades | AdaptiveAS (oracle) | 0.75 | 200 | 442 | 431 | 452 | 75.5 | 5.85 | 317 |
| always trades | InventorySkew | 0.9 | 200 | 462 | 451 | 474 | 84.1 | 5.5 | 330 |
| always trades | AvellanedaStoikov | 0.9 | 200 | 462 | 449 | 474 | 88.3 | 5.23 | 311 |
| always trades | AdaptiveAS (oracle) | 0.9 | 200 | 437 | 425 | 448 | 80.8 | 5.4 | 298 |
| always trades | InventorySkew | 1 | 200 | 452 | 441 | 464 | 83.2 | 5.44 | 314 |
| always trades | AvellanedaStoikov | 1 | 200 | 454 | 442 | 466 | 87.8 | 5.17 | 295 |
| always trades | AdaptiveAS (oracle) | 1 | 200 | 432 | 421 | 443 | 79.9 | 5.41 | 302 |
| trades only at a profit | InventorySkew | 0 | 200 | 586 | 573 | 599 | 96.8 | 6.05 | 433 |
| trades only at a profit | AvellanedaStoikov | 0 | 200 | 605 | 592 | 619 | 97 | 6.24 | 454 |
| trades only at a profit | AdaptiveAS (oracle) | 0 | 200 | 552 | 541 | 563 | 77 | 7.17 | 420 |
| trades only at a profit | InventorySkew | 0.15 | 200 | 457 | 447 | 468 | 78.8 | 5.8 | 329 |
| trades only at a profit | AvellanedaStoikov | 0.15 | 200 | 479 | 468 | 490 | 78.1 | 6.13 | 359 |
| trades only at a profit | AdaptiveAS (oracle) | 0.15 | 200 | 445 | 436 | 455 | 66.8 | 6.67 | 337 |
| trades only at a profit | InventorySkew | 0.3 | 200 | 335 | 325 | 344 | 70.5 | 4.74 | 231 |
| trades only at a profit | AvellanedaStoikov | 0.3 | 200 | 354 | 345 | 362 | 60 | 5.89 | 262 |
| trades only at a profit | AdaptiveAS (oracle) | 0.3 | 200 | 331 | 323 | 338 | 53.7 | 6.17 | 243 |
| trades only at a profit | InventorySkew | 0.45 | 200 | 224 | 216 | 231 | 55.8 | 4.01 | 135 |
| trades only at a profit | AvellanedaStoikov | 0.45 | 200 | 240 | 233 | 248 | 54.1 | 4.44 | 156 |
| trades only at a profit | AdaptiveAS (oracle) | 0.45 | 200 | 228 | 221 | 235 | 47.8 | 4.77 | 160 |
| trades only at a profit | InventorySkew | 0.6 | 200 | 132 | 125 | 139 | 50.5 | 2.61 | 48.5 |
| trades only at a profit | AvellanedaStoikov | 0.6 | 200 | 140 | 134 | 147 | 46.8 | 2.99 | 68.2 |
| trades only at a profit | AdaptiveAS (oracle) | 0.6 | 200 | 134 | 129 | 140 | 41.4 | 3.24 | 74 |
| trades only at a profit | InventorySkew | 0.75 | 200 | 62 | 55.9 | 68.2 | 44.2 | 1.4 | -10.7 |
| trades only at a profit | AvellanedaStoikov | 0.75 | 200 | 61.4 | 55 | 67.8 | 46.1 | 1.33 | -22.2 |
| trades only at a profit | AdaptiveAS (oracle) | 0.75 | 200 | 61.2 | 55.8 | 66.7 | 39.3 | 1.56 | -2 |
| trades only at a profit | InventorySkew | 0.9 | 200 | 18.2 | 11.5 | 24.8 | 48.1 | 0.378 | -42.5 |
| trades only at a profit | AvellanedaStoikov | 0.9 | 200 | 13.5 | 7.07 | 19.9 | 46.2 | 0.291 | -57 |
| trades only at a profit | AdaptiveAS (oracle) | 0.9 | 200 | 11.7 | 6.47 | 17 | 38 | 0.309 | -47.3 |
| trades only at a profit | InventorySkew | 1 | 200 | -2.17 | -9 | 4.66 | 49.3 | -0.0441 | -92 |
| trades only at a profit | AvellanedaStoikov | 1 | 200 | -12 | -18.7 | -5.28 | 48.4 | -0.248 | -97.8 |
| trades only at a profit | AdaptiveAS (oracle) | 1 | 200 | -13.3 | -18.8 | -7.78 | 39.9 | -0.334 | -84.1 |

## Best fixed half-spread at each φ (chosen on even seeds, evaluated on odd)

| Informed trader | φ | Best half-spread | Mean (selection seeds) | Mean (held-out seeds) | 95% lo | 95% hi | Profitable |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| always trades | 0 | 0.5 | 1,504 | 1,597 | 1,324 | 1,871 | yes |
| always trades | 0.15 | 1 | 968 | 1,055 | 910 | 1,201 | yes |
| always trades | 0.3 | 1 | 647 | 631 | 427 | 834 | yes |
| always trades | 0.45 | 2 | 541 | 607 | 500 | 715 | yes |
| always trades | 0.6 | 2 | 486 | 520 | 406 | 634 | yes |
| always trades | 0.75 | 2 | 432 | 474 | 344 | 603 | yes |
| always trades | 0.9 | 2 | 416 | 448 | 324 | 571 | yes |
| always trades | 1 | 2 | 431 | 384 | 245 | 523 | yes |
| trades only at a profit | 0 | 0.5 | 1,504 | 1,597 | 1,324 | 1,871 | yes |
| trades only at a profit | 0.15 | 1 | 889 | 1,024 | 869 | 1,179 | yes |
| trades only at a profit | 0.3 | 1 | 599 | 519 | 369 | 670 | yes |
| trades only at a profit | 0.45 | 1 | 264 | 295 | 141 | 450 | yes |
| trades only at a profit | 0.6 | 2 | 108 | 155 | 94.3 | 216 | yes |
| trades only at a profit | 0.75 | 3 | 55.3 | 49.4 | 23.4 | 75.3 | yes |
| trades only at a profit | 0.9 | 3 | 32.3 | 33.2 | 11.1 | 55.4 | yes |
| trades only at a profit | 1 | 3 | 20.8 | 23.3 | 5.05 | 41.6 | yes |

## Realised informed share of market orders

| Informed trader | φ | Informed share of orders sent |
| :--- | ---: | ---: |
| always trades | 0 | 0 |
| always trades | 0.15 | 0.15 |
| always trades | 0.3 | 0.301 |
| always trades | 0.45 | 0.45 |
| always trades | 0.6 | 0.601 |
| always trades | 0.75 | 0.75 |
| always trades | 0.9 | 0.9 |
| always trades | 1 | 1 |
| trades only at a profit | 0 | 0 |
| trades only at a profit | 0.15 | 0.108 |
| trades only at a profit | 0.3 | 0.218 |
| trades only at a profit | 0.45 | 0.335 |
| trades only at a profit | 0.6 | 0.471 |
| trades only at a profit | 0.75 | 0.634 |
| trades only at a profit | 0.9 | 0.837 |
| trades only at a profit | 1 | 1 |

## Each strategy against FixedSpread at the same φ (paired)

| Informed trader | Strategy | φ | Δ mean | lo | hi | Seeds req. (mean) | Δ SD | Seeds req. (SD) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| always trades | InventorySkew | 0 | -413 | -508 | -319 | 21.3 | -606 | 10.2 |
| always trades | InventorySkew | 0.15 | -239 | -316 | -161 | 43 | -493 | 13.1 |
| always trades | InventorySkew | 0.3 | -171 | -245 | -96.9 | 76.6 | -466 | 12.3 |
| always trades | InventorySkew | 0.45 | -88.2 | -162 | -14.2 | 287 | -462 | 15.6 |
| always trades | InventorySkew | 0.6 | -36.2 | -115 | 42.5 | 1,930 | -495 | 15.8 |
| always trades | InventorySkew | 0.75 | 2.51 | -88.2 | 93.2 | 534,821 | -582 | 16.7 |
| always trades | InventorySkew | 0.9 | 30.4 | -56.3 | 117 | 3,323 | -555 | 15.1 |
| always trades | InventorySkew | 1 | 44.7 | -51.8 | 141 | 1,905 | -624 | 10.1 |
| always trades | AvellanedaStoikov | 0 | -394 | -489 | -299 | 23.9 | -606 | 10.7 |
| always trades | AvellanedaStoikov | 0.15 | -218 | -296 | -140 | 51.8 | -497 | 13.5 |
| always trades | AvellanedaStoikov | 0.3 | -146 | -221 | -71.7 | 106 | -471 | 11.3 |
| always trades | AvellanedaStoikov | 0.45 | -75.5 | -150 | -1.51 | 392 | -463 | 15.6 |
| always trades | AvellanedaStoikov | 0.6 | -26.7 | -105 | 51.8 | 3,529 | -502 | 16.8 |
| always trades | AvellanedaStoikov | 0.75 | 13.1 | -77.6 | 104 | 19,607 | -584 | 16.6 |
| always trades | AvellanedaStoikov | 0.9 | 29.7 | -57 | 116 | 3,488 | -551 | 15.3 |
| always trades | AvellanedaStoikov | 1 | 46.5 | -50.2 | 143 | 1,765 | -619 | 9.67 |
| always trades | AdaptiveAS (oracle) | 0 | -448 | -543 | -352 | 18.7 | -626 | 10.7 |
| always trades | AdaptiveAS (oracle) | 0.15 | -256 | -334 | -178 | 37.9 | -508 | 12.3 |
| always trades | AdaptiveAS (oracle) | 0.3 | -180 | -255 | -105 | 71.1 | -478 | 11.4 |
| always trades | AdaptiveAS (oracle) | 0.45 | -103 | -178 | -28.9 | 212 | -473 | 14.8 |
| always trades | AdaptiveAS (oracle) | 0.6 | -50.4 | -129 | 28.4 | 997 | -510 | 15.7 |
| always trades | AdaptiveAS (oracle) | 0.75 | -11 | -102 | 80.1 | 28,147 | -591 | 15.8 |
| always trades | AdaptiveAS (oracle) | 0.9 | 4.56 | -82.4 | 91.5 | 148,722 | -558 | 15.8 |
| always trades | AdaptiveAS (oracle) | 1 | 24.5 | -72.4 | 121 | 6,392 | -627 | 10.2 |
| trades only at a profit | InventorySkew | 0 | -413 | -508 | -319 | 21.3 | -606 | 11.8 |
| trades only at a profit | InventorySkew | 0.15 | -221 | -295 | -146 | 46.2 | -469 | 17.9 |
| trades only at a profit | InventorySkew | 0.3 | -99.5 | -171 | -28.3 | 209 | -447 | 17.2 |
| trades only at a profit | InventorySkew | 0.45 | -46.2 | -101 | 8.32 | 569 | -339 | 17.9 |
| trades only at a profit | InventorySkew | 0.6 | -0.0733 | -43.2 | 43 | 141,376,322 | -268 | 9.63 |
| trades only at a profit | InventorySkew | 0.75 | 1.55 | -33.2 | 36.3 | 205,526 | -215 | 14.2 |
| trades only at a profit | InventorySkew | 0.9 | -13.3 | -44.3 | 17.7 | 2,236 | -184 | 14.4 |
| trades only at a profit | InventorySkew | 1 | -4.07 | -31.7 | 23.6 | 18,890 | -164 | 10.5 |
| trades only at a profit | AvellanedaStoikov | 0 | -394 | -489 | -299 | 23.9 | -606 | 11.4 |
| trades only at a profit | AvellanedaStoikov | 0.15 | -199 | -274 | -125 | 57 | -470 | 19.1 |
| trades only at a profit | AvellanedaStoikov | 0.3 | -80.3 | -151 | -9.41 | 319 | -458 | 16.5 |
| trades only at a profit | AvellanedaStoikov | 0.45 | -29.8 | -84.4 | 24.8 | 1,376 | -341 | 18.6 |
| trades only at a profit | AvellanedaStoikov | 0.6 | 8.26 | -35.2 | 51.8 | 11,326 | -271 | 9.83 |
| trades only at a profit | AvellanedaStoikov | 0.75 | 0.884 | -34.1 | 35.9 | 639,632 | -214 | 15 |
| trades only at a profit | AvellanedaStoikov | 0.9 | -17.9 | -49 | 13.1 | 1,219 | -186 | 14.1 |
| trades only at a profit | AvellanedaStoikov | 1 | -13.9 | -41.6 | 13.8 | 1,625 | -164 | 11.5 |
| trades only at a profit | AdaptiveAS (oracle) | 0 | -448 | -543 | -352 | 18.7 | -626 | 9.99 |
| trades only at a profit | AdaptiveAS (oracle) | 0.15 | -233 | -307 | -158 | 41.8 | -481 | 18.9 |
| trades only at a profit | AdaptiveAS (oracle) | 0.3 | -103 | -174 | -32 | 195 | -464 | 16.2 |
| trades only at a profit | AdaptiveAS (oracle) | 0.45 | -41.8 | -96.5 | 12.8 | 696 | -347 | 17.3 |
| trades only at a profit | AdaptiveAS (oracle) | 0.6 | 2.36 | -41.1 | 45.8 | 138,885 | -277 | 9.5 |
| trades only at a profit | AdaptiveAS (oracle) | 0.75 | 0.715 | -34.5 | 35.9 | 989,820 | -220 | 13.7 |
| trades only at a profit | AdaptiveAS (oracle) | 0.9 | -19.7 | -51.1 | 11.7 | 1,039 | -194 | 12.4 |
| trades only at a profit | AdaptiveAS (oracle) | 1 | -15.2 | -43.3 | 12.9 | 1,397 | -173 | 9.45 |

## Sample size

Each configuration was run on the same 200 seeds, so differences are paired. `seeds_required` is the number of seeds at which the observed difference would be detected at the 5% level with 80% power, given the observed spread of per-seed differences. A value above the number of seeds used means that difference is not established by this run.

- `mean_seeds_required`: 16 of 48 comparisons need no more than the 200 seeds used (median requirement 1,018, largest 141,376,322).
- `std_seeds_required`: 48 of 48 comparisons need no more than the 200 seeds used (median requirement 14, largest 19).

- `mean_seeds_required`: 56 of 56 comparisons need no more than the 200 seeds used (median requirement 4, largest 34). (each strategy at each φ against the same strategy at φ = 0).

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 0 to 199 (200). Sessions simulated: 28,800. Runtime: 462.3 s.
