# Varden Exchange: Matching Rulebook

Release 2.0. Varden Exchange is a single-instrument electronic order book. This rulebook is the
authoritative description of how the matching engine must behave.

## 1. Conventions

- Prices are integer ticks. Quantities are positive integers.
- Order ids are unique across a log. A MODIFY keeps the order's id.
- Input is an event log, one JSON object per line, processed strictly in order.

| Field | Meaning |
| --- | --- |
| `op` | `NEW`, `CANCEL` or `MODIFY` |
| `id` | order id |
| `trader` | trader id (NEW only) |
| `side` | `BUY` or `SELL` (NEW only) |
| `type` | `LIMIT`, `MARKET`, `IOC`, `ICEBERG` or `STOP` (NEW only) |
| `price` | limit price (LIMIT, IOC, ICEBERG) or new price (MODIFY) |
| `qty` | quantity (NEW) or new remaining quantity (MODIFY) |
| `peak` | displayed slice size (ICEBERG only) |
| `stop` | stop price (STOP only) |

## 2. Book and priority

- Resting orders are ranked by price, then by time priority. An order receives time priority when it is placed in the book.
- An incoming BUY matches resting SELLs priced at or below its limit, lowest price first, then earliest time priority. An incoming SELL matches resting BUYs priced at or above its limit, highest price first, then earliest time priority.
- Every trade executes at the resting order's price and records the price, the quantity, the incoming (aggressor) order id and the resting order id.

## 3. Release 1 order handling

- LIMIT: buys or sells up to `qty` at `price` or better. Any unfilled remainder rests in the book.
- MARKET: no price. Matches against the opposite side until filled or until the opposite side is empty. Any unfilled remainder is cancelled.
- CANCEL: removes a resting order. If the id is not resting, nothing happens.

## 4. Release 2 additions

### 4.1 IOC

Like LIMIT, but any unfilled remainder is cancelled instead of resting.

### 4.2 ICEBERG

A limit order with a total `qty` and a `peak`. On entry it matches with its full quantity exactly like a LIMIT. Any remainder rests as a displayed slice of min(peak, remaining) plus a hidden reserve holding the rest. Only the displayed slice can trade.

When a displayed slice is fully executed and the reserve is above zero, a new slice of min(peak, reserve) is displayed immediately. The new slice keeps the order's existing time priority, so it stays in the same place in the queue, and an aggressor that is still matching continues against it.

MODIFY does not apply to iceberg orders. CANCEL removes the whole order, reserve included.

### 4.3 STOP

A stop-market order with a `stop` price and no limit price. A pending stop never rests in the book and is invisible to other orders. CANCEL removes a pending stop.

A BUY stop is triggered when any trade printed during an event is at a price at or above its stop price. A SELL stop is triggered when any trade printed during an event is at a price at or below its stop price. Only trades printed after the stop was submitted count.

A triggered stop executes as a MARKET order with the stop's trader, side and qty. Its trades carry the stop's id as the aggressor. Stops triggered by the same event execute one at a time, in order of original submission. Newly triggered stops are merged into the waiting queue, and the waiting queue always executes in order of original submission, earliest first, regardless of when each stop was triggered. The trades printed while one triggered stop executes are evaluated by the same trigger rule, exactly as if that execution were an event, and can trigger further pending stops. All triggered stops are fully processed before the next event in the log.

### 4.4 MODIFY

Applies only to a resting LIMIT order. For any other id (filled, cancelled, unknown, ICEBERG, STOP) nothing happens. `price` is the new price and `qty` the new remaining quantity.

- Same price, same qty: nothing happens.
- Same price, lower qty: the qty is reduced in place and the order keeps its time priority.
- Same price, higher qty: the order loses time priority and moves to the back of the queue at its price with the new qty.
- Price changed: the order loses time priority. It is removed and re-entered as a new LIMIT order with the same id, trader and side and the new price and qty. If the new price crosses the opposite side it executes as an aggressor, and its trades can trigger stops.

### 4.5 Self-trade prevention

Applies whenever an incoming order is about to match a resting order from the same trader. Incoming orders include MARKET, IOC and ICEBERG orders, triggered stops, and orders re-entered by MODIFY. Varden Exchange runs one mode:

Cancel Both. The resting order is cancelled in full, including any iceberg reserve, and the incoming order's remaining quantity is cancelled. Trades the incoming order already printed stand, and nothing of the incoming order rests in the book.

## 5. Event processing

1. Apply the event (sections 3 and 4).
2. Evaluate pending stops against the trades that event printed (section 4.3) and process every triggered stop.
3. Move to the next event.
