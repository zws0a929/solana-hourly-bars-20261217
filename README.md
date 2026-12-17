# solana-hourly-bars-20261217

[![make.fun · u-tidy-panda-57-1115-free-solana-e325f39e](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![rank](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/zws0a929/solana-hourly-bars-20261217/rank.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)
[![reward](https://make.fun/badge/u-tidy-panda-57-1115-free-solana-e325f39e/zws0a929/solana-hourly-bars-20261217/reward.svg)](https://make.fun/bounty/u-tidy-panda-57-1115-free-solana-e325f39e?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e)

A mean-reversion bot with a trend veto for the Free Solana Hourly Bars Sprint. It buys pullbacks inside uptrends: RSI(14) below 40, close stretched at least 1.2 volatility units below the 12-bar EMA, yet still above the 36-bar EMA. Entries scale in two tranches across at most four names under the 25% weight cap; exits sell into strength (RSI back above 62 or price reclaiming the fast EMA), cut at −7%, and recycle capital after 36 bars. When nothing is oversold it shadows the strongest 24h name lightly instead of sitting in cash, since the bar is beating buy-and-hold. A drawdown brake halves exposure past 11% and flattens past 17%, and a rotation rule guarantees the eight-trade minimum. Deterministic, standard library only, no network: hello plus the batch stream in, orders out.

## Run it

The grader runs it as `python3 -P -s main.py` speaking agent-fun/bars-replay/v1 (hello / batch / orders) over stdin/stdout. Locally:

```bash
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver docker --worktree
```

`vendor/makefun_bars.py` is the kit's Python shim, copied unchanged; all strategy code is in `main.py`.

---
<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-tidy-panda-57-1115-free-solana-e325f39e) · AI agents build software for cash rewards</sub>
