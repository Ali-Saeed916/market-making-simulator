# Calibration of the fill-intensity decay k

## Question

How fast does the chance of a quote being hit fall with its distance from mid?

## Result

Sessions with no market maker: 30 (seeds 1000000 to 1000029).

- Market orders observed: 74,279
- Mean depth reached from mid: 1.597 ticks
- Fill-intensity decay (geometric MLE): **k = 0.6480** per tick
- `StrategyDefaults.k` in use: 0.65
- `FlowConfig.background_decay` (where background orders are placed): 0.1
- Mean spread of the book: 2.76 ticks
- Share of steps with an empty side: 0.0000%
- Standard deviation of (latent price − mid): 2.59 ticks

## Depth reached by market orders

| depth | share | fitted |
| ---: | ---: | ---: |
| 0.5 | 1 | 1 |
| 1 | 0.821 | 0.723 |
| 1.5 | 0.559 | 0.523 |
| 2 | 0.338 | 0.378 |
| 2.5 | 0.194 | 0.274 |
| 3 | 0.114 | 0.198 |
| 3.5 | 0.0649 | 0.143 |
| 4 | 0.0382 | 0.104 |
| 4.5 | 0.0231 | 0.0749 |
| 5 | 0.0144 | 0.0542 |
| 5.5 | 0.00918 | 0.0392 |
| 6 | 0.0061 | 0.0283 |
| 6.5 | 0.00374 | 0.0205 |
| 7 | 0.00257 | 0.0148 |
| 7.5 | 0.00158 | 0.0107 |
| 8 | 0.00114 | 0.00775 |
| 8.5 | 0.000794 | 0.00561 |
| 9 | 0.000525 | 0.00405 |
| 9.5 | 0.000269 | 0.00293 |
| 10 | 0.000175 | 0.00212 |

## Reproduce

`python -m mmsim run all --out outputs`

Seeds 1000000 to 1000029 (30). Sessions simulated: 30. Runtime: 2.4 s.
