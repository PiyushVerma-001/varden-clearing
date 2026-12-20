"""Deployed Varden engine for offline replay. Its public contract is process + snapshot."""
from __future__ import annotations
from dataclasses import dataclass

BUY, SELL = "BUY", "SELL"


@dataclass
class Order:
    id: str
    trader: str
    side: str
    kind: str  # LIMIT or ICEBERG (only these rest)
    price: int
    display: int
    reserve: int = 0
    peak: int | None = None


@dataclass
class Stop:
    id: str
    trader: str
    side: str
    stop: int
    qty: int
    seq: int


@dataclass(frozen=True)
class Trade:
    price: int
    qty: int
    aggressor: str
    resting: str


class UnsupportedEvent(ValueError):
    pass


class Engine:
    def __init__(self) -> None:
        self.book: dict[str, dict[int, list[Order]]] = {BUY: {}, SELL: {}}
        self.index: dict[str, Order] = {}
        self.stops: dict[str, Stop] = {}  # insertion order = submission order
        self.trades: list[Trade] = []
        self._stop_seq = 0

    # ---- book plumbing -------------------------------------------------------------

    def _rest(self, o: Order) -> None:
        self.book[o.side].setdefault(o.price, []).append(o)
        self.index[o.id] = o

    def _remove(self, o: Order) -> None:
        level = self.book[o.side][o.price]
        level.remove(o)
        if not level:
            del self.book[o.side][o.price]
        del self.index[o.id]

    # ---- matching ------------------------------------------------------------------

    def _match(self, aggressor: str, trader: str, side: str, limit: int | None, qty: int) -> int:
        """Match an incoming order. Returns the qty left to rest (0 if filled or cancelled)."""
        opp = self.book[SELL if side == BUY else BUY]
        while qty > 0 and opp:
            px = min(opp) if side == BUY else max(opp)
            if limit is not None and ((side == BUY and px > limit) or (side == SELL and px < limit)):
                break
            level = opp[px]
            r = level[0]
            if r.trader == trader:
                self._remove(r)
                return 0
            q = min(qty, r.display)
            self.trades.append(Trade(px, q, aggressor, r.id))
            qty -= q
            r.display -= q
            if r.display > 0:
                continue
            if r.reserve > 0:
                new = min(r.peak, r.reserve)
                r.reserve -= new
                r.display = new
            else:
                self._remove(r)
        return qty

    # ---- events --------------------------------------------------------------------

    def process(self, ev: dict) -> None:
        start = len(self.trades)
        op = ev.get("op")
        if op == "CROSS":
            from .auction import uncross
            self.trades.extend(uncross(ev))
        elif op == "NEW":
            self._new(ev)
        elif op == "CANCEL":
            self._cancel(ev["id"])
        elif op == "MODIFY":
            self._modify(ev)
        else:
            raise UnsupportedEvent(f"unknown op {op!r}")
        self._run_stops(self.trades[start:])

    def _new(self, ev: dict) -> None:
        kind, oid, trader, side, qty = ev["type"], ev["id"], ev["trader"], ev["side"], ev["qty"]
        if kind == "STOP":
            self._stop_seq += 1
            self.stops[oid] = Stop(oid, trader, side, ev["stop"], qty, self._stop_seq)
            return
        if kind not in ("LIMIT", "IOC", "MARKET", "ICEBERG"):
            raise UnsupportedEvent(f"unknown order type {kind!r}")
        limit = None if kind == "MARKET" else ev["price"]
        rem = self._match(oid, trader, side, limit, qty)
        if rem == 0 or kind in ("IOC", "MARKET"):
            return
        if kind == "LIMIT":
            self._rest(Order(oid, trader, side, "LIMIT", limit, rem))
        else:
            peak = ev["peak"]
            shown = min(peak, rem)
            self._rest(Order(oid, trader, side, "ICEBERG", limit, shown, rem - shown, peak))

    def _cancel(self, oid: str) -> None:
        if oid in self.index:
            self._remove(self.index[oid])
        elif oid in self.stops:
            del self.stops[oid]

    def _modify(self, ev: dict) -> None:
        o = self.index.get(ev["id"])
        if o is None or o.kind != "LIMIT":
            return
        price, qty = ev["price"], ev["qty"]
        if price == o.price:
            if qty == o.display:
                return
            if qty < o.display:
                o.display = qty
                return
        self._remove(o)
        rem = self._match(o.id, o.trader, o.side, price, qty)
        if rem > 0:
            self._rest(Order(o.id, o.trader, o.side, "LIMIT", price, rem))

    # ---- stops ---------------------------------------------------------------------

    def _triggered(self, trades: list[Trade]) -> list[Stop]:
        if not trades or not self.stops:
            return []
        prices = [t.price for t in trades]
        hi, lo = max(prices), min(prices)
        hit = [s for s in self.stops.values()
               if (s.side == BUY and hi >= s.stop) or (s.side == SELL and lo <= s.stop)]
        for s in hit:
            del self.stops[s.id]
        return hit  # already in submission order

    def _run_stops(self, trades: list[Trade]) -> None:
        queue = self._triggered(trades)
        while queue:
            s = queue.pop(0)
            start = len(self.trades)
            self._match(s.id, s.trader, s.side, None, s.qty)
            queue.extend(self._triggered(self.trades[start:]))
            queue.sort(key=lambda x: x.seq)

    # ---- output --------------------------------------------------------------------

    def snapshot(self) -> dict:
        def side(s: str, best_first) -> list[dict]:
            return [{"price": p, "orders": [{"id": o.id, "display": o.display, "hidden": o.reserve}
                                            for o in self.book[s][p]]}
                    for p in sorted(self.book[s], key=best_first)]

        return {
            "trades": [{"price": t.price, "qty": t.qty, "aggressor": t.aggressor, "resting": t.resting}
                       for t in self.trades],
            "book": {"bids": side(BUY, lambda p: -p), "asks": side(SELL, lambda p: p)},
            "pending_stops": list(self.stops),
        }

