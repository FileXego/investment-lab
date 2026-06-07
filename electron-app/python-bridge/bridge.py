"""Python data bridge for Investment Lab Electron app.

Reads market data CSVs, computes indicators (RSI, MACD, Bollinger, ATR),
statistical metrics (returns, volatility, Sharpe, drawdown), and outputs
JSON for the React renderer.

Usage:
    python bridge.py compute D:/investment/market_data/data/latest/cn_smic.csv
    python bridge.py list D:/investment/market_data/data/latest/
    python bridge.py pipeline D:/investment/market_data/data/latest/ D:/investment/automation/reports/
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

# Ensure project root is on sys.path for data.db import
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from data.db import upsert_metrics, init_db


def load_csv(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        headers = [h.strip().lower() for h in f.readline().strip().split(",")]
        for line in f:
            cells = line.strip().split(",")
            row = {}
            for i, h in enumerate(headers):
                v = cells[i].strip() if i < len(cells) else ""
                try:
                    row[h] = float(v) if v else 0.0
                except ValueError:
                    row[h] = v
            if row.get("close") and row["close"] > 0:
                rows.append(row)
    return rows


def sma(values: list[float], window: int) -> list[float | None]:
    out = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= window:
            s -= values[i - window]
        if i >= window - 1:
            out[i] = round(s / window, 6)
    return out


def ema(values: list[float], window: int) -> list[float | None]:
    out = [None] * len(values)
    mult = 2 / (window + 1)
    out[0] = values[0]
    for i in range(1, len(values)):
        out[i] = round((values[i] - out[i - 1]) * mult + out[i - 1], 6)
    return out


def rsi(values: list[float], window: int = 14) -> list[float | None]:
    out = [None] * len(values)
    gains = 0.0
    losses = 0.0
    for i in range(1, len(values)):
        change = values[i] - values[i - 1]
        gain = max(change, 0)
        loss = max(-change, 0)
        if i <= window:
            gains += gain
            losses += loss
            if i == window:
                avg_gain = gains / window
                avg_loss = losses / window
                out[i] = round(100 - 100 / (1 + avg_gain / max(avg_loss, 1e-10)), 2)
        else:
            gains = (gains * (window - 1) + gain) / window
            losses = (losses * (window - 1) + loss) / window
            out[i] = round(100 - 100 / (1 + gains / max(losses, 1e-10)), 2)
    return out


def macd(values: list[float]) -> dict:
    ema12 = ema(values, 12)
    ema26 = ema(values, 26)
    macd_line = [None] * len(values)
    for i in range(len(values)):
        if ema12[i] is not None and ema26[i] is not None:
            macd_line[i] = round(ema12[i] - ema26[i], 6)
    # Remove Nones from macd_line for signal calculation
    macd_valid = [v for v in macd_line if v is not None]
    signal_line = [None] * (len(macd_line) - len(macd_valid)) + ema(macd_valid, 9)
    # Align signal_line length
    while len(signal_line) < len(values):
        signal_line.insert(0, None)
    histogram = [
        round(macd_line[i] - signal_line[i], 6) if macd_line[i] is not None and signal_line[i] is not None else None
        for i in range(len(values))
    ]
    return {"macd": macd_line, "signal": signal_line, "histogram": histogram}


def bollinger(values: list[float], window: int = 20, std_dev: float = 2.0) -> dict:
    ma = sma(values, window)
    upper = [None] * len(values)
    lower = [None] * len(values)
    for i in range(len(values)):
        if ma[i] is not None:
            start = i - window + 1
            segment = values[start : i + 1]
            mean_v = sum(segment) / len(segment)
            var = sum((v - mean_v) ** 2 for v in segment) / len(segment)
            sd = math.sqrt(var)
            upper[i] = round(mean_v + std_dev * sd, 6)
            lower[i] = round(mean_v - std_dev * sd, 6)
    return {"middle": ma, "upper": upper, "lower": lower}


def atr(highs: list[float], lows: list[float], closes: list[float], window: int = 14) -> list[float | None]:
    out = [None] * len(highs)
    tr = [0.0] * len(highs)
    for i in range(1, len(highs)):
        tr[i] = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
    out[window] = sum(tr[1 : window + 1]) / window
    for i in range(window + 1, len(highs)):
        out[i] = round((out[i - 1] * (window - 1) + tr[i]) / window, 6)
    return out


def returns(values: list[float]) -> list[float]:
    return [(values[i] / values[i - 1] - 1) for i in range(1, len(values))]


def drawdown(values: list[float]) -> list[float]:
    peak = values[0]
    dd = []
    for v in values:
        peak = max(peak, v)
        dd.append(round(v / peak - 1, 6))
    return dd


def sharpe(returns_list: list[float], risk_free: float = 0.02) -> float:
    if len(returns_list) < 2:
        return 0.0
    mean_r = sum(returns_list) / len(returns_list)
    var = sum((r - mean_r) ** 2 for r in returns_list) / (len(returns_list) - 1)
    if var <= 0:
        return 0.0
    daily_rf = risk_free / 252
    return round((mean_r - daily_rf) / math.sqrt(var) * math.sqrt(252), 4)


def compute(path: str) -> dict:
    """Full analysis pipeline for a single CSV file."""
    rows = load_csv(path)
    if len(rows) < 20:
        return {"error": "Not enough data", "rows": len(rows)}

    closes = [r["close"] for r in rows]
    highs = [r.get("high", r["close"]) for r in rows]
    lows = [r.get("low", r["close"]) for r in rows]
    volumes = [r.get("volume", 0) for r in rows]
    dates = [r.get("date", "") for r in rows]
    rets = returns(closes)

    # Indicators
    sma20 = sma(closes, 20)
    sma60 = sma(closes, 60)
    rsi14 = rsi(closes, 14)
    macd_data = macd(closes)
    bb = bollinger(closes)
    atr14 = atr(highs, lows, closes)
    dd = drawdown(closes)

    # Statistics
    total_return = closes[-1] / closes[0] - 1
    annual_vol = round(math.sqrt(sum((r - sum(rets) / len(rets)) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(252), 6)
    max_dd = min(dd)
    sharpe_ratio = sharpe(rets)
    avg_vol_20 = sum(volumes[-20:]) / 20 if len(volumes) >= 20 else 0

    # Sentiment signals
    trend = "up" if (sma20[-1] or 0) > (sma60[-1] or 0) else "down" if (sma20[-1] or 0) < (sma60[-1] or 0) else "flat"
    rsi_signal = "overbought" if (rsi14[-1] or 50) > 70 else "oversold" if (rsi14[-1] or 50) < 30 else "neutral"
    vol_ratio = volumes[-1] / avg_vol_20 if avg_vol_20 else 1.0

    # Build per-point data with indicators
    points = []
    for i in range(len(rows)):
        points.append({
            "date": dates[i],
            "open": rows[i].get("open"),
            "high": rows[i].get("high"),
            "low": rows[i].get("low"),
            "close": closes[i],
            "volume": volumes[i],
            "sma20": sma20[i],
            "sma60": sma60[i],
            "rsi14": rsi14[i],
            "macd": macd_data["macd"][i],
            "macd_signal": macd_data["signal"][i],
            "macd_histogram": macd_data["histogram"][i],
            "bb_upper": bb["upper"][i],
            "bb_lower": bb["lower"][i],
            "bb_middle": bb["middle"][i],
            "atr14": atr14[i],
            "drawdown": dd[i],
        })

    result = {
        "name": Path(path).stem,
        "source": path,
        "rows": len(rows),
        "start": dates[0],
        "end": dates[-1],
        "last_close": closes[-1],
        "total_return": round(total_return * 100, 4),
        "annual_volatility": round(annual_vol * 100, 4),
        "max_drawdown": round(max_dd * 100, 4),
        "sharpe_ratio": sharpe_ratio,
        "trend": trend,
        "rsi": round(rsi14[-1] or 0, 2),
        "rsi_signal": rsi_signal,
        "volume_ratio": round(vol_ratio, 2),
        "data": points,
    }

    # ── Persist metrics to SQLite ────────────────────────────────────
    try:
        init_db()
        asset_id = Path(path).stem
        for pt in points:
            if pt["date"]:
                upsert_metrics(asset_id, pt["date"], {
                    k: v for k, v in pt.items()
                    if v is not None and k not in ("date",)
                })
    except Exception:
        pass  # metrics cache is optional — don't fail the request

    return result


def list_dir(directory: str) -> list[str]:
    """List all CSV files in a directory."""
    p = Path(directory)
    if not p.exists():
        return []
    return [str(f) for f in p.glob("*.csv") if f.name != "training_watchlist_latest.csv"]


def pipeline(data_dir: str, report_dir: str = None) -> dict:
    """Run full pipeline: compute indicators for all CSVs, return summary."""
    files = list_dir(data_dir)
    results = []
    for f in files:
        result = compute(f)
        if "error" not in result:
            results.append(result)
    return {"assets": len(results), "results": results}


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Usage: bridge.py compute|list|pipeline <path>"}))
        sys.exit(1)

    command = sys.argv[1]
    if command == "compute" and len(sys.argv) >= 3:
        print(json.dumps(compute(sys.argv[2]), ensure_ascii=False))
    elif command == "list" and len(sys.argv) >= 3:
        print(json.dumps(list_dir(sys.argv[2]), ensure_ascii=False))
    elif command == "pipeline" and len(sys.argv) >= 3:
        report_dir = sys.argv[3] if len(sys.argv) >= 4 else None
        print(json.dumps(pipeline(sys.argv[2], report_dir), ensure_ascii=False))
    else:
        print(json.dumps({"error": f"Unknown command: {command}"}))
