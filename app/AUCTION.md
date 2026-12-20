# Varden periodic cross

At fixed times a separate pool of auction-only orders trades at one uniform price. A clearing member must not trade with itself. Some member pairs have limited credit. Pairing the first compatible orders can leave executable volume on the table.

An ORDER slot may contain this event

```json
{"op":"CROSS","id":"batch-7","reference":100,
 "orders":[
   {"id":"b1","member":"A","side":"BUY","price":102,"qty":2},
   {"id":"b2","member":"B","side":"BUY","price":102,"qty":2},
   {"id":"s1","member":"C","side":"SELL","price":99,"qty":2},
   {"id":"s2","member":"B","side":"SELL","price":99,"qty":2}],
 "limits":[{"buyer":"A","seller":"C","qty":1}]}
```

Implement `matching.auction.uncross(event)`. Return a list of `matching.engine.Trade` objects. The supplied Engine runs it for each CROSS and evaluates pending stops against the resulting prints after the auction, exactly as for any single event. The auction itself consumes only the orders embedded in its event. Unmatched auction quantities expire. No auction order enters the continuous book. A later AMEND to a CROSS replaces that entire event, keeping its op and id. Credit resets on each cross. No two auctions share an order id and the journal never directly modifies individual auction orders.

## Minimum fills

Some participants will trade a block only if their total execution reaches a minimum size. Either side may include an optional integer `min_fill` between 1 and qty inclusive, defaulting to 1. For each order the **total** filled must be zero or at least min_fill. Several counterparties can contribute to that total. A single match may be smaller than min_fill. Setting min_fill equal to qty makes an order all-or-none. A partial execution above the minimum is valid.

Apply this rule when computing achievable volume at every candidate price and throughout allocation. A minimum never guarantees a fill. Raw imbalance still counts each price-eligible order's entire submitted quantity, including orders that cannot meet their minimum. Priority applies only among maximum-volume allocations.

For example, at one price three buys request 5, 4 and 4 units, all all-or-none, in that order. A single unrelated seller offers 8 units without a minimum, and credit is unrestricted. Skip the first buy and fill the last two for 8. With a single buy of 10 requiring at least 6, two unrelated sellers of 3 and 4 units together fill 7.

## Uniform price

Consider exactly the distinct submitted limit prices plus reference. At price p eligible bids have price >= p, and eligible asks have price <= p. Each order can split into positive integer fills totaling at most its qty. A buyer and seller with the same member cannot trade under any circumstances. For different members a limits entry caps the **total** quantity traded from that buyer member to that seller member across all their orders in this cross. Caps are directional, nonnegative and unique per ordered member pair. A missing pair is unrestricted.

For each price, achievable volume is the maximum total quantity matched under all of those constraints, counting each match once. Choose a price by the following priorities, in order.

1. Highest achievable volume.
2. Smallest absolute imbalance between the **raw** eligible bid and ask quantities, before applying restrictions.
3. Smallest absolute distance to reference.
4. Lower price.

If no volume is possible, emit no trades.

## Allocation at the chosen price

Rank eligible buys by descending bid price, breaking ties by original position in orders. Rank eligible sells by ascending ask price, then original position. Quantities are divisible into integer units. Among allocations achieving maximum volume use these priorities in strict sequence.

1. Lexicographically maximize the vector of executed quantities for individual buy orders in buy rank order. Maximize the first quantity, then the second while preserving the first, and so on.
2. Keeping those buy totals fixed, lexicographically maximize the analogous vector of executed quantities for individual sell orders.
3. Keeping both vectors fixed, lexicographically maximize the matrix of quantities per order pair flattened row by row in buy rank order, with columns in sell rank order.

Emit exactly one trade per positive cell, in that row-major order. Trade.price is the clearing price, qty is that cell's quantity, aggressor is the buy order id and resting is the sell order id. Use the individual ids, never member names.

The example clears four units at 100. b1 takes two from s2, b2 takes two from s1. Allocating even one unit from s1 to b1 would prevent full execution.

## Limits

A cross with any min_fill greater than 1 has at most 100 orders, at most 20 orders with such a minimum, and at most 12 distinct submitted prices. At most one such cross can be active in a revisable suffix or newly processed in one call. All twenty minimums may apply at the same price.

In general a cross has at most 2,000 orders, 20 members, 40 distinct submitted prices, and quantities up to 1,000,000 per order. Members may appear on both sides. The number of prints, storage, session and latency limits in PROTOCOL.md still apply. At most one auction exceeding 100 orders can be active in a revisable suffix or newly processed in a call. Large auctions also occur with many orders from the same members. No external solver is installed. A post can also backfill multiple small auctions after a disconnect. The same live latency budget applies to such a batch.
