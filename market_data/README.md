# 训练行情 CSV 自动采集器

这个工具会定时采集一组固定训练标的的日线行情，输出为 CSV，供 `analysis_lab` 可视化训练台使用。

它不会：

- 不连接交易账户。
- 不自动下单。
- 不给买卖建议。
- 不做收益承诺。

## 默认训练标的

- 黄金：COMEX 黄金期货、GLD
- 美股指数/科技：SPY、QQQ、Apple、Microsoft、NVIDIA
- 港股科技：腾讯控股、阿里巴巴-W
- A 股科技/新能源：中芯国际、宁德时代、比亚迪、中兴通讯

## 运行一次

```powershell
cd D:\investment\market_data
.\run_collect.ps1
```

输出目录：

```text
D:\investment\market_data\data\latest
```

汇总文件：

```text
D:\investment\market_data\data\latest\training_watchlist_latest.csv
```

单标的文件：

```text
D:\investment\market_data\data\latest\gold_futures_gc.csv
D:\investment\market_data\data\latest\us_nvda.csv
D:\investment\market_data\data\latest\cn_smic.csv
...
```

## 每天自动采集

例如每天 17:30 采集：

```powershell
cd D:\investment\market_data
.\install_daily_collection.ps1 -At "17:30"
```

移除计划任务：

```powershell
cd D:\investment\market_data
.\remove_daily_collection.ps1
```

## 修改标的

编辑：

```text
D:\investment\market_data\config\assets.json
```

支持两类来源：

- `eastmoney_kline`：A 股日线，需要配置 `secid`，沪市通常为 `1.代码`，深市通常为 `0.代码`。
- `yahoo_chart`：美股、港股、黄金期货等，需要配置 Yahoo symbol，例如 `AAPL`、`0700.HK`、`GC=F`。

A 股会优先使用东方财富；如果接口失败，会按配置使用 Yahoo Chart 后备代码。

## 使用方式

1. 先运行采集。
2. 打开 `D:\investment\analysis_lab\index.html`。
3. 上传某个单标的 CSV，例如 `us_nvda.csv`、`gold_futures_gc.csv`、`cn_smic.csv`。
4. 只做模拟判断和记录，不直接交易。

不要把 `training_watchlist_latest.csv` 当作单标的图表上传；它是多标的汇总文件，适合后续做组合比较。

