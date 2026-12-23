import { market } from "./market.mjs";

// Read-only relay for Pionex's public WebSocket stream. Pionex refuses the
// connection when a page on another site opens it, so the dashboard connects here.
// The stream carries public market data only. No key, account, order or storage is
// reachable.
const SOURCE = "https://ws.pionex.com/wsPub";
const PATH = "/v2/pionex/stream";
const MARKET_PATH = "/v1/market";
const SITE = "https://qookey109-pixel.github.io";

const refuse = error => Response.json({ error }, { status: 503, headers: { "Cache-Control": "no-store" } });

// Cloudflare caches this Worker's answers, so each one that must stay out says so.
const say = (text, status, headers = {}) =>
  new Response(text, { status, headers: { "Cache-Control": "no-store", ...headers } });

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET") return say("Method not allowed", 405, { Allow: "GET" });
    if (url.pathname === "/") return say("Qookey Pionex price relay is running.", 200);
    if (![PATH, MARKET_PATH].includes(url.pathname)) return say("Not found", 404);
    if (request.headers.get("Origin") !== SITE) return say("Only the dashboard can read this.", 403);
    if (url.pathname === MARKET_PATH) return market(SITE);
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return say("Open this address as a WebSocket.", 426, { Upgrade: "websocket" });
    }

    let upstream;
    try {
      upstream = await fetch(SOURCE, { headers: { Upgrade: "websocket" } });
    } catch {
      return refuse("PIONEX_UNREACHABLE");
    }
    // Cloudflare joins the two connections, so no message runs through this code.
    return upstream.status === 101 ? upstream : refuse(`PIONEX_HTTP_${upstream.status}`);
  }
};
