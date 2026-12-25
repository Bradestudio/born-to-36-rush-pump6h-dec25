# BORN-TO-36 RUSH: buys only coins reaching 36–70 SOL reserves within 100 slots of birth, 0.5 SOL once, 200-slot clock exit — dev +0.288 SOL, 44 coins, 108 fills, 11.9% max drawdown

[![make.fun · u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899)
[![rank](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/Bradestudio/born-to-36-rush-pump6h-dec25/rank.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/leaderboard)
[![reward](https://make.fun/badge/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899/Bradestudio/born-to-36-rush-pump6h-dec25/reward.svg)](https://make.fun/bounty/u-anhtan7d123-pump-fun-6h-paper-sprint-dec-25-192eb899)

Deterministic paper-trading bot for make.fun's `pumpfun-replay/v2` harness
(10 SOL starting balance, ranked by net PnL, guardrails: ≥20 coins with
≥0.01 SOL round trips, max drawdown ≤50%).

## Hook

Speed from birth is the signal. Snipers buy every newborn and pay the dump;
momentum bots buy old coins still drifting and pay the reversal. This bot
buys only a coin other people's money has already sprinted to 36–70 SOL of
real reserves **within 100 slots of its creation** — on the dev window those
coins' median price 250 slots later was ~1.8× the trigger price, versus
~0.95× for the same reserve band reached at any age. One 0.5 SOL clip inside
the 1%-of-reserve order cap, no adds, no re-entry, and a hard 200-slot clock
exit (or curve completion): no tight stop for an illiquid dump to jump
through, no take-profit capping the completion run.

Guardrail pacing: only if fewer than 26 distinct coins have traded after
200,000 slots does a fallback gate (≥14 SOL reserves, ≥3 SOL inflow in 100
slots, 0.1 SOL clips) open, so the 20-coin bar is met even in a quiet window.

## Dev-window proof (official `grade-local`, process driver)

- Net PnL **+0.288 SOL** on 10 SOL (hold-cash baseline: 0; every scored
  competitor entry on the board at build time was negative, best −0.129 SOL)
- 44 distinct coins / 44 counted round trips, 108 fills, win rate 43.2%
- Max drawdown **11.9%** (bar: ≤50%), constraints compliant, valid run

Stdlib-only Python (`python3 -P -s main.py`), vendored make.fun SDK shim in
`vendor/`, deterministic: no clock, no random, sorted candidates.
