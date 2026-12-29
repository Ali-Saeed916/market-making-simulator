"""One trading session: a flow tape, a book and a strategy, stepped through in time.

Order of events within a step ``t``:

1. the latent price takes its value ``S_t`` (including any jump);
2. background orders whose lifetime has expired are cancelled;
3. new background limit orders arrive;
4. the maker reads the book (minus its own orders), is asked for quotes, and its
   resting orders are cancelled and replaced where they differ from what it wants;
5. market orders arriving in the step execute, informed ones choosing their side
   from ``S_t`` against the mid they see;
6. the end-of-step state is recorded.

So the maker reacts with no latency, but always quotes from the book while
informed traders act on the latent price.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
from numpy.typing import NDArray

from mmsim.book import Event, Fill, OrderBook
from mmsim.config import FlowConfig
from mmsim.flow import FlowTape, generate_tape
from mmsim.strategies import BookState, Strategy

__all__ = [
    "OWNER_BACKGROUND",
    "OWNER_INFORMED",
    "OWNER_MAKER",
    "OWNER_UNINFORMED",
    "SessionResult",
    "run_session",
    "simulate",
]

OWNER_BACKGROUND = 0
OWNER_MAKER = 1
OWNER_UNINFORMED = 2
OWNER_INFORMED = 3


@dataclass(frozen=True, slots=True, eq=False)
class SessionResult:
    """Everything recorded about one session. Per-step arrays have length ``n_steps``.

    Fills are the maker's own: ``fill_side`` is +1 when the maker bought and -1
    when it sold. Passive fills are quotes that were hit; aggressive fills are the
    maker's own market orders (end-of-session flattening).
    """

    seed: int
    strategy: str
    config: FlowConfig
    latent: NDArray[np.float64]
    """Latent efficient price S_t."""
    mid: NDArray[np.float64]
    """Mid of the other participants' quotes at the end of each step."""
    spread: NDArray[np.float64]
    """Spread of the other participants' quotes at the end of each step (NaN if one-sided)."""
    inventory: NDArray[np.int64]
    """Maker's signed inventory at the end of each step."""
    cash: NDArray[np.int64]
    """Maker's cash at the end of each step, in tick-units (exact)."""
    bid_price: NDArray[np.float64]
    """Maker's resting bid after requoting at each step (NaN when not quoting)."""
    ask_price: NDArray[np.float64]
    fill_step: NDArray[np.int64]
    fill_side: NDArray[np.int64]
    fill_price: NDArray[np.int64]
    fill_qty: NDArray[np.int64]
    fill_informed: NDArray[np.bool_]
    """Whether the counterparty was an informed trader (ground truth)."""
    fill_aggressive: NDArray[np.bool_]
    """Whether the maker was the aggressor."""
    fill_mid: NDArray[np.float64]
    """Mid of the other participants' quotes just before the trade."""
    n_market_orders: int
    """Market orders sent by informed and uninformed traders during the session."""
    n_informed_orders: int
    jump_step: int
    """Session step at which the jump took effect, or -1."""
    jump_size: float
    diagnostics: dict[str, NDArray[np.float64]] = field(default_factory=dict)
    events: tuple[Event, ...] | None = None
    """Full book event log, kept only on request."""


def run_session(
    cfg: FlowConfig,
    strategy: Strategy,
    seed: int,
    *,
    keep_events: bool = False,
    check_invariants: bool = False,
) -> SessionResult:
    """Generate the flow tape for ``seed`` and run ``strategy`` against it."""
    return simulate(
        generate_tape(cfg, seed), strategy, keep_events=keep_events, check_invariants=check_invariants
    )


def simulate(
    tape: FlowTape,
    strategy: Strategy,
    *,
    keep_events: bool = False,
    check_invariants: bool = False,
) -> SessionResult:
    """Run one session of ``strategy`` against a pre-drawn tape."""
    cfg = tape.config
    burn, n = cfg.burn_in_steps, cfg.n_steps
    total = burn + n
    dt = cfg.dt
    phi = cfg.phi
    anchor = cfg.background_anchor_weight
    selective = cfg.informed_selective

    book = OrderBook(check_invariants=check_invariants)
    submit_limit = book.submit_limit
    submit_market = book.submit_market
    cancel = book.cancel
    best_prices = book.best_prices
    top_excluding = book.top_excluding
    remaining = book.remaining
    quote = strategy.quote
    observes_trades = bool(strategy.observes_trades)
    on_trade = strategy.on_trade
    floor, ceil = math.floor, math.ceil

    # Plain lists index far faster than numpy arrays inside a Python loop.
    latent = tape.latent.price.tolist()
    steps = np.arange(total + 1)
    bg = tape.background
    bg_bounds = np.searchsorted(bg.step, steps).tolist()
    bg_side = bg.side.tolist()
    bg_distance = bg.distance.tolist()
    bg_size = bg.size.tolist()
    bg_cancel = bg.cancel_step.tolist()
    mo = tape.market
    mo_bounds = np.searchsorted(mo.step, steps).tolist()
    mo_informed_u = mo.informed_u.tolist()
    mo_side_u = mo.side_u.tolist()
    mo_size = mo.size.tolist()

    cancel_due: dict[int, list[int]] = {}
    book_mid = float(cfg.initial_price)  # last defined mid of the full book
    maker_mid = book_mid  # last defined mid excluding the maker's orders

    inventory = 0
    cash = 0
    bid_id: int | None = None
    ask_id: int | None = None
    bid_live = 0
    ask_live = 0
    n_market = 0
    n_informed = 0

    nan = math.nan
    rec_mid = [0.0] * n
    rec_spread = [nan] * n
    rec_inventory = [0] * n
    rec_cash = [0] * n
    rec_bid = [nan] * n
    rec_ask = [nan] * n
    f_step: list[int] = []
    f_side: list[int] = []
    f_price: list[int] = []
    f_qty: list[int] = []
    f_informed: list[bool] = []
    f_aggressive: list[bool] = []
    f_mid: list[float] = []

    def take(fills: Sequence[Fill], side: int, step: int) -> None:
        """Book fills in which the maker was the aggressor."""
        nonlocal inventory, cash
        for fill in fills:
            inventory += side * fill.qty
            cash -= side * fill.price * fill.qty
            f_step.append(step)
            f_side.append(side)
            f_price.append(fill.price)
            f_qty.append(fill.qty)
            f_informed.append(False)
            f_aggressive.append(True)
            f_mid.append(maker_mid)

    for t in range(total):
        s = latent[t]

        # ---- background cancellations
        due = cancel_due.pop(t, None)
        if due is not None:
            for oid in due:
                cancel(oid, t)

        # ---- background limit-order arrivals
        lo, hi = bg_bounds[t], bg_bounds[t + 1]
        if hi > lo:
            for i in range(lo, hi):
                best_bid, best_ask = best_prices()
                if best_bid is not None and best_ask is not None:
                    book_mid = (best_bid + best_ask) / 2
                reference = book_mid + anchor * (s - book_mid)
                if bg_side[i] > 0:
                    price = ceil(reference - bg_distance[i])
                    if best_ask is not None and price >= best_ask:
                        price = best_ask - 1
                    oid, _ = submit_limit(1, price, bg_size[i], OWNER_BACKGROUND, t)
                else:
                    price = floor(reference + bg_distance[i])
                    if best_bid is not None and price <= best_bid:
                        price = best_bid + 1
                    oid, _ = submit_limit(-1, price, bg_size[i], OWNER_BACKGROUND, t)
                when = bg_cancel[i]
                bucket = cancel_due.get(when)
                if bucket is None:
                    cancel_due[when] = [oid]
                else:
                    bucket.append(oid)

        if t < burn:
            continue
        step = t - burn

        # ---- maker requotes
        other_bid, other_bid_qty, other_ask, other_ask_qty = top_excluding(bid_id, ask_id)
        if other_bid is not None and other_ask is not None:
            maker_mid = (other_bid + other_ask) / 2
        wanted = quote(
            BookState(maker_mid, other_bid, other_ask, other_bid_qty, other_ask_qty),
            inventory,
            (n - step) * dt,
        )
        want_bid = wanted.bid_price if wanted.bid_size > 0 else None
        want_ask = wanted.ask_price if wanted.ask_size > 0 else None
        # Cancel both stale sides before placing either, so a new quote is never
        # compared against the maker's own outdated order on the other side.
        if bid_id is not None:
            left = remaining(bid_id)
            if left == 0:
                bid_id = None
            elif want_bid != bid_live or left != wanted.bid_size:
                cancel(bid_id, t)
                bid_id = None
        if ask_id is not None:
            left = remaining(ask_id)
            if left == 0:
                ask_id = None
            elif want_ask != ask_live or left != wanted.ask_size:
                cancel(ask_id, t)
                ask_id = None
        if bid_id is None and want_bid is not None:
            bid_id, fills = submit_limit(1, want_bid, wanted.bid_size, OWNER_MAKER, t)
            bid_live = want_bid
            if fills:  # a strategy posted through the book; treat it as taking
                take(fills, 1, step)
                if not remaining(bid_id):
                    bid_id = None
        if ask_id is None and want_ask is not None:
            ask_id, fills = submit_limit(-1, want_ask, wanted.ask_size, OWNER_MAKER, t)
            ask_live = want_ask
            if fills:
                take(fills, -1, step)
                if not remaining(ask_id):
                    ask_id = None
        if bid_id is not None:
            rec_bid[step] = bid_live
        if ask_id is not None:
            rec_ask[step] = ask_live
        if wanted.market_qty:
            side = 1 if wanted.market_qty > 0 else -1
            _, fills = submit_market(side, abs(wanted.market_qty), OWNER_MAKER, t)
            take(fills, side, step)

        # ---- market orders from informed and uninformed traders
        lo, hi = mo_bounds[t], mo_bounds[t + 1]
        if hi > lo:
            for j in range(lo, hi):
                best_bid, best_ask = best_prices()
                if best_bid is not None and best_ask is not None:
                    book_mid = (best_bid + best_ask) / 2
                informed = mo_informed_u[j] < phi
                if informed:
                    if selective:
                        if best_ask is not None and s > best_ask:
                            side = 1
                        elif best_bid is not None and s < best_bid:
                            side = -1
                        else:
                            continue  # no stale quote to pick off; stay out
                    elif s > book_mid:
                        side = 1
                    elif s < book_mid:
                        side = -1
                    else:
                        side = 1 if mo_side_u[j] < 0.5 else -1
                    n_informed += 1
                else:
                    side = 1 if mo_side_u[j] < 0.5 else -1
                n_market += 1

                other_bid, _, other_ask, _ = top_excluding(bid_id, ask_id)
                if other_bid is not None and other_ask is not None:
                    maker_mid = (other_bid + other_ask) / 2
                _, fills = submit_market(
                    side, mo_size[j], OWNER_INFORMED if informed else OWNER_UNINFORMED, t
                )
                if fills:
                    for fill in fills:
                        if fill.resting_owner == OWNER_MAKER:
                            maker_side = -side
                            inventory += maker_side * fill.qty
                            cash -= maker_side * fill.price * fill.qty
                            f_step.append(step)
                            f_side.append(maker_side)
                            f_price.append(fill.price)
                            f_qty.append(fill.qty)
                            f_informed.append(informed)
                            f_aggressive.append(False)
                            f_mid.append(maker_mid)
                    if observes_trades:
                        on_trade(abs(fills[-1].price - maker_mid))

        # ---- end-of-step record. Without a market order the other participants'
        # quotes are unchanged since the maker looked at them, so the view is reused.
        if hi > lo:
            other_bid, _, other_ask, _ = top_excluding(bid_id, ask_id)
        if other_bid is not None and other_ask is not None:
            maker_mid = (other_bid + other_ask) / 2
            rec_spread[step] = other_ask - other_bid
        rec_mid[step] = maker_mid
        rec_inventory[step] = inventory
        rec_cash[step] = cash

    jump_step = tape.latent.jump_step - burn if tape.latent.jump_step >= 0 else -1
    return SessionResult(
        seed=tape.seed,
        strategy=strategy.name,
        config=cfg,
        latent=tape.latent.price[burn:].copy(),
        mid=np.asarray(rec_mid, dtype=np.float64),
        spread=np.asarray(rec_spread, dtype=np.float64),
        inventory=np.asarray(rec_inventory, dtype=np.int64),
        cash=np.asarray(rec_cash, dtype=np.int64),
        bid_price=np.asarray(rec_bid, dtype=np.float64),
        ask_price=np.asarray(rec_ask, dtype=np.float64),
        fill_step=np.asarray(f_step, dtype=np.int64),
        fill_side=np.asarray(f_side, dtype=np.int64),
        fill_price=np.asarray(f_price, dtype=np.int64),
        fill_qty=np.asarray(f_qty, dtype=np.int64),
        fill_informed=np.asarray(f_informed, dtype=np.bool_),
        fill_aggressive=np.asarray(f_aggressive, dtype=np.bool_),
        fill_mid=np.asarray(f_mid, dtype=np.float64),
        n_market_orders=n_market,
        n_informed_orders=n_informed,
        jump_step=jump_step,
        jump_size=tape.latent.jump_size,
        diagnostics={
            name: np.asarray(series, dtype=np.float64)
            for name, series in strategy.diagnostics().items()
        },
        events=book.events if keep_events else None,
    )
