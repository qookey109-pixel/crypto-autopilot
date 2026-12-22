// Live Pionex prices for display. Public WebSocket only: no key, account or order
// message exists here, and nothing is written back to the simulated account.
(() => {
  const ENDPOINT = "wss://ws.pionex.com/wsPub";
  const TOPICS = ["TRADE", "INDEX"];
  const SYMBOL = /^[A-Z0-9]{1,20}_USDT_PERP$/;
  const MAX_SYMBOLS = 10;
  const SEND_GAP_MS = 250; // Pionex accepts at most 5 messages per second.
  const STALE_MS = 30_000;
  const SILENT_MS = 45_000; // Pionex sends a heartbeat every 15 seconds.
  const HIDDEN_GRACE_MS = 30_000;
  const RETRY_MS = [2_000, 5_000, 15_000, 60_000, 300_000];
  const UNAVAILABLE_AFTER = 3;

  const positive = value => {
    const parsed = typeof value === "string" && value.trim() ? Number(value) : NaN;
    return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
  };
  const finite = value => {
    const parsed = typeof value === "string" && value.trim() ? Number(value) : NaN;
    return Number.isFinite(parsed) ? parsed : null;
  };
  const time = value => (Number.isSafeInteger(value) && value > 0 ? value : null);

  function applyTrades(market, rows) {
    for (const row of rows) {
      const price = positive(row?.price);
      const at = time(row?.timestamp);
      if (row?.symbol !== market.symbol || price === null || at === null) continue;
      // Rows arrive newest first, so an equal time never replaces the first one.
      if (at <= (market.lastTradeAtMs ?? 0)) continue;
      market.lastPrice = price;
      market.lastTradeAtMs = at;
    }
  }

  function applyIndex(market, rows) {
    for (const row of rows) {
      const markPrice = positive(row?.markPrice);
      const at = time(row?.updateTime);
      if (row?.symbol !== market.symbol || markPrice === null || at === null) continue;
      if (at < (market.markPriceAtMs ?? 0)) continue;
      market.markPrice = markPrice;
      market.markPriceAtMs = at;
      market.indexPrice = positive(row.indexPrice);
      market.nextFundingRate = finite(row.nextFundingRate);
      market.nextFundingAtMs = time(row.nextFundingTime);
    }
  }

  function start({ symbols, onUpdate }) {
    const wanted = [...new Set(symbols)];
    if (!wanted.length || wanted.length > MAX_SYMBOLS || !wanted.every(s => SYMBOL.test(s))) {
      throw new Error("live market symbols are invalid");
    }
    const markets = new Map(wanted.map(symbol => [symbol, {
      symbol, lastPrice: null, lastTradeAtMs: null, markPrice: null, markPriceAtMs: null,
      indexPrice: null, nextFundingRate: null, nextFundingAtMs: null
    }]));
    let socket = null;
    let sendTimer;
    let retryTimer;
    let hiddenTimer;
    let failures = 0;
    let lastFrameAt = 0;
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
      source: "PIONEX_PUBLIC_WEBSOCKET",
      authority: false,
      status: status(),
      receivedAtMs,
      markets: [...markets.values()].map(market => ({ ...market }))
    });

    function disconnect() {
      clearInterval(sendTimer);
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

    function subscribe(current) {
      const queue = wanted.flatMap(symbol => TOPICS.map(topic => ({ op: "SUBSCRIBE", topic, symbol })));
      sendTimer = setInterval(() => {
        current.send(JSON.stringify(queue.shift()));
        if (!queue.length) clearInterval(sendTimer);
      }, SEND_GAP_MS);
    }

    function receive(current, raw) {
      lastFrameAt = Date.now();
      let message;
      try {
        message = JSON.parse(raw);
      } catch {
        return;
      }
      if (message?.op === "PING") {
        current.send(JSON.stringify({ op: "PONG", timestamp: Date.now() }));
        return;
      }
      if (message?.op === "CLOSE") {
        retry();
        return;
      }
      const market = markets.get(message?.symbol);
      if (!market || !Array.isArray(message.data)) return;
      if (message.topic === "TRADE") applyTrades(market, message.data);
      else if (message.topic === "INDEX") applyIndex(market, message.data);
      else return;
      receivedAtMs = lastFrameAt;
      failures = 0;
    }

    function connect() {
      disconnect();
      if (stopped || paused || !navigator.onLine) return;
      let current;
      try {
        current = new WebSocket(ENDPOINT);
      } catch {
        retry();
        return;
      }
      socket = current;
      lastFrameAt = Date.now();
      // A replaced socket can still deliver events, so each one checks that it is current.
      current.addEventListener("open", () => { if (socket === current) subscribe(current); });
      current.addEventListener("message", event => { if (socket === current) receive(current, event.data); });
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

    // One tick a second keeps a busy market from redrawing the page on every trade.
    const ticker = setInterval(() => {
      if (socket && Date.now() - lastFrameAt >= SILENT_MS) retry();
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

  globalThis.QookeyLiveMarket = Object.freeze({ ENDPOINT, start });
})();
