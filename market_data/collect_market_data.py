from __future__ import annotations

import argparse
import concurrent.futures
import csv
import datetime as dt
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# Ensure project root is on sys.path for share.utils imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from share.utils import load_json, save_json, to_float, epoch, StateManager, setup_logging

from data.db import upsert_asset, insert_prices, log_collection


BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config" / "assets.json"
LATEST_DIR = BASE_DIR / "data" / "latest"
REPORT_DIR = BASE_DIR / "reports"
STATE_DIR = BASE_DIR / "state"

logger = setup_logging("collect_market_data")


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------


def request_json(url: str, user_agent: str, timeout: int, referer: str = "https://finance.yahoo.com/") -> dict[str, Any]:
    req = Request(url, headers={
        "User-Agent": user_agent or "Mozilla/5.0",
        "Accept": "application/json,text/plain,*/*",
        "Referer": referer,
        "Connection": "close",
    })
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8"))


def request_json_with_retry(url: str, user_agent: str, timeout: int, referer: str, attempts: int = 3) -> dict[str, Any]:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return request_json(url, user_agent, timeout, referer)
        except Exception as exc:
            last_error = exc
            time.sleep(0.8 + attempt * 0.8)
    raise RuntimeError(str(last_error))


# ---------------------------------------------------------------------------
# Data helpers
# ---------------------------------------------------------------------------


def get_num(values: Any, idx: int, default: float | None = None) -> float | None:
    """Safely extract a numeric value from a list at *idx*."""
    if not isinstance(values, list) or idx >= len(values):
        return default
    return to_float(values[idx], default=default)


def add_metadata(row: dict[str, Any], asset: dict[str, Any], source: str) -> dict[str, Any]:
    """Attach asset metadata to *row* and return a **new** dict (no mutation)."""
    return {
        **row,
        "asset_id": asset["id"],
        "symbol": asset["symbol"],
        "name": asset["name"],
        "asset_class": asset["asset_class"],
        "currency": asset["currency"],
        "source": source,
        "training_reason": asset.get("training_reason", ""),
    }


def get_fetch_start(last_date: str | None, default_start: str) -> str:
    """Return the effective start date for fetching.

    If a *last_date* is known (from a previous incremental run), go back one
    extra day so we catch any late-arriving data.  Deduplication in
    :func:`merge_new_rows` handles overlaps.
    """
    if last_date is None:
        return default_start
    d = dt.datetime.strptime(last_date, "%Y-%m-%d") - dt.timedelta(days=1)
    return d.strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# Provider fetchers
# ---------------------------------------------------------------------------


def fetch_yahoo(asset: dict[str, Any], config: dict[str, Any], start_date: str | None = None) -> list[dict[str, Any]]:
    """Fetch daily OHLCV from Yahoo Chart for *asset*.

    Accepts an optional *start_date* override (YYYY-MM-DD) for incremental
    collection; defaults to ``config["start_date"]``.
    """
    effective_start = get_fetch_start(start_date, config["start_date"])
    start = epoch(effective_start)
    end = int((dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=3)).timestamp())
    symbol = asset.get("query_symbol") or asset["symbol"]
    params = {
        "period1": start,
        "period2": end,
        "interval": "1d",
        "events": "history",
        "includeAdjustedClose": "true",
    }
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?{urlencode(params)}"
    data = request_json(url, config["user_agent"], config["request_timeout_seconds"], "https://finance.yahoo.com/")
    result = data.get("chart", {}).get("result") or []
    if not result:
        err = data.get("chart", {}).get("error")
        raise RuntimeError(f"Yahoo 无结果：{err}")
    result = result[0]
    timestamps = result.get("timestamp") or []
    quote = (result.get("indicators", {}).get("quote") or [{}])[0]
    adj = (result.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose") or []
    rows = []
    for idx, ts in enumerate(timestamps):
        row = {
            "date": dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc).date().isoformat(),
            "open": get_num(quote.get("open"), idx),
            "high": get_num(quote.get("high"), idx),
            "low": get_num(quote.get("low"), idx),
            "close": get_num(quote.get("close"), idx),
            "volume": get_num(quote.get("volume"), idx, default=0),
            "adj_close": get_num(adj, idx),
        }
        if all(row.get(k) is not None for k in ("date", "open", "high", "low", "close")):
            rows.append(add_metadata(row, asset, "Yahoo Chart"))
    return rows


def fetch_eastmoney(asset: dict[str, Any], config: dict[str, Any], start_date: str | None = None) -> list[dict[str, Any]]:
    """Fetch daily OHLCV from EastMoney K-line API for *asset*.

    Accepts an optional *start_date* override (YYYY-MM-DD) for incremental
    collection; defaults to ``config["start_date"]``.
    """
    effective_start = get_fetch_start(start_date, config["start_date"])
    beg = effective_start.replace("-", "")
    params = {
        "secid": asset["secid"],
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
        "klt": "101",
        "fqt": "1",
        "beg": beg,
        "end": "20500101",
    }
    url = f"https://push2his.eastmoney.com/api/qt/stock/kline/get?{urlencode(params)}"
    data = request_json_with_retry(
        url,
        config["user_agent"],
        config["request_timeout_seconds"],
        "https://quote.eastmoney.com/",
    )
    payload = data.get("data") or {}
    klines = payload.get("klines") or []
    if not klines:
        raise RuntimeError(f"东方财富无 K 线：{asset['secid']}")
    rows = []
    for line in klines:
        parts = line.split(",")
        if len(parts) < 6:
            continue
        row = {
            "date": parts[0],
            "open": to_float(parts[1]),
            "close": to_float(parts[2]),
            "high": to_float(parts[3]),
            "low": to_float(parts[4]),
            "volume": to_float(parts[5]),
            "adj_close": to_float(parts[2]),
        }
        if all(row.get(k) is not None for k in ("date", "open", "high", "low", "close")):
            rows.append(add_metadata(row, asset, "EastMoney Kline"))
    return rows


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------


def load_existing_csv(path: Path) -> list[dict[str, Any]]:
    """Load rows from an existing CSV file.  Returns an empty list if missing."""
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def merge_new_rows(existing: list[dict[str, Any]], new_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge *new_rows* into *existing*, deduplicating by ``date``.

    Returns the combined list sorted by date.  *existing* is modified in place
    (caller owns the list).
    """
    seen = {r["date"] for r in existing}
    for row in new_rows:
        if row["date"] not in seen:
            existing.append(row)
            seen.add(row["date"])
    existing.sort(key=lambda x: x["date"])
    return existing


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    """Write *rows* to *path* as a UTF-8 BOM CSV with the standard field order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = [
        "date", "open", "high", "low", "close", "volume", "adj_close",
        "asset_id", "symbol", "name", "asset_class", "currency", "source", "training_reason",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


# ---------------------------------------------------------------------------
# Single-asset fetch wrapper  (for concurrent execution)
# ---------------------------------------------------------------------------


def fetch_asset(args: tuple[dict[str, Any], dict[str, Any], str | None]) -> tuple[dict[str, Any], list[dict[str, Any]] | None, str | None]:
    """Fetch data for a single asset.

    This is the unit of work submitted to the ``ThreadPoolExecutor``.
    Returns ``(asset, rows, error_message)``.

    On success *error_message* is ``None`` and *rows* is the list of fetched
    rows.  On failure *rows* is ``None`` and *error_message* is the error text.
    """
    asset, config, last_date = args
    try:
        logger.info("正在采集 %s (%s) …", asset["name"], asset["symbol"])
        if asset["provider"] == "yahoo_chart":
            rows = fetch_yahoo(asset, config, last_date)
        elif asset["provider"] == "eastmoney_kline":
            try:
                rows = fetch_eastmoney(asset, config, last_date)
            except Exception:
                if asset.get("fallback_provider") != "yahoo_chart" or not asset.get("fallback_symbol"):
                    raise
                fallback = dict(asset)
                fallback["query_symbol"] = asset["fallback_symbol"]
                rows = fetch_yahoo(fallback, config, last_date)
        else:
            raise RuntimeError(f"未知 provider：{asset['provider']}")
        rows.sort(key=lambda x: x["date"])
        if not rows:
            raise RuntimeError("无有效行")
        logger.info("%s: 取得 %d 行", asset["id"], len(rows))
        return asset, rows, None
    except Exception as exc:
        logger.error("%s 采集失败：%s", asset["id"], exc)
        return asset, None, str(exc)


# ---------------------------------------------------------------------------
# Collect
# ---------------------------------------------------------------------------


def collect(config: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Fetch daily OHLCV data for every asset in *config*.

    Uses ``ThreadPoolExecutor`` for concurrent fetching and
    ``StateManager`` for incremental collection tracking (per-asset
    ``last_date``).

    Returns ``(all_rows, summaries, issues)``.
    """
    # ── Read incremental state ────────────────────────────────────────
    state_mgr = StateManager(STATE_DIR / "last_run.json")
    last_dates: dict[str, str] = {}  # asset_id → last_date
    try:
        state = state_mgr.read()
        for asset_id, info in state.get("assets", {}).items():
            if isinstance(info, dict) and "last_date" in info:
                last_dates[asset_id] = info["last_date"]
    except (json.JSONDecodeError, OSError):
        logger.warning("无法读取上次运行状态（可能为旧格式），将进行完整采集")
        last_dates = {}

    # ── Prepare per-asset arguments ───────────────────────────────────
    asset_args = [
        (asset, config, last_dates.get(asset["id"]))
        for asset in config["assets"]
    ]

    all_rows: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []
    issues: list[str] = []

    # ── Concurrent fetch ──────────────────────────────────────────────
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        fut_map = {executor.submit(fetch_asset, args): args[0] for args in asset_args}
        for future in concurrent.futures.as_completed(fut_map):
            asset = fut_map[future]
            try:
                _, rows, error = future.result(timeout=120)
            except Exception as exc:
                error = str(exc)
                rows = None

            if error:
                issues.append(f"{asset['id']} 采集失败：{error}")
                summaries.append({
                    "asset_id": asset["id"],
                    "name": asset["name"],
                    "ok": False,
                    "issue": error,
                })
                continue

            # ── Merge with existing historical CSV ────────────────────
            csv_path = LATEST_DIR / f"{asset['id']}.csv"
            existing = load_existing_csv(csv_path)
            merged = merge_new_rows(existing, rows)
            write_csv(csv_path, merged)
            all_rows.extend(merged)

            # ── Dual-write to SQLite ────────────────────────────────
            try:
                upsert_asset(asset)
                db_count = insert_prices(asset["id"], merged)
                logger.info("DB insert: %s → %d rows", asset["id"], db_count)
            except Exception as exc:
                logger.warning("DB write failed for %s: %s", asset["id"], exc)

            summaries.append(make_summary(asset, merged, ok=True))

    # ── Write combined CSV ────────────────────────────────────────────
    all_rows.sort(key=lambda x: (x["asset_id"], x["date"]))
    write_csv(LATEST_DIR / "training_watchlist_latest.csv", all_rows)
    return all_rows, summaries, issues


# ---------------------------------------------------------------------------
# Summary & Report
# ---------------------------------------------------------------------------


def make_summary(asset: dict[str, Any], rows: list[dict[str, Any]], ok: bool) -> dict[str, Any]:
    first = rows[0]
    last = rows[-1]
    close0 = float(first["close"])
    close1 = float(last["close"])
    total_return = close1 / close0 - 1 if close0 else 0
    return {
        "asset_id": asset["id"],
        "symbol": asset["symbol"],
        "name": asset["name"],
        "asset_class": asset["asset_class"],
        "currency": asset["currency"],
        "ok": ok,
        "rows": len(rows),
        "start": first["date"],
        "end": last["date"],
        "last_close": close1,
        "total_return": total_return,
        "source": last["source"],
        "training_reason": asset.get("training_reason", ""),
    }


def render_report(summaries: list[dict[str, Any]], issues: list[str]) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    path = REPORT_DIR / f"market_data_{today}.md"
    lines = [
        f"# 训练行情采集报告 - {today}",
        "",
        "用途：生成本地 CSV，用于模拟判断和可视化训练；不构成投资建议，不连接交易账户。",
        "",
        "## 输出文件",
        "",
        f"- 汇总 CSV：`{LATEST_DIR / 'training_watchlist_latest.csv'}`",
        "- 单标的 CSV：`market_data/data/latest/*.csv`",
        "",
        "## 采集结果",
        "",
        "| 标的 | 名称 | 类型 | 行数 | 区间 | 最新收盘 | 区间收益 | 来源 |",
        "|---|---|---|---:|---|---:|---:|---|",
    ]
    for s in summaries:
        if not s.get("ok"):
            lines.append(f"| {s['asset_id']} | {s['name']} | - | - | 失败 | - | - | {s.get('issue', '')} |")
            continue
        lines.append(
            f"| {s['symbol']} | {s['name']} | {s['asset_class']} | {s['rows']} | "
            f"{s['start']} 至 {s['end']} | {s['last_close']:.4f} | {s['total_return'] * 100:.2f}% | {s['source']} |"
        )
    lines += [
        "",
        "## 模拟判断训练问题",
        "",
        "- 哪个标的波动最明显？它是资产本身风险，还是近期市场情绪？",
        "- 黄金、纳斯达克、A 股科技、新能源之间是否同涨同跌？这说明相关性还是偶然？",
        "- 你能不能先只看图写出三个观察，再去查公告、宏观或行业资料？",
        "- 如果某个标的涨幅最大，你会先问估值、业绩、政策，还是只看 K 线？",
        "- 如果某个标的回撤最大，它是否超出你的模拟承受范围？",
        "",
        "## 数据源边界",
        "",
        "- A 股日线优先来自东方财富公开 K 线接口；接口失败时使用 Yahoo Chart 作为后备。",
        "- 美股、港股、黄金期货来自 Yahoo Chart 公开接口。",
        "- 这些数据适合学习和模拟分析；真实交易前应核对交易所、券商或付费数据源。",
    ]
    if issues:
        lines += ["", "## 采集问题", ""]
        for issue in issues:
            lines.append(f"- {issue}")
    path.write_text("\n".join(lines), encoding="utf-8-sig")
    return path


# ---------------------------------------------------------------------------
# State persistence  (per-asset incremental tracking)
# ---------------------------------------------------------------------------


def save_state(rows: list[dict[str, Any]], summaries: list[dict[str, Any]], issues: list[str], report: Path) -> None:
    """Persist collection-state metadata.

    Stores per-asset ``last_date`` and ``last_close`` so the next run can
    fetch incrementally.
    """
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    assets_state: dict[str, dict[str, Any]] = {}
    for s in summaries:
        if s.get("ok"):
            assets_state[s["asset_id"]] = {
                "last_date": s["end"],
                "last_close": s["last_close"],
            }
    payload = {
        "last_run": dt.datetime.now().isoformat(timespec="seconds"),
        "row_count": len(rows),
        "asset_count": len(summaries),
        "issues": issues,
        "report": str(report),
        "combined_csv": str(LATEST_DIR / "training_watchlist_latest.csv"),
        "assets": assets_state,
    }
    save_json(STATE_DIR / "last_run.json", payload)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main() -> int:
    parser = argparse.ArgumentParser(description="收集训练用市场行情 CSV。")
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    args = parser.parse_args()
    config = load_json(args.config)

    t0 = time.monotonic()
    rows, summaries, issues = collect(config)
    elapsed_ms = int((time.monotonic() - t0) * 1000)

    report = render_report(summaries, issues)
    save_state(rows, summaries, issues, report)

    # Collection audit log
    try:
        log_collection(len(summaries), len(rows), issues, elapsed_ms)
    except Exception:
        pass

    logger.info("Collection complete: %d rows, %d assets, %d issues, %dms",
                len(rows), len(summaries), len(issues), elapsed_ms)
    print(f"Combined CSV: {LATEST_DIR / 'training_watchlist_latest.csv'}")
    print(f"Report: {report}")
    print(f"Rows: {len(rows)}; Assets: {len(summaries)}; Issues: {len(issues)}")
    return 0 if rows else 1


if __name__ == "__main__":
    raise SystemExit(main())
