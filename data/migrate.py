"""One-time migration: import existing CSV data into SQLite.

Run: python data/migrate.py

Idempotent — safe to re-run. Skips already-imported assets.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

# Ensure project root on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from data.db import init_db, upsert_asset, insert_prices

MARKET_DATA_DIR = Path(__file__).resolve().parent.parent / "market_data" / "data" / "latest"
ASSETS_CONFIG = Path(__file__).resolve().parent.parent / "market_data" / "config" / "assets.json"


def migrate():
    import json

    print("[migrate] Initializing database schema...")
    init_db()

    # Load asset metadata from config
    assets_config = json.loads(ASSETS_CONFIG.read_text(encoding="utf-8"))
    assets_map = {a["id"]: a for a in assets_config["assets"]}

    total_prices = 0

    for csv_file in sorted(MARKET_DATA_DIR.glob("*.csv")):
        asset_id = csv_file.stem
        if asset_id == "training_watchlist_latest":
            continue

        # Upsert asset metadata
        if asset_id in assets_map:
            upsert_asset(assets_map[asset_id])
            print(f"[migrate] Asset: {asset_id} ({assets_map[asset_id]['name']})")
        else:
            print(f"[migrate] Asset: {asset_id} (no config metadata — skipping)")
            continue

        # Read CSV and insert prices
        rows = []
        with open(csv_file, encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append({
                    "date": row.get("date", ""),
                    "open": float(row["open"]) if row.get("open") else None,
                    "high": float(row["high"]) if row.get("high") else None,
                    "low": float(row["low"]) if row.get("low") else None,
                    "close": float(row["close"]) if row.get("close") else None,
                    "volume": float(row.get("volume", 0)) if row.get("volume") else 0,
                    "adj_close": float(row["adj_close"]) if row.get("adj_close") else None,
                    "source": row.get("source", "CSV Import"),
                    "fetched_at": "",
                    "is_adjusted": 1 if row.get("adj_close") else 0,
                    "quality_flag": "normal",
                })

        if rows:
            count = insert_prices(asset_id, rows)
            total_prices += count
            print(f"  → {count} price rows inserted")

    print(f"\n[migrate] Done. {len(assets_map)} assets, {total_prices} price rows imported.")


if __name__ == "__main__":
    migrate()
