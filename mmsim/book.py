"""Limit order book with strict price-time priority.

Prices are integer ticks and sizes are integer units, so every comparison in the
matching path is exact. Each side keeps

* a ``dict`` from price to a level (a FIFO ``deque`` of resting orders plus the live
  quantity and live order count), and
* a sorted list of the prices that currently have a level, arranged so the best
  price is the *last* element. Reading the best price is O(1) and so is removing it.

Cancellation is O(1) amortised: the order is found through an id index, zeroed in
place and left in its deque as a tombstone, to be discarded when it reaches the
front (or when the level is compacted).

Every submission, fill and cancellation is appended to an append-only log of
immutable records. :func:`replay` rebuilds the book at any timestamp from that log.
"""

from __future__ import annotations

import bisect
from collections import deque
from enum import IntEnum
from typing import Iterable, NamedTuple, Sequence, Union

__all__ = [
    "CancelReason",
    "CrossedBookError",
    "Event",
    "Fill",
    "OrderBook",
    "OrderCancelled",
    "OrderSubmitted",
    "OrderType",
    "Side",
    "TopOfBook",
    "replay",
]


class Side(IntEnum):
    """Order side. The integer value is the sign of the position change for the owner."""

    BUY = 1
    SELL = -1


class OrderType(IntEnum):
    LIMIT = 0
    MARKET = 1


class CancelReason(IntEnum):
    REQUESTED = 0
    """The owner asked for the order to be cancelled."""
    UNFILLED_MARKET = 1
    """The unfilled remainder of a market order, which never rests."""


class OrderSubmitted(NamedTuple):
    seq: int
    ts: float
    order_id: int
    owner: int
    side: int
    order_type: int
    price: int | None
    qty: int


class Fill(NamedTuple):
    seq: int
    ts: float
    resting_id: int
    aggressor_id: int
    resting_owner: int
    aggressor_owner: int
    aggressor_side: int
    price: int
    qty: int


class OrderCancelled(NamedTuple):
    seq: int
    ts: float
    order_id: int
    owner: int
    qty: int
    reason: int


Event = Union[OrderSubmitted, Fill, OrderCancelled]


class TopOfBook(NamedTuple):
    """Best prices and the quantity resting at them. Empty sides are ``None`` / 0."""

    bid: int | None
    bid_qty: int
    ask: int | None
    ask_qty: int


class CrossedBookError(AssertionError):
    """Raised when an invariant check finds best bid >= best ask."""


class _Order:
    __slots__ = ("order_id", "side", "price", "remaining", "owner")

    def __init__(self, order_id: int, side: int, price: int, remaining: int, owner: int) -> None:
        self.order_id = order_id
        self.side = side
        self.price = price
        self.remaining = remaining
        self.owner = owner


class _Level:
    __slots__ = ("queue", "qty", "count")

    def __init__(self) -> None:
        self.queue: deque[_Order] = deque()
        self.qty = 0  # live quantity at this price
        self.count = 0  # live orders at this price (tombstones excluded)


_NO_FILLS: tuple[Fill, ...] = ()
_LIMIT = int(OrderType.LIMIT)
_MARKET = int(OrderType.MARKET)
_REQUESTED = int(CancelReason.REQUESTED)
_UNFILLED_MARKET = int(CancelReason.UNFILLED_MARKET)
# A level is rebuilt without tombstones once they outnumber live orders by this margin.
_COMPACT_SLACK = 16


class OrderBook:
    """Price-time priority limit order book over integer ticks.

    Parameters
    ----------
    check_invariants:
        When true, every mutating call ends by asserting the book is not crossed.
        Intended for tests and debugging; the check itself is O(1).
    """

    def __init__(self, *, check_invariants: bool = False) -> None:
        self._bids: dict[int, _Level] = {}
        self._asks: dict[int, _Level] = {}
        self._bid_prices: list[int] = []  # ascending; best bid is the last element
        self._ask_keys: list[int] = []  # negated prices ascending; best ask is -last
        self._orders: dict[int, _Order] = {}
        self._events: list[Event] = []
        self._next_id = 1
        self._check = check_invariants

    # ------------------------------------------------------------------ submissions

    def submit_limit(
        self, side: int, price: int, qty: int, owner: int = 0, ts: float = 0
    ) -> tuple[int, Sequence[Fill]]:
        """Submit a limit order. Returns its id and any fills it caused on entry.

        A marketable limit order trades against the opposite side up to its limit
        price; whatever is left rests at the limit price at the back of the queue.
        """
        if price.__class__ is not int:
            raise TypeError(f"price must be an integer number of ticks, got {price!r}")
        if qty.__class__ is not int:
            raise TypeError(f"qty must be an integer, got {qty!r}")
        if qty <= 0:
            raise ValueError(f"qty must be positive, got {qty}")
        if side != 1 and side != -1:
            raise ValueError(f"side must be Side.BUY or Side.SELL, got {side!r}")

        oid = self._next_id
        self._next_id = oid + 1
        events = self._events
        events.append(OrderSubmitted(len(events), ts, oid, owner, side, _LIMIT, price, qty))

        fills: Sequence[Fill] = _NO_FILLS
        if side > 0:
            keys = self._ask_keys
            if keys and -keys[-1] <= price:
                matched: list[Fill] = []
                qty = self._match(side, qty, price, oid, owner, ts, matched)
                fills = matched
            if qty > 0:
                level = self._bids.get(price)
                if level is None:
                    level = self._bids[price] = _Level()
                    prices = self._bid_prices
                    if not prices or price > prices[-1]:
                        prices.append(price)
                    else:
                        bisect.insort(prices, price)
                order = _Order(oid, side, price, qty, owner)
                level.queue.append(order)
                level.qty += qty
                level.count += 1
                self._orders[oid] = order
        else:
            prices = self._bid_prices
            if prices and prices[-1] >= price:
                matched = []
                qty = self._match(side, qty, price, oid, owner, ts, matched)
                fills = matched
            if qty > 0:
                level = self._asks.get(price)
                if level is None:
                    level = self._asks[price] = _Level()
                    keys = self._ask_keys
                    key = -price
                    if not keys or key > keys[-1]:
                        keys.append(key)
                    else:
                        bisect.insort(keys, key)
                order = _Order(oid, side, price, qty, owner)
                level.queue.append(order)
                level.qty += qty
                level.count += 1
                self._orders[oid] = order

        if self._check:
            self.assert_not_crossed()
        return oid, fills

    def submit_market(
        self, side: int, qty: int, owner: int = 0, ts: float = 0
    ) -> tuple[int, Sequence[Fill]]:
        """Submit a market order. Any quantity the book cannot fill is cancelled."""
        if qty.__class__ is not int:
            raise TypeError(f"qty must be an integer, got {qty!r}")
        if qty <= 0:
            raise ValueError(f"qty must be positive, got {qty}")
        if side != 1 and side != -1:
            raise ValueError(f"side must be Side.BUY or Side.SELL, got {side!r}")

        oid = self._next_id
        self._next_id = oid + 1
        events = self._events
        events.append(OrderSubmitted(len(events), ts, oid, owner, side, _MARKET, None, qty))
        fills: list[Fill] = []
        remaining = self._match(side, qty, None, oid, owner, ts, fills)
        if remaining > 0:
            events.append(
                OrderCancelled(len(events), ts, oid, owner, remaining, _UNFILLED_MARKET)
            )
        if self._check:
            self.assert_not_crossed()
        return oid, fills

    def _match(
        self,
        side: int,
        qty: int,
        limit: int | None,
        aggressor_id: int,
        aggressor_owner: int,
        ts: float,
        fills: list[Fill],
    ) -> int:
        """Trade ``qty`` against the opposite side. Returns the unfilled quantity."""
        buying = side > 0
        if buying:
            levels = self._asks
            keys = self._ask_keys
        else:
            levels = self._bids
            keys = self._bid_prices
        orders = self._orders
        events = self._events

        while qty > 0 and keys:
            price = -keys[-1] if buying else keys[-1]
            if limit is not None and (price > limit if buying else price < limit):
                break
            level = levels[price]
            queue = level.queue
            while qty > 0 and level.count > 0:
                resting = queue[0]
                available = resting.remaining
                if available == 0:  # tombstone left by a cancellation
                    queue.popleft()
                    continue
                traded = available if available <= qty else qty
                resting.remaining = available - traded
                level.qty -= traded
                qty -= traded
                fill = Fill(
                    len(events),
                    ts,
                    resting.order_id,
                    aggressor_id,
                    resting.owner,
                    aggressor_owner,
                    side,
                    price,
                    traded,
                )
                events.append(fill)
                fills.append(fill)
                if traded == available:
                    queue.popleft()
                    del orders[resting.order_id]
                    level.count -= 1
            if level.count == 0:
                del levels[price]
                keys.pop()
        return qty

    def cancel(self, order_id: int, ts: float = 0) -> bool:
        """Cancel a resting order. Returns ``False`` if it is not resting any more.

        Cancelling an id that was already filled, already cancelled or never
        existed is a no-op, so callers do not have to track fills to cancel safely.
        """
        order = self._orders.pop(order_id, None)
        if order is None:
            return False
        price = order.price
        buying = order.side > 0
        levels = self._bids if buying else self._asks
        level = levels[price]
        cancelled = order.remaining
        order.remaining = 0
        level.qty -= cancelled
        level.count -= 1
        events = self._events
        events.append(
            OrderCancelled(len(events), ts, order_id, order.owner, cancelled, _REQUESTED)
        )

        if level.count == 0:
            del levels[price]
            if buying:
                keys, key = self._bid_prices, price
            else:
                keys, key = self._ask_keys, -price
            if keys[-1] == key:
                keys.pop()
            else:
                del keys[bisect.bisect_left(keys, key)]
        else:
            queue = level.queue
            if queue[0] is order:
                queue.popleft()
                while queue[0].remaining == 0:
                    queue.popleft()
            elif len(queue) > 2 * level.count + _COMPACT_SLACK:
                level.queue = deque(o for o in queue if o.remaining)
        return True

    # -------------------------------------------------------------------- accessors

    @property
    def best_bid(self) -> int | None:
        prices = self._bid_prices
        return prices[-1] if prices else None

    @property
    def best_ask(self) -> int | None:
        keys = self._ask_keys
        return -keys[-1] if keys else None

    def best_prices(self) -> tuple[int | None, int | None]:
        """`(best bid, best ask)` in one call; either is `None` on an empty side."""
        prices = self._bid_prices
        keys = self._ask_keys
        return (prices[-1] if prices else None, -keys[-1] if keys else None)

    def top(self) -> TopOfBook:
        """Best bid and ask with the quantity resting at each."""
        prices = self._bid_prices
        keys = self._ask_keys
        if prices:
            bid: int | None = prices[-1]
            bid_qty = self._bids[prices[-1]].qty
        else:
            bid, bid_qty = None, 0
        if keys:
            ask: int | None = -keys[-1]
            ask_qty = self._asks[-keys[-1]].qty
        else:
            ask, ask_qty = None, 0
        return TopOfBook(bid, bid_qty, ask, ask_qty)

    def top_excluding(self, bid_order_id: int | None, ask_order_id: int | None) -> TopOfBook:
        """Top of book as it would look without the two given orders.

        A participant quoting around its own quotes feeds back on itself, so the
        market maker reads the book through this view of everybody else's orders.
        """
        orders = self._orders
        prices = self._bid_prices
        bid: int | None = None
        bid_qty = 0
        if prices:
            bid = prices[-1]
            bid_qty = self._bids[bid].qty
            own = orders.get(bid_order_id) if bid_order_id is not None else None
            if own is not None and own.side > 0 and own.price == bid:
                bid_qty -= own.remaining
                if bid_qty == 0:
                    if len(prices) > 1:
                        bid = prices[-2]
                        bid_qty = self._bids[bid].qty
                    else:
                        bid = None
        keys = self._ask_keys
        ask: int | None = None
        ask_qty = 0
        if keys:
            ask = -keys[-1]
            ask_qty = self._asks[ask].qty
            own = orders.get(ask_order_id) if ask_order_id is not None else None
            if own is not None and own.side < 0 and own.price == ask:
                ask_qty -= own.remaining
                if ask_qty == 0:
                    if len(keys) > 1:
                        ask = -keys[-2]
                        ask_qty = self._asks[ask].qty
                    else:
                        ask = None
        return TopOfBook(bid, bid_qty, ask, ask_qty)

    def mid(self) -> float | None:
        """Midpoint of best bid and ask, or ``None`` if either side is empty."""
        prices = self._bid_prices
        keys = self._ask_keys
        if not prices or not keys:
            return None
        return (prices[-1] - keys[-1]) / 2

    def spread(self) -> int | None:
        """Best ask minus best bid in ticks, or ``None`` if either side is empty."""
        prices = self._bid_prices
        keys = self._ask_keys
        if not prices or not keys:
            return None
        return -keys[-1] - prices[-1]

    def microprice(self) -> float | None:
        """Mid weighted by the opposite side's top-of-book size.

        A large bid queue pulls the microprice toward the ask, reflecting where the
        next trade is more likely to move the price.
        """
        bid, bid_qty, ask, ask_qty = self.top()
        if bid is None or ask is None:
            return None
        return (bid * ask_qty + ask * bid_qty) / (bid_qty + ask_qty)

    def depth(self, side: int, n_levels: int) -> list[tuple[int, int]]:
        """``(price, quantity)`` for the best ``n_levels`` levels, best first."""
        if n_levels <= 0:
            return []
        if side > 0:
            bids = self._bids
            return [(p, bids[p].qty) for p in self._bid_prices[: -n_levels - 1 : -1]]
        asks = self._asks
        return [(-k, asks[-k].qty) for k in self._ask_keys[: -n_levels - 1 : -1]]

    def level_qty(self, side: int, price: int) -> int:
        """Live quantity resting at ``price`` on ``side`` (0 if there is no level)."""
        level = (self._bids if side > 0 else self._asks).get(price)
        return level.qty if level is not None else 0

    def remaining(self, order_id: int) -> int:
        """Unfilled quantity of a resting order, or 0 if it is no longer resting."""
        order = self._orders.get(order_id)
        return order.remaining if order is not None else 0

    def is_resting(self, order_id: int) -> bool:
        return order_id in self._orders

    def __len__(self) -> int:
        """Number of resting orders."""
        return len(self._orders)

    # -------------------------------------------------------------------- event log

    @property
    def events(self) -> tuple[Event, ...]:
        """Immutable copy of the full event log, in sequence order."""
        return tuple(self._events)

    @property
    def n_events(self) -> int:
        return len(self._events)

    def events_since(self, seq: int) -> tuple[Event, ...]:
        """Events with sequence number ``>= seq``."""
        return tuple(self._events[seq:])

    # ------------------------------------------------------------------- inspection

    def snapshot(self) -> dict[str, list[tuple[int, list[tuple[int, int, int]]]]]:
        """Full book state: per side, best first, ``(price, [(id, remaining, owner)])``.

        Orders within a level are listed in queue priority order.
        """

        def side_view(
            levels: dict[int, _Level], prices: Iterable[int]
        ) -> list[tuple[int, list[tuple[int, int, int]]]]:
            return [
                (p, [(o.order_id, o.remaining, o.owner) for o in levels[p].queue if o.remaining])
                for p in prices
            ]

        return {
            "bids": side_view(self._bids, reversed(self._bid_prices)),
            "asks": side_view(self._asks, (-k for k in reversed(self._ask_keys))),
        }

    def assert_not_crossed(self) -> None:
        prices = self._bid_prices
        keys = self._ask_keys
        if prices and keys and prices[-1] >= -keys[-1]:
            raise CrossedBookError(f"book is crossed: bid {prices[-1]} >= ask {-keys[-1]}")

    def assert_invariants(self) -> None:
        """Audit every internal structure against every other. O(book size)."""
        self.assert_not_crossed()
        assert self._bid_prices == sorted(self._bids), "bid price list out of sync"
        assert self._ask_keys == sorted(-p for p in self._asks), "ask price list out of sync"
        seen = 0
        for side, levels in ((1, self._bids), (-1, self._asks)):
            for price, level in levels.items():
                live = [o for o in level.queue if o.remaining]
                assert live, f"empty level left at {price}"
                assert level.count == len(live), f"live count wrong at {price}"
                assert level.qty == sum(o.remaining for o in live), f"quantity wrong at {price}"
                for order in live:
                    assert order.side == side and order.price == price
                    assert self._orders.get(order.order_id) is order, "id index out of sync"
                seen += len(live)
        assert seen == len(self._orders), "id index holds orders that are not in the book"


def replay(
    events: Iterable[Event],
    *,
    up_to_ts: float | None = None,
    up_to_seq: int | None = None,
    check_invariants: bool = False,
) -> OrderBook:
    """Rebuild the book from an event log.

    Only submissions and requested cancellations are re-applied; fills and the
    cancellation of unfilled market-order remainders are consequences of those and
    are regenerated by the matching engine. Events after ``up_to_ts`` (inclusive
    bound) or ``up_to_seq`` (inclusive bound) are ignored.

    The rebuilt book's own log equals the replayed prefix of ``events``, which is
    how the tests establish that the log is sufficient to reconstruct the book.
    """
    book = OrderBook(check_invariants=check_invariants)
    for event in events:
        if up_to_seq is not None and event.seq > up_to_seq:
            break
        if up_to_ts is not None and event.ts > up_to_ts:
            break
        if isinstance(event, OrderSubmitted):
            if event.order_type == _LIMIT:
                assert event.price is not None
                oid, _ = book.submit_limit(event.side, event.price, event.qty, event.owner, event.ts)
            else:
                oid, _ = book.submit_market(event.side, event.qty, event.owner, event.ts)
            if oid != event.order_id:
                raise ValueError(
                    f"log is not a complete prefix: expected order id {event.order_id}, got {oid}"
                )
        elif isinstance(event, OrderCancelled) and event.reason == _REQUESTED:
            if not book.cancel(event.order_id, event.ts):
                raise ValueError(f"log cancels order {event.order_id}, which is not resting")
    return book
