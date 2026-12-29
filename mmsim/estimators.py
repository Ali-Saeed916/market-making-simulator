"""Online estimators of the two Avellaneda-Stoikov inputs a desk cannot observe.

``sigma`` is the volatility of the efficient price. The maker sees only the mid, so
it is estimated from mid changes sampled every few steps (coarse sampling dilutes
bid-ask bounce, which would otherwise inflate a step-by-step estimate).

``k`` is the decay of fill intensity with distance from mid, in the model
``lambda(delta) = A * exp(-k * delta)``. The observable counterpart is how deep
market orders reach: if the intensity of orders reaching at least ``delta`` decays
as ``exp(-k * delta)``, the depth reached beyond the first half tick is geometric
on the tick grid with ``P(X >= n) = exp(-k * n)``, whose maximum-likelihood
estimate is ``k = log(1 + 1 / mean(X))``.

Both estimators are exponentially weighted and start from a prior that is forgotten
at the same rate as data, so early quotes are driven by the prior and late quotes
by what was observed.
"""

from __future__ import annotations

import math

from mmsim.config import EstimatorConfig

__all__ = ["FillIntensityEstimator", "VolatilityEstimator", "k_from_mean_excess", "mean_excess_from_k"]

_TOUCH_DISTANCE = 0.5
"""Smallest possible distance from mid to a quote, in ticks."""


def mean_excess_from_k(k: float) -> float:
    """Mean of the geometric depth excess implied by decay ``k``."""
    return 1.0 / math.expm1(k)


def k_from_mean_excess(mean_excess: float, k_min: float, k_max: float) -> float:
    """Geometric MLE of ``k`` from a mean depth excess, clipped to ``[k_min, k_max]``."""
    if mean_excess <= 0.0:
        return k_max
    return min(k_max, max(k_min, math.log1p(1.0 / mean_excess)))


class VolatilityEstimator:
    """Exponentially weighted realised volatility of the mid, per sqrt(time unit)."""

    __slots__ = ("_decay", "_den", "_every", "_interval", "_last", "_num", "_since")

    def __init__(self, cfg: EstimatorConfig, prior_sigma: float, dt: float) -> None:
        if prior_sigma < 0:
            raise ValueError("prior_sigma must be non-negative")
        self._every = cfg.sigma_sample_every
        self._interval = cfg.sigma_sample_every * dt
        self._decay = 0.5 ** (self._interval / cfg.sigma_halflife)
        self._num = cfg.sigma_prior_weight * prior_sigma * prior_sigma
        self._den = cfg.sigma_prior_weight
        self._last: float | None = None
        self._since = 0

    def update(self, mid: float) -> None:
        """Feed the mid observed at one step. Call once per step."""
        if self._last is None:
            self._last = mid
            return
        self._since += 1
        if self._since < self._every:
            return
        change = mid - self._last
        self._num = self._decay * self._num + change * change
        self._den = self._decay * self._den + self._interval
        self._last = mid
        self._since = 0

    @property
    def sigma(self) -> float:
        return math.sqrt(self._num / self._den) if self._den > 0 else 0.0


class FillIntensityEstimator:
    """Exponentially weighted geometric MLE of the fill-intensity decay ``k``."""

    __slots__ = ("_decay", "_den", "_k_max", "_k_min", "_num")

    def __init__(self, cfg: EstimatorConfig, prior_k: float) -> None:
        if prior_k <= 0:
            raise ValueError("prior_k must be positive")
        self._decay = 0.5 ** (1.0 / cfg.k_halflife)
        self._k_min = cfg.k_min
        self._k_max = cfg.k_max
        self._num = cfg.k_prior_weight * mean_excess_from_k(prior_k)
        self._den = cfg.k_prior_weight

    def update(self, depth: float) -> None:
        """Feed the depth one market order reached, in ticks from the pre-trade mid."""
        excess = depth - _TOUCH_DISTANCE
        if excess < 0.0:
            excess = 0.0
        self._num = self._decay * self._num + excess
        self._den = self._decay * self._den + 1.0

    @property
    def k(self) -> float:
        if self._den <= 0:
            return self._k_max
        return k_from_mean_excess(self._num / self._den, self._k_min, self._k_max)
