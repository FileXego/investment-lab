# 投研敏感性训练自动化

这是一个本地只读型自动化工具，用于训练金融与投资新手的信息敏感性和可信度判断。

它会做：

- 抓取配置中的权威来源。
- 按来源层级打可信度标签。
- 按关键词识别宏观、行业、披露、合规、诈骗等风险。
- 生成针对性问题和事实拷问。
- 偶尔加入冷门刺激项，防止只看热门信息。
- 对你粘贴的群消息、短视频文案、荐股话术打“不可靠/高危/待核验”标签。
- 输出 Markdown 日报到 `reports`。

它不会做：

- 不给买入/卖出建议。
- 不自动下单。
- 不根据社交媒体或新闻情绪做交易。
- 不把 AI 结论当作事实。

## 运行

在 PowerShell 中运行：

```powershell
cd D:\investment\automation
.\run_once.ps1
```

输出文件在：

```text
D:\investment\automation\reports
```

## 安装每天自动运行

默认提供安装脚本，但我没有自动启用它。你确认时间后可以运行：

```powershell
cd D:\investment\automation
.\install_daily_task.ps1 -At "08:30"
```

移除计划任务：

```powershell
cd D:\investment\automation
.\remove_daily_task.ps1
```

## 粘贴待核验消息

把可疑消息粘到：

```text
D:\investment\automation\config\rumors_inbox.txt
```

一条一行，然后重新运行。

## 修改来源

来源配置在：

```text
D:\investment\automation\config\sources.json
```

优先加入这些来源：

- 监管机构
- 交易所
- 法定信息披露平台
- 政府统计部门
- 央行、财政、外汇、税务等官方部门
- IMF、OECD、WTO 等国际组织

不要把短视频、群消息、自媒体或匿名研报设为高可信来源。

## 修改问题和冷门刺激项

规则配置在：

```text
D:\investment\automation\config\rules.json
```

可以增加：

- 风险关键词
- 针对性问题
- 不可靠消息模式
- 冷门刺激项
- 每日事实拷问

## 后续可扩展

1. 增加定时任务：每天早上自动运行。
2. 增加指定股票公告抓取：输入股票代码后，从巨潮资讯或交易所公告页抓取。
3. 增加个人投资日志联动：买入前必须回答事实拷问。
4. 增加复盘评分：每周检查你之前的判断是否被事实证伪。
