# NQ Stochastic Slow Trading Bot

## Overview
Automated trading bot for E-mini Nasdaq (NQ) futures using a Stochastic Slow crossover strategy.

## Current honest state

What works now:
- strategy logic and offline backtesting
- environment-aware config
- optional Google Sheets trade logging
- status/dashboard plumbing
- clean broker adapter boundary for future live execution

What does **not** work yet:
- live or paper Rithmic execution from this Linux host

Why:
- the bundled Rithmic package in this workspace is the official **R | API+.NET** dev kit
- it ships **Windows .NET DLLs** and sample C# source
- this host currently does **not** have `dotnet`/`mono` installed
- the earlier Python websocket/protobuf scaffold was based on the wrong integration assumption

That means the correct next implementation path is:
1. run/build a small Rithmic bridge on a supported Windows/.NET environment
2. use the bundled official sample code as the baseline
3. connect this Python strategy runtime to that bridge through a stable IPC/API boundary

## Architecture

### Current adapter model

```text
Strategy / Bot Runtime (Python)
        │
        ▼
BrokerAdapter
   ├── StubBrokerAdapter        # safe Linux/dev mode
   └── RithmicDotNetAdapter     # target for official .NET bridge
```

### Why this is better
This keeps the trading logic, journaling, signals, alerts, and dashboard independent from the concrete broker transport. That lets us finish the Rithmic side correctly instead of baking wrong protocol assumptions into the core bot.

## Supported broker backends

### 1) `stub` (default)
Safe non-trading backend.
- no live market data
- no order routing
- useful for offline validation and UI plumbing

### 2) `rithmic-dotnet`
Target backend for the official R | API+.NET flow.
This is **not implemented yet**, but the config surface and adapter boundary are prepared.

## Required environment variables

### Common
- `CONTRACT` — current front month, e.g. `NQM6`
- `EXCHANGE` — default `CME`
- `CONTRACTS` — default `1`

### Backend selection
- `BROKER_BACKEND=stub` or `BROKER_BACKEND=rithmic-dotnet`

### Rithmic .NET target config
These are based on the bundled official sample code and/or connection params provided by Rithmic/AMP:
- `RITHMIC_USER`
- `RITHMIC_PASSWORD`
- `RITHMIC_DOMAIN_SERVER`
- `RITHMIC_DOMAIN_NAME`
- `RITHMIC_LICENSE_SERVER`
- `RITHMIC_LOCATION_BROKER`
- `RITHMIC_LOGGER`
- `RITHMIC_REPOSITORY_CONNECT_POINT`
- `RITHMIC_MARKET_DATA_CONNECT_POINT`
- `RITHMIC_TRADING_SYSTEM_CONNECT_POINT`
- `RITHMIC_HISTORY_CONNECT_POINT` (optional unless using bars/history)
- `RITHMIC_PNL_CONNECT_POINT` (optional)

## Official Rithmic references already in workspace

Bundled dev kit:
- `rithmic-package/13.7.0.0/`

Official sample source used as ground truth:
- `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/SampleMD.cs`
- `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/SampleOrder.cs`
- `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/SampleBar.cs`

Key takeaways from those samples:
- correct integration uses `REngine`, not a guessed websocket client
- repository login can be used to detect unsigned agreements
- market data and trading system connect points are separate
- trade routes must be discovered before sending orders
- order updates come through callback/report flow

## What should be done next

### Best path to first real paper trade
1. Prepare a Windows machine or VM with .NET support
2. Build and run a thin bridge around the official Rithmic sample flow
3. Expose a tiny control surface for Python, e.g.:
   - connect/login
   - list accounts
   - list trade routes
   - subscribe best bid/ask or prints
   - send market order
   - stream fills/order updates
4. Point `RithmicDotNetAdapter` at that bridge
5. Test in **Rithmic Paper Trading** first

### Minimal bridge features
- login to repository + agreement check
- login to market data + trading system
- list accounts
- list trade routes
- subscribe market data for contract
- send market order
- subscribe order updates

## Local commands

### Offline tests
```bash
python3 test_strategy.py
python3 backtester.py
```

### Bot in stub mode
```bash
BROKER_BACKEND=stub CONTRACT=NQM6 python3 bot.py
```

This should start, then stop with a clear setup/runtime message because stub mode cannot provide real market data or execution.

## Warning
This strategy still has **no risk management**:
- no stop loss
- no daily loss cap
- no max trade cap

Even after the Rithmic bridge is completed, it should be treated as unsafe until risk controls are added.
