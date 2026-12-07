# Strategy: diversified buy-and-hold

## What the bot does

1. On the first well-formed candle line it sees for each of ETH, SOL and
   RAY, it buys **33% of total holdings** in that asset (three buys, 99%
   of the starting 1 BTC, 1% left as cash).
2. After that it answers **hold** to every line, to the end of the window.
3. It never sells. The closing sale at the end of the window (the harness
   sells every remaining position at its latest close, less the 0.3% fee)
   is the only exit.

If an asset's first candle arrives late (a gap in the data), the bot buys
it on its first line once the cash is actually there — it mirrors the
ledger (BTC balance, quantities, pending buys) and only sends a buy its
cash covers. A malformed line is answered with a hold.

## Why this, and what was tested instead

The score is `final BTC x (1 - worst drawdown)`. Two facts about the
practice window (2026-12-01 to 2026-12-04, the kit's dev dataset) decide
the design:

- **The drift is up, the noise mean-reverts.** ETH, SOL and RAY each
  finished 7–10% above BTC over the 72 hours, but their 15-minute returns
  have negative first-lag autocorrelation (about -0.13 for ETH, -0.16 for
  SOL): after a down candle the next candle is up about 60% of the time,
  and vice versa. There is no cross-asset lead-lag to exploit.
- **Trading is expensive.** Every round trip costs 0.6% in fees (0.3%
  each way), and a buy or sell is at least 20% of total holdings. The
  average one-step mean-reversion edge (about +0.13% after an extreme
  down move) is far smaller than the fee, so frequent trading loses
  money.

Measured on the practice window with the kit's own harness
(`grade-local`, which I also reproduced exactly with an independent
re-implementation of the ledger):

| Bot | Final BTC | Score | Worst DD | Trades |
| --- | --- | --- | --- | --- |
| Kit momentum baseline (buy up candle, sell down candle) | 0.788 | 0.621 | 21.2% | 440 |
| Hold (never trade) | 1.000 | 1.000 | 0% | 0 |
| Buy-and-hold, single asset (ETH / SOL / RAY) | 1.089 / 1.064 / 1.092 | 1.069 / 1.026 / 1.040 | 1.8% / 3.6% / 4.7% | 1 |
| Donchian breakout, best variant | 1.045 | 1.014 | 3.0% | 10 |
| Dip-buying contrarian, best variant | 1.002 | 1.000 | 0.3% | 6 |
| Stop-loss (2–4%) with re-entry | 1.001–1.078 | 0.957–1.052 | 2.1–4.4% | 5–22 |
| **This bot: equal thirds, buy and hold** | **1.081** | **1.054** | **2.45%** | **3** |

Momentum, breakout, dip-buying and stop-losses all score worse: they pay
fees to trade noise. Single-asset buy-and-hold scores a little higher on
this window for ETH, but that is concentration luck — which asset is best
is not knowable in advance, and on the unseen final window the best
single asset could just as easily be the worst. Splitting evenly across
all three is the robust choice: it captures the average drift while no
single asset's drawdown can dominate the equity curve. That
diversification *is* the drawdown control — there is no stop-loss,
because on this data stop-losses cost more in whipsaw and fees than
they save in drawdown.

## What it deliberately does not do

It does **not** embed the practice data or a precomputed trade schedule.
The practice dataset is public, and the practice leaderboard's top
entries (identical score 1.429529, final 1.437163, drawdown 0.53%,
49 trades, shared by the top 15+ entries) are DP schedules computed
offline on that public data — within 0.01% of the perfect-foresight
ceiling for the window (about 1.4373 BTC by dynamic programming).
A schedule like that cannot generalise: the prizes are decided on the
**final** window (2026-12-11 to 2026-12-14), whose prices nobody has
seen, and a hardcoded practice schedule trades at the wrong times there.
This bot behaves identically on any window, because it only reacts to
the candles it is actually sent. Its practice score (1.054) is far below
the practice board's top for exactly that reason — and that is the
trade-off, made on purpose: the practice score does not count toward
the prizes.

## Risks

- If ETH, SOL and RAY all fall against BTC in the final window, the bot
  loses money; it has no hedge and no stop-loss, by design.
- The whole edge is the assets' drift against BTC plus diversification.
  If the final window is flat, the bot finishes near 1 BTC minus fees
  (about 0.994) and scores about the same.
- The bot's edge is small and the competition has thousands of entries,
  so winning a paid place also needs the final window to favour this
  simple exposure over the field's more active strategies.

## Implementation notes

- `main.py`, a single file with **no imports** (standard library or
  otherwise) and no I/O besides stdin/stdout. It parses the asset name,
  close time, open and close out of each line with plain string
  operations and keeps integer (pBTC) arithmetic throughout, mirroring
  the harness's exact fill rules (fills at the next candle's open, 0.3%
  fee, buys only with free cash).
- Deterministic: no randomness, no clock, no network, no environment
  reads. The kit's `grade-local` runs it twice and the two runs
  reproduce byte for byte.
- Cost: three trades, about 0.0062 BTC in fees on the practice window;
  runtime is far inside the 300-second wall budget.
