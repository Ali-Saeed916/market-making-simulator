# What the results show

This document interprets the output of `python -m mmsim run all --out outputs`
(42,234 sessions; seeds 0 to 199, and 0 to 399 for the jump test). The model and its
parameters are in [README.md](README.md). Every figure quoted here is in the
`summary.md` or CSV of the experiment named. PnL is in ticks × units per session,
marked to the latent price; brackets are 95% intervals.

The three questions asked of this document are answered first.

## Short answers

**What does the frontier show?** That the fixed-spread baseline is not on it. For
the same mean PnL, a small amount of inventory skew removes about four fifths of
the standard deviation. Beyond that, each further reduction in risk costs more
mean, and past γ ≈ 0.001 the strategies give away edge faster than they shed risk.

**Why does inventory skewing help, and in which regime?** It always helps risk and
the tail, because it shortens how long a position is held (from about 590 steps to
about 40). In mean PnL it *costs* when flow is mostly uninformed, because inventory
from uninformed flow is noise that is free to carry on average, and skewing pays
0.2 to 0.35 ticks per unit to get rid of it. The cost disappears once roughly half
of the flow is informed, because inventory acquired from informed traders predicts
the next price move. It never becomes a significant gain in mean.

**At what level of informed flow does market making stop being profitable at any
spread?** At none, in this model, under either model of the informed trader. If
informed traders trade only when it is profitable, the best fixed spread still
earns 23 [5, 42] when *every* market order is informed. That is 1.4% of its PnL
with no informed flow. The practical answer is that profit is under 10% of its
uninformed level by φ = 0.6 and near 3% by φ = 0.75, and that strategies left at
parameters calibrated for φ = 0.3 turn negative at about φ = 0.95.

## 1. The spread trade-off (experiment 1)

Per unit filled, a FixedSpread quote earns two things: the distance of its price
from mid at the fill (the effective half-spread), and whatever that price turns out
to be worth. The table separates them by counterparty.

| Half-spread | Units filled | Uninformed fill, edge against S | Informed fill, edge against S | Mean PnL |
| ---: | ---: | ---: | ---: | ---: |
| 0.5 | 1,688 | +0.90 | −1.46 | 300 |
| 1.5 | 665 | +1.79 | −0.32 | 733 |
| 2 | 402 | +2.31 | +0.22 | 673 |
| 4 | 61 | +4.30 | +2.05 | 243 |
| 8 | 2.4 | +8.12 | +5.50 | 18 |

About 29% of fills are informed at every spread, which is φ: under the as-specified
model informed traders trade regardless of the price, so widening does not screen
them out. Widening only changes what each fill is worth. Informed fills cross from
losing to winning near 2 ticks, which is roughly the tracking error of the mid (2.6
ticks standard deviation): a quote further from mid than the mid is from the truth
is rarely stale.

The two failure modes are both in the table. At 0.5 ticks, 490 informed units at
−1.46 cost 713, more than half of the 1,083 earned from uninformed flow, and the
maker carries a peak inventory of 74 units for it. At 8 ticks every fill is worth
more than 5 ticks and there are two of them.

Mean PnL peaks at 1.5 ticks; the Sharpe-style ratio peaks later, at 2.5, because
standard deviation falls faster than mean as quotes widen. This run cannot separate
the mean at 1, 1.5 and 2 ticks (356 to 497 seeds would be needed).

## 2. The frontier (experiment 2)

`outputs/gamma_frontier/frontier.png` plots mean against standard deviation as γ
runs from 0 to 0.01.

- At γ = 0, InventorySkew and Avellaneda-Stoikov coincide exactly with the
  baseline. For Avellaneda-Stoikov this is a coincidence of rounding: its
  half-spread at γ = 0 is 1/k = 1.54 ticks, which rounds outward to the same quotes
  as a fixed 2 ticks.
- **Avellaneda-Stoikov at γ = 0.0001: mean 661 against 673, standard deviation 121
  against 549.** The mean difference is −12 [−85, 60]. This is the steep part of
  the frontier, and it is the main result of the experiment.
- From γ = 0.0001 to 0.001 the standard deviation falls from 121 to 77 and the mean
  from 661 to 527. The Sharpe-style ratio peaks here, near 7.
- At γ = 0.01 the reservation price moves several ticks per unit of inventory.
  InventorySkew, whose spread does not widen to compensate, quotes through fair
  value to shed inventory and loses money (−61). Avellaneda-Stoikov widens its
  spread with γ and stays positive (80) on a third of the volume.

Two details are worth knowing when reading the figure.

**The jump between γ = 0 and the smallest γ is a tick-size effect.** InventorySkew
gives identical results at γ = 0.00001 and 0.00003, and both differ sharply from
γ = 0 (standard deviation 119 against 549). Quotes are rounded outward, so any
non-zero skew moves a quote that sat exactly on a tick by a whole tick. At small γ
the strategy is in effect "shade one tick against the sign of inventory", and that
alone captures most of the available risk reduction.

**A hard limit is a blunt substitute for skew.** AdaptiveAS at γ = 0 has no skew,
only its 10-unit limit and end-of-session flattening. That cuts the standard
deviation to 176, for a mean of 610. Skew reaches the same risk at a higher mean
(Avellaneda-Stoikov at γ = 0.00003: 166 and 683). The limit matters as a backstop,
not as the mechanism: at γ = 0.001 it binds in 0.001% of steps.

## 3. Why skewing helps (experiments 2, 3 and the comparison)

At the baseline, against FixedSpread on the same seeds, Avellaneda-Stoikov has a
mean lower by 146 [72, 221] and a standard deviation lower by 471 [392, 551].

Where the mean goes: its effective half-spread is 1.79 ticks against 2.14, on 14%
more volume. A skewed quote is, on the reducing side, closer to mid. It is filled
more often and for less, and it is the side informed traders want: the edge on
informed fills goes from +26 to −37 per session.

Where the risk goes: FixedSpread's inventory is a random walk in the order flow. It
spends half of every session beyond 10 units, holds a position for 594 steps on
average, and has an inventory variance of 102 against 2.2. Its inventory carry is
close to zero on average (−9), which is the point: in a driftless market carrying
inventory is free in expectation and expensive in variance.

Whether the mean cost is worth paying depends on how informed the flow is. The gap
in mean between Avellaneda-Stoikov and FixedSpread, same seeds:

| φ | 0 | 0.15 | 0.3 | 0.45 | 0.6 | 0.75 | 0.9 | 1.0 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Informed trader always trades | −394 | −218 | −146 | −76 | −27 | +13 | +30 | +47 |
| Informed trader trades only at a profit | −394 | −199 | −80 | −30 | +8 | +1 | −18 | −14 |

From φ = 0.6 upward none of these differs from zero (the intervals are ±30 to
±95 wide), while the standard deviation is lower by 165 to 620 at every φ. So the regime
statement is: **with little informed flow, skewing sells mean for risk; with a lot,
it is free.** When most of the flow is informed, being long means informed traders
have been selling, so a lower reservation price is also a better estimate of value.
The skew is then doing price discovery, not just risk control.

## 4. Informed flow (experiment 3, the headline)

The two informed-trader models give different pictures, and the difference is the
most important thing this project found.

**As specified, informed traders always trade toward the latent price.** Then
raising φ replaces noise traders with traders who also pay the spread and who,
collectively, keep the mid accurate: its tracking error falls from 3.7 ticks at
φ = 0 to 1.5 at φ = 1. A maker quoting 2 ticks wide finds informed fills
*profitable* at high φ (+1.0 tick per unit at φ = 0.9). The inventory-aware
strategies lose only 22 to 25% of their PnL between φ = 0 and φ = 1. What informed
flow destroys in this model is tight quoting: FixedSpread at 0.5 ticks goes from
+1,551 to −1,033, and the best half-spread moves out from 0.5 ticks to 2.

**If informed traders trade only at a profit**, they stop subsidising the maker.
Realised informed share of orders is then below φ (0.22 at φ = 0.3, 0.84 at
φ = 0.9), yet PnL falls almost linearly in φ for every strategy:

| φ | 0 | 0.3 | 0.6 | 0.75 | 0.9 | 1.0 |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Best fixed half-spread, held-out seeds | 1,597 | 519 | 155 | 49 | 33 | 23 |
| ... which is (ticks) | 0.5 | 1 | 2 | 3 | 3 | 3 |
| AvellanedaStoikov, calibrated at φ = 0.3 | 605 | 354 | 140 | 61 | 13 | −12 |

The strategies calibrated at φ = 0.3 cross zero between φ = 0.9 and 1.0; linear
interpolation puts Avellaneda-Stoikov's crossing at φ ≈ 0.95. A desk that re-chose
its spread at each φ would stay marginally positive throughout.

**Why a residual survives at φ = 1.** With every arrival informed and trading only
at a profit, one would expect every fill to lose. It does at the touch: at 1 tick
FixedSpread loses 332. But market orders have size. An informed buyer who sees `S`
above the best ask sends an order that may walk the book past `S`, and the units
filled beyond `S` are sold to it at a profit. A maker quoting 3 ticks out is filled
almost only in that way: 12 units a session, +1.1 ticks each. This residual is a
property of informed traders using market orders of exogenous size. An informed
trader using a limit price at `S` would remove it, and then the answer at φ = 1
would be that no spread is profitable. The data here support "profit falls to about
1% of its uninformed level", not "it reaches zero".

Sample size: each strategy's decline with φ is established everywhere (all 56
comparisons against φ = 0 need 34 seeds or fewer). The ranking of strategies by
mean at a given φ mostly is not (16 of 48 comparisons against FixedSpread are
established with 200 seeds); the ranking by standard deviation always is.

## 5. Jumps (experiment 4)

Compared on the 5th percentile, with one jump of at least 25 ticks per session:
FixedSpread −789 [−1,156, −481], the three skewing strategies between 332 and 359.
Without the jump the figures are −224 and 372 to 410.

Skewing does not protect by being on the right side. It is caught wrong-way in 31
to 36% of sessions (and is flat in 30 to 40%). It protects by being small: it
carries under one unit into the jump against FixedSpread's 13.6. FixedSpread is
wrong-way 54% of the time, which is chance, and its jump cost is its inventory
times the jump (correlation 0.96, 5th-percentile cost −1,326, worst case −7,913).

There is a second cost that skewing does not remove. The skewing strategies lose 24
to 29 per session to the jump on average, of which their inventory explains under
2. The rest is being picked off in the steps after the jump, while the mid they
quote around catches up with the new price. With no latency in the model this
catch-up loss is small; with realistic latency it would be the larger problem.

The hard inventory limit added nothing here: AdaptiveAS and Avellaneda-Stoikov
carry the same inventory into the jump, because at γ = 0.001 the limit never binds.

## 6. Online estimation (experiment 5)

AdaptiveAS with online estimates earned 536 against 493 with oracle parameters: +43
[36, 50], with standard deviation unchanged (+5 [−2, 11]) and a better 5th
percentile (+32 [18, 58]). Nothing was lost; the question is why.

The estimators are biased, and both biases narrow the quotes:

- σ̂ averages 0.263 against a true 0.30. The mid is a lagged, smoothed version of
  the latent price, so its realised volatility understates it.
- k̂ averages 0.78 against 0.65. The oracle k was measured in a book without the
  maker. Once the maker is quoting, market orders stop at its quotes, reach less
  far from mid, and the estimator reads that as faster decay.

Narrower quotes (1.99 ticks against 2.26) earn more in this book, as experiment 1
already showed. Priors wrong by a factor of two confirm the direction: priors that
widen the quotes cost 60, priors that narrow them gain 86.

So the comparison measures something other than estimation noise. "Oracle"
parameters are the true inputs to a formula that is misspecified for this book (the
formula assumes fill intensity `A·exp(−kδ)`; here it is flat inside the spread and
falls off beyond it). An estimator that is wrong in the direction of the model's
error does better than the truth. The honest conclusion is that the cost of online
estimation is small relative to the cost of the model's own misspecification, and
that its sign depends on the direction of the estimator's bias.

## What these results do not support

- **The level of profit.** No other maker competes with this one, and there are no
  fees. Differences between strategies are more reliable than any PnL level.
- **A sharp break-even φ.** There is none in the data, and the residual at φ = 1
  rests on one modelling choice about informed order size.
- **Rankings by mean among the three skewing strategies.** They are within 35 of
  each other at the baseline and the ordering changes with φ.
- **The value of the hard inventory limit.** It was never tested in a regime where
  it binds at the calibrated γ. Its value is against failures this simulation does
  not contain, such as a mis-set γ or a broken estimator.
- **Anything about γ in other units.** The skew scales with σ²(T − t); the useful
  range of γ found here belongs to σ = 0.3 and 10,000-step sessions.
