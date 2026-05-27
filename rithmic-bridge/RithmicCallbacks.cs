using System;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace RithmicBridge
{
    /*
     * RithmicCallbacks
     *
     * Implements the full RCallbacks interface as seen in the official samples.
     * Each callback translates the native Rithmic event into a JSON bridge event
     * that the Python bot can consume over stdio.
     *
     * Key state machine from SampleMD / SampleOrder:
     * - loginRepository() → wait for Alert(LoginComplete) on Repository connection
     * - Check / accept agreements if needed
     * - login() → wait for LoggedIntoMd AND LoggedIntoTs
     * - getAccounts() / AccountList callback
     * - subscribeOrder() / listTradeRoutes() → wait for GotTradeRoutes
     * - sendOrder() → wait for LineUpdate with CompletionReason
     */

    public class RithmicCallbacks : RCallbacks
    {
        // ── Login State ──────────────────────────────────────────────────
        public enum LoginStatus { NotLoggedIn, LoginInProgress, LoginFailed, LoggedIn }

        public LoginStatus RepositoryLoginStatus { get; private set; } = LoginStatus.NotLoggedIn;
        public LoginStatus MarketDataLoginStatus { get; private set; } = LoginStatus.NotLoggedIn;
        public LoginStatus TradingLoginStatus { get; private set; } = LoginStatus.NotLoggedIn;

        public bool LoggedIntoMd => MarketDataLoginStatus == LoginStatus.LoggedIn;
        public bool LoggedIntoTs => TradingLoginStatus == LoginStatus.LoggedIn;

        public bool ReceivedAgreementList { get; private set; }
        public int UnacceptedMandatoryAgreementCount { get; private set; }

        // ── Accounts / Trade Routes ──────────────────────────────────────
        public bool GotAccounts { get; private set; }
        public AccountInfo Account { get; private set; }

        public bool GotTradeRoutes { get; private set; }
        public string TradeRouteToUse { get; private set; }

        public bool GotPriceIncrInfo { get; private set; }

        // ── Orders ───────────────────────────────────────────────────────
        public bool OrderComplete { get; private set; }
        public string LastOrderId { get; private set; }

        // ── Configured Exchange / Symbol (from connect payload) ──────────
        public string Exchange { get; set; }
        public string Symbol { get; set; }

        // ── Event Output ─────────────────────────────────────────────────
        private readonly BridgeOutput _out;

        public RithmicCallbacks(BridgeOutput out_, string exchange, string symbol)
        {
            _out = out_;
            Exchange = exchange;
            Symbol = symbol;
        }

        // ── RCallbacks: Alert ────────────────────────────────────────────
        public override void Alert(com.omnesys.rapi.AlertInfo oInfo)
        {
            _out.Log("info", $"[Alert] conn={oInfo.ConnectionId} type={oInfo.AlertType} msg={oInfo.Message}");

            if (oInfo.ConnectionId == ConnectionId.Repository)
            {
                if (oInfo.AlertType == AlertType.LoginComplete)
                    RepositoryLoginStatus = LoginStatus.LoggedIn;
                else if (oInfo.AlertType == AlertType.LoginFailed)
                    RepositoryLoginStatus = LoginStatus.LoginFailed;
                else if (oInfo.AlertType == AlertType.AgreementListReady)
                    ReceivedAgreementList = true;
            }

            if (oInfo.ConnectionId == ConnectionId.MarketData)
            {
                if (oInfo.AlertType == AlertType.LoginComplete)
                    MarketDataLoginStatus = LoginStatus.LoggedIn;
                else if (oInfo.AlertType == AlertType.LoginFailed)
                    MarketDataLoginStatus = LoginStatus.LoginFailed;
            }

            if (oInfo.ConnectionId == ConnectionId.TradingSystem)
            {
                if (oInfo.AlertType == AlertType.LoginComplete)
                    TradingLoginStatus = LoginStatus.LoggedIn;
                else if (oInfo.AlertType == AlertType.LoginFailed)
                    TradingLoginStatus = LoginStatus.LoginFailed;
            }
        }

        // ── RCallbacks: Market Data ──────────────────────────────────────
        public override void MarketDataUpdate(MarketDataUpdateInfo oInfo)
        {
            // Primary tradeable price = last trade price from prints
            double? lastPrice = null;
            int? lastSize = null;

            if ((oInfo.InfoMask & InfoMaskConstants.Prices) != 0)
            {
                lastPrice = oInfo.LastTradePrice;
                lastSize = oInfo.LastTradeSize;
            }

            if (lastPrice.HasValue)
            {
                _out.Tick(lastPrice.Value, lastSize ?? 1, oInfo.Timestamp);
            }
        }

        public override void TimeDataUpdate(TimeDataUpdateInfo oInfo)
        {
            // Can emit heartbeat / time sync events here if needed
        }

        public override void MktClose(MarketCloseInfo oInfo)
        {
            _out.Event("market_close", new Dictionary<string, object>
            {
                { "message", oInfo.ToString() }
            });
        }

        // ── RCallbacks: Orders ───────────────────────────────────────────
        public override void LineUpdate(LineInfo oInfo)
        {
            _out.Log("info", $"[LineUpdate] order={oInfo.OrderId} status={oInfo.Status} filled={oInfo.FilledQty} completion={oInfo.CompletionReason}");

            LastOrderId = oInfo.OrderId;

            if (!string.IsNullOrEmpty(oInfo.CompletionReason))
            {
                OrderComplete = true;
            }

            _out.OrderUpdate(new Dictionary<string, object>
            {
                { "order_id", oInfo.OrderId ?? "" },
                { "status", oInfo.Status ?? "" },
                { "filled_qty", oInfo.FilledQty },
                { "avg_fill_price", oInfo.AvgFillPrice },
                { "completion_reason", oInfo.CompletionReason ?? "" },
            });
        }

        public override void FillReport(OrderFillReport oReport)
        {
            double price = oReport.ExecPrice;
            int qty = oReport.ExecQty;
            string side = oReport.BuySellType == BuySellType.Buy ? "BUY" : "SELL";

            _out.Log("info", $"[FillReport] order={oReport.OrderId} {side} {qty} @ {price}");
            _out.Fill(new Dictionary<string, object>
            {
                { "order_id", oReport.OrderId ?? "" },
                { "side", side },
                { "price", price },
                { "qty", qty },
                { "timestamp", oReport.ExecutionTime }
            });
        }

        public override void FailureReport(OrderFailureReport oReport)
        {
            _out.Log("error", $"[FailureReport] order={oReport.OrderId} error={oReport.Message}");
            _out.Event("order_failure", new Dictionary<string, object>
            {
                { "order_id", oReport.OrderId ?? "" },
                { "error", oReport.Message ?? "" }
            });
        }

        // ── RCallbacks: Account / Trade Routes ───────────────────────────
        public override void AccountList(AccountListInfo oInfo)
        {
            _out.Log("info", $"[AccountList] count={oInfo.Accounts.Count}");
            GotAccounts = true;

            if (oInfo.Accounts.Count > 0)
            {
                var first = oInfo.Accounts[0];
                Account = new AccountInfo(first.FcmId, first.IbId, first.AccountId);
            }
        }

        public override void TradeRouteList(TradeRouteListInfo oInfo)
        {
            _out.Log("info", $"[TradeRouteList] count={oInfo.TradeRoutes.Count}");
            GotTradeRoutes = true;

            string route = null;
            for (int i = 0; i < oInfo.TradeRoutes.Count; i++)
            {
                var tr = oInfo.TradeRoutes[i];
                _out.Log("info", $"  TradeRoute[{i}]: {tr.Exchange}/{tr.TradeRoute} status={tr.Status} fcm={tr.FcmId} ib={tr.IbId}");

                if (route == null &&
                    tr.FcmId == Account.FcmId &&
                    tr.IbId == Account.IbId &&
                    tr.Exchange == Exchange &&
                    tr.Status == Constants.TRADE_ROUTE_STATUS_UP)
                {
                    route = tr.TradeRoute;
                }
            }

            TradeRouteToUse = route;
        }

        // ── RCallbacks: Price Increments ────────────────────────────────
        public override void PriceIncrUpdate(PriceIncrInfo oInfo)
        {
            GotPriceIncrInfo = true;
        }

        // ── RCallbacks: Bar / History ────────────────────────────────────
        public override void Bar(BarInfo oInfo)
        {
            _out.Event("bar", new Dictionary<string, object>
            {
                { "timestamp", oInfo.BarStartTime },
                { "open", oInfo.OpenPrice },
                { "high", oInfo.HighPrice },
                { "low", oInfo.LowPrice },
                { "close", oInfo.ClosePrice },
                { "volume", oInfo.Volume }
            });
        }

        public override void BarReplay(BarReplayInfo oInfo)
        {
            _out.Bar(new Dictionary<string, object>
            {
                { "timestamp", oInfo.BarStartTime },
                { "open", oInfo.OpenPrice },
                { "high", oInfo.HighPrice },
                { "low", oInfo.LowPrice },
                { "close", oInfo.ClosePrice },
                { "volume", oInfo.Volume }
            });
        }

        // ── Spare stubs ──────────────────────────────────────────────────
        public override void ExecutionReplay(ExecutionReplayInfo oInfo) { }
        public override void OpenOrderReplay(OrderReplayInfo oInfo) { }
        public override void OrderReplay(OrderReplayInfo oInfo) { }
        public override void TradeReplay(TradeReplayInfo oInfo) { }
        public override void PnlReplay(PnlReplayInfo oInfo) { }
        public override void PnlUpdate(PnlUpdateInfo oInfo) { }
        public override void PositionUpdate(PositionUpdateInfo oInfo) { }
        public override void SettlementReplay(SettlementReplayInfo oInfo) { }
        public override void SystemShutdown(SystemShutdownInfo oInfo) { }
        public override void ModifyReport(OrderModifyReport oReport) { }
        public override void NotCancelledReport(OrderNotCancelledReport oReport) { }
        public override void NotModifiedReport(OrderNotModifiedReport oReport) { }
        public override void ProductRmsList(ProductRmsListInfo oInfo) { }
        public override void PasswordChange(PasswordChangeInfo oInfo) { }
    }

    // ── Bridge JSON Output Helper ─────────────────────────────────────────
    public class BridgeOutput
    {
        private readonly JavaScriptSerializer _ser = new JavaScriptSerializer();

        public void Tick(double price, int size, double timestamp)
        {
            Event("tick", new Dictionary<string, object>
            {
                { "price", price },
                { "size", size },
                { "timestamp", timestamp }
            });
        }

        public void Fill(Dictionary<string, object> d)
        {
            d["event"] = "fill";
            Emit(new BridgeEnvelope { type = "event", payload = d });
        }

        public void OrderUpdate(Dictionary<string, object> d)
        {
            d["event"] = "order_update";
            Emit(new BridgeEnvelope { type = "event", payload = d });
        }

        public void Event(string eventName, Dictionary<string, object> payload)
        {
            payload["event"] = eventName;
            Emit(new BridgeEnvelope { type = "event", payload = payload });
        }

        public void Log(string level, string message)
        {
            Event("log", new Dictionary<string, object>
            {
                { "level", level },
                { "message", message }
            });
        }

        public void Bar(Dictionary<string, object> d)
        {
            d["event"] = "bar";
            Emit(new BridgeEnvelope { type = "event", payload = d });
        }

        private void Emit(BridgeEnvelope env)
        {
            string json = _ser.Serialize(env);
            Console.WriteLine(json);
            Console.Out.Flush();
        }
    }
}