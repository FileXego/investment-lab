from __future__ import annotations

import argparse
import datetime as dt
from email.utils import parsedate_to_datetime
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from automation.investment_intel import (
    classify_item,
    classify_rumor,
    collect_items,
    pick_cold_prompts,
    read_rumors,
)
from data.db import (
    ensure_schema,
    get_assets,
    get_prices,
    log_event_collection,
    upsert_event,
    upsert_event_impact,
)
from share.utils import StateManager, load_json, save_json, setup_logging


logger = setup_logging("collect_events")

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SOURCES = BASE_DIR / "config" / "sources.json"
DEFAULT_RULES = BASE_DIR / "config" / "rules.json"
DEFAULT_RUMORS = BASE_DIR / "config" / "rumors_inbox.txt"
DEFAULT_STATE_DIR = BASE_DIR / "events_state"
DEFAULT_REPORT_DIR = BASE_DIR / "events_reports"
DEFAULT_OUT_DIR = BASE_DIR / "events"

IMPACT_WINDOWS = [1, 3, 5, 20]


ASSET_KEYWORDS = {
    "gold_futures_gc": ["黄金", "gold", "美元", "美联储", "利率", "通胀", "cpi", "ppi", "地缘", "避险", "real yield", "yield", "geopolitical", "war", "conflict", "sanction", "ceasefire", "middle east", "red sea", "ukraine"],
    "gold_etf_gld": ["黄金", "gold", "美元", "美联储", "利率", "通胀", "cpi", "ppi", "地缘", "避险", "real yield", "yield", "geopolitical", "war", "conflict", "sanction", "ceasefire", "middle east", "red sea", "ukraine"],
    "sp500_spy": ["美股", "美国", "fed", "federal reserve", "inflation", "rates", "sec", "s&p", "sp500", "tariff", "geopolitical", "sanction", "trade war", "export control", "conflict"],
    "nasdaq_qqq": ["科技", "纳斯达克", "nasdaq", "ai", "芯片", "半导体", "fed", "inflation", "rates", "出口管制", "export control", "sanction", "tariff", "geopolitical"],
    "us_aapl": ["apple", "苹果", "iphone", "消费电子", "关税", "供应链"],
    "us_msft": ["microsoft", "微软", "azure", "cloud", "ai", "软件"],
    "us_nvda": ["nvidia", "英伟达", "gpu", "ai", "芯片", "半导体", "出口管制", "export control", "sanction", "trade restriction"],
    "hk_tencent": ["腾讯", "tencent", "平台经济", "游戏", "互联网", "监管", "中国科技"],
    "hk_alibaba": ["阿里", "alibaba", "电商", "云", "平台经济", "消费", "监管"],
    "cn_smic": ["中芯", "smic", "半导体", "芯片", "出口管制", "科技", "制造", "export control", "sanction", "technology restriction"],
    "cn_catl": ["宁德", "catl", "电池", "新能源", "储能", "汽车", "价格战"],
    "cn_byd": ["比亚迪", "byd", "汽车", "新能源", "ev", "出口", "关税", "价格战", "tariff", "trade", "sanction"],
    "cn_zte": ["中兴", "zte", "通信", "5g", "出口管制", "科技"],
}

BROAD_MARKET_KEYWORDS = {
    "cn": ["中国", "央行", "证监会", "上交所", "深交所", "a股", "pmi", "cpi", "ppi", "gdp", "社融", "信贷", "人民币", "外交", "制裁", "关税", "出口管制", "geopolitical", "sanction", "tariff", "export control"],
    "hk": ["香港", "港股", "恒生", "南向", "互联网", "中国"],
    "us": ["美国", "fed", "federal reserve", "sec", "nasdaq", "s&p", "inflation", "rates", "美元", "sanction", "tariff", "export control", "geopolitical", "conflict"],
    "commodity": ["黄金", "gold", "美元", "利率", "通胀", "地缘", "避险", "war", "conflict", "sanction", "ceasefire", "middle east", "red sea"],
}

CATEGORY_RULES = [
    ("macro_policy", ["货币政策", "利率", "存款准备金", "社融", "信贷", "cpi", "ppi", "gdp", "pmi", "通胀", "汇率", "外汇"]),
    ("regulation", ["监管", "处罚", "风险提示", "非法", "合规", "证监会", "交易所", "sec", "disclosure"]),
    ("company_disclosure", ["公告", "年报", "季报", "业绩", "减持", "回购", "质押", "诉讼", "问询", "处罚"]),
    ("sector_cycle", ["房地产", "新能源", "半导体", "汽车", "医药", "消费", "出口", "库存", "产能", "价格战"]),
    ("geopolitics", ["地缘", "外交", "制裁", "关税", "出口管制", "冲突", "战争", "停火", "中东", "俄乌", "台湾", "红海", "sanction", "tariff", "export control", "ceasefire", "conflict", "war", "geopolitical", "security council"]),
    ("global_macro", ["imf", "world bank", "weo", "global", "trade", "tariff", "growth", "inflation"]),
    ("education", ["投资者教育", "基础知识", "风险教育", "learning", "education"]),
]

CHANNEL_RULES = [
    ("rates", ["利率", "货币政策", "存款准备金", "fed", "federal reserve", "yield"]),
    ("fx", ["汇率", "人民币", "美元", "外汇", "fx"]),
    ("demand", ["消费", "出口", "订单", "销售", "需求", "growth"]),
    ("cost", ["成本", "原材料", "能源", "价格", "ppi", "库存"]),
    ("regulation", ["监管", "处罚", "合规", "规则", "政策", "sec", "证监会"]),
    ("valuation", ["估值", "利润", "业绩", "盈利", "现金流", "回购"]),
    ("geopolitics", ["地缘", "外交", "制裁", "关税", "出口管制", "冲突", "战争", "停火", "sanction", "tariff", "export control", "ceasefire", "conflict", "war", "geopolitical"]),
    ("sentiment", ["风险提示", "避险", "恐慌", "信心", "预期"]),
]


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def parse_event_date(value: str, fallback: dt.date) -> str:
    raw = normalize_text(value)
    if not raw:
        return fallback.isoformat()

    m = re.search(r"(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})", raw)
    if m:
        y, mo, day = [int(x) for x in m.groups()]
        return dt.date(y, mo, day).isoformat()

    m = re.search(r"\b(20\d{2})(\d{2})(\d{2})\b", raw)
    if m:
        y, mo, day = [int(x) for x in m.groups()]
        return dt.date(y, mo, day).isoformat()

    try:
        parsed = parsedate_to_datetime(raw)
        if parsed:
            return parsed.date().isoformat()
    except Exception:
        pass

    m = re.search(r"\b(20\d{2})\b", raw)
    if m:
        # Annual data is not a dated market event; use collection day for chart placement.
        return fallback.isoformat()

    return fallback.isoformat()


def classify_category(item: dict[str, Any]) -> str:
    topics = {str(t).lower() for t in item.get("topics", [])}
    if "geopolitics" in topics or "international_politics" in topics or "foreign_policy" in topics or "trade_policy" in topics:
        return "geopolitics"
    if "monetary_policy" in topics or "rates" in topics or "global_macro" in topics:
        return "macro_policy"
    if "disclosure" in topics or "company" in topics or "announcements" in topics:
        return "company_disclosure"
    if "investor_protection" in topics or "fraud" in topics or "consumer_protection" in topics:
        return "regulation"
    if "education" in topics:
        return "education"

    text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
    for category, keywords in CATEGORY_RULES:
        if any(k.lower() in text for k in keywords):
            return category
    return "general"


def expected_channels(item: dict[str, Any]) -> list[str]:
    text = f"{item.get('title', '')} {item.get('summary', '')}".lower()
    hits = []
    for channel, keywords in CHANNEL_RULES:
        if any(k.lower() in text for k in keywords):
            hits.append(channel)
    return hits or ["unknown"]


def infer_asset_ids(item: dict[str, Any], assets: list[dict[str, Any]]) -> list[str]:
    text = f"{item.get('title', '')} {item.get('summary', '')} {' '.join(item.get('topics', []))}".lower()
    hits: set[str] = set()

    for asset_id, keywords in ASSET_KEYWORDS.items():
        if any(k.lower() in text for k in keywords):
            hits.add(asset_id)

    for asset in assets:
        asset_id = asset["id"]
        name = str(asset.get("name") or "").lower()
        symbol = str(asset.get("symbol") or "").lower()
        if name and name in text:
            hits.add(asset_id)
        if symbol and symbol in text:
            hits.add(asset_id)

    market_hits = []
    for market, keywords in BROAD_MARKET_KEYWORDS.items():
        if any(k.lower() in text for k in keywords):
            market_hits.append(market)

    for asset in assets:
        asset_id = asset["id"]
        if "cn" in market_hits and asset_id.startswith("cn_"):
            hits.add(asset_id)
        if "hk" in market_hits and asset_id.startswith("hk_"):
            hits.add(asset_id)
        if "us" in market_hits and (asset_id.startswith("us_") or asset_id.startswith("sp500_") or asset_id.startswith("nasdaq_")):
            hits.add(asset_id)
        if "commodity" in market_hits and asset_id.startswith("gold_"):
            hits.add(asset_id)

    return sorted(hits)


def infer_scope(item: dict[str, Any], asset_ids: list[str], category: str) -> str:
    if category == "education":
        return "training"
    if asset_ids:
        return "asset" if len(asset_ids) <= 3 else "market"
    region = str(item.get("region") or "").upper()
    return "global" if region in {"", "GLOBAL"} else "market"


def stable_event_id(item: dict[str, Any]) -> str:
    raw = f"{item.get('id', '')}|{item.get('url', '')}|{item.get('title', '')}"
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:16]


def build_event(item: dict[str, Any], assets: list[dict[str, Any]], today: dt.date) -> dict[str, Any]:
    category = classify_category(item)
    asset_ids = infer_asset_ids(item, assets)
    labels = []
    if item.get("tier", "").startswith("T4"):
        labels.append("unreliable")
    if item.get("risk_level") == "high":
        labels.append("high_risk")
    if category == "education":
        labels.append("training_only")

    return {
        "id": stable_event_id(item),
        "event_date": parse_event_date(item.get("published", ""), today),
        "event_time": "",
        "title": normalize_text(item.get("title", ""))[:240],
        "summary": normalize_text(item.get("summary", ""))[:800],
        "category": category,
        "region": item.get("region") or "GLOBAL",
        "scope": infer_scope(item, asset_ids, category),
        "source_id": item.get("source_id", ""),
        "source_name": item.get("source_name", ""),
        "authority": item.get("authority", ""),
        "source_url": item.get("url", ""),
        "tier": item.get("tier", ""),
        "reliability_score": item.get("reliability_score", 1),
        "reliability_label": item.get("reliability", ""),
        "risk_level": item.get("risk_level", "low"),
        "risk_tags": item.get("risk_tags", []),
        "asset_ids": asset_ids,
        "sectors": [],
        "expected_channels": expected_channels(item),
        "questions": (item.get("questions") if isinstance(item.get("questions"), list) else [])[:5] + [
            "这条事件改变的是事实、预期，还是流动性？",
            "如果价格已经大幅波动，市场是在消化信息，还是在过度反应？",
            "哪个后续事实最能证明你现在的判断错了？",
        ],
        "labels": labels,
    }


def rumor_event(rumor: dict[str, Any], idx: int, assets: list[dict[str, Any]], today: dt.date) -> dict[str, Any]:
    text = normalize_text(rumor["text"])
    item = {
        "id": f"rumor_{today.isoformat()}_{idx}",
        "title": text[:160],
        "summary": "",
        "published": today.isoformat(),
        "source_id": "RUMORS_INBOX",
        "source_name": "本地待核验消息箱",
        "authority": "未验证",
        "tier": "T4_UNVERIFIED",
        "region": "GLOBAL",
        "topics": ["rumor", "risk"],
        "risk_level": "high" if rumor.get("label") == "HIGH_RISK_UNVERIFIED" else "medium",
        "reliability": "低可信：未验证材料，只能作为线索，不能作为事实",
        "reliability_score": 1,
        "risk_tags": rumor.get("risk_tags", []) or ["UNVERIFIED_NEEDS_CHECK"],
        "questions": rumor.get("questions", []),
        "url": "",
    }
    event = build_event(item, assets, today)
    event["category"] = "unverified"
    event["scope"] = "manual"
    event["labels"] = sorted(set(event["labels"] + ["unreliable", "needs_check"]))
    return event


def cold_prompt_event(prompt: dict[str, str], idx: int, today: dt.date) -> dict[str, Any]:
    return {
        "id": f"cold_{today.isoformat()}_{idx}",
        "event_date": today.isoformat(),
        "event_time": "",
        "title": f"冷门敏感性训练：{prompt['topic']}",
        "summary": prompt["prompt"],
        "category": "cold_training",
        "region": "GLOBAL",
        "scope": "training",
        "source_id": "COLD_PROMPT_RULES",
        "source_name": "本地训练规则",
        "authority": "训练规则",
        "source_url": "",
        "tier": "T2_INVESTOR_EDU",
        "reliability_score": 4,
        "reliability_label": "训练项：用于提醒不常被新手注意的风险边界",
        "risk_level": "medium",
        "risk_tags": ["SENSITIVITY_TRAINING"],
        "asset_ids": [],
        "sectors": [],
        "expected_channels": ["unknown"],
        "questions": [
            "这个冷门点为什么可能在极端行情里突然变重要？",
            "你有没有把它误当成小概率、所以完全不看？",
            "它和现金流、合规、流动性或估值哪一项有关？",
        ],
        "labels": ["cold_prompt", "training_only"],
    }


def price_at_or_after(rows: list[dict[str, Any]], date_str: str) -> tuple[int, dict[str, Any]] | None:
    for idx, row in enumerate(rows):
        if row["date"] >= date_str and row.get("close") is not None:
            return idx, row
    return None


def benchmark_for(asset_id: str) -> str:
    if asset_id.startswith(("us_", "nasdaq_")):
        return "sp500_spy"
    return ""


def compute_return(rows: list[dict[str, Any]], start_date: str, window: int) -> tuple[str, float] | None:
    hit = price_at_or_after(rows, start_date)
    if not hit:
        return None
    idx, start = hit
    target_idx = idx + window
    if target_idx >= len(rows):
        return None
    start_close = float(start["close"])
    future = rows[target_idx]
    future_close = float(future["close"])
    if start_close <= 0:
        return None
    return future["date"], future_close / start_close - 1


def compute_impacts(events: list[dict[str, Any]], assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prices_by_asset = {asset["id"]: get_prices(asset["id"]) for asset in assets}
    impacts: list[dict[str, Any]] = []
    all_asset_ids = [asset["id"] for asset in assets]

    for event in events:
        if "training_only" in event.get("labels", []):
            continue
        target_assets = event["asset_ids"] or all_asset_ids
        for asset_id in target_assets:
            rows = prices_by_asset.get(asset_id) or []
            hit = price_at_or_after(rows, event["event_date"])
            if not hit:
                continue
            idx, start = hit
            asset_close = float(start["close"])
            benchmark_id = benchmark_for(asset_id)
            benchmark_rows = prices_by_asset.get(benchmark_id, []) if benchmark_id else []

            for window in IMPACT_WINDOWS:
                if idx + window >= len(rows):
                    continue
                future = rows[idx + window]
                asset_return = float(future["close"]) / asset_close - 1 if asset_close else None
                benchmark_return = None
                abnormal_return = None
                if benchmark_rows:
                    bench = compute_return(benchmark_rows, event["event_date"], window)
                    if bench:
                        _, benchmark_return = bench
                        abnormal_return = asset_return - benchmark_return if asset_return is not None else None

                impacts.append({
                    "event_id": event["id"],
                    "asset_id": asset_id,
                    "window_days": window,
                    "event_date": event["event_date"],
                    "asset_close": asset_close,
                    "future_date": future["date"],
                    "future_close": float(future["close"]),
                    "asset_return": asset_return,
                    "benchmark_id": benchmark_id,
                    "benchmark_return": benchmark_return,
                    "abnormal_return": abnormal_return,
                })
    return impacts


def render_report(events: list[dict[str, Any]], impacts: list[dict[str, Any]], issues: list[str], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    path = out_dir / f"events_{today}.md"
    chart_events = [e for e in events if "training_only" not in e.get("labels", [])]
    high = [e for e in events if e.get("risk_level") == "high"]

    lines = [
        f"# 市场事件标注采集报告 - {today}",
        "",
        "用途：给曲线/K线添加事件标注，并做事后影响观察；不构成买卖建议，也不证明因果关系。",
        "",
        "## 今日概览",
        "",
        f"- 结构化事件：{len(events)}",
        f"- 可画到图上的事件：{len(chart_events)}",
        f"- 高风险/待核验事件：{len(high)}",
        f"- 事后影响记录：{len(impacts)}",
        "",
    ]
    if issues:
        lines += ["## 访问问题", ""]
        lines.extend(f"- {issue}" for issue in issues)
        lines.append("")

    lines += ["## 高优先级事件", ""]
    for event in sorted(events, key=lambda e: (e["event_date"], e["reliability_score"]), reverse=True)[:20]:
        labels = ", ".join(event.get("labels", [])) or "-"
        assets = ", ".join(event.get("asset_ids", [])) or "全局/待判断"
        lines.append(f"### {event['event_date']} {event['title']}")
        lines.append(f"- 分类：{event['category']} / 风险：{event['risk_level']} / 标签：{labels}")
        lines.append(f"- 来源：{event.get('source_name', '')} / {event.get('authority', '')} / 可信度 {event.get('reliability_score', 1)}/5")
        lines.append(f"- 相关资产：{assets}")
        if event.get("source_url"):
            lines.append(f"- 链接：{event['source_url']}")
        if event.get("questions"):
            lines.append(f"- 拷问：{event['questions'][0]}")
        lines.append("")

    lines += [
        "## 使用边界",
        "",
        "- `event_impacts` 是事后观察，不是因果证明。",
        "- 同一天多事件叠加时，不能把收益变化归因给单一新闻。",
        "- 没有一手来源、只有社交平台或群消息的内容会被标记为 `unreliable`。",
    ]
    path.write_text("\n".join(lines), encoding="utf-8-sig")
    return path


def save_outputs(events: list[dict[str, Any]], impacts: list[dict[str, Any]], out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    path = out_dir / f"events_{today}.json"
    latest = out_dir / "events_latest.json"
    payload = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "events": events,
        "impacts": impacts,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    path.write_text(text, encoding="utf-8-sig")
    latest.write_text(text, encoding="utf-8-sig")
    return path


def collect_event_data(
    sources_path: Path,
    rules_path: Path,
    rumors_path: Path,
    state_dir: Path,
) -> tuple[list[dict[str, Any]], list[str], dict[str, dict[str, str]]]:
    sources_config = load_json(sources_path)
    rules = load_json(rules_path)
    state_mgr = StateManager(state_dir / "last_run.json")
    state = state_mgr.read()

    items, issues, etag_cache = collect_items(sources_config, state)
    items = [classify_item(item, rules) for item in items]
    assets = get_assets()
    today = dt.date.today()
    events = [build_event(item, assets, today) for item in items]

    rumor_texts = read_rumors(rumors_path)
    rumors = [classify_rumor(text, rules) for text in rumor_texts]
    events.extend(rumor_event(rumor, idx, assets, today) for idx, rumor in enumerate(rumors, 1))
    events.extend(cold_prompt_event(prompt, idx, today) for idx, prompt in enumerate(pick_cold_prompts(rules, count=2), 1))

    # Deduplicate while preserving the newest version of a stable id.
    by_id = {event["id"]: event for event in events}
    return list(by_id.values()), issues, etag_cache


def save_state(
    events: list[dict[str, Any]],
    issues: list[str],
    report: Path,
    state_dir: Path,
    etag_cache: dict[str, dict[str, str]],
) -> None:
    mgr = StateManager(state_dir / "last_run.json")
    prev = mgr.read()
    merged_etags = dict(prev.get("etags", {}))
    merged_etags.update(etag_cache)
    save_json(state_dir / "last_run.json", {
        "last_run": dt.datetime.now().isoformat(timespec="seconds"),
        "event_count": len(events),
        "issues": issues,
        "report": str(report),
        "events": [{"id": e["id"], "date": e["event_date"], "title": e["title"]} for e in events[:100]],
        "etags": merged_etags,
    })


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect structured market events for chart markers.")
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--rumors", type=Path, default=DEFAULT_RUMORS)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_DIR)
    parser.add_argument("--reports", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args()

    t0 = time.monotonic()
    ensure_schema()

    events, issues, etag_cache = collect_event_data(args.sources, args.rules, args.rumors, args.state)
    for event in events:
        upsert_event(event)

    assets = get_assets()
    impacts = compute_impacts(events, assets)
    for impact in impacts:
        upsert_event_impact(impact)

    json_path = save_outputs(events, impacts, args.out)
    report = render_report(events, impacts, issues, args.reports)
    save_state(events, issues, report, args.state, etag_cache)

    elapsed_ms = int((time.monotonic() - t0) * 1000)
    log_event_collection(len(events), len(impacts), issues, elapsed_ms)

    logger.info("Event collection complete: %d events, %d impacts, %d issues, %dms",
                len(events), len(impacts), len(issues), elapsed_ms)
    print(f"Events JSON: {json_path}")
    print(f"Report: {report}")
    print(f"Events: {len(events)}; Impacts: {len(impacts)}; Issues: {len(issues)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
