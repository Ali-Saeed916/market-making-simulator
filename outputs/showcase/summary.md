# Single-session figures

## Question

What does one session look like for each strategy?

## Sessions

All four strategies on seed 7: same latent price, same arrivals.

| strategy | pnl | pnl_realised | pnl_open_mtm | max_abs_inventory | units_filled |
| :--- | ---: | ---: | ---: | ---: | ---: |
| FixedSpread | -421 | -4 | -417 | 38 | 330 |
| InventorySkew | 393 | 388 | 4.54 | 4 | 327 |
| AvellanedaStoikov | 477 | 473 | 3.54 | 6 | 379 |
| AdaptiveAS (oracle) | 432 | 432 | 0 | 6 | 358 |

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 7 to 7 (1). Sessions simulated: 4. Runtime: 2.1 s.
