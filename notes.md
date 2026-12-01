# Project Notes

## Rate-limit pacing and per-IP budget

Hyperliquid gives requests from one IP address a shared budget of 1,200 weight
units per minute. A candle request costs 20 units plus one unit per complete
block of 60 candles returned. Before each attempt, the [client](src/hyperliquid_long_term/hyperliquid/client.py)
reserves enough units for every requested minute, even if some candles are missing.

For example, a 35-minute request reserves 20 units. Checking 500 symbols once
uses 10,000 units before retries. At the configured refill rate of 1,000 units
per minute, that is ten minutes of budget. The [rate limiter](src/hyperliquid_long_term/ratelimit.py)
starts with a full minute of credit, so the first requests can run in a burst.
Other users of the same IP also consume the exchange budget. Reduce the
collector's budget when they need room.

The [scheduler](src/hyperliquid_long_term/scheduler.py) waits after each sweep.
A ten-minute sweep followed by the configured 30-minute wait puts the next
sweep about 40 minutes after the first one began, plus a small random delay.
For recovery, compare the time since each symbol's last stored candle with
the [configured history window](config.toml) of 5,000 minutes (about 3.47 days).
A longer gap can put missing candles beyond the exchange's available history.

## ClickHouse duplicate behavior

This project intentionally re-fetches a small overlap window on every ingestion cycle. The overlap protects the dataset from short restarts, late writes, and small off-by-one timing issues because the service can safely request candles it may have already stored.

The raw `candles_1m` table uses ClickHouse `ReplacingMergeTree(inserted_at)` with `(symbol, open_time)` as the sorting key. In this context, a duplicate means multiple raw rows share the same symbol and 1-minute candle open time. During background merges, ClickHouse keeps the row with the largest `inserted_at` value for that key.

Important nuance: this physical deduplication is eventual, not immediate. Until ClickHouse background merges run, duplicate raw rows can still exist in `candles_1m`.

For research queries, deduplicate at extract time: group by `(symbol, open_time)` and use `argMax(..., inserted_at)` (or `FINAL`) so each minute resolves to the latest inserted row, even before ClickHouse has physically merged duplicate raw rows.

Operational concern: overlap refetching is correct, but duplicate raw rows and many small ClickHouse parts should be monitored. If duplicate counts or active parts grow persistently, consider manual ClickHouse maintenance such as `OPTIMIZE TABLE hyperliquid.candles_1m FINAL`. Do not run that automatically every cycle without measuring cost, because forced final optimization can be expensive.

Current recommendation:

- Keep overlap refetching enabled.
- Deduplicate `candles_1m` at extract time when building research datasets.
- Monitor duplicate raw keys and active parts in the quality report.
- Only add manual maintenance if duplicate or part buildup becomes a real operational problem.

## Hyperliquid candle field names and precision quirks

Hyperliquid's `candleSnapshot` endpoint uses short field names. The project
stores the same values with descriptive ClickHouse column names:

| Hyperliquid field | ClickHouse column | Meaning |
|---|---|---|
| `s` | `symbol` | Perpetual market symbol, such as `BTC` or `0G`. |
| `t` | `open_time` | Candle open time as Unix epoch milliseconds in UTC. |
| `T` | `close_time` | Candle close time as Unix epoch milliseconds in UTC. |
| `o` | `open` | First trade price in the candle, or Hyperliquid's carried price when there are no trades. |
| `h` | `high` | Highest price in the candle, or the carried price when there are no trades. |
| `l` | `low` | Lowest price in the candle, or the carried price when there are no trades. |
| `c` | `close` | Last trade price in the candle, or the carried price when there are no trades. |
| `v` | `volume` | Base-asset volume traded during the candle. This is not dollar notional. |
| `n` | `trades` | Number of trades in the candle. |

The collector does not deliberately round, rescale, or otherwise transform the
market values. Hyperliquid sends `o`, `h`, `l`, `c`, and `v` as decimal
strings; the parser converts them to Python `float`, and ClickHouse stores them
as `Float64`. Hyperliquid sends `n` as an integer-like count, and ClickHouse
stores it as `UInt32`. This is the high-fidelity path used by the current
schema. Do not downcast `volume` to `Float32`, convert it to an integer, or
round it unless the goal explicitly changes from official-value fidelity to
lossy storage optimization.

Some official Hyperliquid values look strange but are source behavior, not a
collector bug:

- BTC prices often look like integers, for example `59587.0`, because
  Hyperliquid's valid quoted price precision for a large-price asset commonly
  lands on whole-dollar increments.
- 0G volumes look like integers because Hyperliquid's `meta` endpoint reports
  `szDecimals = 0` for `0G`. `szDecimals` is Hyperliquid metadata, not a
  project setting. It means trade sizes for that market have zero decimal places,
  so all 0G trade sizes are whole-token quantities and their candle-volume sum is
  also a whole-token quantity.
- `szDecimals` controls size precision, not price precision. A market can have
  integer sizes and decimal prices; `0G` is an example.
- Hyperliquid emits one-minute candles even when `n = 0` and `v = 0`. In those
  no-trade minutes, `open = high = low = close` can repeat a carried price. Treat
  these as valid source candles, but account for `trades = 0` when doing
  liquidity, return, or volatility research.

For cross-symbol research, raw `volume` is not comparable across coins because
it is base-asset quantity. A rough dollar or USDC notional estimate is:

```text
notional_volume = volume * close
```

For example, `92.68076` BTC of volume at a `59494` close is roughly
`92.68076 * 59494 = 5.51 million` USDC of notional volume.
