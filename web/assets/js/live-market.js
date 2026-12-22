// Live Pionex prices for display. The relay in workers/pionex-relay joins this page to
// Pionex's public trade stream. No key, account or order message exists here, and
// nothing reaches the simulated account.
(() => {
  const ENDPOINT = "wss://qookey-pionex-relay.q-oo109.workers.dev/v2/pionex/stream";
  // The hourly coin list supplies the pairs, the price 24 hours ago and the turnover.
  const LIST = "./data/coin-plans/index.json";
  const LIST_RELOAD_MS = 30 * 60_000;
  const LIST_OLD_MS = 4 * 3_600_000;
  // Pionex closes a connection that sends 120 requests at once. Five a second is accepted.
  const REQUEST_MS = 200;
  const MAX_PAIRS = 40;
  // Pionex sends a PING every 15 seconds.
  const SILENT_MS = 45_000;
  const RETRY_MS = [5_000, 15_000, 60_000, 300_000];
  const SETTLED_MS = 60_000;
  const IDLE_CLOSE_MS = 30_000;
  const UNAVAILABLE_AFTER = 2;
  const decoder = new TextDecoder();
  const SYMBOL = /^[\p{L}\p{N}]{1,30}_USDT(_PERP)?$/u;

  // Each connection is one of the 100,000 requests a day that Cloudflare allows the
  // account. It stays open only while the page shows at least one pair.
  function start({ onTrade, onStatus }) {
    let wanted = new Set();
    let sent = new Set();
    let socket = null;
    let openedAt = null;
    let lastMessageAt = 0;
    let failures = 0;
    let nextAt = 0;
    let retryTimer;
    let requestTimer;
    let idleTimer;
    let stopped = false;

    const needed = () => !stopped && !document.hidden && navigator.onLine && wanted.size > 0;

    function status() {
      if (!navigator.onLine) return "OFFLINE";
      if (openedAt !== null) return document.hidden ? "PAUSED" : "LIVE";
      if (!needed()) return "PAUSED";
      return failures >= UNAVAILABLE_AFTER ? "UNAVAILABLE" : "CONNECTING";
    }
    const publish = () => { if (!stopped) onStatus(status()); };

    function drop() {
      const closing = socket;
      socket = null;
      openedAt = null;
      sent = new Set();
      clearTimeout(requestTimer);
      requestTimer = undefined;
      closing?.close();
    }

    function lost() {
      failures = openedAt !== null && Date.now() - openedAt >= SETTLED_MS ? 1 : failures + 1;
      nextAt = Date.now() + RETRY_MS[Math.min(failures, RETRY_MS.length) - 1];
      drop();
      update();
    }

    // Sends one request at a time. New pairs go first, unless there is no room for them.
    function request() {
      requestTimer = undefined;
      if (openedAt === null) return;
      const add = [...wanted].find(symbol => !sent.has(symbol));
      const remove = [...sent].find(symbol => !wanted.has(symbol));
      const removing = remove !== undefined && (add === undefined || sent.size >= MAX_PAIRS);
      const symbol = removing ? remove : add;
      if (symbol === undefined) return;
      if (removing) sent.delete(symbol);
      else sent.add(symbol);
      socket.send(JSON.stringify({ op: removing ? "UNSUBSCRIBE" : "SUBSCRIBE", topic: "TRADE", symbol }));
      requestTimer = setTimeout(request, REQUEST_MS);
    }

    // Pionex sends its JSON in binary messages.
    function receive(data) {
      let message;
      try {
        message = JSON.parse(typeof data === "string" ? data : decoder.decode(data));
      } catch {
        return;
      }
      if (message?.op === "PING") {
        socket.send(JSON.stringify({ op: "PONG", timestamp: Date.now() }));
      } else if (message?.op === "CLOSE") {
        lost();
      } else if (message?.topic === "TRADE" && sent.has(message.symbol) && Array.isArray(message.data)) {
        for (const trade of message.data) {
          const price = Number(trade?.price);
          if (trade?.symbol === message.symbol && Number.isFinite(price) && price > 0
            && Number.isSafeInteger(trade.timestamp)) onTrade(message.symbol, price, trade.timestamp, trade.tradeId);
        }
      }
    }

    function connect() {
      const opening = new WebSocket(ENDPOINT);
      opening.binaryType = "arraybuffer";
      socket = opening;
      lastMessageAt = Date.now();
      opening.addEventListener("open", () => {
        if (socket !== opening) return;
        openedAt = lastMessageAt = Date.now();
        request();
        publish();
      });
      opening.addEventListener("message", event => {
        if (socket !== opening) return;
        lastMessageAt = Date.now();
        receive(event.data);
      });
      opening.addEventListener("close", () => { if (socket === opening) lost(); });
    }

    function update() {
      clearTimeout(retryTimer);
      if (needed()) {
        clearTimeout(idleTimer);
        idleTimer = undefined;
        if (socket) {
          if (openedAt !== null && requestTimer === undefined) request();
        } else if (nextAt > Date.now()) {
          retryTimer = setTimeout(update, nextAt - Date.now());
        } else {
          connect();
        }
      } else if (socket && idleTimer === undefined) {
        // A short look at another tab does not cost a new connection.
        idleTimer = setTimeout(() => { idleTimer = undefined; drop(); publish(); }, IDLE_CLOSE_MS);
      }
      publish();
    }

    const watchdog = setInterval(() => {
      if (openedAt !== null && Date.now() - openedAt >= SETTLED_MS) failures = 0;
      if (socket && Date.now() - lastMessageAt > SILENT_MS) lost();
    }, 5_000);
    const events = [[document, "visibilitychange"], [window, "online"], [window, "offline"]];
    for (const [target, name] of events) target.addEventListener(name, update);
    publish();

    return {
      watch(symbols) {
        wanted = new Set([...symbols].filter(symbol => SYMBOL.test(symbol)).slice(0, MAX_PAIRS));
        update();
      },
      stop() {
        stopped = true;
        drop();
        clearTimeout(retryTimer);
        clearTimeout(idleTimer);
        clearInterval(watchdog);
        for (const [target, name] of events) target.removeEventListener(name, update);
      }
    };
  }

  const positive = value => (Number.isFinite(value) && value > 0 ? value : null);

  function readList(index) {
    if (index?.schema !== "qookey-coin-plans-v0.1" || index.authority !== false || index.source !== "PIONEX_PUBLIC"
      || index.status !== "READY" || !Number.isSafeInteger(index.pricesAtMs) || !Array.isArray(index.coins)) return null;
    const coins = index.coins.filter(coin => SYMBOL.test(coin?.symbol) && typeof coin.id === "string")
      .map(({ id, symbol, market, price, open24h, amount24h }) => ({
        id, symbol, spot: market === "SPOT",
        price: positive(price), open: positive(open24h), turnover: positive(amount24h)
      }))
      .sort((left, right) => (right.turnover ?? 0) - (left.turnover ?? 0));
    return coins.length ? { coins, atMs: index.pricesAtMs } : null;
  }

  const SHORT_LIST = 10;
  const STATES = {
    CONNECTING: ["連線中", "neutral"],
    LIVE: ["即時", "pass"],
    PAUSED: ["已暫停", "neutral"],
    OFFLINE: ["網路離線", "pending"],
    UNAVAILABLE: ["連不上 Pionex", "danger"]
  };
  const clock = options => new Intl.DateTimeFormat("zh-TW", {
    timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23", ...options
  });
  const minute = clock();
  const second = clock({ second: "2-digit" });

  function price(value) {
    if (value === null) return "—";
    return value.toLocaleString("en-US", value >= 1
      ? { minimumFractionDigits: 2, maximumFractionDigits: value >= 100 ? 2 : 4 }
      : { maximumSignificantDigits: 5 });
  }

  function change(value) {
    if (value === null) return "—";
    const size = Math.abs(value).toFixed(2);
    return `${Number(size) === 0 ? "" : value < 0 ? "−" : "+"}${size}%`;
  }

  // Turnover in 萬 or 億, as Taiwanese readers count.
  function turnover(value) {
    if (value === null) return "—";
    const [size, unit] = value >= 1e8 ? [value / 1e8, " 億"] : [value / 1e4, " 萬"];
    return size.toLocaleString("en-US", { maximumFractionDigits: size >= 100 ? 0 : 1 }) + unit;
  }

  function mount(panel) {
    const badge = panel.querySelector(".badge");
    const body = panel.querySelector("tbody");
    const search = panel.querySelector("input");
    const all = panel.querySelector("button");
    const count = panel.querySelector(".live-market-count");
    const updated = panel.querySelector(".live-market-time");
    const basis = panel.querySelector(".live-market-basis");
    const trades = new Map();
    const rows = new Map();
    const visible = new Set();
    let list = null;
    let expanded = false;
    let newestMs = null;
    let watchTimer;
    let changed = new Set();

    const stream = start({
      onStatus(status) {
        const [label, tone] = STATES[status];
        // The badge is announced to screen readers, so it changes only with the status.
        if (badge.textContent !== label) badge.textContent = label;
        badge.className = `badge ${tone}`;
        panel.classList.toggle("is-old", status !== "LIVE");
        showTime();
      },
      onTrade(symbol, value, timeMs, id) {
        const known = trades.get(symbol);
        if (known && (timeMs < known.timeMs || (timeMs === known.timeMs && String(id) < known.id))) return;
        trades.set(symbol, { price: value, timeMs, id: String(id) });
        newestMs = Math.max(newestMs ?? 0, timeMs);
        changed.add(symbol);
      }
    });

    function showTime() {
      if (!list) return;
      const live = !panel.classList.contains("is-old");
      if (newestMs === null) updated.textContent = live ? "已連線，等待第一筆成交。" : "還沒有收到即時價格，先顯示每小時的價格。";
      else updated.textContent = `${live ? "最新成交" : "即時價格停在"}：${second.format(newestMs)}（台北）`;
    }

    function fill(coin) {
      const row = rows.get(coin.symbol);
      const trade = trades.get(coin.symbol);
      // A trade can be older than the hourly list when a pair was off the screen.
      const live = trade && trade.timeMs > list.atMs;
      const last = live ? trade.price : coin.price;
      const moved = last === null || coin.open === null || Date.now() - list.atMs > LIST_OLD_MS
        ? null : (last / coin.open - 1) * 100;
      const cells = row.querySelectorAll("td");
      row.classList.toggle("is-hourly", !live);
      cells[0].textContent = price(last);
      cells[1].textContent = change(moved);
      cells[1].className = moved === null ? "" : moved < 0 ? "cell-fall" : "cell-pass";
      cells[2].textContent = turnover(coin.turnover);
    }

    const sight = new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) visible.add(target.dataset.symbol);
        else visible.delete(target.dataset.symbol);
      }
      clearTimeout(watchTimer);
      watchTimer = setTimeout(() => stream.watch(visible), 300);
    });

    function draw() {
      const wanted = search.value.trim().toUpperCase();
      const found = wanted ? list.coins.filter(coin => coin.id.toUpperCase().includes(wanted)) : list.coins;
      const shown = expanded ? found : found.slice(0, SHORT_LIST);
      sight.disconnect();
      visible.clear();
      rows.clear();
      body.replaceChildren(...shown.map(coin => {
        const row = document.createElement("tr");
        const name = document.createElement("th");
        name.scope = "row";
        name.textContent = coin.id;
        if (coin.spot) {
          const tag = document.createElement("small");
          tag.textContent = " 現貨";
          name.append(tag);
        }
        row.dataset.symbol = coin.symbol;
        row.append(name, ...Array.from({ length: 3 }, () => document.createElement("td")));
        rows.set(coin.symbol, row);
        fill(coin);
        return row;
      }));
      for (const row of rows.values()) sight.observe(row);
      if (!rows.size) stream.watch([]);
      count.textContent = !found.length ? "找不到這個幣種。" : `顯示 ${shown.length}／${found.length} 個，依 24 小時成交額排序。`;
      all.hidden = found.length <= SHORT_LIST;
      all.textContent = expanded ? `只看前 ${SHORT_LIST} 個` : `顯示全部 ${found.length} 個`;
      all.setAttribute("aria-expanded", String(expanded));
    }

    async function load() {
      let next = null;
      try {
        const response = await fetch(LIST, { cache: "no-cache" });
        if (response.ok) next = readList(await response.json());
      } catch { /* The list on the page still applies. */ }
      if (next && next.atMs !== list?.atMs) {
        list = next;
        basis.textContent = `漲跌和成交額用 ${minute.format(list.atMs)}（台北）的資料計算，大約每小時更新。`;
        draw();
      }
      if (list) showTime();
      else updated.textContent = "目前讀不到幣種清單，稍後會再試。";
    }

    search.addEventListener("input", () => { if (list) draw(); });
    all.addEventListener("click", () => { expanded = !expanded; draw(); });
    setInterval(() => {
      if (!changed.size) return;
      const symbols = changed;
      changed = new Set();
      for (const coin of list.coins) if (symbols.has(coin.symbol) && rows.has(coin.symbol)) fill(coin);
      showTime();
    }, 1_000);
    setInterval(() => { if (!document.hidden) load(); }, LIST_RELOAD_MS);
    load();
  }

  globalThis.QookeyLiveMarket = Object.freeze({ ENDPOINT, start, readList });
  // Deferred scripts finish before this event, so the panel is in the page by then.
  globalThis.document?.addEventListener("DOMContentLoaded", () => {
    const panel = document.getElementById("live-market");
    if (panel) mount(panel);
  });
})();
