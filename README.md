# Investment Lab

Investment Lab is a local Windows desktop toolkit for investment-learning, market-data collection, source-backed event annotation, and rule-based prediction drills. It is built for simulation and judgment training, not for live trading.

## What It Does

- Collects daily training market data for gold, US equities, Hong Kong equities, and selected China technology/new-energy stocks.
- Collects source-backed investment intelligence from official regulators, exchanges, central banks, statistical agencies, and international organizations.
- Turns important events into chart markers with reliability labels, risk tags, and fact-check questions.
- Runs a rule-based prediction engine with trend, momentum, volatility, volume, support/resistance, cross-asset, and international-politics factors.
- Shows expected T+5 and T+20 return/price ranges for training purposes.
- Provides an Electron + React desktop UI with charts, event timelines, and prediction cards.

This project does not connect to brokerage accounts, place orders, promise returns, or provide investment advice.

## Repository Layout

```text
analysis_lab/                 Static browser prototype
automation/                   Official-source intelligence and event collection
data/                         SQLite schema and database access layer
docs/adr/                     Architecture notes
electron-app/                 Electron + React desktop app
investment_starter_pack_zh_*/ Learning documents and starter pack
market_data/                  Market-data collection scripts
share/                        Shared Python utilities
tests/                        Python regression tests
scripts/                      Local install/uninstall scripts
```

Generated files such as `node_modules`, Electron build output, logs, local databases, CSVs, and daily reports are intentionally ignored by Git.

## Requirements

- Windows 10/11
- PowerShell 5+
- Python 3.10+
- Node.js 20+
- Git

## Setup

```powershell
git clone <repo-url>
cd investment-lab

cd electron-app
npm ci
npm run build
cd ..

powershell -ExecutionPolicy Bypass -File .\scripts\install.ps1
```

The install script creates desktop and Start Menu shortcuts named `Investment Lab`. You can also run the app directly:

```powershell
powershell -ExecutionPolicy Bypass -File .\electron-app\launch.ps1
```

## Collect Data Manually

```powershell
python .\market_data\collect_market_data.py
python .\automation\investment_intel.py
python .\automation\collect_events.py
```

## Run Checks

```powershell
python .\tests\test_core.py
python -m py_compile .\automation\collect_events.py .\automation\investment_intel.py .\electron-app\python-bridge\predict.py

cd electron-app
npm run build
```

## Clean Uninstall

Default uninstall removes local shortcuts, scheduled tasks, running app processes, generated data, logs, reports, event snapshots, local database files, and build output. It keeps the source repository.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall.ps1
```

Remove dependencies too:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall.ps1 -RemoveNodeModules
```

Remove the whole workspace after cleaning generated state:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\uninstall.ps1 -RemoveWorkspace -Yes
```

The uninstall script verifies paths before recursive deletion and will not remove files outside the repository root.

## Source Policy

The intelligence and event pipeline should prioritize official or high-authority sources: regulators, exchanges, legally required disclosure platforms, central banks, statistical agencies, tax/foreign-exchange authorities, and international organizations such as IMF, WTO, World Bank, and United Nations sources. Social-media rumors and unverified messages should be labeled as unreliable and used only for credibility training.
