from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import argparse
import datetime as dt
import hashlib
import html
from html.parser import HTMLParser
import json
import logging
import random
import re
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    import cloudscraper
    _HAS_CLOUDSCRAPER = True
except ImportError:
    _HAS_CLOUDSCRAPER = False

from share.utils import load_json, save_json, to_float, StateManager, setup_logging


logger = setup_logging("investment_intel")

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_SOURCES = BASE_DIR / "config" / "sources.json"
DEFAULT_RULES = BASE_DIR / "config" / "rules.json"
DEFAULT_RUMORS = BASE_DIR / "config" / "rumors_inbox.txt"
DEFAULT_REPORT_DIR = BASE_DIR / "reports"
DEFAULT_STATE_DIR = BASE_DIR / "state"


class LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr = {k.lower(): v for k, v in attrs}
            href = attr.get("href")
            if href:
                self._href = href
                self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            text = normalize_space("".join(self._text))
            if text:
                self.links.append({"href": self._href, "text": text})
            self._href = None
            self._text = []


def normalize_space(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def fetch_bytes(
    url: str,
    user_agent: str,
    timeout: int,
    etag: str | None = None,
    last_modified: str | None = None,
    proxy: str | None = None,
) -> tuple[bytes | None, dict[str, str]]:
    """Fetch URL content with optional conditional (ETag / If-Modified-Since) headers.

    Returns (raw, headers). When the server responds 304 Not Modified, *raw* is
    ``None`` — the caller should treat this as "content unchanged".
    """
    headers: dict[str, str] = {
        "User-Agent": user_agent,
        "Accept": "text/html,application/rss+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    req = Request(url, headers=headers)

    # Apply proxy if configured
    opener_args = []
    if proxy:
        from urllib.request import ProxyHandler, build_opener
        opener_args.append(ProxyHandler({"http": proxy, "https": proxy}))

    opener = build_opener(*opener_args) if opener_args else None
    open_fn = opener.open if opener else urlopen

    try:
        with open_fn(req, timeout=timeout) as resp:
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.read(), resp_headers
    except HTTPError as e:
        if e.code == 304:
            return None, {}
        # Cloudflare / WAF blocking? Try cloudscraper fallback
        if e.code in (403, 503) and _HAS_CLOUDSCRAPER:
            return _fetch_cloudscraper(url, user_agent, timeout, proxy)
        raise


def _fetch_cloudscraper(url: str, user_agent: str, timeout: int, proxy: str | None = None) -> tuple[bytes, dict[str, str]]:
    """Fallback: use cloudscraper to bypass Cloudflare anti-bot protection."""
    scraper_args = {"browser": {"custom": user_agent}, "delay": 0.5}
    scraper = cloudscraper.create_scraper(**scraper_args)
    if proxy:
        scraper.proxies = {"http": proxy, "https": proxy}
    resp = scraper.get(url, timeout=timeout)
    resp.raise_for_status()
    headers = {k.lower(): v for k, v in resp.headers.items()}
    return resp.content, headers


def decode_response(raw: bytes, headers: dict[str, str]) -> str:
    content_type = headers.get("content-type", "")
    match = re.search(r"charset=([\w\-]+)", content_type, flags=re.I)
    encodings = []
    if match:
        encodings.append(match.group(1))
    prefix = raw[:2000].decode("ascii", errors="ignore")
    match = re.search(r"charset=['\"]?([\w\-]+)", prefix, flags=re.I)
    if match:
        encodings.append(match.group(1))
    encodings.extend(["utf-8", "gb18030", "big5"])
    seen = set()
    for enc in encodings:
        enc = enc.lower()
        if enc in seen:
            continue
        seen.add(enc)
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", errors="replace")


def source_domain(url: str) -> str:
    return urlparse(url).netloc.lower().replace("www.", "")


def item_id(title: str, url: str) -> str:
    return hashlib.sha1(f"{title}|{url}".encode("utf-8", errors="ignore")).hexdigest()[:12]


def fetch_rss(
    source: dict[str, Any],
    policy: dict[str, Any],
    etag: str | None = None,
    last_modified: str | None = None,
) -> tuple[list[dict[str, Any]], str | None, dict[str, str] | None]:
    """Fetch and parse an RSS/Atom feed.

    Returns (items, error_message, etag_info).
    *etag_info* is ``None`` when the feed hasn't changed (304) or on error.
    """
    try:
        raw, headers = fetch_bytes(
            source["url"], policy["user_agent"], policy["request_timeout_seconds"],
            etag, last_modified, policy.get("proxy"),
        )
        if raw is None:
            return [], None, None  # 304 Not Modified
        new_etag = headers.get("etag") or etag
        new_last_modified = headers.get("last-modified") or last_modified
        text = decode_response(raw, headers)
        root = ET.fromstring(text.encode("utf-8"))
    except HTTPError as exc:
        code = exc.code if hasattr(exc, 'code') else 0
        return [], f"{source['id']} HTTP {code} — 跳过（可能需代理或已失效）", None
    except Exception as exc:
        return [], f"{source['id']} RSS 读取失败：{exc}", None

    items: list[dict[str, Any]] = []
    if root.tag.endswith("rss") or root.find(".//channel") is not None:
        for node in root.findall(".//item"):
            title = normalize_space(node.findtext("title", ""))
            link = normalize_space(node.findtext("link", ""))
            pub = normalize_space(node.findtext("pubDate", "") or node.findtext("date", ""))
            desc = normalize_space(node.findtext("description", ""))
            if title and link:
                items.append(make_item(source, title, link, pub, desc))
    else:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for node in root.findall(".//atom:entry", ns):
            title = normalize_space(node.findtext("atom:title", "", ns))
            link_node = node.find("atom:link", ns)
            link = link_node.attrib.get("href", "") if link_node is not None else ""
            pub = normalize_space(node.findtext("atom:updated", "", ns) or node.findtext("atom:published", "", ns))
            desc = normalize_space(node.findtext("atom:summary", "", ns))
            if title and link:
                items.append(make_item(source, title, link, pub, desc))
    return filter_items(items, source), None, {"etag": new_etag, "last_modified": new_last_modified}


def fetch_html_links(
    source: dict[str, Any],
    policy: dict[str, Any],
    etag: str | None = None,
    last_modified: str | None = None,
) -> tuple[list[dict[str, Any]], str | None, dict[str, str] | None]:
    """Fetch and parse HTML links from a page.

    Returns (items, error_message, etag_info).
    *etag_info* is ``None`` when the page hasn't changed (304) or on error.
    """
    try:
        raw, headers = fetch_bytes(
            source["url"], policy["user_agent"], policy["request_timeout_seconds"],
            etag, last_modified, policy.get("proxy"),
        )
        if raw is None:
            return [], None, None  # 304 Not Modified
        new_etag = headers.get("etag") or etag
        new_last_modified = headers.get("last-modified") or last_modified
        text = decode_response(raw, headers)
    except Exception as exc:
        return [], f"{source['id']} 网页读取失败：{exc}", None

    parser = LinkParser()
    try:
        parser.feed(text)
    except Exception:
        pass

    items: list[dict[str, Any]] = []
    base = source["url"]
    base_domain = source_domain(base)
    for link in parser.links:
        title = normalize_space(link["text"])
        if len(title) < 4 or title in {"更多", "首页", "下一页", "上一页", "English"}:
            continue
        url = urljoin(base, link["href"])
        if url.lower().startswith(("javascript:", "mailto:", "#")):
            continue
        # Keep only links from the same domain as the source page.
        # This filters out cross-domain links that would lead to unrelated content.
        link_domain = source_domain(url)
        if link_domain and base_domain and not link_domain.endswith(base_domain.split(":")[0]):
            continue
        pub = extract_date_from_text(title) or extract_date_from_text(url)
        items.append(make_item(source, title, url, pub, ""))
    return filter_items(items, source), None, {"etag": new_etag, "last_modified": new_last_modified}


def extract_date_from_text(text: str) -> str:
    patterns = [
        r"(20\d{2})[-年/](\d{1,2})[-月/](\d{1,2})",
        r"(20\d{2})(\d{2})(\d{2})",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            y, mo, d = m.groups()
            return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    return ""


def make_item(source: dict[str, Any], title: str, url: str, published: str, summary: str) -> dict[str, Any]:
    return {
        "id": item_id(title, url),
        "title": title,
        "url": url,
        "published": published,
        "summary": summary,
        "source_id": source["id"],
        "source_name": source["name"],
        "authority": source.get("authority", ""),
        "tier": source["tier"],
        "region": source.get("region", ""),
        "topics": source.get("topics", []),
    }


def filter_items(items: list[dict[str, Any]], source: dict[str, Any]) -> list[dict[str, Any]]:
    keywords = source.get("include_keywords", [])
    if not keywords:
        return items
    filtered = []
    for item in items:
        haystack = f"{item['title']} {item.get('summary', '')}".lower()
        if any(k.lower() in haystack for k in keywords):
            filtered.append(item)
    return filtered


def fetch_api_json(
    source: dict[str, Any],
    policy: dict[str, Any],
    etag: str | None = None,
    last_modified: str | None = None,
) -> tuple[list[dict[str, Any]], str | None, dict[str, str] | None]:
    """Fetch a JSON API endpoint and convert results to items.
    Handles World Bank API format: [metadata, [records...]]
    """
    try:
        raw, headers = fetch_bytes(
            source["url"], policy["user_agent"], policy["request_timeout_seconds"],
            etag, last_modified,
        )
        if raw is None:
            return [], None, None
        new_etag = headers.get("etag") or etag
        new_last_modified = headers.get("last-modified") or last_modified

        data = json.loads(raw.decode("utf-8-sig"))
        items: list[dict[str, Any]] = []

        # World Bank API: [metadata_array, records_array]
        records = data[1] if isinstance(data, list) and len(data) > 1 else data
        for record in records[:10]:
            country = record.get("country", {}).get("value", "") if isinstance(record.get("country"), dict) else ""
            indicator = record.get("indicator", {}).get("value", "") if isinstance(record.get("indicator"), dict) else ""
            year = record.get("date", "")
            value = record.get("value")
            title = f"{country}: {indicator} = {value} ({year})" if value else f"{country}: {indicator} ({year})"
            items.append(make_item(source, title, source["url"], year, f"World Bank: {indicator}"))

        return filter_items(items, source), None, {"etag": new_etag, "last_modified": new_last_modified}
    except Exception as exc:
        return [], f"{source['id']} API 读取失败：{exc}", None


def collect_items(
    sources_config: dict[str, Any],
    state: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str], dict[str, dict[str, str]]]:
    """Fetch items from all sources concurrently using a thread pool.

    Returns (all_items, issues, etag_cache) where *etag_cache* maps source id
    to ``{"etag": ..., "last_modified": ...}``.
    """
    policy = sources_config["run_policy"]
    max_items = int(policy.get("max_items_per_source", 10))
    all_items: list[dict[str, Any]] = []
    issues: list[str] = []
    seen: set[str] = set()
    etag_cache: dict[str, dict[str, str]] = {}

    def do_fetch(source: dict[str, Any]) -> tuple[str, list[dict[str, Any]], str | None, dict[str, str] | None]:
        etag_data = state.get("etags", {}).get(source["id"], {})
        etag = etag_data.get("etag")
        lm = etag_data.get("last_modified")
        logger.info("正在获取：%s (%s)", source["name"], source["id"])

        method = source.get("method")
        if method == "rss":
            items, issue, etag_info = fetch_rss(source, policy, etag, lm)
        elif method == "html_links":
            items, issue, etag_info = fetch_html_links(source, policy, etag, lm)
        elif method == "api_json":
            items, issue, etag_info = fetch_api_json(source, policy, etag, lm)
        else:
            items, issue, etag_info = [], f"{source['id']} method 未支持：{method}", None

        if issue:
            logger.warning("获取失败 [%s]: %s", source["id"], issue)
        else:
            logger.info("成功获取 [%s]: %d 条", source["id"], len(items))
        return source["id"], items, issue, etag_info

    with ThreadPoolExecutor(max_workers=5) as executor:
        future_map = {executor.submit(do_fetch, s): s for s in sources_config["sources"]}
        for future in as_completed(future_map):
            try:
                sid, items, issue, etag_info = future.result()
            except Exception as exc:
                issues.append(f"内部异常: {exc}")
                continue

            if issue:
                issues.append(issue)
            if etag_info:
                etag_cache[sid] = etag_info

            for item in items[:max_items]:
                key = item["id"]
                if key in seen:
                    continue
                seen.add(key)
                all_items.append(item)

    return all_items, issues, etag_cache


def classify_item(item: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """Classify a single item by risk level, returning a **new** dict (no mutation)."""
    classified = dict(item)
    text = f"{classified['title']} {classified.get('summary', '')}".lower()
    risk_tags: list[str] = []
    questions: list[str] = []
    level_score = 0
    for rule in rules["risk_keywords"]:
        if any(k.lower() in text for k in rule["keywords"]):
            risk_tags.append(rule["tag"])
            questions.extend(rule.get("questions", []))
            if rule["level"] == "high":
                level_score = max(level_score, 3)
            elif rule["level"] == "medium":
                level_score = max(level_score, 2)
            else:
                level_score = max(level_score, 1)

    if not risk_tags:
        risk_tags.append("GENERAL_LEARNING")
        level_score = max(level_score, 1)
        questions.extend([
            "这个资料是训练基础观念，还是会直接影响投资判断？",
            "你能不能用一句话说明它和你的现金流、资产配置或风险边界有什么关系？"
        ])

    tier = classified["tier"]
    if tier.startswith("T1"):
        reliability = "高可信：权威/官方/法定来源"
        reliability_score = 5
    elif tier.startswith("T2"):
        reliability = "较高可信：权威教育或国际组织资料"
        reliability_score = 4
    elif tier.startswith("T3"):
        reliability = "中等可信：需回到原始来源核验"
        reliability_score = 2
    else:
        reliability = "低可信：未验证材料，仅可作为线索"
        reliability_score = 1

    classified["risk_tags"] = sorted(set(risk_tags))
    classified["risk_level"] = ["low", "low", "medium", "high"][min(level_score, 3)]
    classified["reliability"] = reliability
    classified["reliability_score"] = reliability_score
    classified["questions"] = dedupe_keep_order(questions)[:5]
    return classified


def dedupe_keep_order(values: list[str]) -> list[str]:
    seen = set()
    out = []
    for value in values:
        if value not in seen:
            seen.add(value)
            out.append(value)
    return out


def read_rumors(path: Path) -> list[str]:
    if not path.exists():
        return []
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        lines.append(line)
    return lines


def classify_rumor(text: str, rules: dict[str, Any]) -> dict[str, Any]:
    hits = [p for p in rules["untrusted_patterns"] if p.lower() in text.lower()]
    risk_hits = []
    questions = []
    for rule in rules["risk_keywords"]:
        if any(k.lower() in text.lower() for k in rule["keywords"]):
            risk_hits.append(rule["tag"])
            questions.extend(rule.get("questions", []))
    label = "UNVERIFIED_NEEDS_CHECK"
    if hits or risk_hits:
        label = "HIGH_RISK_UNVERIFIED" if any(tag in {"HIGH_RISK_FRAUD_SIGNAL", "COMPLIANCE_BOUNDARY"} for tag in risk_hits) else "UNRELIABLE_SIGNAL"
    questions.extend([
        "这条消息的一手出处在哪里？如果只有聊天记录或短视频，它不是事实。",
        "能否在监管机构、交易所、法定披露平台或公司公告中找到同一事实？",
        "如果它错了，你会损失什么？本金、流动性、信用、税务合规，还是个人信息？"
    ])
    return {
        "text": text,
        "label": label,
        "untrusted_markers": hits,
        "risk_tags": sorted(set(risk_hits)),
        "questions": dedupe_keep_order(questions)[:6],
    }


def pick_cold_prompts(rules: dict[str, Any], count: int = 3) -> list[dict[str, str]]:
    today = dt.date.today().isoformat()
    rng = random.Random(today)
    prompts = list(rules["cold_prompts"])
    rng.shuffle(prompts)
    return prompts[:count]


def render_report(
    items: list[dict[str, Any]],
    issues: list[str],
    rumors: list[dict[str, Any]],
    rules: dict[str, Any],
    out_dir: Path,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    today = dt.date.today().isoformat()
    path = out_dir / f"intel_{today}.md"
    high = [i for i in items if i["risk_level"] == "high"]
    medium = [i for i in items if i["risk_level"] == "medium"]
    low = [i for i in items if i["risk_level"] == "low"]
    cold = pick_cold_prompts(rules)

    lines: list[str] = []
    lines.append(f"# 投研敏感性训练日报 - {today}")
    lines.append("")
    lines.append("用途：只读型学习与风控训练。它不提供买卖建议，不自动下单。")
    lines.append("")
    lines.append("## 今日摘要")
    lines.append("")
    lines.append(f"- 收集条目：{len(items)}")
    lines.append(f"- 高风险/合规/诈骗信号：{len(high)}")
    lines.append(f"- 中等风险/宏观/行业/披露信号：{len(medium)}")
    lines.append(f"- 基础学习/低风险条目：{len(low)}")
    lines.append(f"- 待核验消息：{len(rumors)}")
    lines.append("")

    if issues:
        lines.append("## 访问问题")
        lines.append("")
        for issue in issues:
            lines.append(f"- {issue}")
        lines.append("")

    lines.append("## 高优先级风险与拷问")
    lines.append("")
    selected = (high + medium)[:12]
    if not selected:
        lines.append("- 今天未识别到高/中风险条目。仍需完成下方事实拷问。")
    for idx, item in enumerate(selected, 1):
        lines.extend(render_item(idx, item))

    lines.append("## 冷门刺激项")
    lines.append("")
    for prompt in cold:
        lines.append(f"### {prompt['topic']}")
        lines.append(prompt["prompt"])
        lines.append("")

    lines.append("## 待核验消息标签")
    lines.append("")
    if not rumors:
        lines.append("- `config/rumors_inbox.txt` 里没有待核验消息。把群消息、短视频文案或别人推荐粘进去后再运行。")
    for idx, rumor in enumerate(rumors, 1):
        lines.append(f"### 消息 {idx}: {rumor['label']}")
        lines.append(f"> {rumor['text']}")
        if rumor["untrusted_markers"]:
            lines.append(f"- 不可靠标记：{', '.join(rumor['untrusted_markers'])}")
        if rumor["risk_tags"]:
            lines.append(f"- 风险标签：{', '.join(rumor['risk_tags'])}")
        lines.append("- 拷问：")
        for q in rumor["questions"]:
            lines.append(f"  - {q}")
        lines.append("")

    lines.append("## 今日事实拷问")
    lines.append("")
    for q in rules["daily_fact_grilling"]:
        lines.append(f"- {q}")
    lines.append("")

    lines.append("## 全部收集条目")
    lines.append("")
    for idx, item in enumerate(items[:60], 1):
        tags = ", ".join(item["risk_tags"])
        lines.append(f"{idx}. [{item['title']}]({item['url']})")
        lines.append(f"   - 来源：{item['source_name']} / {item['authority']} / {item['tier']}")
        lines.append(f"   - 可信度：{item['reliability']}")
        lines.append(f"   - 风险：{item['risk_level']} / {tags}")
        if item.get("published"):
            lines.append(f"   - 日期：{item['published']}")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8-sig")
    return path


def render_item(idx: int, item: dict[str, Any]) -> list[str]:
    lines = []
    tags = ", ".join(item["risk_tags"])
    lines.append(f"### {idx}. {item['title']}")
    lines.append(f"- 链接：{item['url']}")
    lines.append(f"- 来源：{item['source_name']} / {item['authority']}")
    lines.append(f"- 可信度：{item['reliability']}")
    lines.append(f"- 风险标签：{item['risk_level']} / {tags}")
    if item.get("published"):
        lines.append(f"- 日期：{item['published']}")
    lines.append("- 针对性问题：")
    for q in item.get("questions", [])[:5]:
        lines.append(f"  - {q}")
    lines.append("")
    return lines


def save_state(
    items: list[dict[str, Any]],
    issues: list[str],
    report: Path,
    state_dir: Path,
    etag_cache: dict[str, dict[str, str]],
) -> None:
    state_path = state_dir / "last_run.json"
    mgr = StateManager(state_path)
    # Merge with any existing state to preserve etags of untouched sources
    prev = mgr.read()
    merged_etags = dict(prev.get("etags", {}))
    merged_etags.update(etag_cache)
    payload = {
        "last_run": dt.datetime.now().isoformat(timespec="seconds"),
        "item_count": len(items),
        "issues": issues,
        "report": str(report),
        "items": [{"id": i["id"], "title": i["title"], "url": i["url"], "risk_level": i["risk_level"]} for i in items],
        "etags": merged_etags,
    }
    mgr.write(payload)


def main() -> int:
    parser = argparse.ArgumentParser(description="只读型投研敏感性训练自动化。")
    parser.add_argument("--sources", type=Path, default=DEFAULT_SOURCES)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument("--rumors", type=Path, default=DEFAULT_RUMORS)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORT_DIR)
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE_DIR)
    args = parser.parse_args()

    sources_config = load_json(args.sources)
    rules = load_json(args.rules)

    state_mgr = StateManager(args.state / "last_run.json")
    state = state_mgr.read()

    items, issues, etag_cache = collect_items(sources_config, state)
    items = [classify_item(item, rules) for item in items]
    items.sort(key=lambda x: ({"high": 0, "medium": 1, "low": 2}.get(x["risk_level"], 3), -x["reliability_score"], x["source_id"], x["title"]))

    rumor_texts = read_rumors(args.rumors)
    rumors = [classify_rumor(text, rules) for text in rumor_texts]

    report = render_report(items, issues, rumors, rules, args.out)
    save_state(items, issues, report, args.state, etag_cache)
    print(f"Report written: {report}")
    print(f"Items: {len(items)}; issues: {len(issues)}; rumors: {len(rumors)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
