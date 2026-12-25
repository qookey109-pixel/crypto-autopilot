// Candles and live prices of Binance's spot market, for what the site shows. Nothing from here
// reaches a plan, a strategy or the simulated account. They read Pionex.
// Binance allows this use without a key. web/README.md has the limits.
(() => {
  const REST = "https://data-api.binance.vision/api/v3/klines";
  const STREAM = "wss://data-stream.binance.vision/stream";
  const DAY_MS = 86_400_000;
  const PAGE = 1000;
  // Bars shorter than a day of this week stay unread, because later tests need prices nobody has seen.
  const KEPT_FROM = Date.UTC(2026, 7, 28);
  const KEPT_UNTIL = Date.UTC(2026, 8, 4);
  const RETRY_MS = [2_000, 10_000, 60_000, 300_000];
  const IDLE_CLOSE_MS = 30_000;
  const ASK_MS = 400;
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

  // One connection whose list of streams can change while it is open. It closes while the page
  // is hidden or the list is empty.
  function connection({ onMessage, onReturn = () => {}, onStatus = () => {} }) {
    let wanted = new Set();
    let sent = new Set();
    let socket = null;
    let openedAt = null;
    // The page has everything up to now, so only a later opening is a return.
    let current = false;
    let failures = 0;
    let messages = 0;
    let nextAt = 0;
    let retryTimer;
    let idleTimer;
    let askTimer;
    const status = () => onStatus(openedAt !== null ? "LIVE" : document.hidden ? "PAUSED" : failures > 1 ? "UNAVAILABLE" : "CONNECTING");

    function close() {
      clearTimeout(retryTimer);
      clearTimeout(askTimer);
      askTimer = undefined;
      const closing = socket;
      socket = null;
      openedAt = null;
      sent = new Set();
      closing?.close();
    }
    // Binance accepts five messages a second. One message can name many streams.
    function ask() {
      askTimer = undefined;
      if (openedAt === null) return;
      const [add, remove] = [[...wanted].filter(name => !sent.has(name)), [...sent].filter(name => !wanted.has(name))];
      const [method, params] = add.length ? ["SUBSCRIBE", add] : ["UNSUBSCRIBE", remove];
      if (!params.length) return;
      for (const name of params) sent[add.length ? "add" : "delete"](name);
      messages += 1;
      socket.send(JSON.stringify({ method, params, id: messages }));
      askTimer = setTimeout(ask, ASK_MS);
    }
    function connect() {
      close();
      if (!wanted.size || document.hidden) return;
      // A new list does not shorten the wait after a failure.
      if (nextAt > Date.now()) {
        retryTimer = setTimeout(connect, nextAt - Date.now());
        return;
      }
      const opening = new WebSocket(STREAM);
      socket = opening;
      opening.addEventListener("open", () => {
        if (socket !== opening) return;
        openedAt = Date.now();
        ask();
        if (current) onReturn();
        current = true;
        status();
      });
      opening.addEventListener("message", ({ data }) => {
        if (socket !== opening) return;
        let message;
        try { message = JSON.parse(data)?.data; } catch { return; }
        if (message?.s) onMessage(message);
      });
      opening.addEventListener("close", () => {
        if (socket !== opening) return;
        failures = openedAt !== null && Date.now() - openedAt > 60_000 ? 1 : failures + 1;
        nextAt = Date.now() + RETRY_MS[Math.min(failures, RETRY_MS.length) - 1];
        connect();
        status();
      });
    }
    document.addEventListener("visibilitychange", () => {
      clearTimeout(idleTimer);
      if (document.hidden) idleTimer = setTimeout(() => { close(); status(); }, IDLE_CLOSE_MS);
      else if (wanted.size && !socket) connect();
    });
    return {
      watch(names) {
        wanted = new Set(names);
        current = openedAt !== null;
        if (!wanted.size) close();
        else if (!socket) connect();
        else if (askTimer === undefined) ask();
      }
    };
  }

  function dayOf(message) {
    const [price, open, high, low, turnover] = [message.c, message.o, message.h, message.l, message.q].map(Number);
    return price > 0 ? { price, open, high, low, turnover, timeMs: message.E } : null;
  }

  // The coin on the chart.
  let wanted = null;
  const chart = connection({
    onReturn: () => wanted?.onReturn(),
    onMessage(message) {
      if (!wanted || message.s !== pair(wanted.id)) return;
      if (message.e === "aggTrade") {
        const price = Number(message.p);
        if (price > 0) wanted.onTrade(price);
      } else if (message.e === "kline" && message.k.i === wanted.interval) {
        const { t, o, h, l, c, v } = message.k;
        wanted.onBar(bar([t, o, h, l, c, v]));
      } else if (message.e === "24hrMiniTicker") {
        const day = dayOf(message);
        if (day) wanted.onDay(day);
      }
    }
  });
  function follow(next) {
    wanted = next;
    const name = pair(next.id).toLowerCase();
    chart.watch([`${name}@aggTrade`, `${name}@miniTicker`, `${name}@kline_${next.interval}`]);
  }

  // The prices of many coins, once a second, for the lists.
  function prices({ onDay, onStatus }) {
    const list = connection({ onStatus, onMessage(message) {
      const day = message.e === "24hrMiniTicker" ? dayOf(message) : null;
      if (day) onDay(message.s, day);
    } });
    return { watch: symbols => list.watch([...symbols].map(symbol => `${symbol.toLowerCase()}@miniTicker`)) };
  }

  globalThis.QookeyBinanceSpot = Object.freeze({ read, follow, prices, stop: () => { wanted = null; chart.watch([]); } });
})();
