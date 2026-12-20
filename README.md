# Varden Clearing

A coding-agent task set at a fictional exchange. During a failover, the clearing service lost a price correction, published an execution twice, and ran out of memory while restoring the morning tape.

Your job is to recover the feed and implement a periodic auction. A corrected auction can change which stop orders fire, so the book, settlement totals, and outgoing trade corrections must agree after every restart.

## Start here

Read the [task brief](instruction.md). Use Python 3.12 and the standard library. Run the nine public tests from the repository root with these commands.

```sh
cd app
python -m unittest discover -s tests -v
```

The starter is intentionally incomplete. Expect test failures until you implement [the recovery service](app/matching/service.py) and [the auction](app/matching/auction.py). The matching engine and command-line adapter are supplied.

| Specification | What it covers |
| --- | --- |
| [Recovery protocol](app/PROTOCOL.md) | Out-of-order records, corrections, retries, settlement, crash recovery, and resource limits |
| [Auction rules](app/AUCTION.md) | Uniform pricing, bilateral credit, minimum fills, and allocation priority |
| [Exchange rulebook](app/RULEBOOK.md) | Continuous matching, icebergs, stops, modifications, and self-trade prevention |

## Evaluation

Submit the complete `app/` directory. A separate evaluator checks full sessions through the command-line interface, including concurrent requests and restarts. The public tests illustrate the contract. The hidden sessions and reference solution are kept private.
