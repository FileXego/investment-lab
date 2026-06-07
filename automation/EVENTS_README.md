# 市场事件标注自动化

这个模块把权威来源、待核验消息和冷门训练项转成结构化事件，用于在 Electron 应用的 K 线图上做标注。

## 手动运行

```powershell
D:\investment\automation\run_events.ps1
```

输出：

- `D:\investment\automation\events\events_latest.json`
- `D:\investment\automation\events_reports\events_YYYY-MM-DD.md`
- SQLite：`D:\investment\data\investment.db`

## 安装每天定时任务

```powershell
D:\investment\automation\install_daily_events.ps1
```

默认每天 08:15 运行。取消：

```powershell
D:\investment\automation\remove_daily_events.ps1
```

## 数据库表

- `events`：事件日期、标题、来源、可信度、风险标签、相关资产、拷问问题。
- `event_impacts`：T+1、T+3、T+5、T+20 的事后收益观察。
- `event_collection_log`：每次事件采集的运行日志。

`event_impacts` 只是事后观察，不是因果证明。一天内可能有多个事件、多个市场因素和已有预期同时影响价格。

## 图上标注规则

- 宏观/政策：标为“宏观”
- 公司公告：标为“公告”
- 监管：标为“监管”
- 待核验消息：标为“待核”
- 非交易日事件：标到下一个交易日

## 不建议现在做的事

现在不建议引入本地大模型或自己写底层向量算子。先积累结构化事件、事后影响和你的判断记录，再决定是否需要统计模型或机器学习模型。
