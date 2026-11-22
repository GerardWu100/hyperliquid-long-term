"""Console entrypoint for exactly one ingestion cycle."""

from __future__ import annotations

from hyperliquid_long_term.app import run_once


def main() -> None:
    """Run one ingestion cycle using project configuration."""
    result = run_once()
    print(
        f"run_id={result.run_id} status={result.status} symbols_ok={result.symbols_ok} "
        f"symbols_failed={result.symbols_failed} symbols_skipped={result.symbols_skipped} "
        f"candles_inserted={result.candles_inserted}"
    )
