# LiveBot — Immediate Next Steps

## What is now in place
The repo now has:
- Python trading runtime
- adapter boundary
- JSON bridge protocol
- Python bridge client scaffold
- .NET bridge project scaffold

## What still needs doing for live/paper execution

### A. Build bridge on Windows
Open `nq-stoch-bot/rithmic-bridge/RithmicBridge.csproj` on a Windows machine with .NET Framework build tooling.

Expected output:
- `RithmicBridge.exe`

### B. Replace bridge stubs with official REngine flow
Use bundled sample code as direct reference:
- `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/SampleMD.cs`
- `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/SampleOrder.cs`
- `rithmic-package/13.7.0.0/samples/SamplesPlus.NET_src/SampleBar.cs`

Implement inside `Program.cs` / supporting classes:
1. REngineParams construction
2. optional repository login + agreement check
3. market data login
4. trading system login
5. get accounts
6. subscribe orders
7. list trade routes and choose active route
8. subscribe market data
9. send market order
10. emit JSON `tick`, `order_update`, and `fill` events

### C. Connect Python bot to built bridge
Set env vars on the machine running Python bot:
- `BROKER_BACKEND=rithmic-dotnet`
- `RITHMIC_BRIDGE_EXE=<full path to RithmicBridge.exe>`
- plus the Rithmic credential/connect-point vars in `config.py`

## Recommended order of testing
1. Bridge launches and replies to `connect`
2. Bridge logs into paper environment
3. Bridge subscribes market data for one contract
4. Python bot receives tick events
5. Manual test order through bridge
6. Bot-driven paper signal/order flow
7. Only then consider live

## Hard truth
Getting truly live is now mostly an environment/integration task, not a strategy-code task.
The repo is much closer, but still needs the official .NET bridge completed on a supported host.
