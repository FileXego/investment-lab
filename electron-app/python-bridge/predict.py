"""Rule-based prediction engine with event-cycle tests.

This module intentionally avoids ML dependencies. It produces:
- latest technical prediction
- rolling factor accuracy and dynamic weights
- dated major-event cycle tests with explicit formulas
- post-event influence and factor scores
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from data.db import get_connection, get_prices


DEFAULT_WEIGHTS = {
    "trend": 0.22,
    "momentum": 0.18,
    "volatility": 0.15,
    "volume": 0.12,
    "support_resistance": 0.13,
    "cross_asset": 0.10,
    "geopolitics": 0.10,
}

ROLLING_WINDOW = 20
EVENT_WINDOWS = [1, 3, 5, 20]

EVENT_FORMULAS = {
    "macro_policy": {
        "name": "Macro policy transmission",
        "horizon": 20,
        "weights": {
            "event_bias": 0.30,
            "trend": 0.20,
            "momentum": 0.10,
            "volatility": 0.20,
            "cross_asset": 0.20,
        },
    },
    "company_disclosure": {
        "name": "Company disclosure reaction",
        "horizon": 5,
        "weights": {
            "event_bias": 0.35,
            "trend": 0.15,
            "momentum": 0.20,
            "volume": 0.20,
            "support_resistance": 0.10,
        },
    },
    "regulation": {
        "name": "Regulatory risk repricing",
        "horizon": 10,
        "weights": {
            "event_bias": 0.35,
            "trend": 0.15,
            "momentum": 0.10,
            "volatility": 0.25,
            "cross_asset": 0.15,
        },
    },
    "sector_cycle": {
        "name": "Sector-cycle transmission",
        "horizon": 20,
        "weights": {
            "event_bias": 0.25,
            "trend": 0.25,
            "momentum": 0.15,
            "volume": 0.10,
            "cross_asset": 0.25,
        },
    },
    "global_macro": {
        "name": "Global macro risk channel",
        "horizon": 20,
        "weights": {
            "event_bias": 0.25,
            "trend": 0.15,
            "momentum": 0.10,
            "volatility": 0.25,
            "cross_asset": 0.25,
        },
    },
    "geopolitics": {
        "name": "Geopolitical risk channel",
        "horizon": 10,
        "weights": {
            "event_bias": 0.30,
            "geopolitics": 0.25,
            "volatility": 0.15,
            "cross_asset": 0.15,
            "trend": 0.10,
            "momentum": 0.05,
        },
    },
    "default": {
        "name": "General event cycle",
        "horizon": 5,
        "weights": {
            "event_bias": 0.25,
            "trend": 0.20,
            "momentum": 0.20,
            "volume": 0.15,
            "support_resistance": 0.10,
            "cross_asset": 0.10,
        },
    },
}

POSITIVE_EVENT_WORDS = [
    "回购", "增持", "分红", "增长", "上升", "批准", "通过", "降息", "刺激",
    "支持", "超预期", "beat", "approval", "buyback", "dividend", "growth",
    "停火", "降温", "协议", "谈判", "缓和", "ceasefire", "de-escalation", "agreement", "peace",
]

NEGATIVE_EVENT_WORDS = [
    "处罚", "诉讼", "仲裁", "问询", "补缴", "减持", "亏损", "下滑", "风险",
    "退市", "监管", "制裁", "关税", "调查", "违约", "sanction", "tariff",
    "战争", "冲突", "出口管制", "升级", "袭击", "红海", "中东", "lawsuit", "fine", "default", "risk",
    "war", "conflict", "export control", "attack", "escalation", "geopolitical",
]


def is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(float(value))


def clamp(value: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def direction(value: float | None, deadband: float = 0.0) -> int:
    if value is None or not is_num(value):
        return 0
    if value > deadband:
        return 1
    if value < -deadband:
        return -1
    return 0


def signal_from_score(score: float) -> str:
    if score > 0.5:
        return "strong_bullish"
    if score > 0.2:
        return "bullish"
    if score < -0.5:
        return "strong_bearish"
    if score < -0.2:
        return "bearish"
    return "neutral"


def sma(values: list[float], window: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    total = 0.0
    for i, value in enumerate(values):
        total += value
        if i >= window:
            total -= values[i - window]
        if i >= window - 1:
            out[i] = total / window
    return out


def ema(values: list[float], window: int) -> list[float | None]:
    if not values:
        return []
    out: list[float | None] = [None] * len(values)
    mult = 2 / (window + 1)
    out[0] = values[0]
    for i in range(1, len(values)):
        prev = out[i - 1] if out[i - 1] is not None else values[i - 1]
        out[i] = (values[i] - prev) * mult + prev
    return out


def ema_nullable(values: list[float | None], window: int) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    mult = 2 / (window + 1)
    prev: float | None = None
    for i, value in enumerate(values):
        if value is None:
            continue
        prev = value if prev is None else (value - prev) * mult + prev
        out[i] = prev
    return out


def rsi(values: list[float], window: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(values)
    if len(values) <= window:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, window + 1):
        change = values[i] - values[i - 1]
        gains += max(change, 0.0)
        losses += max(-change, 0.0)
    avg_gain = gains / window
    avg_loss = losses / window
    out[window] = 100 - 100 / (1 + avg_gain / max(avg_loss, 1e-10))
    for i in range(window + 1, len(values)):
        change = values[i] - values[i - 1]
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        avg_gain = (avg_gain * (window - 1) + gain) / window
        avg_loss = (avg_loss * (window - 1) + loss) / window
        out[i] = 100 - 100 / (1 + avg_gain / max(avg_loss, 1e-10))
    return out


def macd(values: list[float]) -> tuple[list[float | None], list[float | None], list[float | None]]:
    e12 = ema(values, 12)
    e26 = ema(values, 26)
    line: list[float | None] = [None] * len(values)
    for i in range(len(values)):
        if e12[i] is not None and e26[i] is not None:
            line[i] = e12[i] - e26[i]
    sig = ema_nullable(line, 9)
    hist: list[float | None] = [None] * len(values)
    for i in range(len(values)):
        if line[i] is not None and sig[i] is not None:
            hist[i] = line[i] - sig[i]
    return line, sig, hist


def bollinger(values: list[float], window: int = 20) -> tuple[list[float | None], list[float | None], list[float | None]]:
    middle = sma(values, window)
    upper: list[float | None] = [None] * len(values)
    lower: list[float | None] = [None] * len(values)
    for i in range(window - 1, len(values)):
        segment = values[i - window + 1: i + 1]
        mean = middle[i]
        if mean is None:
            continue
        variance = sum((value - mean) ** 2 for value in segment) / len(segment)
        sd = math.sqrt(variance)
        upper[i] = mean + 2 * sd
        lower[i] = mean - 2 * sd
    return upper, middle, lower


def atr(highs: list[float], lows: list[float], closes: list[float], window: int = 14) -> list[float | None]:
    out: list[float | None] = [None] * len(highs)
    if len(highs) <= window:
        return out
    true_ranges = [0.0] * len(highs)
    for i in range(1, len(highs)):
        true_ranges[i] = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1]),
        )
    out[window] = sum(true_ranges[1:window + 1]) / window
    for i in range(window + 1, len(highs)):
        prev = out[i - 1] if out[i - 1] is not None else true_ranges[i - 1]
        out[i] = (prev * (window - 1) + true_ranges[i]) / window
    return out


def drawdown(values: list[float]) -> list[float]:
    out: list[float] = []
    peak = values[0] if values else 0.0
    for value in values:
        peak = max(peak, value)
        out.append(value / max(peak, 1e-10) - 1)
    return out


def build_context(rows: list[dict[str, Any]], benchmark_id: str | None = None, asset_id: str | None = None) -> dict[str, Any]:
    closes = [float(row["close"]) for row in rows]
    highs = [float(row.get("high") if row.get("high") is not None else row["close"]) for row in rows]
    lows = [float(row.get("low") if row.get("low") is not None else row["close"]) for row in rows]
    volumes = [float(row.get("volume") or 0) for row in rows]
    opens = [float(row.get("open") if row.get("open") is not None else row["close"]) for row in rows]
    dates = [row["date"] for row in rows]

    benchmark_closes = None
    if benchmark_id:
        bench_rows = get_prices(benchmark_id)
        bench_map = {row["date"]: float(row["close"]) for row in bench_rows}
        benchmark_closes = [bench_map.get(row["date"]) for row in rows]

    macd_line, macd_signal, macd_hist = macd(closes)
    bb_upper, bb_middle, bb_lower = bollinger(closes)

    return {
        "rows": rows,
        "dates": dates,
        "closes": closes,
        "highs": highs,
        "lows": lows,
        "volumes": volumes,
        "opens": opens,
        "sma20": sma(closes, 20),
        "sma60": sma(closes, 60),
        "rsi14": rsi(closes, 14),
        "macd_line": macd_line,
        "macd_signal": macd_signal,
        "macd_hist": macd_hist,
        "bb_upper": bb_upper,
        "bb_middle": bb_middle,
        "bb_lower": bb_lower,
        "atr14": atr(highs, lows, closes, 14),
        "drawdown": drawdown(closes),
        "benchmark_closes": benchmark_closes,
        "benchmark_id": benchmark_id,
        "asset_id": asset_id,
        "geopolitics_series": build_geopolitical_series(asset_id, dates) if asset_id else [],
    }


def insufficient(label: str = "insufficient_data", detail: str = "") -> dict[str, Any]:
    return {"score": 0.0, "label": label, "detail": detail, "valid": False}


def score_trend(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    s20 = ctx["sma20"]
    s60 = ctx["sma60"]
    if idx < 60 or s20[idx] is None or s60[idx] is None:
        return insufficient()

    position = 1.0 if s20[idx] > s60[idx] else (-1.0 if s20[idx] < s60[idx] else 0.0)
    slope_val = 0.0
    if idx >= 5 and s20[idx - 5] is not None:
        slope_val = (s20[idx] - s20[idx - 5]) / max(s20[idx - 5], 1e-10)
    slope_sign = 0.5 if slope_val > 0.005 else (-0.5 if slope_val < -0.005 else 0.0)
    score = round(position * 0.6 + slope_sign * 0.4, 3)
    return {
        "score": score,
        "label": "bullish" if score > 0.3 else ("bearish" if score < -0.3 else "neutral"),
        "detail": f"SMA20={s20[idx]:.2f} vs SMA60={s60[idx]:.2f}, slope={slope_val:.4f}",
        "valid": True,
    }


def score_momentum(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    rsi14 = ctx["rsi14"]
    macd_hist = ctx["macd_hist"]
    if idx < 14 or rsi14[idx] is None:
        return insufficient()

    rsi_val = rsi14[idx]
    if rsi_val > 70:
        rsi_score = 0.5
    elif rsi_val < 30:
        rsi_score = -0.5
    else:
        rsi_score = (rsi_val - 50) / 40

    macd_score = 0.0
    hist_now = macd_hist[idx]
    hist_prev = macd_hist[idx - 1] if idx >= 1 else None
    if hist_now is not None:
        hist_prev = hist_prev if hist_prev is not None else 0.0
        if hist_now > 0 and hist_now > hist_prev:
            macd_score = 0.7
        elif hist_now > 0:
            macd_score = 0.3
        elif hist_now < 0 and hist_now < hist_prev:
            macd_score = -0.7
        elif hist_now < 0:
            macd_score = -0.3

    score = round(rsi_score * 0.4 + macd_score * 0.6, 3)
    detail = f"RSI(14)={rsi_val:.1f}"
    if hist_now is not None:
        detail += f", MACD_hist={hist_now:.4f}"
    return {
        "score": score,
        "label": "bullish" if score > 0.3 else ("bearish" if score < -0.3 else "neutral"),
        "detail": detail,
        "valid": True,
    }


def score_volatility(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    bb_upper = ctx["bb_upper"]
    bb_middle = ctx["bb_middle"]
    bb_lower = ctx["bb_lower"]
    atr14 = ctx["atr14"]
    closes = ctx["closes"]
    if idx < 30 or bb_upper[idx] is None or bb_lower[idx] is None or bb_middle[idx] is None:
        return insufficient()

    bbw_now = (bb_upper[idx] - bb_lower[idx]) / max(bb_middle[idx], 1e-10)
    widths = []
    for j in range(max(0, idx - 20), idx):
        if bb_upper[j] is not None and bb_lower[j] is not None and bb_middle[j] is not None:
            widths.append((bb_upper[j] - bb_lower[j]) / max(bb_middle[j], 1e-10))
    bbw_avg = sum(widths) / len(widths) if widths else bbw_now
    bb_score = -0.5 if bbw_now > bbw_avg * 1.2 else (0.5 if bbw_now < bbw_avg * 0.8 else 0.0)

    atr_score = 0.0
    atr_pct = None
    if atr14[idx] is not None:
        atr_pct = atr14[idx] / max(closes[idx], 1e-10)
        if atr_pct > 0.04:
            atr_score = -0.5
        elif atr_pct < 0.015:
            atr_score = 0.5

    score = round(bb_score * 0.5 + atr_score * 0.5, 3)
    detail = f"BB_width={bbw_now:.4f}"
    if atr_pct is not None:
        detail += f", ATR/close={atr_pct:.4f}"
    return {
        "score": score,
        "label": "low_vol" if score > 0.3 else ("high_vol" if score < -0.3 else "normal"),
        "detail": detail,
        "valid": True,
    }


def score_volume(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    volumes = ctx["volumes"]
    closes = ctx["closes"]
    if idx < 20:
        return insufficient()
    avg_vol = sum(volumes[idx - 20:idx]) / 20
    ratio = volumes[idx] / max(avg_vol, 1)
    vol_score = 0.3 if ratio > 1.5 else (-0.3 if ratio < 0.5 else 0.0)

    day_change = closes[idx] - closes[idx - 1] if idx >= 1 else 0.0
    pv_score = 0.0
    if day_change > 0 and ratio > 1.2:
        pv_score = 0.5
    elif day_change < 0 and ratio > 1.2:
        pv_score = -0.5

    score = round(vol_score * 0.4 + pv_score * 0.6, 3)
    return {
        "score": score,
        "label": "confirmed" if score > 0.2 else ("unconfirmed" if score < -0.2 else "neutral"),
        "detail": f"Vol ratio={ratio:.2f}x, day_change={'+' if day_change > 0 else ''}{day_change:.2f}",
        "valid": True,
    }


def score_support_resistance(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    bb_upper = ctx["bb_upper"]
    bb_lower = ctx["bb_lower"]
    closes = ctx["closes"]
    dd = ctx["drawdown"]
    if idx < 20 or bb_upper[idx] is None or bb_lower[idx] is None:
        return insufficient()

    bb_range = max(bb_upper[idx] - bb_lower[idx], 1e-10)
    pos = (closes[idx] - bb_lower[idx]) / bb_range
    bb_pos_score = -0.5 if pos > 0.8 else (0.5 if pos < 0.2 else 0.0)
    dd_score = 0.3 if dd[idx] > -0.05 else (-0.3 if dd[idx] < -0.2 else 0.0)
    score = round(bb_pos_score * 0.5 + dd_score * 0.5, 3)
    return {
        "score": score,
        "label": "support_zone" if score > 0.2 else ("resistance_zone" if score < -0.2 else "mid_range"),
        "detail": f"BB_pos={pos:.2f}, drawdown={dd[idx] * 100:.1f}%",
        "valid": True,
    }


def score_cross_asset(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    benchmark = ctx.get("benchmark_closes")
    closes = ctx["closes"]
    if benchmark is None or idx < 20 or len(benchmark) <= idx:
        return insufficient("no_benchmark", "No benchmark data available")
    b0 = benchmark[idx - 20]
    b1 = benchmark[idx]
    if not is_num(b0) or not is_num(b1):
        return insufficient("no_aligned_benchmark", "Benchmark missing on aligned date")

    asset_ret = closes[idx] / max(closes[idx - 20], 1e-10) - 1
    bench_ret = b1 / max(b0, 1e-10) - 1
    relative = asset_ret - bench_ret
    score = round(clamp(relative * 10), 3)
    return {
        "score": score,
        "label": "outperforming" if score > 0.2 else ("underperforming" if score < -0.2 else "in_line"),
        "detail": f"Asset 20d return={asset_ret * 100:.1f}%, Benchmark={bench_ret * 100:.1f}%, Relative={relative * 100:.1f}%",
        "valid": True,
    }


def score_geopolitics(ctx: dict[str, Any], idx: int) -> dict[str, Any]:
    series = ctx.get("geopolitics_series") or []
    if idx >= len(series):
        return insufficient("no_geopolitical_series", "No geopolitical event series available")
    row = series[idx]
    if not row.get("event_count"):
        return insufficient("no_recent_geopolitical_event", "No recent official geopolitical event")

    value = float(row.get("score") or 0.0)
    if value > 0.2:
        label = "risk_off_support" if is_gold_asset(ctx.get("asset_id")) else "deescalation_support"
    elif value < -0.2:
        label = "geopolitical_pressure"
    else:
        label = "mixed_or_limited"
    detail = f"Recent official geopolitical events={row.get('event_count', 0)}"
    if row.get("latest_title"):
        detail += f", latest={row.get('latest_date', '')} {row.get('latest_title', '')[:80]}"
    return {
        "score": round(value, 3),
        "label": label,
        "detail": detail,
        "valid": True,
    }


FACTOR_SCORERS = {
    "trend": score_trend,
    "momentum": score_momentum,
    "volatility": score_volatility,
    "volume": score_volume,
    "support_resistance": score_support_resistance,
    "cross_asset": score_cross_asset,
    "geopolitics": score_geopolitics,
}


def score_all_factors(ctx: dict[str, Any], idx: int) -> dict[str, dict[str, Any]]:
    return {name: scorer(ctx, idx) for name, scorer in FACTOR_SCORERS.items()}


def backtest_accuracy(signal_rows: list[dict[str, Any]], closes: list[float], window: int = ROLLING_WINDOW) -> dict[str, float]:
    if len(signal_rows) < window + 2:
        return {"accuracy": 0.5, "coverage": 0.0}
    correct = 0
    total = 0
    start = max(0, len(signal_rows) - window - 1)
    for t in range(start, len(signal_rows) - 1):
        signal = signal_rows[t]
        if not signal.get("valid", False):
            continue
        pred_dir = direction(signal.get("score"), deadband=0.05)
        if pred_dir == 0:
            continue
        total += 1
        actual_dir = direction(closes[t + 1] - closes[t], deadband=0.0)
        if actual_dir == pred_dir:
            correct += 1
    return {
        "accuracy": correct / total if total else 0.5,
        "coverage": total / max(window, 1),
    }


def softmax(accuracies: dict[str, float]) -> dict[str, float]:
    if not accuracies:
        return {}
    max_v = max(accuracies.values())
    exp_values = {key: math.exp((value - max_v) * 3) for key, value in accuracies.items()}
    exp_sum = sum(exp_values.values())
    if exp_sum <= 0:
        equal = 1.0 / len(accuracies)
        return {key: round(equal, 4) for key in accuracies}
    return {key: round(value / exp_sum, 4) for key, value in exp_values.items()}


def merge_weights(dynamic: dict[str, float]) -> dict[str, float]:
    total = sum(dynamic.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    raw = {key: dynamic.get(key, DEFAULT_WEIGHTS[key]) for key in DEFAULT_WEIGHTS}
    raw_total = sum(raw.values()) or 1.0
    raw = {key: value / raw_total for key, value in raw.items()}
    blended = {
        key: DEFAULT_WEIGHTS[key] * 0.65 + raw[key] * 0.35
        for key in DEFAULT_WEIGHTS
    }
    blended_total = sum(blended.values()) or 1.0
    return {key: round(value / blended_total, 4) for key, value in blended.items()}


def coverage_adjusted_skill(row: dict[str, float]) -> float:
    accuracy = row.get("accuracy", 0.5)
    coverage = row.get("coverage", 0.0)
    credibility = min(1.0, max(0.0, coverage) * 1.5)
    return 0.5 + (accuracy - 0.5) * credibility


def weighted_direction(factors: dict[str, dict[str, Any]], weights: dict[str, float]) -> float:
    score = 0.0
    for name, weight in weights.items():
        score += factors[name]["score"] * weight
    return round(clamp(score), 3)


def confidence_score(factors: dict[str, dict[str, Any]], weights: dict[str, float]) -> float:
    confidence = 0.0
    for name, weight in weights.items():
        if factors[name].get("valid", False):
            confidence += abs(factors[name]["score"]) * weight
    return round(min(1.0, confidence), 3)


def historical_forward_abs_move(closes: list[float], idx: int, horizon: int, lookback: int = 160) -> float:
    start = max(0, idx - lookback - horizon)
    end = max(0, idx - horizon + 1)
    samples = []
    for i in range(start, end):
        if closes[i] > 0:
            samples.append(abs(closes[i + horizon] / closes[i] - 1))
    return sum(samples) / len(samples) if samples else 0.0


def realized_daily_vol(closes: list[float], idx: int, window: int = 20) -> float:
    if idx < 2:
        return 0.0
    start = max(1, idx - window + 1)
    rets = []
    for i in range(start, idx + 1):
        if closes[i - 1] > 0:
            rets.append(closes[i] / closes[i - 1] - 1)
    if len(rets) < 2:
        return 0.0
    mean = sum(rets) / len(rets)
    variance = sum((value - mean) ** 2 for value in rets) / (len(rets) - 1)
    return math.sqrt(max(variance, 0.0))


def forecast_for_horizon(ctx: dict[str, Any], idx: int, direction_score: float, confidence: float, horizon: int) -> dict[str, Any]:
    closes = ctx["closes"]
    last_close = closes[idx]
    vol_move = realized_daily_vol(closes, idx) * math.sqrt(max(horizon, 1))
    history_move = historical_forward_abs_move(closes, idx, horizon)
    base_move = max(0.002, 0.65 * vol_move + 0.35 * history_move)
    strength = min(1.25, 0.55 + 0.65 * confidence)
    expected_return = clamp(direction_score * base_move * strength, -0.45, 0.45)
    half_range = max(base_move * 0.95, abs(expected_return) * 0.75, 0.003)

    return {
        "horizon_days": horizon,
        "expected_return": round(expected_return, 4),
        "expected_price": round(last_close * (1 + expected_return), 4),
        "range_low_return": round(clamp(expected_return - half_range, -0.65, 0.65), 4),
        "range_high_return": round(clamp(expected_return + half_range, -0.65, 0.65), 4),
        "range_low_price": round(last_close * (1 + clamp(expected_return - half_range, -0.65, 0.65)), 4),
        "range_high_price": round(last_close * (1 + clamp(expected_return + half_range, -0.65, 0.65)), 4),
        "base_move": round(base_move, 4),
    }


def build_return_forecast(ctx: dict[str, Any], idx: int, direction_score: float, confidence: float) -> dict[str, Any]:
    forecasts = [
        forecast_for_horizon(ctx, idx, direction_score, confidence, 5),
        forecast_for_horizon(ctx, idx, direction_score, confidence, 20),
    ]
    return {
        "method": "Rule-based magnitude estimate from direction score, recent volatility, and historical forward moves.",
        "forecasts": forecasts,
    }


def parse_json_field(value: Any, fallback: list[Any] | None = None) -> list[Any]:
    if fallback is None:
        fallback = []
    if isinstance(value, list):
        return value
    if not value:
        return fallback
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else fallback
    except Exception:
        return fallback


def asset_region(asset_id: str) -> str:
    if asset_id.startswith("cn_"):
        return "CN"
    if asset_id.startswith("hk_"):
        return "HK"
    if asset_id.startswith(("us_", "nasdaq_", "sp500_")):
        return "US"
    if asset_id.startswith("gold_"):
        return "COMMODITY"
    return "GLOBAL"


def normalize_event(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event_date": row["event_date"],
        "title": row["title"],
        "summary": row.get("summary") or "",
        "category": row.get("category") or "general",
        "region": row.get("region") or "GLOBAL",
        "scope": row.get("scope") or "global",
        "source_name": row.get("source_name") or "",
        "authority": row.get("authority") or "",
        "source_url": row.get("source_url") or "",
        "tier": row.get("tier") or "",
        "reliability_score": int(row.get("reliability_score") or 1),
        "risk_level": row.get("risk_level") or "low",
        "risk_tags": parse_json_field(row.get("risk_tags")),
        "asset_ids": parse_json_field(row.get("asset_ids")),
        "expected_channels": parse_json_field(row.get("expected_channels")),
        "questions": parse_json_field(row.get("questions")),
        "labels": parse_json_field(row.get("labels")),
    }


def event_relevant(event: dict[str, Any], asset_id: str) -> bool:
    if asset_id in event["asset_ids"]:
        return True
    if event["scope"] == "global" or event["region"] == "GLOBAL":
        return True
    region = asset_region(asset_id)
    if region == "CN" and event["region"] == "CN":
        return True
    if region == "HK" and event["region"] in {"HK", "CN"}:
        return True
    if region == "US" and event["region"] == "US":
        return True
    if region == "COMMODITY" and event["region"] in {"GLOBAL", "US"}:
        return True
    return False


def load_events_for_asset(asset_id: str, start: str, end: str) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT * FROM events
               WHERE event_date >= ? AND event_date <= ?
               ORDER BY event_date ASC, reliability_score DESC""",
            (start, end),
        ).fetchall()
        events = [normalize_event(dict(row)) for row in rows]
        events = [
            event for event in events
            if "training_only" not in event["labels"] and event_relevant(event, asset_id)
        ]
        impact_rows = conn.execute(
            """SELECT * FROM event_impacts
               WHERE asset_id = ?
               ORDER BY event_date ASC, window_days ASC""",
            (asset_id,),
        ).fetchall()
    finally:
        conn.close()

    impacts_by_event: dict[str, list[dict[str, Any]]] = {}
    for row in impact_rows:
        impact = dict(row)
        impacts_by_event.setdefault(impact["event_id"], []).append(impact)
    return events, impacts_by_event


def index_at_or_after(dates: list[str], event_date: str) -> int | None:
    for idx, date in enumerate(dates):
        if date >= event_date:
            return idx
    return None


def event_sentiment(event: dict[str, Any]) -> float:
    text = f"{event.get('title', '')} {event.get('summary', '')}".lower()
    pos = sum(1 for word in POSITIVE_EVENT_WORDS if word.lower() in text)
    neg = sum(1 for word in NEGATIVE_EVENT_WORDS if word.lower() in text)
    if pos == 0 and neg == 0:
        if event.get("risk_level") == "high" and event.get("category") in {"regulation", "company_disclosure", "geopolitics"}:
            return -0.4
        if event.get("risk_level") == "medium" and event.get("category") == "geopolitics":
            return -0.25
        return 0.0
    return clamp((pos - neg) / max(pos + neg, 1))


def risk_norm(event: dict[str, Any]) -> float:
    return {"high": 1.0, "medium": 0.6, "low": 0.25}.get(event.get("risk_level"), 0.25)


def relevance_norm(event: dict[str, Any], asset_id: str) -> float:
    if asset_id in event.get("asset_ids", []):
        return 1.0
    if event.get("scope") == "market":
        return 0.65
    if event.get("scope") == "global":
        return 0.55
    return 0.45


def is_gold_asset(asset_id: str | None) -> bool:
    return bool(asset_id and asset_id.startswith("gold_"))


def is_geopolitical_event(event: dict[str, Any]) -> bool:
    text = f"{event.get('title', '')} {event.get('summary', '')}".lower()
    channels = {str(v).lower() for v in event.get("expected_channels", [])}
    tags = {str(v).lower() for v in event.get("risk_tags", [])}
    category = str(event.get("category", "")).lower()
    keywords = [
        "地缘", "外交", "制裁", "关税", "出口管制", "冲突", "战争", "停火",
        "中东", "俄乌", "台湾", "红海", "geopolitical", "sanction", "tariff",
        "export control", "ceasefire", "conflict", "war", "security council",
    ]
    return (
        category == "geopolitics"
        or "geopolitics" in channels
        or "trade_policy" in channels
        or "geopolitical_risk" in tags
        or any(keyword in text for keyword in keywords)
    )


def geopolitical_event_score(event: dict[str, Any], asset_id: str) -> float:
    sentiment = event_sentiment(event)
    risk = risk_norm(event)
    rel = relevance_norm(event, asset_id)
    if sentiment == 0.0:
        sentiment = -0.35 * risk

    # Risk-off geopolitical pressure is usually negative for equities, but can
    # support gold. De-escalation does the opposite, with a smaller gold weight.
    if is_gold_asset(asset_id):
        raw = -sentiment if sentiment < 0 else -0.6 * sentiment
    else:
        raw = sentiment
    return clamp(raw * (0.45 + 0.55 * rel))


def build_geopolitical_series(asset_id: str | None, dates: list[str], lookback_days: int = 10) -> list[dict[str, Any]]:
    if not asset_id or not dates:
        return []
    series = [
        {"score": 0.0, "event_count": 0, "latest_title": "", "latest_date": ""}
        for _ in dates
    ]
    try:
        events, _ = load_events_for_asset(asset_id, dates[0], dates[-1])
    except Exception:
        return series

    for event in events:
        if not is_geopolitical_event(event):
            continue
        idx = index_at_or_after(dates, event["event_date"])
        if idx is None:
            continue
        base = geopolitical_event_score(event, asset_id)
        for j in range(idx, min(len(series), idx + lookback_days)):
            decay = 0.82 ** (j - idx)
            series[j]["score"] += base * decay
            series[j]["event_count"] += 1
            if not series[j]["latest_date"] or event["event_date"] >= series[j]["latest_date"]:
                series[j]["latest_date"] = event["event_date"]
                series[j]["latest_title"] = event["title"]

    for entry in series:
        entry["score"] = round(clamp(entry["score"]), 3)
    return series


def formula_for_category(category: str) -> dict[str, Any]:
    return EVENT_FORMULAS.get(category, EVENT_FORMULAS["default"])


def formula_text(profile: dict[str, Any]) -> str:
    terms = [f"{weight:.2f}*{name}" for name, weight in profile["weights"].items()]
    return "cycle_direction_score = " + " + ".join(terms)


def event_components(event: dict[str, Any], asset_id: str, factors: dict[str, dict[str, Any]]) -> dict[str, float]:
    rel = event.get("reliability_score", 1) / 5
    risk = risk_norm(event)
    sentiment = event_sentiment(event)
    event_bias = sentiment * (0.5 + 0.5 * rel) * (0.5 + 0.5 * risk)
    return {
        "event_bias": round(clamp(event_bias), 3),
        "trend": factors["trend"]["score"],
        "momentum": factors["momentum"]["score"],
        "volatility": factors["volatility"]["score"],
        "volume": factors["volume"]["score"],
        "support_resistance": factors["support_resistance"]["score"],
        "cross_asset": factors["cross_asset"]["score"],
        "geopolitics": factors["geopolitics"]["score"],
        "reliability": round(rel, 3),
        "risk_intensity": round(risk, 3),
        "relevance": round(relevance_norm(event, asset_id), 3),
        "sentiment": round(sentiment, 3),
    }


def cycle_prediction_score(components: dict[str, float], profile: dict[str, Any]) -> float:
    score = 0.0
    for name, weight in profile["weights"].items():
        score += components.get(name, 0.0) * weight
    return round(clamp(score), 3)


def impact_by_window(impacts: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    return {int(impact["window_days"]): impact for impact in impacts}


def available_horizon(profile_horizon: int, impacts: dict[int, dict[str, Any]]) -> int | None:
    if profile_horizon in impacts:
        return profile_horizon
    available = [window for window in EVENT_WINDOWS if window in impacts]
    return max(available) if available else None


def influence_scores(
    event: dict[str, Any],
    asset_id: str,
    impacts: dict[int, dict[str, Any]],
    predicted_dir: int,
    test_horizon: int | None,
) -> dict[str, Any]:
    returns = [impact.get("asset_return") for impact in impacts.values() if impact.get("asset_return") is not None]
    abnormal = [impact.get("abnormal_return") for impact in impacts.values() if impact.get("abnormal_return") is not None]

    realized_impact = min(1.0, max([abs(value) for value in returns] or [0.0]) * 12)
    abnormality = min(1.0, max([abs(value) for value in abnormal] or [0.0]) * 12)
    signs = [direction(value, deadband=0.001) for value in returns]
    signs = [sign for sign in signs if sign != 0]
    persistence = 0.0
    if signs:
        persistence = max(signs.count(1), signs.count(-1)) / len(signs)

    technical_alignment = 0.5
    if test_horizon is not None and test_horizon in impacts:
        realized_dir = direction(impacts[test_horizon].get("asset_return"), deadband=0.001)
        if predicted_dir != 0 and realized_dir != 0:
            technical_alignment = 1.0 if predicted_dir == realized_dir else 0.0

    scores = {
        "reliability": event.get("reliability_score", 1) / 5,
        "risk_intensity": risk_norm(event),
        "asset_relevance": relevance_norm(event, asset_id),
        "realized_impact": realized_impact,
        "abnormality": abnormality,
        "persistence": persistence,
        "technical_alignment": technical_alignment,
    }
    influence = (
        scores["realized_impact"] * 0.28
        + scores["abnormality"] * 0.22
        + scores["persistence"] * 0.16
        + scores["asset_relevance"] * 0.14
        + scores["risk_intensity"] * 0.10
        + scores["reliability"] * 0.10
    )
    return {
        "influence_score": round(influence * 100, 1),
        "factor_scores": {key: round(value * 100, 1) for key, value in scores.items()},
    }


def is_major_event(event: dict[str, Any], impacts: dict[int, dict[str, Any]]) -> bool:
    if not impacts:
        return False
    category = event.get("category", "general")
    if category in {"macro_policy", "company_disclosure", "regulation", "sector_cycle", "global_macro", "geopolitics"}:
        return True
    if event.get("risk_level") in {"high", "medium"} and event.get("reliability_score", 1) >= 4:
        return True
    max_abs = max([abs(impact.get("asset_return") or 0.0) for impact in impacts.values()] or [0.0])
    return max_abs >= 0.03


def build_event_cycle_tests(asset_id: str, ctx: dict[str, Any], max_cycles: int = 24) -> dict[str, Any]:
    dates = ctx["dates"]
    events, raw_impacts = load_events_for_asset(asset_id, dates[0], dates[-1])
    cycles = []
    for event in events:
        impact_map = impact_by_window(raw_impacts.get(event["id"], []))
        if not is_major_event(event, impact_map):
            continue
        idx = index_at_or_after(dates, event["event_date"])
        if idx is None or idx >= len(dates):
            continue
        factors_at_event = score_all_factors(ctx, idx)
        profile = formula_for_category(event.get("category", "general"))
        horizon = available_horizon(int(profile["horizon"]), impact_map)
        components = event_components(event, asset_id, factors_at_event)
        pred_score = cycle_prediction_score(components, profile)
        pred_dir = direction(pred_score, deadband=0.08)
        forecast_horizon = horizon or int(profile["horizon"])
        event_confidence = min(1.0, 0.35 + components.get("relevance", 0.0) * 0.35 + components.get("risk_intensity", 0.0) * 0.20)
        event_forecast = forecast_for_horizon(ctx, idx, pred_score, event_confidence, forecast_horizon)

        realized_return = None
        realized_dir = 0
        correct = None
        if horizon is not None:
            realized_return = impact_map[horizon].get("asset_return")
            realized_dir = direction(realized_return, deadband=0.001)
            correct = None if pred_dir == 0 or realized_dir == 0 else pred_dir == realized_dir

        influence = influence_scores(event, asset_id, impact_map, pred_dir, horizon)
        cycles.append({
            "event_id": event["id"],
            "event_date": event["event_date"],
            "market_date": dates[idx],
            "title": event["title"],
            "category": event.get("category", "general"),
            "risk_level": event.get("risk_level", "low"),
            "reliability_score": event.get("reliability_score", 1),
            "source": event.get("source_name", ""),
            "source_url": event.get("source_url", ""),
            "formula_name": profile["name"],
            "formula": formula_text(profile),
            "test_horizon_days": horizon,
            "components": components,
            "prediction": {
                "direction_score": pred_score,
                "signal": signal_from_score(pred_score),
                "predicted_direction": pred_dir,
                "expected_return": event_forecast["expected_return"],
                "expected_price": event_forecast["expected_price"],
                "forecast": event_forecast,
            },
            "realized": {
                "return": realized_return,
                "direction": realized_dir,
                "windows": {
                    str(window): {
                        "return": impact.get("asset_return"),
                        "abnormal_return": impact.get("abnormal_return"),
                        "future_date": impact.get("future_date"),
                    }
                    for window, impact in sorted(impact_map.items())
                },
            },
            "test": {
                "correct": correct,
                "status": "tested" if correct is not None else "neutral_or_partial",
            },
            **influence,
        })

    cycles.sort(key=lambda row: (row["event_date"], row["influence_score"]), reverse=True)
    tested = [cycle for cycle in cycles if cycle["test"]["correct"] is not None]
    correct = sum(1 for cycle in tested if cycle["test"]["correct"])
    by_category: dict[str, dict[str, Any]] = {}
    for cycle in tested:
        bucket = by_category.setdefault(cycle["category"], {"tested": 0, "correct": 0})
        bucket["tested"] += 1
        bucket["correct"] += 1 if cycle["test"]["correct"] else 0
    for bucket in by_category.values():
        bucket["accuracy"] = round(bucket["correct"] / max(bucket["tested"], 1), 3)

    return {
        "general_formula": (
            "每个重大事件周期先取事件日或之后第一个交易日的因子分量；"
            "cycle_direction_score = sum(profile_weight_i * component_i)。"
            "检验时比较预测方向与该事件公式周期内实际收益方向。"
            "影响分数只用于事后观察，综合实际影响、异常收益、持续性、资产相关性、风险强度与来源可信度。"
        ),
        "formula_profiles": {
            key: {
                "name": value["name"],
                "horizon": value["horizon"],
                "formula": formula_text(value),
                "weights": value["weights"],
            }
            for key, value in EVENT_FORMULAS.items()
        },
        "summary": {
            "major_event_count": len(cycles),
            "returned_count": min(len(cycles), max_cycles),
            "tested_count": len(tested),
            "correct_count": correct,
            "accuracy": round(correct / len(tested), 3) if tested else None,
            "by_category": by_category,
        },
        "cycles": cycles[:max_cycles],
    }


def predict(asset_id: str, benchmark_id: str | None = None) -> dict[str, Any]:
    started = time.perf_counter()
    rows = get_prices(asset_id)
    if len(rows) < 60:
        return {"error": f"Need at least 60 data points, got {len(rows)}", "asset_id": asset_id}

    ctx = build_context(rows, benchmark_id, asset_id)
    closes = ctx["closes"]
    idx = len(closes) - 1

    signal_rows_by_factor: dict[str, list[dict[str, Any]]] = {name: [] for name in FACTOR_SCORERS}
    for t in range(len(closes)):
        scores = score_all_factors(ctx, t)
        for name, score in scores.items():
            signal_rows_by_factor[name].append(score)

    accuracy_rows = {
        name: backtest_accuracy(signal_rows, closes)
        for name, signal_rows in signal_rows_by_factor.items()
    }
    dynamic_weights = softmax({name: coverage_adjusted_skill(row) for name, row in accuracy_rows.items()})
    dynamic_weights = merge_weights(dynamic_weights)

    factors = score_all_factors(ctx, idx)
    direction_score = weighted_direction(factors, dynamic_weights)
    confidence = confidence_score(factors, dynamic_weights)
    return_forecast = build_return_forecast(ctx, idx, direction_score, confidence)
    event_cycle_tests = build_event_cycle_tests(asset_id, ctx)

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    return {
        "asset_id": asset_id,
        "date": ctx["dates"][idx],
        "last_close": closes[idx],
        "data_points": len(rows),
        "prediction": {
            "direction_score": direction_score,
            "confidence": confidence,
            "signal": signal_from_score(direction_score),
            "expected_return_5d": return_forecast["forecasts"][0]["expected_return"],
            "expected_price_5d": return_forecast["forecasts"][0]["expected_price"],
            "expected_return_20d": return_forecast["forecasts"][1]["expected_return"],
            "expected_price_20d": return_forecast["forecasts"][1]["expected_price"],
        },
        "return_forecast": return_forecast,
        "factors": {
            name: {
                **factors[name],
                "weight": dynamic_weights[name],
                "baseline_weight": DEFAULT_WEIGHTS[name],
                "accuracy": round(accuracy_rows[name]["accuracy"], 3),
                "coverage": round(accuracy_rows[name]["coverage"], 3),
                "contribution": round(factors[name]["score"] * dynamic_weights[name], 3),
            }
            for name in dynamic_weights
        },
        "weights": {
            "dynamic": dynamic_weights,
            "baseline": DEFAULT_WEIGHTS,
        },
        "event_cycle_tests": event_cycle_tests,
        "benchmark": benchmark_id or "none",
        "runtime_ms": elapsed_ms,
        "notes": [
            "This is a rule-based training model, not investment advice.",
            "Event influence scores are post-event observations and do not prove causality.",
        ],
    }


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] != "compute":
        print(json.dumps({"error": "Usage: predict.py compute <asset_id> [benchmark_id]"}))
        sys.exit(1)

    result = predict(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    print(json.dumps(result, ensure_ascii=False, indent=2))
