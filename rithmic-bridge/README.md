# Rithmic .NET Bridge

This folder is the scaffold for the **official R | API+.NET bridge** that will make the Python bot actually tradable.

## Purpose
The Python strategy runtime should not guess Rithmic's wire protocol.
Instead, a small local .NET bridge should:
- use the official `rapiplus.dll`
- log in using the same flow as the bundled `SampleMD.cs` / `SampleOrder.cs`
- expose a tiny newline-delimited JSON protocol over stdin/stdout

## Why a bridge
The bundled Rithmic package in this repo is:
- `rithmic-package/13.7.0.0/win10/lib_472/rapiplus.dll`
- official .NET samples in `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/`

That means the clean architecture is:

```text
Python bot
  -> local JSON stdio bridge client
  -> RithmicBridge.exe
  -> official R | API+.NET (rapiplus.dll)
  -> Rithmic
```

## First milestone
The first usable bridge should support these commands:
- `connect`
- `subscribe_market_data`
- `place_market_order`
- `disconnect`

And these events:
- `tick`
- `order_update`
- `fill`
- `log`
- `alert`

## Build target
Recommended:
- Windows
- .NET Framework 4.7.2 or later compatible tooling

## Source of truth for API calls
Use the bundled samples as baseline:
- `SampleMD.cs`
- `SampleOrder.cs`
- `SampleBar.cs`

## Important runtime notes
Before real live trading:
1. confirm logins in R | Trader / R | Trader Pro
2. confirm unsigned agreements are resolved
3. confirm market data permissions
4. confirm account risk settings
5. confirm trade routes are available and up
6. paper trade first
