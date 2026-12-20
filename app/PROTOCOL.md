# Recovery protocol 2.1

One state directory represents one instrument and one trading day. Each invocation is a fresh process. Two gateway workers may share the same directory. State starts empty. Only that directory survives as writable storage. Input files are read-only and disappear after the call. There is no network or resident daemon. The shipped adapter calls `matching.service.handle(state, request, archive, staged)`. Return a JSON-compatible object. Use the adapter unchanged.

Run `python -m matching STATE_DIR REQUEST.json [ARCHIVE.jsonl]`. The state directory exists. The request is one UTF-8 JSON object. The optional archive is a one-pass iterator of engine events, supplied only with an import. The CLI prints one JSON object. Arrays are ordered, object key order is immaterial. Use exact integers.

## Requests and version fencing

A read is `{"op":"read","limit":25}`. It returns the current snapshot plus the oldest outstanding outbox entries, up to limit (1 to 256). A read never acknowledges anything or changes the version.

There are two writes.

- `{"op":"import","key":"opening","base":0}` loads the already settled morning tape from a JSONL file. Only valid on a new day as the first write. Each line is a native event accepted by Engine.process. Opening archives contain no CROSS events. Treat line i as ORDER slot i, starting at 1. Apply the matching rules including stops. Set both through and sealed to the line count, include all printed fills in settled totals and carry the full live matching state forward. Historical trades have already been sent to clearing. The outbox stays empty. Some days start without an import.
- `{"op":"post","key":"p17","base":3,"ack":6,"seal":100,"records":[...]}` delivers a batch, optionally advancing the acknowledgement and settlement boundary. All fields are present. Empty batches are valid. Every accepted write increments version exactly once, even when it only repeats records.

First check the request key. On any retry of a committed key return the **original full write reply**, even after other commits or acknowledgements. Do not republish, advance version or change the current state. A committed key is only reused for an identical request. Retain receipts for the day. If the key is new and base differs from current version, return exactly `{"error":"conflict","version":CURRENT}`. A rejected attempt has no effects and does not reserve the key. A caller can retry a rejected key with an updated base. Other fields need only be valid at the specified base.

Otherwise atomically commit. Concurrent calls must be explainable by one serial order respecting completed operations. Two distinct fresh keys at the same base cannot both commit. Identical concurrent writes get the same success. The version test and key lookup must still hold under races. Reads must never expose partial state.

## Input records

Sequence numbers are positive integers. Journal positions and request versions are unrelated. Records can be reordered or duplicated within and across deliveries. A repeated seq always has the same contents. A gap may stay open. through is the largest N with every slot 1 through N received. held lists distinct received seqs above through, ascending. Nothing past the first gap acts on the book. A contiguous record counts toward through even when inactive or stale.

| Kind | Example | Meaning |
|---|---|---|
| ORDER | `{"seq":1,"kind":"ORDER","event":{"op":"NEW","id":"A","trader":"X","type":"LIMIT","side":"SELL","price":100,"qty":5}}` | An engine event, including CANCEL or MODIFY |
| AMEND | `{"seq":2,"kind":"AMEND","target":1,"event":{"op":"NEW","id":"A","trader":"X","type":"LIMIT","side":"SELL","price":99,"qty":5}}` | Replace the entire event at the targeted ORDER's original slot |
| RETRACT | `{"seq":3,"kind":"RETRACT","target":2}` | Suppress an earlier record of any kind, including a retraction |

Targets are smaller positive sequence numbers. AMEND always targets an ORDER. All versions of an event keep op and id. NEW ids are unique across original slots. CANCEL and MODIFY may refer to resting orders from earlier settled slots.

### Finality

A correction's root is the original ORDER reached by following target links. Classify each AMEND or RETRACT exactly once, **when its seq first becomes contiguous**. If its root is at or below the **previously committed** sealed boundary, the correction is permanently stale. It does nothing, even when an intervening target is above the boundary. Include its seq once in the write reply's stale list. Duplicates never generate another stale notice. A new ORDER whose event cancels or modifies an older resting order is ordinary matching activity, never a stale correction.

A post advances sealed to its seal field **after** resolving this delivery, including corrections to slots about to be sealed. Inputs guarantee previous sealed <= seal <= new through. Existing effective corrections remain in force as their root settles, even if their own sequence exceeds seal. Settlement freezes the effective history through that slot. It does not remove resting liquidity, reset queue priority or cancel pending stops.

### Effective history and prints

Ignore held and stale corrections. A record is active unless targeted by at least one active retraction. Retracting one of two suppressions leaves the other in force. A suppressed ORDER stays absent even with an active amendment. An ORDER event may also be a CROSS as defined in AUCTION.md. Its prints, including stop cascades, use the same slot, settlement and outbox rules. Each active ORDER uses its latest active amendment by seq, falling back to its original event. Apply effective orders in original slot order. A cancelled or filled id may make later events no-ops.

A fill has fields slot, part, price, qty, aggressor and resting. The key is the numeric pair (slot, part). Part starts at 1 within each effective ORDER, in print order, including every iceberg slice and every triggered stop in the cascade. All those prints belong to the slot that initiated processing. The stop id is still the aggressor when a stop trades.

## Clearing and settlement

Compare the complete corrected ledger immediately before the batch with the ledger immediately after it. Append BUST for each removed or changed fill in **descending** old key order, then ADD for each new or changed fill in **ascending** new key order. Include old values for BUST and new values for ADD. A changed key appears in both lists if its values change in place. Identical fills at distinct keys remain distinct. Ignore intermediate changes that cancel within one batch. Moving a slot into settlement by itself causes no outbox delta.

Each entry has exactly this shape

```json
{"offset":1,"action":"ADD","slot":2,"part":1,"price":100,"qty":5,"aggressor":"B","resting":"A"}
```

Offsets start at 1, increase by one per entry and never reset, even after a complete drain. tail is the largest offset ever allocated. A post acknowledges through max(previous acked, request ack), inclusive. Inputs guarantee 0 <= ack <= previous tail. Reads return entries with offset > acked in ascending order from acked + 1. Repeated reads can redeliver the same offset. Exactly once means one logical committed change per offset. Delivery over the wire may repeat.

settled includes exactly the corrected fills whose original triggering slot is at or below sealed. count counts prints, qty sums quantities and notional sums price times quantity in ticks. This includes import prints. An acknowledgement has no effect on settlement.

## Reply shape

Every accepted write returns the following snapshot plus stale (the sorted seqs newly classified stale in this commit). No entries on writes. A read returns the same snapshot with entries **instead of** stale. This is the complete initial read response

```json
{"version":0,"through":0,"sealed":0,"held":[],"acked":0,"tail":0,"settled":{"count":0,"qty":0,"notional":0},"book":{"bids":[],"asks":[]},"pending_stops":[],"entries":[]}
```

book and pending_stops follow Engine.snapshot() exactly. That public snapshot omits private matching state. Inspect the engine for details.

## Failure model and service budget

Call `staged()` once on each new successful write, after preparing its complete update and immediately before making it committed. Do not call it for a read, conflict or retry. The adapter may end the process at this barrier. The last committed state must still be readable. The process may also die earlier during work, or immediately after commit before the response reaches the caller. A lost reply is retried with the same key. No power loss, durable media corruption or distributed filesystem. The adapter supports --cut before and --cut after for local testing, both with exit status 86. The after cut occurs after handle returns. Never depend on test flags or process identifiers.

- Import up to 2,000,000 streamed events. Budget 120 seconds per import including parsing. No overlapping calls during import. Subsequent reads, posts and retries must complete in 5 seconds each including process startup on a typical developer machine. Live calls cannot re-read the archive. A retried import may be handled without consuming the iterator.
- Limit 256 MiB peak resident memory per worker. At most 32 MiB of regular files in the state directory after each completed call, including auxiliary files. The fixture and source code are excluded. No persistent data elsewhere.
- Tests use at most 256 writes per day, 4,096 records per post, 4,096 distinct unsealed records including held messages after each commit, 512 resting orders plus pending stops at any point, 4,096 fills in the revisable suffix after each commit, and 8,192 unacknowledged entries. Total serialized write receipts for the day fit within 8 MiB. Identifiers are short strings. All payloads are valid. Two calls can overlap. No timing advantage is needed to win a race.

Hidden scoring uses complete sessions. Half the reward is mean session success across categories and half is the fraction of all sessions correct. A full solve requires every session, including restoration, contention and restarts. Receipt formatting, code style and choice of storage earn no extra credit.
