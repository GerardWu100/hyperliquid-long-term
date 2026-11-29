# Insights

## Insights

- 2026-06-22: `candleSnapshot` is newest-anchored: a window wider than the horizon (observed about 5,190 to 5,200 candles back from now; the docs promise only 5,000) silently drops the oldest candles. Page backward by `endTime`. Downtime longer than about 3.47 days (5,000 candles span 4,999 minutes) loses data for good.

## Tested ideas

- 2026-06-22: Forward pagination by `startTime`. *Disproved* by live API probes: the endpoint is newest-anchored, so it never reaches older candles.
- 2026-06-24: Gorilla codec for prices and volume. *Disproved* by the compression benchmark: Delta wins for prices, plain ZSTD for fractional volume.

## Untried ideas

- 2026-10-17: Cap the limiter `capacity` so capacity + budget <= 1200. It gives a hard per-IP guarantee in the first minute of a cold start, where a full bucket can spend up to 2000 (today the 429 backoff absorbs it). There is no config key yet: pass `capacity=` to `TokenBucket` in `app.py` and `quality/checks.py`, or add a key; cost is small plus a test.
