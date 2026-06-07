"""Unit tests for shared utilities, market_data, and automation modules.

Run with: python -m pytest tests/ -v
Or standalone: python tests/test_core.py
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

# Ensure project root on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "electron-app" / "python-bridge"))

from share.utils import to_float, epoch, load_json, save_json, StateManager, setup_logging
from predict import DEFAULT_WEIGHTS, drawdown, merge_weights, softmax


# ---------------------------------------------------------------------------
# to_float
# ---------------------------------------------------------------------------

def test_to_float_valid():
    assert to_float("3.14") == 3.14
    assert to_float(42) == 42.0
    assert to_float("-1.5") == -1.5


def test_to_float_none():
    assert to_float(None) is None
    assert to_float(None, default=0.0) == 0.0


def test_to_float_nan_inf():
    assert to_float(float("nan")) is None
    assert to_float(float("inf")) is None
    assert to_float(float("-inf")) is None


def test_to_float_invalid():
    assert to_float("abc") is None
    assert to_float("abc", default=-1.0) == -1.0
    assert to_float("") is None


# ---------------------------------------------------------------------------
# epoch
# ---------------------------------------------------------------------------

def test_epoch():
    ts = epoch("2024-01-01")
    # 2024-01-01 00:00:00 UTC
    expected = int(dt.datetime(2024, 1, 1, tzinfo=dt.timezone.utc).timestamp())
    assert ts == expected


def test_epoch_another():
    ts = epoch("2026-06-05")
    expected = int(dt.datetime(2026, 6, 5, tzinfo=dt.timezone.utc).timestamp())
    assert ts == expected


# ---------------------------------------------------------------------------
# load_json / save_json
# ---------------------------------------------------------------------------

def test_load_save_json_roundtrip():
    data = {"key": "value", "num": 42, "list": [1, 2, 3]}
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump(data, f)
        tmp = Path(f.name)
    try:
        loaded = load_json(tmp)
        assert loaded == data
    finally:
        tmp.unlink(missing_ok=True)


def test_save_json_creates_parent():
    with tempfile.TemporaryDirectory() as td:
        base = Path(td) / "sub" / "nested"
        p = base / "data.json"
        save_json(p, {"x": 1})
        assert p.exists()
        loaded = load_json(p)
        assert loaded == {"x": 1}


# ---------------------------------------------------------------------------
# StateManager
# ---------------------------------------------------------------------------

def test_state_manager_new():
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        tmp = Path(f.name)
    tmp.unlink(missing_ok=True)
    try:
        mgr = StateManager(tmp)
        assert mgr.read() == {}
        mgr.write({"last_run": "2026-01-01", "count": 5})
        assert mgr.read() == {"last_run": "2026-01-01", "count": 5}
    finally:
        tmp.unlink(missing_ok=True)


def test_state_manager_overwrite():
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False, mode="w", encoding="utf-8") as f:
        json.dump({"old": "data"}, f)
        tmp = Path(f.name)
    try:
        mgr = StateManager(tmp)
        assert mgr.read() == {"old": "data"}
        mgr.write({"new": "data"})
        assert mgr.read() == {"new": "data"}
    finally:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# logging
# ---------------------------------------------------------------------------

def test_setup_logging():
    logger = setup_logging("test_core")
    assert logger.name == "test_core"
    assert len(logger.handlers) > 0
    # second call should reuse the same logger
    logger2 = setup_logging("test_core")
    assert logger is logger2


# ===========================================================================
# market_data module tests
# ===========================================================================

from market_data.collect_market_data import add_metadata, make_summary, write_csv


def test_add_metadata_no_mutation():
    """add_metadata must not mutate the input row."""
    row = {"date": "2026-01-01", "close": 100.0}
    original = dict(row)
    asset = {"id": "test", "symbol": "TST", "name": "Test", "asset_class": "test", "currency": "USD"}
    result = add_metadata(row, asset, "Yahoo Chart")
    # input row unchanged
    assert row == original
    # result contains metadata
    assert result["asset_id"] == "test"
    assert result["source"] == "Yahoo Chart"
    assert result["close"] == 100.0


def test_make_summary():
    asset = {"id": "t1", "symbol": "T1", "name": "Test1", "asset_class": "eq", "currency": "USD", "training_reason": "test"}
    rows = [
        {"date": "2026-01-01", "open": 10, "high": 12, "low": 9, "close": 11, "volume": 1000, "source": "Y"},
        {"date": "2026-01-05", "open": 11, "high": 14, "low": 10, "close": 13, "volume": 2000, "source": "Y"},
    ]
    s = make_summary(asset, rows, ok=True)
    assert s["asset_id"] == "t1"
    assert s["rows"] == 2
    assert s["start"] == "2026-01-01"
    assert s["end"] == "2026-01-05"
    assert s["last_close"] == 13.0
    assert abs(s["total_return"] - (13 / 11 - 1)) < 0.001
    assert s["ok"] is True


def test_write_csv():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "test.csv"
        rows = [
            {"date": "2026-01-01", "open": 10, "high": 12, "low": 9, "close": 11, "volume": 1000, "adj_close": 11,
             "asset_id": "t1", "symbol": "T1", "name": "Test", "asset_class": "eq", "currency": "USD",
             "source": "Y", "training_reason": ""}
        ]
        write_csv(p, rows)
        assert p.exists()
        content = p.read_text(encoding="utf-8-sig")
        assert "date" in content
        assert "t1" in content


# ===========================================================================
# automation module tests
# ===========================================================================

from automation.investment_intel import (
    normalize_space,
    item_id,
    extract_date_from_text,
    classify_item,
    classify_rumor,
    dedupe_keep_order,
)


def test_normalize_space():
    assert normalize_space("  hello   world  ") == "hello world"
    assert normalize_space("a\nb\tc") == "a b c"
    assert normalize_space("") == ""


def test_item_id():
    id1 = item_id("Title A", "https://example.com/1")
    id2 = item_id("Title A", "https://example.com/1")
    id3 = item_id("Title B", "https://example.com/1")
    assert id1 == id2
    assert id1 != id3
    assert len(id1) == 12


def test_extract_date_from_text():
    assert extract_date_from_text("2026-01-15 发布") == "2026-01-15"
    assert extract_date_from_text("报告 2026年3月8日") == "2026-03-08"
    assert extract_date_from_text("20260315数据") == "2026-03-15"
    assert extract_date_from_text("no date here") == ""


def test_dedupe_keep_order():
    assert dedupe_keep_order(["a", "b", "a", "c", "b"]) == ["a", "b", "c"]
    assert dedupe_keep_order([]) == []


def test_classify_item_no_mutation():
    """classify_item must not mutate the input item."""
    item = {
        "id": "abc", "title": "Test Item", "url": "http://x.com",
        "summary": "about CPI and monetary policy changes",
        "source_id": "src1", "source_name": "Test Source",
        "authority": "Test Authority", "tier": "T1_REGULATOR",
        "region": "CN", "topics": ["macro"],
    }
    original = dict(item)
    rules = {
        "risk_keywords": [
            {"tag": "MACRO_POLICY", "level": "medium",
             "keywords": ["CPI", "货币政策"],
             "questions": ["Q1: source?", "Q2: impact?"]},
            {"tag": "HIGH_RISK_FRAUD_SIGNAL", "level": "high",
             "keywords": ["保本", "稳赚"],
             "questions": ["Q: fraud check"]},
        ]
    }
    result = classify_item(item, rules)
    # Original item unchanged
    assert item == original
    assert "risk_tags" not in item
    # Result has classification
    assert "MACRO_POLICY" in result["risk_tags"]
    assert result["risk_level"] in ("low", "medium", "high")
    assert result["reliability_score"] == 5  # T1
    assert len(result["questions"]) > 0


def test_classify_item_no_keywords():
    """Item with no matching keywords gets GENERAL_LEARNING tag."""
    item = {
        "id": "x", "title": "Random news", "url": "http://x.com",
        "summary": "nothing relevant",
        "source_id": "s", "source_name": "S", "authority": "A",
        "tier": "T3_NEWS_OR_COMMENTARY", "region": "GLOBAL", "topics": [],
    }
    rules = {"risk_keywords": [{"tag": "MACRO", "level": "medium", "keywords": ["GDP"], "questions": ["Q?"]}]}
    result = classify_item(item, rules)
    assert "GENERAL_LEARNING" in result["risk_tags"]
    assert result["risk_level"] == "low"


def test_classify_rumor():
    rules = {
        "untrusted_patterns": ["微信群", "稳赚", "保本"],
        "risk_keywords": [
            {"tag": "HIGH_RISK_FRAUD_SIGNAL", "level": "high",
             "keywords": ["保本", "稳赚"],
             "questions": ["Q: fraud?"]}
        ],
    }
    result = classify_rumor("微信群推荐稳赚不赔的项目", rules)
    assert result["label"] == "HIGH_RISK_UNVERIFIED"
    assert "HIGH_RISK_FRAUD_SIGNAL" in result["risk_tags"]


def test_classify_rumor_clean():
    rules = {"untrusted_patterns": ["微信群"], "risk_keywords": []}
    result = classify_rumor("今天天气不错适合春游", rules)
    assert result["label"] == "UNVERIFIED_NEEDS_CHECK"


# ===========================================================================
# prediction module tests
# ===========================================================================

def test_prediction_drawdown_updates_peak():
    values = [100.0, 120.0, 90.0, 130.0, 117.0]
    result = drawdown(values)
    assert result[0] == 0.0
    assert result[1] == 0.0
    assert abs(result[2] - (-0.25)) < 1e-9
    assert result[3] == 0.0
    assert abs(result[4] - (-0.1)) < 1e-9
    assert all(value <= 0 for value in result)


def test_prediction_dynamic_weights_keep_factor_shape():
    accuracies = {key: 0.5 for key in DEFAULT_WEIGHTS}
    weights = merge_weights(softmax(accuracies))
    assert set(weights) == set(DEFAULT_WEIGHTS)
    assert 0.99 <= sum(weights.values()) <= 1.01
    assert all(value > 0 for value in weights.values())


# ===========================================================================
# Runner
# ===========================================================================

if __name__ == "__main__":
    import traceback

    tests = [
        ("to_float valid", test_to_float_valid),
        ("to_float none", test_to_float_none),
        ("to_float nan/inf", test_to_float_nan_inf),
        ("to_float invalid", test_to_float_invalid),
        ("epoch 2024-01-01", test_epoch),
        ("epoch 2026-06-05", test_epoch_another),
        ("load/save json roundtrip", test_load_save_json_roundtrip),
        ("save_json creates parent", test_save_json_creates_parent),
        ("StateManager new", test_state_manager_new),
        ("StateManager overwrite", test_state_manager_overwrite),
        ("setup_logging", test_setup_logging),
        ("add_metadata no mutation", test_add_metadata_no_mutation),
        ("make_summary", test_make_summary),
        ("write_csv", test_write_csv),
        ("normalize_space", test_normalize_space),
        ("item_id", test_item_id),
        ("extract_date_from_text", test_extract_date_from_text),
        ("dedupe_keep_order", test_dedupe_keep_order),
        ("classify_item no mutation", test_classify_item_no_mutation),
        ("classify_item no keywords", test_classify_item_no_keywords),
        ("classify_rumor high risk", test_classify_rumor),
        ("classify_rumor clean", test_classify_rumor_clean),
        ("prediction drawdown peak", test_prediction_drawdown_updates_peak),
        ("prediction dynamic weights shape", test_prediction_dynamic_weights_keep_factor_shape),
    ]

    passed = 0
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception:
            print(f"  FAIL  {name}")
            traceback.print_exc()
            failed += 1

    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
