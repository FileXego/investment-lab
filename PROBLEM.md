# Problem Index

> 格式：现象 → 根因 → 修复 → 预防措施  
> 来源：双 Oracle Code Review（kotoba-method, 2026-06-05 session）

---

## Index

| # | Severity | Module | Phenomenon | Status |
|---|----------|--------|-----------|--------|
| 1 | CRITICAL | `predict.py:162` | MACD 信号数组 None 导致 TypeError 崩溃 | ✅ fixed |
| 2 | CRITICAL | `predict.py:338` | 跨资产因子按 index 对齐而非 date，产出错误评分 | ✅ fixed |
| 3 | CRITICAL | `index.css:511-570` | 事件样式块重复定义，60 行死代码 | ✅ fixed |
| 4 | HIGH | `collect_events.py:233` | `questions[:5]` 无类型检查，字符串时切片字符 | ✅ fixed |
| 5 | HIGH | `predict.py:293` | 零分期间被当作错误预测，拉低准确率 | ✅ fixed |
| 6 | HIGH | `EventTimeline.jsx:98` | Electron CSP 拦截 `target="_blank"` | ✅ fixed |
| 7 | HIGH | `EventTimeline.jsx` | 事件组件 CSS 完全缺失 | ✅ fixed |
| 8 | HIGH | `AppContext.jsx` | 按钮未检查 `window.investmentAPI` 存在性 | ✅ fixed |
| 9 | MEDIUM | `predict.py:177,215` | `0.0` 被 falsy 检查吞掉 | ✅ fixed |
| 10 | MEDIUM | `main/index.js:59` | Windows 下只尝试 `python`，无 `python3`/`py` 回退 | ✅ fixed |
| 11 | MEDIUM | `db.py:100` | FK 违规被 `IntegrityError` 通吃吞掉 | ✅ fixed |
| 12 | LOW | `EventTimeline.jsx:30` | `localeCompare` 在 `undefined` 上抛异常 | ✅ fixed |

---

## Detailed Entries

### 1. MACD 信号数组 None 导致 TypeError

**Severity**: CRITICAL  
**File**: `electron-app/python-bridge/predict.py:162`  
**Date**: 2026-06-05  
**Status**: ✅ fixed  

**Phenomenon**:  
预测引擎执行 `score_momentum()` 时崩溃，报 `TypeError: unsupported operand type(s) for -: 'float' and 'NoneType'`。

**Root Cause**:  
Line 162:
```python
hist_prev = macd_line[idx - 1] - macd_sig[idx - 1] if macd_line[idx - 1] is not None else 0
```
MACD 信号线在头部有 `None` 填充（对齐 EMA 起算窗口）。当 `idx-1` 落入填充区时，`macd_sig[idx-1]` 为 `None`，但守卫只检查了 `macd_line` 的 None，没检查 `macd_sig`。

**Fix**:  
```python
hist_prev = macd_line[idx - 1] - macd_sig[idx - 1] \
    if macd_line[idx - 1] is not None and macd_sig[idx - 1] is not None else 0
```

**Prevention**:  
任何涉及两个可能为 None 的变量运算时，两个都检查。写预测层单元测试覆盖早期索引。

---

### 2. 跨资产因子按 index 对齐而非 date

**Severity**: CRITICAL  
**File**: `electron-app/python-bridge/predict.py:338-342`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
跨资产因子（`score_cross_asset`）的基准数据与资产数据日期错位。例如资产第 100 行是 2025-03-15，但基准第 100 行可能是 2025-03-14（交易日历不同），导致比较的是不同日期的数据，评分无意义。

**Root Cause**:  
```python
bench_closes = [r["close"] for r in bench_rows]
```
按 row index 直接取基准的价格数组，然后用 `closes[t]` 和 `bench_closes[t]` 做相对强度计算。两个序列的 index 和 date 没有对齐。

**Fix**:  
```python
bench_map = {r["date"]: r["close"] for r in bench_rows}
bench_closes = [bench_map.get(r["date"]) for r in rows]
```
按 date 列做 join，缺失日期对应 `None`。

**Prevention**:  
任何跨数据源的数值比较必须先按时间戳对齐。不允许假设两个数据源的 index 语义相同。

---

### 3. 事件样式块重复定义

**Severity**: CRITICAL  
**File**: `electron-app/src/renderer/src/styles/index.css:511-570`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
同一组 CSS 选择器（`.event-panel`、`.event-list`、`.event-item` 等）在文件中出现两次（line 511-570 和 line 1205+），部分属性冲突（`display: flex` vs `display: grid`）。

**Root Cause**:  
我（orchestrator）先写了一个 flex 版本的事件 CSS 占位，用户随后编写了 grid 版本的正式样式但不知道已有占位块。

**Fix**:  
删除 line 511-570 的占位块，保留用户的 grid 版本。CSS 从 34.68KB 降至 31.70KB。

**Prevention**:  
添加新 CSS 块前先 `grep` 检查选择器是否已存在。大段 CSS 用注释标注作者和日期。

---

### 4. `questions[:5]` 无类型检查

**Severity**: HIGH  
**File**: `automation/collect_events.py:233`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
如果上游 `classify_item` 返回的 `questions` 不是 list（如字符串或 dict），`[:5]` 切片字符而非取前 5 条，且后续 `+ [...]` 操作可能 TypeError。

**Root Cause**:  
`item.get("questions", [])[:5]` — 如果 `questions` key 存在但 value 是字符串，`.get()` 返回字符串，`[:5]` 取前 5 个字符。

**Fix**:  
```python
"questions": (item.get("questions") if isinstance(item.get("questions"), list) else [])[:5] + [...]
```

**Prevention**:  
CPython 无类型系统。所有从外部 JSON/dict 取值后做集合操作的地方加 `isinstance(x, list)` 守卫。

---

### 5. 零分期间被当作错误预测

**Severity**: HIGH  
**File**: `electron-app/python-bridge/predict.py:293-308`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
动态权重计算（`backtest_accuracy`）的系统性偏低。趋势和动量因子的准确率被压到 45-50%。

**Root Cause**:  
早期索引（t < 60）因子函数返回 `score: 0.0`（数据不足）。`backtest_accuracy` 把它们当成中性预测（`pred_dir=0`），而实际价格几乎从不平盘（`actual_dir ≠ 0`），因此每个早期数据点都算"预测错误"。

**Fix**:  
在 `pred_dir == 0` 时 `continue` 跳过，不计入 correct 或 total。

**Prevention**:  
打分函数使用 sentinel 值（如 `NaN`）而非 `0.0` 表示"无数据"。0.0 是一个合法的评分值（真正中性），不应被复用为缺省标记。

---

### 6. Electron CSP 拦截 `target="_blank"`

**Severity**: HIGH  
**File**: `electron-app/src/renderer/src/components/EventTimeline.jsx:98`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
事件详情中的"查看来源"链接点击无效，不打开浏览器。

**Root Cause**:  
Electron 的 CSP（Content-Security-Policy）拦截 `target="_blank"` 导航。index.html 中 CSP 设为 `default-src 'self'`，禁止弹出窗口。

**Fix**:  
```jsx
<a href={url} onClick={(e) => { e.preventDefault(); window.open(url, '_blank', 'noopener,noreferrer') }}>
```

**Prevention**:  
Electron 应用中所有外部链接统一用 `window.open` 或 `shell.openExternal`。不用 `target="_blank"`。

---

### 7. 事件组件 CSS 缺失

**Severity**: HIGH  
**File**: `electron-app/src/renderer/src/styles/index.css`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
`EventTimeline.jsx` 组件可渲染但布局错乱——事件列表与详情面板未分栏、无 hover 效果、影响网格不可见。

**Root Cause**:  
组件使用了 `event-panel`、`event-layout`、`event-item` 等类名，但 CSS 文件中没有对应的样式规则。

**Fix**:  
添加完整的 ~60 行事件样式：grid 布局（280px/1fr 分栏）、hover/active 高亮、4 列影响网格、chip 行。

**Prevention**:  
新组件提交时同步提交 CSS。用 `grep` 验证组件中引用的每个 className 在 CSS 中有定义。

---

### 8. 按钮未检查 `window.investmentAPI`

**Severity**: HIGH  
**File**: `electron-app/src/renderer/src/context/AppContext.jsx:67,80,113`  
**Date**: 2026-06-05  
**Status**: ✅ fixed

**Phenomenon**:  
在普通浏览器（非 Electron）中打开 dev server，点击"Collect Data"按钮报 `TypeError: Cannot read properties of undefined` 白屏。

**Root Cause**:  
`loadMarketData` 和 `useEffect` 有 API 存在性检查，但 `handleCollectData`、`handleGenerateIntel`、`handleOpenCsv` 没有。

**Fix**:  
每个 handler 开头加：
```js
const api = window.investmentAPI
if (!api) { setError('API not available'); return }
```

**Prevention**:  
所有使用 `window.investmentAPI` 的函数统一在入口处检查。考虑提取为 `useAPI()` hook。

---

### 9-12. Follow-up Fixed

以下问题已在 2026-06-05 后续修复，表格保留原风险说明用于审计：

| # | File | Issue | Risk if left |
|---|------|-------|-------------|
| 9 | `predict.py:177,215` | `0.0` 被 falsy 检查 (`if macd_line[idx]`) 吞掉 | MACD/ATR 恰好为 0 时 detail 字段丢失 |
| 10 | `main/index.js:59` | Windows 下 `spawn('python')` 无 `python3`/`py` 回退 | Conda 用户无法运行 Python 脚本 |
| 11 | `db.py:100` | FK 违规被 `IntegrityError` 通吃吞掉 | 静默丢失数据，不报警 |
| 12 | `EventTimeline.jsx:30` | `localeCompare` 在 `undefined` 上抛异常 | 缺日期事件导致组件崩溃 |

---

## Session Notes

- **Review method**: Dual Oracle（kotoba-method），2 个独立 session 审查 10 个文件
- **Findings**: O1 20 issues, O2 18 issues, 交叉验证确认 8 CRITICAL/HIGH
- **Fixes applied**: 12/12
- **Remaining**: 0 open items in this index
