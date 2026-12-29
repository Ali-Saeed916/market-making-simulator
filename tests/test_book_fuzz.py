"""Randomised differential test: the engine against a deliberately naive reference.

The reference keeps one flat list of resting orders and re-sorts it for every match,
which is slow but too simple to get wrong. Any divergence in fills, cancellations or
resulting book state is a bug in the real engine.
"""

from __future__ import annotations

import numpy as np
import pytest

from mmsim.book import OrderBook, Side, replay


class ReferenceBook:
    def __init__(self) -> None:
        self.resting: list[dict[str, int]] = []
        self.next_id = 1
        self.arrival = 0

    def _candidates(self, side: int) -> list[dict[str, int]]:
        opposite = [o for o in self.resting if o["side"] == -side]
        # Best price first (lowest ask for a buyer, highest bid for a seller), then oldest.
        return sorted(opposite, key=lambda o: (o["price"] * side, o["arrival"]))

    def _match(self, side: int, qty: int, limit: int | None) -> tuple[list[tuple[int, int, int]], int]:
        fills = []
        for order in self._candidates(side):
            if qty == 0:
                break
            if limit is not None and (order["price"] - limit) * side > 0:
                break
            traded = min(qty, order["remaining"])
            order["remaining"] -= traded
            qty -= traded
            fills.append((order["id"], order["price"], traded))
        self.resting = [o for o in self.resting if o["remaining"] > 0]
        return fills, qty

    def limit(self, side: int, price: int, qty: int) -> tuple[int, list[tuple[int, int, int]]]:
        oid = self.next_id
        self.next_id += 1
        fills, left = self._match(side, qty, price)
        if left:
            self.arrival += 1
            self.resting.append(
                {"id": oid, "side": side, "price": price, "remaining": left, "arrival": self.arrival}
            )
        return oid, fills

    def market(self, side: int, qty: int) -> tuple[int, list[tuple[int, int, int]]]:
        oid = self.next_id
        self.next_id += 1
        fills, _ = self._match(side, qty, None)
        return oid, fills

    def cancel(self, oid: int) -> bool:
        before = len(self.resting)
        self.resting = [o for o in self.resting if o["id"] != oid]
        return len(self.resting) < before

    def snapshot(self) -> dict[str, list[tuple[int, list[tuple[int, int, int]]]]]:
        out: dict[str, list[tuple[int, list[tuple[int, int, int]]]]] = {}
        for name, side in (("bids", 1), ("asks", -1)):
            orders = sorted(
                (o for o in self.resting if o["side"] == side),
                key=lambda o: (-o["price"] * side, o["arrival"]),
            )
            levels: list[tuple[int, list[tuple[int, int, int]]]] = []
            for o in orders:
                if not levels or levels[-1][0] != o["price"]:
                    levels.append((o["price"], []))
                levels[-1][1].append((o["id"], o["remaining"], 0))
            out[name] = levels
        return out


@pytest.mark.parametrize("seed", range(12))
def test_engine_matches_reference_on_random_order_streams(seed: int) -> None:
    rng = np.random.default_rng(seed)
    book = OrderBook(check_invariants=True)
    reference = ReferenceBook()
    issued: list[int] = []
    snapshots: dict[int, dict] = {}
    # Some seeds use a tight price band (deep queues, many crossings), some a wide one.
    band = int(rng.choice([3, 8, 25]))
    n_ops = 1_500

    for ts in range(n_ops):
        roll = rng.random()
        if roll < 0.55:
            side = int(rng.choice([1, -1]))
            price = 1_000 + int(rng.integers(-band, band + 1))
            qty = int(rng.integers(1, 8))
            oid, fills = book.submit_limit(side, price, qty, ts=ts)
            ref_oid, ref_fills = reference.limit(side, price, qty)
            issued.append(oid)
        elif roll < 0.75:
            side = int(rng.choice([1, -1]))
            qty = int(rng.integers(1, 25))
            oid, fills = book.submit_market(side, qty, ts=ts)
            ref_oid, ref_fills = reference.market(side, qty)
        else:
            # Mostly cancel real ids (live or dead); sometimes an id that never existed.
            if issued and rng.random() < 0.95:
                target = issued[int(rng.integers(len(issued)))]
            else:
                target = 10**9 + ts
            assert book.cancel(target, ts=ts) == reference.cancel(target)
            oid = ref_oid = 0
            fills, ref_fills = [], []

        assert oid == ref_oid
        assert [(f.resting_id, f.price, f.qty) for f in fills] == ref_fills
        bid, ask = book.best_bid, book.best_ask
        assert bid is None or ask is None or bid < ask
        if ts % 50 == 0:
            book.assert_invariants()
            assert book.snapshot() == reference.snapshot()
            snapshots[ts] = book.snapshot()

    book.assert_invariants()
    assert book.snapshot() == reference.snapshot()

    # The event log alone reconstructs the book at every sampled timestamp.
    events = book.events
    for ts in list(snapshots)[:: max(1, len(snapshots) // 6)]:
        assert replay(events, up_to_ts=ts).snapshot() == snapshots[ts]
    assert replay(events).events == events


def test_conservation_of_quantity() -> None:
    """Submitted quantity = filled (counted on both sides) + cancelled + resting."""
    rng = np.random.default_rng(99)
    book = OrderBook(check_invariants=True)
    ids: list[int] = []
    for ts in range(3_000):
        roll = rng.random()
        if roll < 0.6:
            oid, _ = book.submit_limit(
                int(rng.choice([1, -1])), 500 + int(rng.integers(-6, 7)), int(rng.integers(1, 6)), ts=ts
            )
            ids.append(oid)
        elif roll < 0.8:
            book.submit_market(int(rng.choice([1, -1])), int(rng.integers(1, 15)), ts=ts)
        elif ids:
            book.cancel(ids[int(rng.integers(len(ids)))], ts=ts)

    submitted = filled = cancelled = 0
    for event in book.events:
        name = type(event).__name__
        if name == "OrderSubmitted":
            submitted += event.qty
        elif name == "Fill":
            filled += event.qty
        else:
            cancelled += event.qty
    resting = sum(qty for side in (Side.BUY, Side.SELL) for _, qty in book.depth(side, 10**6))
    assert submitted == 2 * filled + cancelled + resting
