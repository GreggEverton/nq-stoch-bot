using System;
using System.Collections.Generic;
using System.Web.Script.Serialization;

namespace RithmicBridge
{
    public class BridgeEnvelope
    {
        public string type { get; set; }
        public Dictionary<string, object> payload { get; set; }
        public string request_id { get; set; }
        public int protocol_version { get; set; } = 1;
    }

    public static class BridgeJson
    {
        private static readonly JavaScriptSerializer Serializer = new JavaScriptSerializer();

        public static string Serialize(BridgeEnvelope env)
        {
            return Serializer.Serialize(env);
        }

        public static BridgeEnvelope Deserialize(string line)
        {
            return Serializer.Deserialize<BridgeEnvelope>(line);
        }

        public static BridgeEnvelope Response(string requestId, bool ok, Dictionary<string, object> payload = null)
        {
            var merged = payload ?? new Dictionary<string, object>();
            merged["ok"] = ok;
            return new BridgeEnvelope
            {
                type = "response",
                request_id = requestId,
                payload = merged,
            };
        }

        public static BridgeEnvelope Event(string eventName, Dictionary<string, object> payload = null)
        {
            var merged = payload ?? new Dictionary<string, object>();
            merged["event"] = eventName;
            return new BridgeEnvelope
            {
                type = "event",
                payload = merged,
            };
        }
    }
}
