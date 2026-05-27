/*
 * Rithmic Bridge
 *
 * A small local .NET process that bridges:
 *   Python bot ←→ Rithmic R|API+.NET
 *
 * The Python bot speaks newline-delimited JSON over stdin/stdout.
 * This bridge uses the official Rithmic R|API+.NET (rapiplus.dll)
 * to connect to Rithmic.
 *
 * Flow:
 *   1. Wait for "connect" command with credential/connect-point config
 *   2. Instantiate REngine + REngineParams
 *   3. loginRepository() → wait for Alert(LoginComplete)
 *   4. Optional agreement check/accept (see SampleMD)
 *   5. login() → wait for LoggedIntoMd AND LoggedIntoTs  
 *   6. getAccounts() + subscribeOrder() + listTradeRoutes()
 *   7. subscribeMktData() for configured symbol
 *   8. Forward ticks over JSON to Python
 *   9. On "place_market_order" command: sendOrder() -> forward fills
 */

using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;
using com.omnesys.rapi;

namespace RithmicBridge
{
    class Program
    {
        private static void Main(string[] args)
        {
            var app = new RithmicBridgeApp();
            app.Run();
        }
    }

    class RithmicBridgeApp
    {
        private BridgeInput _in;
        private BridgeOutput _out;
        private REngine _engine;
        private RithmicCallbacks _callbacks;
        private REngineParams _params;

        private bool _connected;
        private bool _authenticated;
        private string _exchange;
        private string _symbol;
        private string _system;
        private string _user;
        private string _password;

        public void Run()
        {
            _in = new BridgeInput(HandleCommand);
            _out = new BridgeOutput();

            string line;
            while ((line = Console.ReadLine()) != null)
            {
                if (string.IsNullOrWhiteSpace(line))
                    continue;

                _in.OnLine(line);
            }
        }

        private void HandleCommand(BridgeEnvelope env)
        {
            var cmd = env.payload.ContainsKey("command") ? Convert.ToString(env.payload["command"]) : "";

            switch (cmd)
            {
                case "connect":
                    HandleConnect(env);
                    break;

                case "subscribe_market_data":
                    HandleSubscribeMarketData(env);
                    break;

                case "place_market_order":
                    HandlePlaceMarketOrder(env);
                    break;

                case "cancel_order":
                    HandleCancelOrder(env);
                    break;

                case "disconnect":
                    HandleDisconnect(env);
                    break;

                default:
                    Respond(env.request_id, false, "error", $"unknown command: {cmd}");
                    break;
            }
        }

        private void HandleConnect(BridgeEnvelope env)
        {
            // Extract config from payload
            var cfg = env.payload["config"] as Dictionary<string, object>;
            if (cfg == null)
            {
                Respond(env.request_id, false, "error", "missing config payload");
                return;
            }

            _system = cfg.ContainsKey("system") ? Convert.ToString(cfg["system"]) : "Rithmic Paper Trading";
            _user = cfg.ContainsKey("user") ? Convert.ToString(cfg["user"]) : "";
            _password = cfg.ContainsKey("password") ? Convert.ToString(cfg["password"]) : "";
            _exchange = cfg.ContainsKey("exchange") ? Convert.ToString(cfg["exchange"]) : "CME";
            _symbol = cfg.ContainsKey("symbol") ? Convert.ToString(cfg["symbol"]) : "NQ";
            var contract = cfg.ContainsKey("contract") ? Convert.ToString(cfg["contract"]) : "";
            if (!string.IsNullOrEmpty(contract) && contract != _symbol)
                _symbol = contract;

            // Override with explicit connect points if given
            string dmnSrvrAddr = cfg.ContainsKey("domain_server") ? Convert.ToString(cfg["domain_server"]) : "";
            string domainName = cfg.ContainsKey("domain_name") ? Convert.ToString(cfg["domain_name"]) : "rithmic_uat_dmz_domain";
            string licSrvrAddr = cfg.ContainsKey("license_server") ? Convert.ToString(cfg["license_server"]) : "";
            string locBrokAddr = cfg.ContainsKey("location_broker") ? Convert.ToString(cfg["location_broker"]) : "";
            string loggerAddr = cfg.ContainsKey("logger_addr") ? Convert.ToString(cfg["logger_addr"]) : "";
            string mdCnnctPt = cfg.ContainsKey("market_data_connect_point") ? Convert.ToString(cfg["market_data_connect_point"]) : "login_agent_tpc";
            string tsCnnctPt = cfg.ContainsKey("trading_system_connect_point") ? Convert.ToString(cfg["trading_system_connect_point"]) : "login_agent_opc";

            if (string.IsNullOrEmpty(_user) || string.IsNullOrEmpty(_password))
            {
                Respond(env.request_id, false, "error", "RITHMIC_USER and RITHMIC_PASSWORD required");
                return;
            }

            try
            {
                // ── Build REngineParams (exact pattern from official samples) ──
                _params = new REngineParams();
                _params.AppName = "RithmicBridge";
                _params.AppVersion = "1.0.0.0";
                _params.AdmCallbacks = new bridgeAdmCallbacks();  // stub below
                _params.DmnSrvrAddr = dmnSrvrAddr;
                _params.DomainName = domainName;
                _params.LicSrvrAddr = licSrvrAddr;
                _params.LocBrokAddr = locBrokAddr;
                _params.LoggerAddr = loggerAddr;

                _out.Log("info", $"[Connect] system={_system} user={_user} exchange={_exchange} symbol={_symbol}");

                // ── Callback set with exchange/symbol ──
                _callbacks = new RithmicCallbacks(_out, _exchange, _symbol);

                // ── Instantiate REngine (pattern from samples) ──
                _engine = new REngine(_params);

                // ── Start login flow (pattern from SampleOrder.cs) ──
                // 1. Repository login
                _engine.loginRepository(_callbacks, "", _user, _password, "login_agent_repositoryc");
                _callbacks.RepositoryLoginStatus = RithmicCallbacks.LoginStatus.LoginInProgress;
                
                // Wait for repository login
                if (!SpinWait(() => _callbacks.RepositoryLoginStatus == RithmicCallbacks.LoginStatus.LoggedIn, 30000))
                {
                    Respond(env.request_id, false, "error", "repository login timed out");
                    return;
                }

                // 2. Full login (market data + trading system)
                _engine.login(_callbacks, 
                    "",  // sEnvKey
                    _user, 
                    _password,
                    mdCnnctPt,  // login to market data
                    Constants.DEFAULT_ENVIRONMENT_KEY,
                    _user,
                    _password,
                    tsCnnctPt,  // login to trading system 
                    "",   // sPnlCnnctPt
                    "",   // sIhEnvKey
                    "",   // sIhUser
                    "",   // sIhPassword
                    "");  // sIhCnnctPt

                // Wait for MD + TS login
                if (!SpinWait(() => _callbacks.LoggedIntoMd && _callbacks.LoggedIntoTs, 30000))
                {
                    Respond(env.request_id, false, "error", "login timed out (md=" + _callbacks.LoggedIntoMd + ", ts=" + _callbacks.LoggedIntoTs + ")");
                    return;
                }

                _out.Log("info", "[Connect] logged in to MD and TS");

                // 3. Get accounts
                _engine.getAccounts(_callbacks);

                if (!SpinWait(() => _callbacks.GotAccounts, 5000))
                {
                    _out.Log("warn", "[Connect] no accounts received");
                }

                if (_callbacks.Account == null)
                {
                    Respond(env.request_id, false, "error", "no accounts available");
                    return;
                }

                // 4. Subscribe to orders
                _engine.subscribeOrder(_callbacks.Account);

                // 5. List trade routes
                _callbacks.Exchange = _exchange;
                _engine.listTradeRoutes(null);

                if (!SpinWait(() => _callbacks.GotTradeRoutes, 10000))
                {
                    Respond(env.request_id, false, "error", "trade route list timed out");
                    return;
                }

                if (string.IsNullOrEmpty(_callbacks.TradeRouteToUse))
                {
                    Respond(env.request_id, false, "error", "no available trade route");
                    return;
                }

                _out.Log("info", $"[Connect] using trade route {_callbacks.TradeRouteToUse}");
                _connected = true;
                _authenticated = true;

                Respond(env.request_id, true, "message", "connected and authenticated");
            }
            catch (Exception ex)
            {
                _out.Log("error", $"[Connect] exception: {ex}");
                Respond(env.request_id, false, "error", ex.Message);
            }
        }

        private void HandleSubscribeMarketData(BridgeEnvelope env)
        {
            if (!_authenticated)
            {
                Respond(env.request_id, false, "error", "not authenticated");
                return;
            }

            try
            {
                // Pattern from SampleMD.cs
                _engine.subscribe(_exchange, _symbol, SubscriptionFlags.Prints | SubscriptionFlags.Best, null);
                _out.Log("info", $"[Subscribe] {_exchange}:{_symbol}");
                Respond(env.request_id, true);
            }
            catch (Exception ex)
            {
                _out.Log("error", $"[Subscribe] exception: {ex}");
                Respond(env.request_id, false, "error", ex.Message);
            }
        }

        private void HandlePlaceMarketOrder(BridgeEnvelope env)
        {
            if (!_authenticated)
            {
                Respond(env.request_id, false, "error", "not authenticated");
                return;
            }

            var side = env.payload.ContainsKey("side") ? Convert.ToString(env.payload["side"]) : "BUY";
            var qty = env.payload.ContainsKey("quantity") ? Convert.ToInt32(env.payload["quantity"]) : 1;

            try
            {
                MarketOrderParams mop = new MarketOrderParams();
                mop.Account = _callbacks.Account;
                mop.BuySellType = side == "SELL" ? BuySellType.Sell : BuySellType.Buy;
                mop.Duration = Constants.ORDER_DURATION_DAY;
                mop.EntryType = Constants.ORDER_ENTRY_TYPE_MANUAL;
                mop.Exchange = _exchange;
                mop.Qty = qty;
                mop.Symbol = _symbol;
                mop.TradeRoute = _callbacks.TradeRouteToUse;

                _callbacks.OrderComplete = false;

                _engine.sendOrder(mop);

                // Wait for fill (or immediate rejection)
                if (!SpinWait(() => _callbacks.OrderComplete, 15000))
                {
                    Respond(env.request_id, false, "error", "order timed out");
                    return;
                }

                _out.Log("info", $"[Order] placed {side} {qty} {_symbol}");
                Respond(env.request_id, true, "order_id", _callbacks.LastOrderId ?? "");
            }
            catch (Exception ex)
            {
                _out.Log("error", $"[Order] exception: {ex}");
                Respond(env.request_id, false, "error", ex.Message);
            }
        }

        private void HandleCancelOrder(BridgeEnvelope env)
        {
            if (!_authenticated)
            {
                Respond(env.request_id, false, "error", "not authenticated");
                return;
            }

            var orderId = env.payload.ContainsKey("order_id") ? Convert.ToString(env.payload["order_id"]) : "";
            if (string.IsNullOrEmpty(orderId))
            {
                Respond(env.request_id, false, "error", "order_id required");
                return;
            }

            try
            {
                OrderCancelParams ocp = new OrderCancelParams();
                ocp.OrderId = orderId;
                _engine.sendOrder(ocp);

                _out.Log("info", $"[Cancel] order {orderId}");
                Respond(env.request_id, true);
            }
            catch (Exception ex)
            {
                _out.Log("error", $"[Cancel] exception: {ex}");
                Respond(env.request_id, false, "error", ex.Message);
            }
        }

        private void HandleDisconnect(BridgeEnvelope env)
        {
            try
            {
                if (_engine != null)
                {
                    _engine.logout();
                    _engine.shutdown();
                    _engine = null;
                }
                _connected = false;
                _authenticated = false;
                _out.Log("info", "[Disconnect] done");
                Respond(env.request_id, true);
            }
            catch (Exception ex)
            {
                _out.Log("error", $"[Disconnect] exception: {ex}");
                Respond(env.request_id, false, "error", ex.Message);
            }
        }

        private void Respond(string requestId, bool ok, string extraKey = "", string extraVal = "")
        {
            var payload = new Dictionary<string, object>();
            payload["ok"] = ok;
            if (!string.IsNullOrEmpty(extraKey))
                payload[extraKey] = extraVal;

            var resp = new BridgeEnvelope
            {
                type = "response",
                request_id = requestId,
                payload = payload
            };

            string json = new JavaScriptSerializer().Serialize(resp);
            Console.WriteLine(json);
            Console.Out.Flush();
        }

        private bool SpinWait(Func<bool> predicate, int timeoutMs)
        {
            int waited = 0;
            while (waited < timeoutMs)
            {
                Thread.Sleep(100);
                waited += 100;
                if (predicate())
                    return true;
            }
            return false;
        }
    }

    // ── Command Input Parsing ────────────────────────────────────────────────────
    class BridgeInput
    {
        private readonly Action<BridgeEnvelope> _handler;

        public BridgeInput(Action<BridgeEnvelope> handler)
        {
            _handler = handler;
        }

        public void OnLine(string line)
        {
            try
            {
                var env = new JavaScriptSerializer().Deserialize<BridgeEnvelope>(line);
                if (env != null && env.type == "command")
                    _handler(env);
            }
            catch (Exception ex)
            {
                Console.Error.WriteLine($"JSON parse error: {ex.Message}");
            }
        }
    }

    // ── Minimal stub for AdmCallbacks (required by REngineParams) ──────────────────────
    class bridgeAdmCallbacks : AdmCallbacks
    {
        public override void Alert(AlertInfo oInfo) { }
    }
}