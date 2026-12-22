// Live Pionex prices for display. The relay in workers/pionex-relay joins this page to
// Pionex's public trade stream. No key, account or order message exists here, and
// nothing reaches the simulated account.
(() => {
  const ENDPOINT = "wss://qookey-pionex-relay.q-oo109.workers.dev/v2/pionex/stream";
  // The hourly coin list supplies the pairs, their earlier prices and the turnover.
  const LIST = "./data/coin-plans/market.json";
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
      if (document.hidden) return "PAUSED";
      if (openedAt !== null) return "LIVE";
      if (!needed()) return "WAITING";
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

  const HOUR_MS = 3_600_000;
  // A change compares a price with the known price nearest to that long before it.
  // Hourly prices exist for the last hours and 4H closes for the last week.
  const WINDOWS = {
    hour: { ms: HOUR_MS, within: 40 * 60_000 },
    fourHours: { ms: 4 * HOUR_MS, within: HOUR_MS },
    week: { ms: 7 * 24 * HOUR_MS, within: 2 * HOUR_MS }
  };
  const positive = value => (Number.isFinite(value) && value > 0 ? value : null);

  function readList(index) {
    if (index?.schema !== "qookey-coin-market-v0.1" || index.authority !== false || index.source !== "PIONEX_PUBLIC"
      || index.status !== "READY" || !Number.isSafeInteger(index.pricesAtMs) || !Array.isArray(index.coins)) return null;
    const coins = index.coins.filter(coin => SYMBOL.test(coin?.symbol) && typeof coin.id === "string"
      && positive(coin.price) && Array.isArray(coin.recent) && Array.isArray(coin.week))
      .map(coin => ({
        id: coin.id, symbol: coin.symbol, spot: coin.market === "SPOT", kind: coin.class,
        price: coin.price, open: positive(coin.open24h), turnover: positive(coin.amount24h) ?? 0, week: coin.week,
        points: [
          ...coin.week.map((price, place) => [coin.weekEndMs - (coin.week.length - 1 - place) * 4 * HOUR_MS, price]),
          ...coin.recent.map(([minute, price]) => [minute * 60_000, price]),
          [index.pricesAtMs, coin.price]
        ]
      }))
      .sort((left, right) => right.turnover - left.turnover);
    return coins.length ? { coins, atMs: index.pricesAtMs, withoutPrice: index.withoutPrice } : null;
  }

  // Returns the changes in percent up to this price, or null where no earlier price is known.
  function changes(coin, price, atMs, listMs) {
    const since = earlier => (earlier === null ? null : (price / earlier - 1) * 100);
    const before = ({ ms, within }) => {
      let best = null;
      for (const [timeMs, value] of coin.points) {
        const away = Math.abs(timeMs - (atMs - ms));
        if (away <= within && (best === null || away < best.away)) best = { away, value };
      }
      return best?.value ?? null;
    };
    return {
      hour: since(before(WINDOWS.hour)),
      fourHours: since(before(WINDOWS.fourHours)),
      day: since(atMs - listMs > LIST_OLD_MS ? null : coin.open),
      week: since(before(WINDOWS.week))
    };
  }

  const SHORT_LIST = 10;
  const CHANGE_COLUMNS = ["hour", "fourHours", "day", "week"];
  const STATES = {
    CONNECTING: ["連線中", "neutral"],
    LIVE: ["即時", "pass"],
    WAITING: ["看到表格時更新", "neutral"],
    PAUSED: ["已暫停", "neutral"],
    OFFLINE: ["網路離線", "pending"],
    UNAVAILABLE: ["連不上 Pionex", "danger"]
  };
  // Logos only where the name can mean one coin. The others show their first letter.
  const ICONS = new Set(`
    AAVE ACH ADA AKT ALGO APT AR ARB ARPA ATOM AUDIO AVAX AXL AXS BAT BCH BLUR BNB BNT BTC C98 CAKE
    CELR CHR CHZ CKB COMP COTI CRO CSPR CTSI CVC DASH DCR DGB DODO DOGE DOT DUSK DYDX EGLD ENJ ENS
    ETC ETH FET FIL GALA GLM GMX GRT HBAR ICP ILV IMX JASMY JUP KAS KAVA KSM LDO LINK LPT LQTY LSK
    LTC LUNA LUNC MANA MASK METIS MTL NEAR NEO NEXO NMR OGN ONE ONT OP ORDI PAXG PENDLE PEPE PHA POL
    POWR PYTH QKC QNT QTUM RAY REQ RLC ROSE RPL RSR RUNE SAND SEI SHIB SKL SNX SOL SSV STRK STX SUI
    SUSHI TAO TFUEL THETA TIA TLM TRB TRX TWT UMA UNI USDC USTC VET VTHO WAXP XAUT XCH XEC XLM XMR
    XRP XTZ XVG XVS YFI YGG ZEC ZEN ZIL ZRX
  `.trim().split(/\s+/));
  const clock = options => new Intl.DateTimeFormat("zh-TW", {
    timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23", ...options
  });
  const minute = clock();
  const second = clock({ second: "2-digit" });

  function price(value) {
    return value.toLocaleString("en-US", value >= 1
      ? { minimumFractionDigits: 2, maximumFractionDigits: value >= 100 ? 2 : 4 }
      : { maximumSignificantDigits: 5 });
  }

  function showChange(cell, value) {
    const size = value === null ? "" : Math.abs(value).toFixed(2);
    const direction = value === null || Number(size) === 0 ? "" : value < 0 ? "fall" : "rise";
    // The style adds an arrow, so the direction never depends on the colour alone.
    cell.textContent = value === null ? "—" : `${size}%`;
    cell.className = direction;
  }

  function coinMark(id) {
    if (ICONS.has(id)) {
      const image = document.createElement("img");
      Object.assign(image, { src: `./assets/icons/coins/${id}.svg`, alt: "", width: 24, height: 24, loading: "lazy" });
      image.className = "coin-mark";
      return image;
    }
    const letter = document.createElement("span");
    letter.className = "coin-mark";
    letter.textContent = [...id][0];
    letter.setAttribute("aria-hidden", "true");
    return letter;
  }

  // The column beside it says the same in a number.
  function weekLine(coin) {
    const values = [...coin.week, coin.price];
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 120 32");
    svg.setAttribute("aria-hidden", "true");
    if (values.length < 3) return svg;
    const low = Math.min(...values);
    const height = Math.max(...values) - low;
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", values.map((value, place) => {
      const x = (place / (values.length - 1)) * 118 + 1;
      const y = height ? 30 - ((value - low) / height) * 28 : 16;
      return `${place ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join(""));
    svg.setAttribute("class", `week-line ${coin.price < values[0] ? "fall" : "rise"}`);
    svg.append(path);
    return svg;
  }

  function mount(panel) {
    const badge = panel.querySelector(".badge");
    const body = panel.querySelector("tbody");
    const headers = [...panel.querySelectorAll("th[data-sort]")];
    const search = panel.querySelector("input");
    const kinds = panel.querySelector("select");
    const all = panel.querySelector(".live-market-all");
    const count = panel.querySelector(".live-market-count");
    const updated = panel.querySelector(".live-market-time");
    const trades = new Map();
    const rows = new Map();
    const visible = new Set();
    let list = null;
    let sort = { by: "rank", down: false };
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
      const hourly = `每小時價格是 ${minute.format(list.atMs)} 的資料`;
      updated.textContent = newestMs === null ? `${hourly}（台北）。`
        : `${live ? "最新成交" : "即時價格停在"} ${second.format(newestMs)}，${hourly}（台北）。`;
    }

    // A trade can be older than the hourly list when a pair was off the screen.
    function now(coin) {
      const trade = trades.get(coin.symbol);
      const live = trade !== undefined && trade.timeMs > list.atMs;
      const last = live ? trade.price : coin.price;
      return { live, price: last, ...changes(coin, last, live ? trade.timeMs : list.atMs, list.atMs) };
    }

    function fill(coin) {
      const row = rows.get(coin.symbol);
      const state = now(coin);
      const cells = row.querySelectorAll("td");
      row.classList.toggle("is-hourly", !state.live);
      cells[1].textContent = price(state.price);
      CHANGE_COLUMNS.forEach((name, place) => showChange(cells[place + 2], state[name]));
    }

    const sight = new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) visible.add(target.dataset.symbol);
        else visible.delete(target.dataset.symbol);
      }
      clearTimeout(watchTimer);
      watchTimer = setTimeout(() => stream.watch(visible), 300);
    });

    // Prices move while the page is open, but rows change places only when the user asks.
    function sorted(coins) {
      if (sort.by === "rank") return sort.down ? [...coins].reverse() : coins;
      const value = sort.by === "id" ? coin => coin.id : coin => now(coin)[sort.by];
      return coins.map(coin => ({ coin, value: value(coin) })).sort((left, right) => {
        if (left.value === null || right.value === null) return (left.value === null) - (right.value === null);
        const order = sort.by === "id" ? left.value.localeCompare(right.value) : left.value - right.value;
        return sort.down ? -order : order;
      }).map(({ coin }) => coin);
    }

    function draw() {
      const ranked = list.coins.filter(coin => PLAN_FILTERS[kinds.value].includes(coin.kind));
      const ranks = new Map(ranked.map((coin, place) => [coin, place + 1]));
      const wanted = search.value.trim().toUpperCase();
      const found = sorted(ranked.filter(coin => coin.id.toUpperCase().includes(wanted)));
      const shown = expanded ? found : found.slice(0, SHORT_LIST);
      sight.disconnect();
      visible.clear();
      rows.clear();
      body.replaceChildren(...shown.map(coin => {
        const row = document.createElement("tr");
        const cells = Array.from({ length: 7 }, () => document.createElement("td"));
        cells[0].textContent = ranks.get(coin);
        cells[6].append(weekLine(coin));
        const name = document.createElement("th");
        name.scope = "row";
        const label = document.createElement("span");
        label.className = "coin-name";
        label.append(coinMark(coin.id), coin.id);
        if (coin.spot) {
          const tag = document.createElement("small");
          tag.textContent = "現貨";
          label.append(tag);
        }
        name.append(label);
        row.dataset.symbol = coin.symbol;
        row.append(cells[0], name, ...cells.slice(1));
        rows.set(coin.symbol, row);
        fill(coin);
        return row;
      }));
      for (const row of rows.values()) sight.observe(row);
      if (!rows.size) stream.watch([]);
      for (const header of headers) {
        const active = header.dataset.sort === sort.by;
        if (active) header.setAttribute("aria-sort", sort.down ? "descending" : "ascending");
        else header.removeAttribute("aria-sort");
      }
      count.textContent = !found.length ? "找不到這個幣種。"
        : `顯示 ${shown.length}／${found.length} 個，名次依 24 小時成交額。`
          + (list.withoutPrice ? `另有 ${list.withoutPrice} 個幣種在 Pionex 沒有報價，沒有列出。` : "");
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
        draw();
      }
      if (list) showTime();
      else updated.textContent = "目前讀不到幣種清單，稍後會再試。";
    }

    for (const header of headers) {
      header.querySelector("button").addEventListener("click", () => {
        if (!list) return;
        const by = header.dataset.sort;
        // Numbers start with the highest, names and ranks with the first.
        sort = { by, down: sort.by === by ? !sort.down : !["rank", "id"].includes(by) };
        draw();
      });
    }
    search.addEventListener("input", () => { if (list) draw(); });
    kinds.addEventListener("change", () => { if (list) draw(); });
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

  globalThis.QookeyLiveMarket = Object.freeze({ ENDPOINT, start, readList, changes });
  // Deferred scripts finish before this event, so the panel is in the page by then.
  globalThis.document?.addEventListener("DOMContentLoaded", () => {
    const panel = document.getElementById("live-market");
    if (panel) mount(panel);
  });
})();
