// Candles and live prices of Binance's spot market, for the chart page only. Pionex stays the
// source of everything else: nothing from here reaches a plan, a strategy or the simulated account.
// Binance allows this use without a key. web/README.md has the limits.
(() => {
  const REST = "https://data-api.binance.vision/api/v3/klines";
  const STREAM = "wss://data-stream.binance.vision/stream?streams=";
  const DAY_MS = 86_400_000;
  const PAGE = 1000;
  // Bars shorter than a day of this week stay unread, because later tests need prices nobody has seen.
  const KEPT_FROM = Date.UTC(2026, 7, 28);
  const KEPT_UNTIL = Date.UTC(2026, 8, 4);
  const RETRY_MS = [2_000, 10_000, 60_000, 300_000];
  const IDLE_CLOSE_MS = 30_000;
  const pair = id => `${id}USDT`;
  const bar = ([timestamp, open, high, low, close, volume]) => ({
    timestamp, open: Number(open), high: Number(high), low: Number(low), close: Number(close), volume: Number(volume)
  });

  // The times to ask for, so that a page never touches the week that stays unread.
  function pageOf(end, stepMs) {
    if (stepMs >= DAY_MS || end < KEPT_FROM) return { endTime: end };
    if (end < KEPT_UNTIL) return { endTime: KEPT_FROM - 1 };
    return { startTime: Math.max(end - PAGE * stepMs + 1, KEPT_UNTIL), endTime: end };
  }

  // Up to 1,000 bars that begin before this time, oldest first. null: Binance has no such pair.
  async function read(id, interval, stepMs, before = Date.now() + 1) {
    if (!/^[A-Z0-9]{1,20}$/.test(id)) return null;
    const times = pageOf(before - 1, stepMs);
    const response = await fetch(`${REST}?${new URLSearchParams({ symbol: pair(id), interval, limit: PAGE, ...times })}`);
    if (response.status === 400) return null;
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const bars = (await response.json()).map(bar);
    return { bars, more: "startTime" in times || bars.length === PAGE };
  }

  // One connection for the coin on the chart. It closes while the page is hidden.
  let wanted = null;
  let socket = null;
  let failures = 0;
  let retryTimer;
  let idleTimer;

  function close() {
    clearTimeout(retryTimer);
    const closing = socket;
    socket = null;
    closing?.close();
  }
  function connect() {
    close();
    if (!wanted || document.hidden) return;
    const { id, interval, onBar, onDay, onTrade, onReturn } = wanted;
    const name = pair(id).toLowerCase();
    const opening = new WebSocket(`${STREAM}${name}@aggTrade/${name}@miniTicker/${name}@kline_${interval}`);
    let openedAt = null;
    socket = opening;
    opening.addEventListener("open", () => {
      if (socket !== opening) return;
      openedAt = Date.now();
      onReturn();
    });
    opening.addEventListener("message", ({ data }) => {
      if (socket !== opening) return;
      let message;
      try { message = JSON.parse(data)?.data; } catch { return; }
      if (message?.s !== pair(id)) return;
      if (message.e === "aggTrade") {
        const price = Number(message.p);
        if (price > 0) onTrade(price);
      } else if (message.e === "kline") {
        const { t, o, h, l, c, v } = message.k;
        onBar(bar([t, o, h, l, c, v]));
      } else if (message.e === "24hrMiniTicker") {
        const [price, open, high, low, turnover] = [message.c, message.o, message.h, message.l, message.q].map(Number);
        if (price > 0) onDay({ price, open, high, low, turnover });
      }
    });
    opening.addEventListener("close", () => {
      if (socket !== opening) return;
      socket = null;
      failures = openedAt !== null && Date.now() - openedAt > 60_000 ? 1 : failures + 1;
      retryTimer = setTimeout(connect, RETRY_MS[Math.min(failures, RETRY_MS.length) - 1]);
    });
  }
  function follow(next) {
    wanted = next;
    failures = 0;
    clearTimeout(idleTimer);
    connect();
  }
  document.addEventListener("visibilitychange", () => {
    clearTimeout(idleTimer);
    if (document.hidden) idleTimer = setTimeout(close, IDLE_CLOSE_MS);
    else if (wanted && !socket) connect();
  });

  globalThis.QookeyBinanceSpot = Object.freeze({ read, follow, stop: () => { wanted = null; close(); } });
})();
