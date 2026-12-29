"""Deterministic unit tests for the matching engine."""

from __future__ import annotations

import pytest

from mmsim.book import (
    CancelReason,
    CrossedBookError,
    Fill,
    OrderBook,
    OrderCancelled,
    OrderSubmitted,
    OrderType,
    Side,
    replay,
)

BUY, SELL = Side.BUY, Side.SELL


def make_book() -> OrderBook:
    return OrderBook(check_invariants=True)


def fills_as_tuples(fills) -> list[tuple[int, int, int]]:
    """(resting order id, price, quantity) for each fill, in execution order."""
    return [(f.resting_id, f.price, f.qty) for f in fills]


# ----------------------------------------------------------------- required scenarios


def test_market_order_sweeps_multiple_price_levels() -> None:
    book = make_book()
    a1, _ = book.submit_limit(SELL, 101, 3)
    a2, _ = book.submit_limit(SELL, 102, 4)
    a3, _ = book.submit_limit(SELL, 103, 5)

    _, fills = book.submit_market(BUY, 9)

    assert fills_as_tuples(fills) == [(a1, 101, 3), (a2, 102, 4), (a3, 103, 2)]
    assert book.best_ask == 103
    assert book.depth(SELL, 5) == [(103, 3)]
    assert book.remaining(a3) == 3
    assert not book.is_resting(a1) and not book.is_resting(a2)
    book.assert_invariants()


def test_limit_order_crosses_and_partially_rests() -> None:
    book = make_book()
    a1, _ = book.submit_limit(SELL, 101, 3)
    a2, _ = book.submit_limit(SELL, 102, 4)
    book.submit_limit(SELL, 104, 5)

    # Buy 10 up to 102: takes all of 101 and 102 (7 units), rests 3 at 102.
    bid, fills = book.submit_limit(BUY, 102, 10)

    assert fills_as_tuples(fills) == [(a1, 101, 3), (a2, 102, 4)]
    assert book.remaining(bid) == 3
    assert book.best_bid == 102
    assert book.best_ask == 104
    assert book.depth(BUY, 5) == [(102, 3)]
    book.assert_invariants()


def test_cancel_partially_filled_order() -> None:
    book = make_book()
    bid, _ = book.submit_limit(BUY, 100, 10)
    _, fills = book.submit_market(SELL, 4)
    assert fills_as_tuples(fills) == [(bid, 100, 4)]
    assert book.remaining(bid) == 6

    assert book.cancel(bid) is True

    assert book.best_bid is None
    assert book.remaining(bid) == 0
    cancel_event = book.events[-1]
    assert isinstance(cancel_event, OrderCancelled)
    assert cancel_event.qty == 6  # only the unfilled remainder is cancelled
    assert cancel_event.reason == CancelReason.REQUESTED
    assert book.cancel(bid) is False  # cancelling twice is a no-op
    _, fills = book.submit_market(SELL, 1)
    assert list(fills) == []
    book.assert_invariants()


def test_queue_priority_preserved_across_mid_queue_cancellation() -> None:
    book = make_book()
    first, _ = book.submit_limit(BUY, 100, 2)
    second, _ = book.submit_limit(BUY, 100, 2)
    third, _ = book.submit_limit(BUY, 100, 2)
    fourth, _ = book.submit_limit(BUY, 100, 2)

    assert book.cancel(second) is True
    assert book.level_qty(BUY, 100) == 6

    _, fills = book.submit_market(SELL, 5)

    # first, then third (skipping the cancelled order), then part of fourth.
    assert fills_as_tuples(fills) == [(first, 100, 2), (third, 100, 2), (fourth, 100, 1)]
    assert book.remaining(fourth) == 1
    book.assert_invariants()


def test_empty_book() -> None:
    book = make_book()
    assert book.best_bid is None and book.best_ask is None
    assert book.mid() is None and book.spread() is None and book.microprice() is None
    assert book.depth(BUY, 3) == [] and book.depth(SELL, 3) == []
    assert book.top() == (None, 0, None, 0)
    assert len(book) == 0

    oid, fills = book.submit_market(BUY, 5)
    assert list(fills) == []
    submitted, cancelled = book.events
    assert isinstance(submitted, OrderSubmitted) and submitted.order_type == OrderType.MARKET
    assert isinstance(cancelled, OrderCancelled)
    assert (cancelled.order_id, cancelled.qty) == (oid, 5)
    assert cancelled.reason == CancelReason.UNFILLED_MARKET
    assert book.cancel(12345) is False
    book.assert_invariants()


def test_one_sided_book() -> None:
    book = make_book()
    bid, _ = book.submit_limit(BUY, 99, 4)
    assert book.best_bid == 99 and book.best_ask is None
    assert book.mid() is None and book.spread() is None and book.microprice() is None

    # A market buy has nothing to hit; a market sell larger than the book empties it.
    _, fills = book.submit_market(BUY, 3)
    assert list(fills) == []
    _, fills = book.submit_market(SELL, 10)
    assert fills_as_tuples(fills) == [(bid, 99, 4)]
    assert book.best_bid is None
    assert book.events[-1].qty == 6  # unfilled remainder of the market order
    book.assert_invariants()


def test_crossed_book_assertion_never_fires_and_does_detect() -> None:
    book = make_book()
    # Aggressive limits on both sides, repeatedly: the engine must match, not cross.
    for i in range(50):
        book.submit_limit(BUY, 100 + (i % 7), 1 + i % 3)
        book.submit_limit(SELL, 100 + ((i * 3) % 7), 1 + i % 2)
        book.assert_invariants()
    bid, ask = book.best_bid, book.best_ask
    assert bid is None or ask is None or bid < ask

    # The assertion itself works: corrupt the book by hand and it must raise.
    broken = OrderBook()
    broken.submit_limit(BUY, 100, 1)
    broken.submit_limit(SELL, 105, 1)
    broken._bid_prices.append(106)  # noqa: SLF001 - deliberately corrupting internals
    with pytest.raises(CrossedBookError):
        broken.assert_not_crossed()


# ------------------------------------------------------------------- further coverage


def test_price_priority_beats_time_priority() -> None:
    book = make_book()
    early_worse, _ = book.submit_limit(BUY, 99, 5)
    late_better, _ = book.submit_limit(BUY, 100, 5)
    _, fills = book.submit_market(SELL, 7)
    assert fills_as_tuples(fills) == [(late_better, 100, 5), (early_worse, 99, 2)]


def test_fills_execute_at_resting_price() -> None:
    book = make_book()
    ask, _ = book.submit_limit(SELL, 100, 2)
    _, fills = book.submit_limit(BUY, 105, 2)
    (fill,) = fills
    assert isinstance(fill, Fill)
    assert (fill.resting_id, fill.price, fill.qty, fill.aggressor_side) == (ask, 100, 2, BUY)
    assert book.best_bid is None and book.best_ask is None  # nothing rests


def test_limit_order_does_not_trade_through_its_limit() -> None:
    book = make_book()
    book.submit_limit(SELL, 101, 1)
    book.submit_limit(SELL, 103, 1)
    bid, fills = book.submit_limit(BUY, 102, 5)
    assert [f.price for f in fills] == [101]
    assert book.remaining(bid) == 4
    assert (book.best_bid, book.best_ask) == (102, 103)


def test_mid_spread_and_microprice() -> None:
    book = make_book()
    book.submit_limit(BUY, 100, 30)
    book.submit_limit(SELL, 102, 10)
    assert book.mid() == 101.0
    assert book.spread() == 2
    # Heavier bid pulls the microprice toward the ask.
    assert book.microprice() == pytest.approx((100 * 10 + 102 * 30) / 40)
    assert book.microprice() > book.mid()
    assert book.top() == (100, 30, 102, 10)


def test_depth_profile_is_best_first_and_truncated() -> None:
    book = make_book()
    for price, qty in ((100, 1), (98, 2), (99, 3), (97, 4)):
        book.submit_limit(BUY, price, qty)
    for price, qty in ((103, 5), (101, 6), (102, 7)):
        book.submit_limit(SELL, price, qty)
    book.submit_limit(BUY, 99, 10)  # aggregates into the existing level

    assert book.depth(BUY, 3) == [(100, 1), (99, 13), (98, 2)]
    assert book.depth(SELL, 2) == [(101, 6), (102, 7)]
    assert book.depth(SELL, 10) == [(101, 6), (102, 7), (103, 5)]
    assert book.depth(BUY, 0) == []


def test_cancel_best_and_interior_levels() -> None:
    book = make_book()
    low, _ = book.submit_limit(BUY, 98, 1)
    mid, _ = book.submit_limit(BUY, 99, 1)
    high, _ = book.submit_limit(BUY, 100, 1)
    book.cancel(mid)  # interior level
    assert book.depth(BUY, 5) == [(100, 1), (98, 1)]
    book.cancel(high)  # best level
    assert book.best_bid == 98
    book.cancel(low)
    assert book.best_bid is None
    book.assert_invariants()


def test_cancel_front_of_queue_then_more_tombstones() -> None:
    book = make_book()
    ids = [book.submit_limit(SELL, 101, 1)[0] for _ in range(5)]
    book.cancel(ids[1])
    book.cancel(ids[0])  # front goes, and the tombstone behind it is cleared with it
    _, fills = book.submit_market(BUY, 2)
    assert [f.resting_id for f in fills] == [ids[2], ids[3]]
    book.assert_invariants()


def test_level_compaction_keeps_order() -> None:
    book = make_book()
    ids = [book.submit_limit(BUY, 100, 1)[0] for _ in range(200)]
    keep = set(ids[::40]) | {ids[0]}
    for oid in ids:
        if oid not in keep:
            book.cancel(oid)
    book.assert_invariants()
    assert len(book._bids[100].queue) < 60  # noqa: SLF001 - tombstones were compacted
    _, fills = book.submit_market(SELL, len(keep))
    assert [f.resting_id for f in fills] == sorted(keep)


def test_top_excluding_own_orders() -> None:
    book = make_book()
    own_bid, _ = book.submit_limit(BUY, 100, 2, owner=1)
    book.submit_limit(BUY, 98, 5)
    own_ask, _ = book.submit_limit(SELL, 102, 3, owner=1)
    book.submit_limit(SELL, 102, 4)

    assert book.top() == (100, 2, 102, 7)
    # Own bid is alone at the best level, so the view falls back to the next level.
    # Own ask shares its level, so only its quantity is removed.
    assert book.top_excluding(own_bid, own_ask) == (98, 5, 102, 4)
    assert book.top_excluding(None, None) == book.top()
    # Passing ids on the wrong side changes nothing.
    assert book.top_excluding(own_ask, own_bid) == book.top()


def test_top_excluding_when_own_order_is_the_whole_side() -> None:
    book = make_book()
    own_bid, _ = book.submit_limit(BUY, 100, 2, owner=1)
    assert book.top_excluding(own_bid, None) == (None, 0, None, 0)


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"side": BUY, "price": 100.0, "qty": 1}, TypeError),
        ({"side": BUY, "price": 100, "qty": 1.5}, TypeError),
        ({"side": BUY, "price": 100, "qty": 0}, ValueError),
        ({"side": BUY, "price": 100, "qty": -3}, ValueError),
        ({"side": 0, "price": 100, "qty": 1}, ValueError),
    ],
)
def test_invalid_limit_orders_are_rejected(kwargs, error) -> None:
    book = make_book()
    with pytest.raises(error):
        book.submit_limit(**kwargs)
    assert book.n_events == 0


def test_invalid_market_orders_are_rejected() -> None:
    book = make_book()
    with pytest.raises(ValueError):
        book.submit_market(BUY, 0)
    with pytest.raises(TypeError):
        book.submit_market(BUY, 2.0)
    with pytest.raises(ValueError):
        book.submit_market(2, 1)


# ---------------------------------------------------------------------------- event log


def test_event_log_records_everything_in_order() -> None:
    book = make_book()
    ask, _ = book.submit_limit(SELL, 101, 3, owner=7, ts=1)
    bid, _ = book.submit_limit(BUY, 99, 2, owner=8, ts=2)
    mkt, _ = book.submit_market(BUY, 5, owner=9, ts=3)
    book.cancel(bid, ts=4)

    events = book.events
    assert [type(e).__name__ for e in events] == [
        "OrderSubmitted",
        "OrderSubmitted",
        "OrderSubmitted",
        "Fill",
        "OrderCancelled",
        "OrderCancelled",
    ]
    assert [e.seq for e in events] == list(range(6))
    assert [e.ts for e in events] == [1, 2, 3, 3, 3, 4]
    fill = events[3]
    assert isinstance(fill, Fill)
    assert (fill.resting_id, fill.aggressor_id) == (ask, mkt)
    assert (fill.resting_owner, fill.aggressor_owner) == (7, 9)
    assert events[4].reason == CancelReason.UNFILLED_MARKET and events[4].qty == 2
    assert events[5].reason == CancelReason.REQUESTED and events[5].order_id == bid


def test_event_log_is_immutable() -> None:
    book = make_book()
    book.submit_limit(BUY, 100, 1)
    events = book.events
    assert isinstance(events, tuple)
    with pytest.raises(AttributeError):
        events[0].qty = 99  # type: ignore[misc]
    with pytest.raises(TypeError):
        events[0] = None  # type: ignore[index]
    book.submit_limit(BUY, 101, 1)
    assert len(events) == 1  # the earlier view is a copy, not a live window
    assert book.n_events == 2
    assert book.events_since(1) == book.events[1:]


def test_replay_reconstructs_book_at_each_timestamp() -> None:
    book = make_book()
    snapshots = {}
    script = [
        ("limit", BUY, 100, 5),
        ("limit", SELL, 103, 4),
        ("limit", BUY, 101, 2),
        ("market", SELL, 3),
        ("limit", SELL, 100, 6),  # crosses, rests the remainder
        ("cancel", 1),
        ("market", BUY, 50),  # exhausts the ask side
        ("limit", BUY, 99, 1),
    ]
    for ts, action in enumerate(script):
        if action[0] == "limit":
            book.submit_limit(action[1], action[2], action[3], ts=ts)
        elif action[0] == "market":
            book.submit_market(action[1], action[2], ts=ts)
        else:
            book.cancel(action[1], ts=ts)
        snapshots[ts] = book.snapshot()

    events = book.events
    for ts, expected in snapshots.items():
        rebuilt = replay(events, up_to_ts=ts, check_invariants=True)
        assert rebuilt.snapshot() == expected
        # The rebuilt book regenerates exactly the prefix of the log it was given.
        assert rebuilt.events == tuple(e for e in events if e.ts <= ts)

    assert replay(events, up_to_seq=0).snapshot() == snapshots[0]
    assert replay(events).snapshot() == book.snapshot()
    assert replay(events, up_to_ts=-1).snapshot() == {"bids": [], "asks": []}


def test_replay_rejects_an_incomplete_log() -> None:
    book = make_book()
    book.submit_limit(BUY, 100, 1)
    book.submit_limit(BUY, 101, 1)
    with pytest.raises(ValueError):
        replay(book.events[1:])
