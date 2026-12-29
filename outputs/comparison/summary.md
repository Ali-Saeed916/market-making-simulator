# Strategy comparison: full metric set

## Question

How do the strategies compare on every metric at the baseline parameters?

## Parameters

- FixedSpread: `FixedSpreadParams(half_spread=2.0, quote_size=2)`
- InventorySkew: `InventorySkewParams(gamma=0.001, sigma=0.3, half_spread=2.0, quote_size=2)`
- AvellanedaStoikov: `AvellanedaStoikovParams(gamma=0.001, sigma=0.3, k=0.65, quote_size=2)`
- AdaptiveAS (oracle): `AdaptiveASParams(gamma=0.001, sigma=0.3, k=0.65, quote_size=2, inventory_limit=10, flatten_fraction=0.05, online=False, estimator=EstimatorConfig(sigma_sample_every=25, sigma_halflife=3000.0, sigma_prior_weight=1000.0, k_halflife=400.0, k_prior_weight=50.0, k_min=0.02, k_max=5.0))`
- AdaptiveAS (online): `AdaptiveASParams(gamma=0.001, sigma=0.3, k=0.65, quote_size=2, inventory_limit=10, flatten_fraction=0.05, online=True, estimator=EstimatorConfig(sigma_sample_every=25, sigma_halflife=3000.0, sigma_prior_weight=1000.0, k_halflife=400.0, k_prior_weight=50.0, k_min=0.02, k_max=5.0))`

## Results table

| Metric | FixedSpread | InventorySkew | AvellanedaStoikov | AdaptiveAS (oracle) | AdaptiveAS (online) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Seeds | 200 | 200 | 200 | 200 | 200 |
| Mean PnL | 673 | 502 | 527 | 493 | 536 |
|   95% CI low | 597 | 491 | 516 | 484 | 526 |
|   95% CI high | 749 | 514 | 538 | 503 | 547 |
| PnL standard deviation | 549 | 83.1 | 77.4 | 70.3 | 75.3 |
| Sharpe-style ratio (mean / SD) | 1.23 | 6.04 | 6.8 | 7.01 | 7.12 |
|   95% CI low | 1.03 | 5.47 | 6.23 | 6.45 | 6.54 |
|   95% CI high | 1.48 | 6.73 | 7.54 | 7.76 | 7.91 |
| 5th-percentile PnL | -304 | 367 | 405 | 386 | 418 |
|   95% CI low | -422 | 359 | 376 | 367 | 404 |
|   95% CI high | -1.38 | 383 | 419 | 399 | 435 |
| Spread capture (realised round trips) | 623 | 497 | 522 | 493 | 536 |
| Mark-to-market of open inventory | 50.3 | 5.57 | 5.09 | 0 | 0 |
| Largest reconciliation error | 0 | 0 | 0 | 0 | 0 |
| Edge on uninformed fills | 656 | 522 | 570 | 537 | 617 |
| Edge on informed fills | 26.4 | -14.3 | -36.9 | -37.4 | -75.5 |
| Edge on own market orders | 0 | 0 | 0 | -1.5 | -1.41 |
| Inventory carry | -9.16 | -5.13 | -6.07 | -4.48 | -3.44 |
| PnL marked to mid instead | 671 | 501 | 526 | 493 | 536 |
| Max |inventory|, mean over sessions | 30.8 | 6.32 | 6.77 | 5.92 | 7.29 |
| Max |inventory|, worst session | 80 | 15 | 14 | 10 | 10 |
| Time-weighted inventory variance | 102 | 2.4 | 2.2 | 1.71 | 2.53 |
| Share of time at the inventory limit | 0.499 | 0.000469 | 0.000653 | 1.35e-05 | 0.000403 |
| Final inventory, mean | -1.17 | -0.03 | -0.11 | 0 | 0 |
| Fill rate, bid (share of quoting steps) | 0.0131 | 0.0129 | 0.0152 | 0.0152 | 0.0193 |
| Fill rate, ask (share of quoting steps) | 0.0132 | 0.0129 | 0.0152 | 0.0153 | 0.0193 |
| Units bought passively | 200 | 197 | 230 | 219 | 276 |
| Units sold passively | 202 | 197 | 230 | 219 | 276 |
| Units traded by own market orders | 0 | 0 | 0 | 0.86 | 0.92 |
| Informed share of passive fills | 0.294 | 0.312 | 0.31 | 0.311 | 0.305 |
| Round trips (FIFO lot pairs) | 170 | 176 | 206 | 198 | 250 |
| Average holding period (steps) | 594 | 53.8 | 41.7 | 39.8 | 38.7 |
| Quoted half-spread (ticks) | 2.26 | 2.43 | 2.25 | 2.26 | 1.99 |
| Effective half-spread earned (ticks) | 2.14 | 1.94 | 1.79 | 1.78 | 1.57 |
| Markout to mid +1 step, all fills | 1.49 | 1.33 | 1.24 | 1.23 | 1.1 |
| Markout to mid +10, all | 1.52 | 1.22 | 1.12 | 1.1 | 0.977 |
| Markout to mid +100, all | 1.61 | 1.24 | 1.11 | 1.09 | 0.949 |
| Markout to mid +1000, all | 1.75 | 1.24 | 1.11 | 1.11 | 0.965 |
| Edge against latent price at fill, all | 1.7 | 1.29 | 1.16 | 1.14 | 0.98 |
| Markout to mid +1, informed | 1.47 | 1.29 | 1.19 | 1.18 | 1.05 |
| Markout to mid +10, informed | 1.26 | 0.953 | 0.855 | 0.836 | 0.725 |
| Markout to mid +100, informed | 0.626 | 0.288 | 0.163 | 0.152 | 0.0312 |
| Markout to mid +1000, informed | 0.281 | -0.22 | -0.329 | -0.331 | -0.535 |
| Edge against latent price at fill, informed | 0.224 | -0.117 | -0.258 | -0.274 | -0.448 |
| Markout to mid +1, uninformed | 1.5 | 1.36 | 1.26 | 1.25 | 1.12 |
| Markout to mid +10, uninformed | 1.63 | 1.34 | 1.24 | 1.22 | 1.09 |
| Markout to mid +100, uninformed | 2.03 | 1.67 | 1.53 | 1.52 | 1.35 |
| Markout to mid +1000, uninformed | 2.37 | 1.9 | 1.77 | 1.77 | 1.63 |
| Edge against latent price at fill, uninformed | 2.31 | 1.93 | 1.8 | 1.78 | 1.61 |

PnL figures are in ticks × units per session, marked to the latent price. Markouts and spreads are in ticks per unit. Markouts are marked to the mid of the other participants' quotes; the edge against the latent price at the fill is the value they converge to.

## Markout per unit by side and counterparty (horizon ∞: edge against the latent price at the fill)

| Strategy | Horizon | Side | Counterparty | Markout | 95% lo | 95% hi | Units per session |
| :--- | ---: | :--- | :--- | ---: | ---: | ---: | ---: |
| FixedSpread | 0 | bid | informed | 2.13 | 2.12 | 2.14 | 59.2 |
| FixedSpread | 0 | bid | uninformed | 2.14 | 2.14 | 2.15 | 141 |
| FixedSpread | 0 | bid | all | 2.14 | 2.13 | 2.14 | 200 |
| FixedSpread | 0 | ask | informed | 2.13 | 2.13 | 2.14 | 58.8 |
| FixedSpread | 0 | ask | uninformed | 2.14 | 2.14 | 2.15 | 143 |
| FixedSpread | 0 | ask | all | 2.14 | 2.13 | 2.14 | 202 |
| FixedSpread | 1 | bid | informed | 1.47 | 1.45 | 1.49 | 59.2 |
| FixedSpread | 1 | bid | uninformed | 1.51 | 1.5 | 1.52 | 141 |
| FixedSpread | 1 | bid | all | 1.5 | 1.49 | 1.51 | 200 |
| FixedSpread | 1 | ask | informed | 1.46 | 1.45 | 1.48 | 58.8 |
| FixedSpread | 1 | ask | uninformed | 1.5 | 1.49 | 1.51 | 143 |
| FixedSpread | 1 | ask | all | 1.49 | 1.48 | 1.5 | 202 |
| FixedSpread | 10 | bid | informed | 1.25 | 1.22 | 1.28 | 59.2 |
| FixedSpread | 10 | bid | uninformed | 1.63 | 1.61 | 1.66 | 141 |
| FixedSpread | 10 | bid | all | 1.52 | 1.5 | 1.54 | 200 |
| FixedSpread | 10 | ask | informed | 1.27 | 1.23 | 1.3 | 58.7 |
| FixedSpread | 10 | ask | uninformed | 1.63 | 1.61 | 1.65 | 143 |
| FixedSpread | 10 | ask | all | 1.52 | 1.5 | 1.54 | 201 |
| FixedSpread | 100 | bid | informed | 0.652 | 0.582 | 0.724 | 58.6 |
| FixedSpread | 100 | bid | uninformed | 2.02 | 1.95 | 2.09 | 140 |
| FixedSpread | 100 | bid | all | 1.61 | 1.55 | 1.68 | 198 |
| FixedSpread | 100 | ask | informed | 0.601 | 0.527 | 0.671 | 58.1 |
| FixedSpread | 100 | ask | uninformed | 2.03 | 1.96 | 2.1 | 141 |
| FixedSpread | 100 | ask | all | 1.62 | 1.55 | 1.68 | 199 |
| FixedSpread | 1,000 | bid | informed | 0.599 | 0.155 | 1.08 | 53.1 |
| FixedSpread | 1,000 | bid | uninformed | 2.57 | 2.11 | 3.02 | 126 |
| FixedSpread | 1,000 | bid | all | 1.99 | 1.55 | 2.42 | 179 |
| FixedSpread | 1,000 | ask | informed | -0.0382 | -0.52 | 0.431 | 52.8 |
| FixedSpread | 1,000 | ask | uninformed | 2.17 | 1.73 | 2.61 | 128 |
| FixedSpread | 1,000 | ask | all | 1.52 | 1.08 | 1.95 | 180 |
| FixedSpread | ∞ | bid | informed | 0.22 | 0.169 | 0.271 | 59.2 |
| FixedSpread | ∞ | bid | uninformed | 2.29 | 2.22 | 2.36 | 141 |
| FixedSpread | ∞ | bid | all | 1.68 | 1.62 | 1.74 | 200 |
| FixedSpread | ∞ | ask | informed | 0.228 | 0.169 | 0.286 | 58.8 |
| FixedSpread | ∞ | ask | uninformed | 2.33 | 2.26 | 2.4 | 143 |
| FixedSpread | ∞ | ask | all | 1.72 | 1.65 | 1.79 | 202 |
| InventorySkew | 0 | bid | informed | 1.89 | 1.88 | 1.91 | 61.8 |
| InventorySkew | 0 | bid | uninformed | 1.97 | 1.95 | 1.98 | 135 |
| InventorySkew | 0 | bid | all | 1.94 | 1.93 | 1.95 | 197 |
| InventorySkew | 0 | ask | informed | 1.88 | 1.86 | 1.89 | 60.8 |
| InventorySkew | 0 | ask | uninformed | 1.97 | 1.96 | 1.97 | 136 |
| InventorySkew | 0 | ask | all | 1.94 | 1.93 | 1.95 | 197 |
| InventorySkew | 1 | bid | informed | 1.3 | 1.28 | 1.32 | 61.8 |
| InventorySkew | 1 | bid | uninformed | 1.36 | 1.35 | 1.38 | 135 |
| InventorySkew | 1 | bid | all | 1.34 | 1.33 | 1.35 | 197 |
| InventorySkew | 1 | ask | informed | 1.27 | 1.25 | 1.29 | 60.8 |
| InventorySkew | 1 | ask | uninformed | 1.35 | 1.34 | 1.36 | 136 |
| InventorySkew | 1 | ask | all | 1.33 | 1.31 | 1.34 | 197 |
| InventorySkew | 10 | bid | informed | 0.949 | 0.918 | 0.982 | 61.8 |
| InventorySkew | 10 | bid | uninformed | 1.35 | 1.33 | 1.38 | 135 |
| InventorySkew | 10 | bid | all | 1.23 | 1.21 | 1.25 | 196 |
| InventorySkew | 10 | ask | informed | 0.956 | 0.925 | 0.988 | 60.7 |
| InventorySkew | 10 | ask | uninformed | 1.34 | 1.32 | 1.36 | 136 |
| InventorySkew | 10 | ask | all | 1.22 | 1.2 | 1.24 | 197 |
| InventorySkew | 100 | bid | informed | 0.314 | 0.243 | 0.382 | 61.3 |
| InventorySkew | 100 | bid | uninformed | 1.68 | 1.61 | 1.75 | 134 |
| InventorySkew | 100 | bid | all | 1.25 | 1.19 | 1.31 | 195 |
| InventorySkew | 100 | ask | informed | 0.262 | 0.187 | 0.336 | 60.2 |
| InventorySkew | 100 | ask | uninformed | 1.66 | 1.59 | 1.73 | 135 |
| InventorySkew | 100 | ask | all | 1.23 | 1.16 | 1.29 | 195 |
| InventorySkew | 1,000 | bid | informed | 0.14 | -0.329 | 0.571 | 56.6 |
| InventorySkew | 1,000 | bid | uninformed | 2.16 | 1.71 | 2.59 | 122 |
| InventorySkew | 1,000 | bid | all | 1.52 | 1.09 | 1.93 | 179 |
| InventorySkew | 1,000 | ask | informed | -0.587 | -1.05 | -0.126 | 55.5 |
| InventorySkew | 1,000 | ask | uninformed | 1.64 | 1.23 | 2.08 | 123 |
| InventorySkew | 1,000 | ask | all | 0.952 | 0.535 | 1.39 | 179 |
| InventorySkew | ∞ | bid | informed | -0.103 | -0.162 | -0.0453 | 61.8 |
| InventorySkew | ∞ | bid | uninformed | 1.94 | 1.86 | 2.01 | 135 |
| InventorySkew | ∞ | bid | all | 1.29 | 1.23 | 1.36 | 197 |
| InventorySkew | ∞ | ask | informed | -0.131 | -0.196 | -0.07 | 60.8 |
| InventorySkew | ∞ | ask | uninformed | 1.92 | 1.84 | 1.99 | 136 |
| InventorySkew | ∞ | ask | all | 1.29 | 1.22 | 1.35 | 197 |
| AvellanedaStoikov | 0 | bid | informed | 1.74 | 1.73 | 1.75 | 72.1 |
| AvellanedaStoikov | 0 | bid | uninformed | 1.81 | 1.8 | 1.82 | 158 |
| AvellanedaStoikov | 0 | bid | all | 1.79 | 1.78 | 1.8 | 230 |
| AvellanedaStoikov | 0 | ask | informed | 1.73 | 1.72 | 1.74 | 70.8 |
| AvellanedaStoikov | 0 | ask | uninformed | 1.82 | 1.81 | 1.83 | 159 |
| AvellanedaStoikov | 0 | ask | all | 1.79 | 1.78 | 1.8 | 230 |
| AvellanedaStoikov | 1 | bid | informed | 1.2 | 1.18 | 1.22 | 72.1 |
| AvellanedaStoikov | 1 | bid | uninformed | 1.26 | 1.25 | 1.28 | 158 |
| AvellanedaStoikov | 1 | bid | all | 1.24 | 1.23 | 1.25 | 230 |
| AvellanedaStoikov | 1 | ask | informed | 1.18 | 1.17 | 1.2 | 70.8 |
| AvellanedaStoikov | 1 | ask | uninformed | 1.26 | 1.25 | 1.27 | 159 |
| AvellanedaStoikov | 1 | ask | all | 1.24 | 1.23 | 1.25 | 230 |
| AvellanedaStoikov | 10 | bid | informed | 0.853 | 0.823 | 0.879 | 72 |
| AvellanedaStoikov | 10 | bid | uninformed | 1.23 | 1.21 | 1.25 | 158 |
| AvellanedaStoikov | 10 | bid | all | 1.11 | 1.1 | 1.13 | 230 |
| AvellanedaStoikov | 10 | ask | informed | 0.858 | 0.829 | 0.886 | 70.7 |
| AvellanedaStoikov | 10 | ask | uninformed | 1.24 | 1.23 | 1.26 | 159 |
| AvellanedaStoikov | 10 | ask | all | 1.13 | 1.11 | 1.14 | 230 |
| AvellanedaStoikov | 100 | bid | informed | 0.194 | 0.132 | 0.264 | 71.5 |
| AvellanedaStoikov | 100 | bid | uninformed | 1.53 | 1.47 | 1.6 | 156 |
| AvellanedaStoikov | 100 | bid | all | 1.11 | 1.05 | 1.17 | 228 |
| AvellanedaStoikov | 100 | ask | informed | 0.131 | 0.0659 | 0.197 | 70.1 |
| AvellanedaStoikov | 100 | ask | uninformed | 1.54 | 1.47 | 1.6 | 158 |
| AvellanedaStoikov | 100 | ask | all | 1.11 | 1.05 | 1.16 | 228 |
| AvellanedaStoikov | 1,000 | bid | informed | -0.0347 | -0.48 | 0.408 | 64.9 |
| AvellanedaStoikov | 1,000 | bid | uninformed | 1.94 | 1.51 | 2.38 | 141 |
| AvellanedaStoikov | 1,000 | bid | all | 1.32 | 0.889 | 1.75 | 206 |
| AvellanedaStoikov | 1,000 | ask | informed | -0.629 | -1.08 | -0.186 | 63.7 |
| AvellanedaStoikov | 1,000 | ask | uninformed | 1.6 | 1.17 | 2.02 | 142 |
| AvellanedaStoikov | 1,000 | ask | all | 0.91 | 0.468 | 1.33 | 206 |
| AvellanedaStoikov | ∞ | bid | informed | -0.243 | -0.299 | -0.187 | 72.1 |
| AvellanedaStoikov | ∞ | bid | uninformed | 1.78 | 1.71 | 1.85 | 158 |
| AvellanedaStoikov | ∞ | bid | all | 1.15 | 1.08 | 1.21 | 230 |
| AvellanedaStoikov | ∞ | ask | informed | -0.274 | -0.329 | -0.218 | 70.8 |
| AvellanedaStoikov | ∞ | ask | uninformed | 1.81 | 1.74 | 1.88 | 159 |
| AvellanedaStoikov | ∞ | ask | all | 1.17 | 1.11 | 1.23 | 230 |
| AdaptiveAS (oracle) | 0 | bid | informed | 1.73 | 1.71 | 1.74 | 68.9 |
| AdaptiveAS (oracle) | 0 | bid | uninformed | 1.8 | 1.79 | 1.81 | 150 |
| AdaptiveAS (oracle) | 0 | bid | all | 1.78 | 1.77 | 1.78 | 219 |
| AdaptiveAS (oracle) | 0 | ask | informed | 1.72 | 1.7 | 1.73 | 67.7 |
| AdaptiveAS (oracle) | 0 | ask | uninformed | 1.81 | 1.8 | 1.81 | 152 |
| AdaptiveAS (oracle) | 0 | ask | all | 1.78 | 1.77 | 1.79 | 219 |
| AdaptiveAS (oracle) | 1 | bid | informed | 1.19 | 1.17 | 1.21 | 68.9 |
| AdaptiveAS (oracle) | 1 | bid | uninformed | 1.25 | 1.24 | 1.27 | 150 |
| AdaptiveAS (oracle) | 1 | bid | all | 1.23 | 1.22 | 1.24 | 219 |
| AdaptiveAS (oracle) | 1 | ask | informed | 1.17 | 1.15 | 1.19 | 67.7 |
| AdaptiveAS (oracle) | 1 | ask | uninformed | 1.25 | 1.24 | 1.26 | 152 |
| AdaptiveAS (oracle) | 1 | ask | all | 1.22 | 1.21 | 1.23 | 219 |
| AdaptiveAS (oracle) | 10 | bid | informed | 0.831 | 0.802 | 0.861 | 68.9 |
| AdaptiveAS (oracle) | 10 | bid | uninformed | 1.22 | 1.2 | 1.24 | 150 |
| AdaptiveAS (oracle) | 10 | bid | all | 1.1 | 1.08 | 1.12 | 219 |
| AdaptiveAS (oracle) | 10 | ask | informed | 0.84 | 0.812 | 0.868 | 67.7 |
| AdaptiveAS (oracle) | 10 | ask | uninformed | 1.23 | 1.21 | 1.25 | 152 |
| AdaptiveAS (oracle) | 10 | ask | all | 1.11 | 1.09 | 1.13 | 219 |
| AdaptiveAS (oracle) | 100 | bid | informed | 0.182 | 0.113 | 0.251 | 68.9 |
| AdaptiveAS (oracle) | 100 | bid | uninformed | 1.52 | 1.46 | 1.58 | 150 |
| AdaptiveAS (oracle) | 100 | bid | all | 1.1 | 1.04 | 1.16 | 219 |
| AdaptiveAS (oracle) | 100 | ask | informed | 0.121 | 0.0566 | 0.185 | 67.7 |
| AdaptiveAS (oracle) | 100 | ask | uninformed | 1.52 | 1.45 | 1.58 | 152 |
| AdaptiveAS (oracle) | 100 | ask | all | 1.09 | 1.03 | 1.15 | 219 |
| AdaptiveAS (oracle) | 1,000 | bid | informed | -0.0396 | -0.463 | 0.391 | 64.9 |
| AdaptiveAS (oracle) | 1,000 | bid | uninformed | 1.94 | 1.51 | 2.37 | 141 |
| AdaptiveAS (oracle) | 1,000 | bid | all | 1.32 | 0.906 | 1.74 | 206 |
| AdaptiveAS (oracle) | 1,000 | ask | informed | -0.628 | -1.09 | -0.171 | 63.7 |
| AdaptiveAS (oracle) | 1,000 | ask | uninformed | 1.6 | 1.17 | 2.02 | 142 |
| AdaptiveAS (oracle) | 1,000 | ask | all | 0.911 | 0.493 | 1.33 | 206 |
| AdaptiveAS (oracle) | ∞ | bid | informed | -0.254 | -0.314 | -0.197 | 68.9 |
| AdaptiveAS (oracle) | ∞ | bid | uninformed | 1.76 | 1.68 | 1.83 | 150 |
| AdaptiveAS (oracle) | ∞ | bid | all | 1.12 | 1.06 | 1.19 | 219 |
| AdaptiveAS (oracle) | ∞ | ask | informed | -0.294 | -0.351 | -0.238 | 67.7 |
| AdaptiveAS (oracle) | ∞ | ask | uninformed | 1.8 | 1.72 | 1.87 | 152 |
| AdaptiveAS (oracle) | ∞ | ask | all | 1.15 | 1.08 | 1.22 | 219 |
| AdaptiveAS (online) | 0 | bid | informed | 1.53 | 1.52 | 1.55 | 84.1 |
| AdaptiveAS (online) | 0 | bid | uninformed | 1.59 | 1.58 | 1.61 | 192 |
| AdaptiveAS (online) | 0 | bid | all | 1.58 | 1.56 | 1.59 | 276 |
| AdaptiveAS (online) | 0 | ask | informed | 1.52 | 1.5 | 1.53 | 84.5 |
| AdaptiveAS (online) | 0 | ask | uninformed | 1.59 | 1.58 | 1.6 | 192 |
| AdaptiveAS (online) | 0 | ask | all | 1.57 | 1.55 | 1.58 | 276 |
| AdaptiveAS (online) | 1 | bid | informed | 1.06 | 1.04 | 1.07 | 84.1 |
| AdaptiveAS (online) | 1 | bid | uninformed | 1.12 | 1.11 | 1.14 | 192 |
| AdaptiveAS (online) | 1 | bid | all | 1.1 | 1.09 | 1.12 | 276 |
| AdaptiveAS (online) | 1 | ask | informed | 1.04 | 1.02 | 1.06 | 84.5 |
| AdaptiveAS (online) | 1 | ask | uninformed | 1.12 | 1.11 | 1.13 | 192 |
| AdaptiveAS (online) | 1 | ask | all | 1.09 | 1.08 | 1.1 | 276 |
| AdaptiveAS (online) | 10 | bid | informed | 0.719 | 0.694 | 0.745 | 84.1 |
| AdaptiveAS (online) | 10 | bid | uninformed | 1.09 | 1.07 | 1.11 | 192 |
| AdaptiveAS (online) | 10 | bid | all | 0.978 | 0.961 | 0.995 | 276 |
| AdaptiveAS (online) | 10 | ask | informed | 0.731 | 0.705 | 0.755 | 84.5 |
| AdaptiveAS (online) | 10 | ask | uninformed | 1.08 | 1.07 | 1.1 | 192 |
| AdaptiveAS (online) | 10 | ask | all | 0.976 | 0.96 | 0.991 | 276 |
| AdaptiveAS (online) | 100 | bid | informed | 0.0693 | 0.00417 | 0.132 | 84.1 |
| AdaptiveAS (online) | 100 | bid | uninformed | 1.35 | 1.29 | 1.41 | 192 |
| AdaptiveAS (online) | 100 | bid | all | 0.957 | 0.903 | 1.01 | 276 |
| AdaptiveAS (online) | 100 | ask | informed | -0.00678 | -0.0658 | 0.0551 | 84.5 |
| AdaptiveAS (online) | 100 | ask | uninformed | 1.36 | 1.3 | 1.42 | 192 |
| AdaptiveAS (online) | 100 | ask | all | 0.941 | 0.882 | 0.995 | 276 |
| AdaptiveAS (online) | 1,000 | bid | informed | -0.212 | -0.662 | 0.236 | 78.8 |
| AdaptiveAS (online) | 1,000 | bid | uninformed | 1.79 | 1.36 | 2.22 | 179 |
| AdaptiveAS (online) | 1,000 | bid | all | 1.18 | 0.736 | 1.6 | 258 |
| AdaptiveAS (online) | 1,000 | ask | informed | -0.857 | -1.3 | -0.415 | 79 |
| AdaptiveAS (online) | 1,000 | ask | uninformed | 1.46 | 1.03 | 1.89 | 179 |
| AdaptiveAS (online) | 1,000 | ask | all | 0.753 | 0.328 | 1.18 | 258 |
| AdaptiveAS (online) | ∞ | bid | informed | -0.42 | -0.474 | -0.364 | 84.1 |
| AdaptiveAS (online) | ∞ | bid | uninformed | 1.59 | 1.52 | 1.66 | 192 |
| AdaptiveAS (online) | ∞ | bid | all | 0.977 | 0.913 | 1.04 | 276 |
| AdaptiveAS (online) | ∞ | ask | informed | -0.475 | -0.533 | -0.415 | 84.5 |
| AdaptiveAS (online) | ∞ | ask | uninformed | 1.62 | 1.56 | 1.69 | 192 |
| AdaptiveAS (online) | ∞ | ask | all | 0.982 | 0.913 | 1.05 | 276 |

## Against FixedSpread (paired)

| Strategy | Δ mean | lo | hi | Seeds req. (mean) | Δ SD | Seeds req. (SD) | Δ 5th pct | Seeds req. (5th pct) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| InventorySkew | -171 | -245 | -96.9 | 76.6 | -466 | 11.4 | 671 | 49.3 |
| AvellanedaStoikov | -146 | -221 | -71.7 | 106 | -471 | 12 | 709 | 42.5 |
| AdaptiveAS (oracle) | -180 | -255 | -105 | 71.1 | -478 | 11.1 | 690 | 45.5 |
| AdaptiveAS (online) | -137 | -212 | -62.4 | 121 | -473 | 10.7 | 722 | 40.6 |

## Sample size

Each configuration was run on the same 200 seeds, so differences are paired. `seeds_required` is the number of seeds at which the observed difference would be detected at the 5% level with 80% power, given the observed spread of per-seed differences. A value above the number of seeds used means that difference is not established by this run.

- `mean_seeds_required`: 4 of 4 comparisons need no more than the 200 seeds used (median requirement 92, largest 121).
- `std_seeds_required`: 4 of 4 comparisons need no more than the 200 seeds used (median requirement 11, largest 12).
- `p5_seeds_required`: 4 of 4 comparisons need no more than the 200 seeds used (median requirement 44, largest 49).

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 0 to 199 (200). Sessions simulated: 1,000. Runtime: 19.5 s.
