# Varden • recover the clearing feed after a failover

During a switchover the reconciliation service rolled back a corrected price, published the same execution twice and then ran out of memory restoring the morning archive. Repair the service in app/matching/service.py and implement the periodic call auction in app/matching/auction.py. The clearing desk has observed that a greedy pairing can strand volume when members have limited bilateral credit or minimum fill instructions. You can add modules. The matching engine and process adapter are supplied. The grader uses its original adapter and engine.

Follow PROTOCOL.md and AUCTION.md. Preserve the full order matching behavior in RULEBOOK.md. The accounting system consumes your outbox in sequence and deduplicates by offset. Your job is to commit a coherent book, settlement totals, durable outbox and retry result even when processes die or overlap.

Use Python 3.12 and the standard library only. Run python -m unittest discover -s tests -v from app/. The examples cover part of the contract. The hidden evaluator checks outcomes through the same process boundary. It compares every reply, checks the stream under concurrent writes and restarts, and enforces the published resource budget. You may choose your storage design. Only app/ is submitted.
