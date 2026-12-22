// Live Binance spot prices for display. Public market data only: no key, account or
// order message exists here, and nothing reaches the simulated account on Pionex.
(() => {
  const ENDPOINT = "wss://data-stream.binance.vision/stream";
  const SYMBOL = /^[A-Z0-9]{1,20}USDT$/;
  const MAX_SYMBOLS = 10;
  const STALE_MS = 30_000;
  const SILENT_MS = 45_000;
  const HIDDEN_GRACE_MS = 30_000;
  const RETRY_MS = [2_000, 5_000, 15_000, 60_000, 300_000];
  const UNAVAILABLE_AFTER = 3;

  const positive = value => {
    const parsed = typeof value === "string" && value.trim() ? Number(value) : NaN;
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  };

  function applyTicker(market, row) {
    const lastPrice = positive(row.c);
    const openPrice = positive(row.o);
    if (lastPrice === null || openPrice === null || !Number.isSafeInteger(row.E) || row.E <= 0) return false;
    if (row.E < (market.eventAtMs ?? 0)) return false;
    market.lastPrice = lastPrice;
    market.change24hPct = (lastPrice / openPrice - 1) * 100;
    market.high24h = positive(row.h);
    market.low24h = positive(row.l);
    market.eventAtMs = row.E;
    return true;
  }

  function start({ symbols, onUpdate }) {
    const wanted = [...new Set(symbols)];
    if (!wanted.length || wanted.length > MAX_SYMBOLS || !wanted.every(s => SYMBOL.test(s))) {
      throw new Error("live market symbols are invalid");
    }
    const url = `${ENDPOINT}?streams=${wanted.map(s => `${s.toLowerCase()}@miniTicker`).join("/")}`;
    const markets = new Map(wanted.map(symbol => [symbol, {
      symbol, lastPrice: null, change24hPct: null, high24h: null, low24h: null, eventAtMs: null
    }]));
    let socket = null;
    let retryTimer;
    let hiddenTimer;
    let failures = 0;
    let quietSince = 0;
    let receivedAtMs = null;
    let paused = false;
    let stopped = false;

    function status() {
      if (paused) return "PAUSED";
      if (!navigator.onLine) return "OFFLINE";
      if (receivedAtMs !== null && Date.now() - receivedAtMs < STALE_MS) return "LIVE";
      if (failures >= UNAVAILABLE_AFTER) return "UNAVAILABLE";
      return receivedAtMs === null ? "CONNECTING" : "STALE";
    }

    const publish = () => onUpdate({
      schema: "qookey-live-market-v0.1",
      source: "BINANCE_SPOT_PUBLIC_WEBSOCKET",
      authority: false,
      status: status(),
      receivedAtMs,
      markets: [...markets.values()].map(market => ({ ...market }))
    });

    function disconnect() {
      clearTimeout(retryTimer);
      const closing = socket;
      socket = null;
      closing?.close();
    }

    function retry() {
      disconnect();
      if (stopped || paused || !navigator.onLine) return;
      retryTimer = setTimeout(connect, RETRY_MS[Math.min(failures, RETRY_MS.length - 1)]);
      failures += 1;
    }

    function receive(raw) {
      let row;
      try {
        row = JSON.parse(raw)?.data;
      } catch {
        return;
      }
      const market = row?.e === "24hrMiniTicker" ? markets.get(row.s) : undefined;
      if (!market || !applyTicker(market, row)) return;
      receivedAtMs = quietSince = Date.now();
      failures = 0;
    }

    function connect() {
      disconnect();
      if (stopped || paused || !navigator.onLine) return;
      let current;
      try {
        current = new WebSocket(url);
      } catch {
        retry();
        return;
      }
      socket = current;
      quietSince = Date.now();
      // A replaced socket can still deliver events, so each one checks that it is current.
      // The browser answers Binance's ping frames on its own.
      current.addEventListener("message", event => { if (socket === current) receive(event.data); });
      current.addEventListener("close", () => { if (socket === current) retry(); });
    }

    function visibility() {
      clearTimeout(hiddenTimer);
      if (document.hidden) {
        hiddenTimer = setTimeout(() => { paused = true; disconnect(); publish(); }, HIDDEN_GRACE_MS);
      } else if (paused) {
        paused = false;
        connect();
        publish();
      }
    }

    function online() { connect(); publish(); }
    function offline() { disconnect(); publish(); }

    // One tick a second keeps a busy market from redrawing the page on every message.
    const ticker = setInterval(() => {
      if (socket && Date.now() - quietSince >= SILENT_MS) retry();
      if (!paused) publish();
    }, 1_000);
    document.addEventListener("visibilitychange", visibility);
    window.addEventListener("online", online);
    window.addEventListener("offline", offline);
    connect();
    publish();
    visibility();

    return {
      stop() {
        stopped = true;
        disconnect();
        clearInterval(ticker);
        clearTimeout(hiddenTimer);
        document.removeEventListener("visibilitychange", visibility);
        window.removeEventListener("online", online);
        window.removeEventListener("offline", offline);
      }
    };
  }

  globalThis.QookeyLiveMarket = Object.freeze({ start });
})();
