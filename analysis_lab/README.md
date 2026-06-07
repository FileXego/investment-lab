# 投资分析训练台

这是一个本地可视化小工具。它用于训练行情分析和风险意识，不提供买卖建议，也不连接交易接口。

## 打开方式

直接打开：

```text
D:\investment\analysis_lab\index.html
```

## 使用采集器数据

如果已经运行行情采集器，可以直接上传这些单标的 CSV：

```text
D:\investment\market_data\data\latest\us_nvda.csv
D:\investment\market_data\data\latest\gold_futures_gc.csv
D:\investment\market_data\data\latest\cn_smic.csv
```

不要把 `training_watchlist_latest.csv` 当作单标的图表上传；它是多标的汇总文件，适合后续做组合比较。

## CSV 格式

支持英文列名：

```text
date,open,high,low,close,volume
```

也支持中文列名：

```text
日期,开盘,最高,最低,收盘,成交量
```

## 当前分析内容

- 收盘价曲线
- 短均线和长均线
- 成交量柱状图
- 回撤曲线
- 总收益
- 最大回撤
- 年化波动
- RSI
- 成交量异常
- 风险标签
- 事实拷问

## 使用边界

这个工具只做可解释指标分析，不做预测承诺。

不要把均线、RSI 或成交量异常当作买卖信号。它们只能帮助你提出问题：趋势是否变化、波动是否过高、回撤是否超过承受范围、成交量异常是否有公告或基本面事实支持。

