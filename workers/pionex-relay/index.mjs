// Read-only relay for Pionex's public WebSocket stream. Pionex refuses the
// connection when a page on another site opens it, so the dashboard connects here.
// The stream carries public market data only. No key, account, order or storage is
// reachable.
const SOURCE = "https://ws.pionex.com/wsPub";
const PATH = "/v2/pionex/stream";
const SITE = "https://qookey109-pixel.github.io";

const refuse = error => Response.json({ error }, { status: 503, headers: { "Cache-Control": "no-store" } });

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (request.method !== "GET") return new Response("Method not allowed", { status: 405, headers: { Allow: "GET" } });
    if (url.pathname === "/") return new Response("Qookey Pionex price relay is running.");
    if (url.pathname !== PATH) return new Response("Not found", { status: 404 });
    if (request.headers.get("Origin") !== SITE) return new Response("Only the dashboard can read this.", { status: 403 });
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket") {
      return new Response("Open this address as a WebSocket.", { status: 426, headers: { Upgrade: "websocket" } });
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
