# mmsim — a market-making simulator

A limit order book, simulated order flow and four market-making strategies, built to
study one question:

> **How much spread can a market maker capture, and what does it pay for it in
> inventory risk and adverse selection?**

Everything is simulated; there is no market data. The microstructure logic (matching
engine, flow, strategies, metrics) is implemented directly on numpy, pandas and the
standard library. The interpretation of the results is in [ANALYSIS.md](ANALYSIS.md).

## Headline results

200 seeds per configuration (400 for the jump test), 10,000-step sessions, PnL in
ticks × units per session marked to the latent price. Brackets are 95% intervals.
Every number below is copied from `outputs/*/summary.md`.

### 1. Spread: PnL is non-monotonic, and fails differently at each end

![FixedSpread half-spread sweep](outputs/spread_sweep/spread_sweep.png)

FixedSpread earns 300 [137, 464] at a half-spread of 0.5 ticks, peaks at 733
[635, 832] at 1.5 ticks, and earns 2 at 14 ticks.

- **Too tight: adverse selection.** At 0.5 ticks the maker fills 1,688 units a
  session. Uninformed fills earn +1,083; informed fills cost −713 and inventory
  carry −69. Session PnL has a standard deviation of 1,177 and inventory peaks at
  74 units on average.
- **Too wide: no fills.** Every fill is profitable, but there are 11.5 units a
  session at 6 ticks and 0.08 at 14.

The peak is established against both ends (best minus 0.5 ticks: +433 [298, 567]).
Its exact location between 1 and 2 ticks is not (best minus 2 ticks: +60 [−6, 126]).

### 2. Risk aversion: the fixed-spread baseline is far inside the frontier

![Mean against standard deviation across gamma](outputs/gamma_frontier/frontier.png)

| | Mean PnL | SD | Sharpe-style ratio |
| :--- | ---: | ---: | ---: |
| FixedSpread, δ = 2 (baseline) | 673 | 549 | 1.23 |
| AvellanedaStoikov, γ = 0.0001 | 661 | 121 | 5.48 |
| AvellanedaStoikov, γ = 0.001 | 527 | 77 | 6.80 |
| InventorySkew, γ = 0.001 | 502 | 83 | 6.04 |
| AdaptiveAS (oracle), γ = 0.001 | 493 | 70 | 7.01 |
| AvellanedaStoikov, γ = 0.01 | 80 | 35 | 2.29 |

A little risk aversion removes most of the risk for almost none of the return:
Avellaneda-Stoikov at γ = 0.0001 has a mean within noise of the baseline (−12
[−85, 60]) and 78% less standard deviation (−428 [−505, −350]). More risk aversion
buys less and costs more: the best Sharpe-style ratio is near γ = 0.001, at a cost
of 146 to 180 in mean, and by γ = 0.01 the strategies give most of their edge away.

### 3. Informed flow: the answer depends on what an informed trader does

![PnL against the informed fraction](outputs/informed_sweep/pnl_vs_phi.png)

Mean PnL at selected values of φ, the informed fraction of market-order arrivals:

| Informed trader | Strategy | φ = 0 | 0.3 | 0.6 | 0.9 | 1.0 |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| always trades (as specified) | FixedSpread | 1,000 | 673 | 503 | 432 | 408 |
| | InventorySkew | 586 | 502 | 467 | 462 | 452 |
| | AvellanedaStoikov | 605 | 527 | 476 | 462 | 454 |
| | AdaptiveAS (oracle) | 552 | 493 | 453 | 437 | 432 |
| trades only at a profit | FixedSpread | 1,000 | 434 | 132 | 31 | 2 |
| | InventorySkew | 586 | 335 | 132 | 18 | −2 |
| | AvellanedaStoikov | 605 | 354 | 140 | 13 | −12 |
| | AdaptiveAS (oracle) | 552 | 331 | 134 | 12 | −13 |

- **Informed traders who always trade barely hurt a maker quoting 2 ticks wide.**
  They pay the spread whether or not the mispricing covers it, and their flow keeps
  the mid close to the latent price (its tracking error falls from 3.7 ticks at
  φ = 0 to 1.5 at φ = 1). FixedSpread loses 59% of its PnL across the sweep; the
  three inventory-aware strategies lose 22 to 25%. Tight quotes are a different
  matter: at 0.5 ticks FixedSpread goes from +1,551 at φ = 0 to −1,033 at φ = 1.
- **Informed traders who trade only at a profit take almost everything.** PnL falls
  nearly linearly in φ for every strategy and crosses zero between φ = 0.9 and
  φ = 1.0 for the three inventory-aware strategies at their calibrated parameters.

![FixedSpread over the half-spread and informed-fraction grid](outputs/informed_sweep/fixed_spread_grid.png)

**Is there a φ at which no spread is profitable? Not in this model.** The best fixed
half-spread, chosen on half the seeds and evaluated on the other half, still earns
23 [5, 42] at φ = 1 under the profit-only model. That is 1.4% of what the best
spread earns at φ = 0 (1,597), from about 12 units filled per session. It is already
below 10% by φ = 0.6 and near 3% by φ = 0.75. See ANALYSIS.md for why a residual
survives.

### 4. Jumps: skewing protects the tail by not being there

![Jump-risk stress test](outputs/jump_stress/jump_stress.png)

With one jump of at least 25 ticks per session (400 seeds):

| | 5th-percentile PnL, no jump | With jump | Mean \|inventory\| before the jump |
| :--- | ---: | ---: | ---: |
| FixedSpread | −224 | −789 [−1,156, −481] | 13.6 |
| InventorySkew | 372 | 332 [325, 354] | 0.94 |
| AvellanedaStoikov | 410 | 359 [344, 383] | 0.85 |
| AdaptiveAS (oracle) | 388 | 343 [325, 357] | 0.85 |

The skewing strategies' 5th percentile is better than FixedSpread's by about 1,130
[820, 1,500] on the same seeds. FixedSpread is caught the wrong way round in 54% of
sessions, as often as chance; its loss is its inventory times the jump (correlation
0.96). The skewing strategies are caught too, but holding under one unit.

### 5. Online estimation costs nothing here, and that is a finding about the oracle

AdaptiveAS with σ and k estimated online earns **more** than with the oracle values:
+43 [36, 50] in mean, with the same standard deviation (+5 [−2, 11]). The estimators
are biased in a consistent direction (σ̂ = 0.263 against a true 0.30; k̂ = 0.78
against a measured 0.65), both of which narrow the quotes by 12%, and narrower
quotes earn more in this book. Starting from priors wrong by a factor of two moves
the mean by −60 or +86 depending on whether the error widens or narrows the quotes.
The oracle parameters are the correct inputs to the Avellaneda-Stoikov formula, not
the PnL-maximising ones.

### Strategy comparison at the baseline (φ = 0.3, no jumps)

| | FixedSpread | InventorySkew | AvellanedaStoikov | AdaptiveAS (oracle) | AdaptiveAS (online) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| Mean PnL | 673 | 502 | 527 | 493 | 536 |
| PnL standard deviation | 549 | 83 | 77 | 70 | 75 |
| Sharpe-style ratio | 1.23 | 6.04 | 6.80 | 7.01 | 7.12 |
| 5th-percentile PnL | −304 | 367 | 405 | 386 | 418 |
| Spread capture (round trips) | 623 | 497 | 522 | 493 | 536 |
| Mark-to-market of open inventory | 50 | 6 | 5 | 0 | 0 |
| Max \|inventory\|, mean | 30.8 | 6.3 | 6.8 | 5.9 | 7.3 |
| Share of time at the limit (10) | 0.50 | 0.0005 | 0.0007 | 0.00001 | 0.0004 |
| Average holding period (steps) | 594 | 54 | 42 | 40 | 39 |
| Quoted half-spread (ticks) | 2.26 | 2.43 | 2.25 | 2.26 | 1.99 |
| Effective half-spread (ticks) | 2.14 | 1.94 | 1.79 | 1.78 | 1.57 |
| Markout +100 steps, informed fills | 0.63 | 0.29 | 0.16 | 0.15 | 0.03 |
| Markout +1000 steps, informed fills | 0.28 | −0.22 | −0.33 | −0.33 | −0.54 |
| Markout +1000 steps, uninformed fills | 2.37 | 1.90 | 1.77 | 1.77 | 1.63 |

The full table (49 rows, including fill rates, round trips, both PnL
decompositions and markouts at every horizon by side and counterparty) is in
`outputs/comparison/summary.md`, with PnL histograms and markout curves alongside.
Single-session figures (quotes, fills, inventory path, cumulative PnL and its
decomposition) are in `outputs/showcase/`.

## Quick start

Requires Python 3.11+ with numpy, pandas, matplotlib and pytest (`requirements.txt`).

```bash
python -m pip install -r requirements.txt
```

```bash
python -m pytest
```

```bash
python -m mmsim list
```

```bash
python -m mmsim run all --out outputs
```

`run all` simulates 42,234 sessions and took 11 minutes 45 seconds on an 8-core
laptop (about 17 ms per session across 8 worker processes). To try it in seconds:

```bash
python -m mmsim run all --out outputs_quick --quick
```

`--quick` uses tiny grids, 8 seeds and short sessions. It is a smoke test, not a
result. Other options: `--seeds N`, `--base-seed S`, `--workers W`, `--steps N`.
Any single experiment can be run by name, for example
`python -m mmsim run informed_sweep --out outputs`.

Each experiment writes to `outputs/<name>/`:

| File | Contents |
| :--- | :--- |
| `summary.md` | The question, the result in words, the tables, the sample-size note, the command |
| `*.png` | Figures |
| `runs.csv` | One row per simulated session: seed, labels and every metric |
| `summary*.csv`, `differences*.csv`, ... | The tables behind the figures, at full precision |
| `manifest.json` | Seeds, every configuration value, package versions, runtime |

## Layout

```
mmsim/
  config.py       frozen dataclasses holding every parameter
  book.py         matching engine: OrderBook, immutable event log, replay()
  flow.py         latent price, market orders, background liquidity, jumps
  strategies.py   Strategy interface and the four strategies
  estimators.py   online estimators of sigma and k
  simulator.py    one session: tape + book + strategy -> SessionResult
  metrics.py      per-session metrics, cross-seed statistics, paired comparisons
  runner.py       many sessions, serially or across processes
  experiments.py  the experiments
  plotting.py     all figures, one style
  report.py       tables and manifests
  cli.py          python -m mmsim
tests/            181 tests; the book is also fuzzed against a naive reference
```

Each module is tested on its own (`tests/test_<module>.py`).

## The model

Units: prices in **ticks**, sizes in **units**, time in **steps**. PnL is in
ticks × units.

### Time

A session is `n_steps = 10,000` steps of length `dt = 1`, preceded by 500 burn-in
steps in which only background liquidity arrives, so the maker starts with a
populated book. Within each step, in this order:

1. the latent price takes its new value (including any jump);
2. background orders whose lifetime has expired are cancelled;
3. new background limit orders arrive;
4. the maker reads the book (without its own orders), is asked for quotes, and its
   resting orders are cancelled and replaced where they differ from what it wants;
5. the step's market orders execute;
6. state is recorded.

The maker therefore reacts with no latency, but it quotes from the book while
informed traders act on the latent price.

### Latent efficient price

Arithmetic Brownian motion on the step grid, unobservable to the maker:

    S[t+1] = S[t] + sigma * sqrt(dt) * Z[t],   Z ~ N(0, 1)

### Market orders

Arrivals are Poisson with total intensity `mu`. Each arrival is informed with
probability `phi` and uninformed otherwise.

- **Uninformed**: buys or sells with equal probability.
- **Informed**: sees `S` and sends a market order in the direction of `S - mid`.

Sizes are drawn from a configurable discrete distribution; the default is
P(size) ∝ size^-1.5 on {1, 2, 3, 5, 10, 20} (60% of orders are for 1 unit, 2.6% for
10 or 20; mean 1.95).

### Background liquidity

Other participants' limit orders arrive on each side as a Poisson process whose
intensity decays with distance δ (in ticks, δ = 1, 2, ..., 30) from a reference
price:

    lambda(delta) = A * exp(-k * delta)

Each order is cancelled at a constant per-order hazard rate (equivalently, it draws
an exponential lifetime on arrival). A bid at distance δ is placed at
`ceil(reference - delta)` and an ask at `floor(reference + delta)`, and neither is
allowed to cross the book.

### Jump regime

With probability `jump_probability` a session contains one jump in `S`, at a time
uniform over the middle 60% of the session, of random sign and Pareto-distributed
size: at least `jump_min_size`, with P(|jump| > x) = (jump_min_size / x)^alpha.

### Parameter values

All defaults live in `mmsim/config.py` and are recorded in every `manifest.json`.

| Parameter | Field in `FlowConfig` | Value |
| :--- | :--- | ---: |
| Steps per session, step length | `n_steps`, `dt` | 10,000, 1 |
| Burn-in steps | `burn_in_steps` | 500 |
| Volatility of the latent price σ | `sigma` | 0.30 ticks/√step (30 ticks per session) |
| Market-order intensity μ | `mu` | 0.25 per step (about 2,500 per session) |
| Informed fraction φ | `phi` | 0.30 (swept from 0 to 1 in experiment 3) |
| Market-order sizes | `market_order_sizes` | ∝ size^-1.5 on {1, 2, 3, 5, 10, 20} |
| Background intensity A | `background_intensity` | 0.07 per tick, per side, per step |
| Background decay k | `background_decay` | 0.10 per tick |
| Background distances | `background_max_distance` | 1 to 30 ticks |
| Background sizes | `background_sizes` | ∝ size^-1.5 on {1, 2, 3, 5} |
| Cancellation hazard | `background_cancel_hazard` | 0.01 per step (mean lifetime 100 steps) |
| Anchor weight w | `background_anchor_weight` | 0.15 |
| Jump probability | `jump_probability` | 0 (1.0 in the stress regime) |
| Jump size | `jump_min_size`, `jump_tail_exponent` | ≥ 25 ticks, Pareto α = 3 |

With these values and no maker present, the book has a mean spread of 2.8 ticks, is
never one-sided, and its mid tracks the latent price with an error of standard
deviation 2.6 ticks (`outputs/calibrate/summary.md`).

| Maker and strategy defaults | Value |
| :--- | ---: |
| Quote size | 2 units per side |
| FixedSpread and InventorySkew half-spread δ | 2 ticks |
| Risk aversion γ | 0.001 |
| σ given to the strategies ("oracle") | 0.30, the true value |
| k given to the strategies ("oracle") | 0.65, measured (see below) |
| Inventory limit (AdaptiveAS; reference for reporting) | 10 units |
| Flattening window (AdaptiveAS) | final 5% of the session |

γ and δ were chosen for the best Sharpe-style ratio on seeds 1,000,000 onward.
Reported results use seeds 0 to 199 (0 to 399 for the jump test), so nothing reported
was selected on the data it is reported on.

### Strategies

All four implement one interface (`Strategy.quote(book, inventory, time_remaining)`
returning a bid and an ask with sizes) and hold their parameter set from construction.

| Strategy | Quotes |
| :--- | :--- |
| **FixedSpread** | `mid ± δ` |
| **InventorySkew** | `r ± δ`, with reservation price `r = mid - q γ σ² (T - t)` |
| **AvellanedaStoikov** | `r ± ½ [γ σ² (T - t) + (2/γ) ln(1 + γ/k)]` |
| **AdaptiveAS** | Avellaneda-Stoikov plus a hard inventory limit (sizes are capped so a fill cannot breach it, which at the limit means quoting one side), forced flattening over the final 5% of the session (one-sided quotes at the touch, and market orders for anything above a linear glide path to zero), and optionally σ and k estimated online |

`(2/γ) ln(1 + γ/k)` is evaluated as `(2/k) · ln(1+x)/x` with `x = γ/k`, using the
series `1 - x/2 + x²/3` for `x < 1e-6`, so `γ = 0` gives exactly `2/k`.

Quotes are rounded **outward** to the tick grid (bid down, ask up) and never cross
the rest of the book. An unchanged quote is left resting, so it keeps its queue
position; a quote whose price or size changes is cancelled and replaced.

The online estimators (`mmsim/estimators.py`): σ from an exponentially weighted
realised variance of the mid sampled every 25 steps; k from the geometric maximum
likelihood estimate of how far market orders reach from mid,
`k = ln(1 + 1/mean excess depth)`. Both start from a prior that is forgotten at the
same rate as data.

## Decisions the specification left open

These change what the numbers mean, so they are stated here and not buried in code.

1. **What ties the book to the latent price.** If background orders are placed
   around mid alone, nothing but informed market orders connects mid to `S`, and at
   φ = 0 the two drift apart without bound. Background orders are therefore placed
   around `(1 - w)·mid + w·S` with `w = 0.15`: other liquidity providers are
   partly informed. `w = 0` recovers placement around mid alone.
2. **Two models of the informed trader.** As specified, an informed arrival *always*
   trades in the direction of `S - mid`, so φ is exactly the informed share of
   market orders. Such a trader pays the spread even when the mispricing is smaller
   than the spread, which subsidises a wide-quoting maker. Experiment 3 therefore
   also runs a second model (`informed_selective=True`) in which the informed
   trader trades *only at a profit*: it buys only if `S` is above the best ask and
   sells only if `S` is below the best bid. Then φ is the informed share of
   arrivals, and the realised informed share of orders is lower and is reported.
   The answer to "when does market making stop paying" depends on which model is
   used; both are shown.
3. **Mark price.** PnL is marked to the latent price `S`, the position's true value.
   The mid lags `S` and is moved by the maker's own activity. PnL marked to mid is
   reported alongside and differs little.
4. **The maker's view of the book excludes its own orders.** Otherwise a maker that
   quotes around the mid of its own quotes feeds back on itself.
5. **The k in Avellaneda-Stoikov is not the k of the background flow.** The first is
   the decay of *fill intensity* with distance; the second governs where background
   orders are *placed*. In a real book the first is emergent. The "oracle" k = 0.65
   is measured by the `calibrate` experiment: sessions with no maker, with the same
   estimator the adaptive strategy runs online (`outputs/calibrate/`).
6. **Round trips are matched first-in-first-out.** The x-th unit bought is paired
   with the x-th unit sold. "Spread capture" is the PnL of those matched pairs;
   "mark-to-market" is the open position against its entry prices. A matched pair's
   PnL includes any move in price between its two legs.

## Metrics

Per session, then aggregated across seeds (`mmsim/metrics.py`):

- **Total PnL** = cash + inventory × latent price, with two exact decompositions:
  - *round-trip*: realised PnL of FIFO-matched lots + mark-to-market of the open
    position. Computed from the fills alone and compared with the total from the
    cash and inventory accounts; the largest discrepancy over every session in the
    sweep is reported in the results table and is zero to rounding.
  - *edge and carry*: each fill's edge against `S` at the moment of the fill, split
    by counterparty (uninformed, informed, own market orders), plus the PnL of
    carrying inventory through moves in `S`.
- **Across seeds**: mean (normal 95% CI), standard deviation, Sharpe-style ratio
  (mean ÷ standard deviation of session PnL) and 5th percentile, the last three with
  seed-level bootstrap intervals (2,000 resamples).
- **Inventory**: maximum absolute inventory, time-weighted variance, share of
  session time at or beyond the inventory limit.
- **Fills**: fill rate per side (share of quoting steps with a fill), volume per
  side, number of round trips, average holding period.
- **Markouts** at 1, 10, 100 and 1000 steps after each passive fill, per unit, signed
  so negative means adversely selected, by side and by whether the counterparty was
  informed (the simulator knows). Markouts are marked to the **mid**, the price a
  desk can observe. Marked to `S` they would be flat in the horizon, because `S` is a
  martingale; the fill's edge against `S` at the moment of the fill is reported next
  to them as the value they converge to.
- **Quoted versus effective half-spread**: time-average of (ask − bid)/2 against the
  volume-weighted distance of fill prices from the pre-trade mid.

## Statistics, and how many seeds are enough

Every configuration in every experiment is run on the same seeds, and all randomness
is drawn up front from the seed: the latent path, arrival times, sizes, and the
uniform that decides whether an arrival is informed. Two configurations on the same
seed therefore share their inputs, and differences are estimated from per-seed
differences. That pairing is what makes 200 seeds enough for most comparisons.

Each `summary.md` reports, for every difference it claims, a 95% interval and
`seeds_required`: the number of seeds at which the observed difference would be
detected at the 5% level with 80% power, from the observed spread of per-seed
differences. Across the sweep:

| Kind of difference | Seeds required | Established with 200? |
| :--- | :--- | :--- |
| Standard deviation, skewing strategies against FixedSpread | 10 to 21 | Yes, everywhere |
| Mean PnL, a strategy against itself at another φ | 3 to 34 | Yes, all 56 comparisons |
| Mean PnL, best half-spread against the tight and wide ends | 7 to 52 | Yes |
| 5th percentile under jumps, skewing against FixedSpread | about 100 | Yes (400 used) |
| Mean PnL, online against oracle estimation | 3 to 11 | Yes |
| Mean PnL, skewing strategies against FixedSpread | 24 to over 10,000 | Only where the gap is large: 16 of 48 comparisons in the φ sweep |
| Mean PnL, best half-spread against its neighbours | 356 to 497 | No |
| Standard deviation, online against oracle estimation | 265 to 732 | No |

The pattern: differences in risk and in the tail are large and settle within tens
of seeds. Differences in mean between FixedSpread and anything else are hard,
because FixedSpread's own PnL is so noisy (standard deviation near 550 against a
mean near 670); where the README says two means are "within noise", that is what
is meant, and those comparisons would need thousands of seeds to resolve.

## Reproducibility

- Every stochastic component draws from its own `numpy.random.Generator`, spawned
  from one `SeedSequence(seed)` and passed in explicitly. Nothing reads global numpy
  random state; a test changes that state between runs and checks nothing moves.
- Results do not depend on the number of worker processes. A test compares a
  parallel run with a serial one.
- `manifest.json` in every output directory records the seeds, every configuration
  value, package versions and the command.
- Re-running a command reproduces `runs.csv` byte for byte (tested).

On Windows 11, background processes are power-throttled after about a second of
sustained load, which slowed the sweep roughly five-fold on the development laptop.
Worker processes opt themselves out through a documented API (`mmsim/_platform.py`).
This affects only the simulator's own processes and can be turned off with
`--allow-throttling`.

## Limitations

What the simulation assumes that real markets violate:

- **No latency.** The maker sees the book and requotes within the step, before the
  step's market orders. Real makers are picked off in the gap between a price move
  and their requote. Here that gap exists only because the maker quotes from a mid
  that lags the latent price, not because of any delay of its own.
- **No competition that reacts to the maker.** Background liquidity arrives at fixed
  intensities around a reference price. No other maker undercuts the maker's quotes,
  joins its queue in response, or widens when it widens. Profits here are not
  competed away, so their level is optimistic; comparisons between strategies are
  more trustworthy than the level.
- **No fees or rebates.** Maker rebates and taker fees move the break-even spread by
  amounts comparable to the edges measured here. AdaptiveAS's flattening market
  orders pay the spread but no fee.
- **No tick-size-induced queue dynamics.** The book is sparse (mean spread near 3
  ticks, a few units resting per price level), so a quote is rarely behind a long
  queue and the maker competes on price. In a large-tick market the spread is
  pinned at one tick, queues are long, and queue position, not price, decides who
  is filled. The engine implements price-time priority correctly, but the flow
  does not put the maker in that regime.
- **Gaussian latent price between jumps.** Constant volatility, independent
  increments, no intraday pattern, no volatility clustering. Inventory risk in real
  markets is fatter-tailed than the no-jump results suggest; the jump regime is one
  move per session, not a model of clustered stress.
- **Informed flow is exogenous, not strategic.** Informed traders arrive at a fixed
  rate, trade a size drawn from a fixed distribution, and do not split orders, hide,
  time their trades or respond to the maker's skew. A strategic informed trader
  would learn that a skewed quote reveals the maker's inventory and trade against it.
  The two informed models in experiment 3 bracket one dimension of this (whether
  they trade when it is unprofitable) and leave the rest out.

Others worth knowing:

- **The maker is small and has no market impact beyond its own fills.** It quotes 2
  units; the background flow does not respond to its presence.
- **The Avellaneda-Stoikov model is misspecified here by construction.** It assumes
  fill intensity `A exp(-k δ)`; in this book fill intensity is flat inside the
  spread and falls off beyond it. "Oracle" parameters are the right inputs to the
  formula, not the PnL-maximising ones (experiment 5 shows the difference).
- **Outward rounding makes the smallest skew one tick.** Any non-zero skew moves a
  quote that sat exactly on a tick by a whole tick, so results are discontinuous
  between γ = 0 and the smallest positive γ (visible in experiment 2).
- **One session length, one volatility, one arrival rate.** The reservation-price
  skew scales with σ²(T − t), so the useful range of γ is specific to these values.
- **Parameters are tuned to one regime.** γ, δ and k were chosen at φ = 0.3 and held
  fixed across the φ sweep and the jump test, as a desk's calibration would be.
