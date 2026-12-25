// Live Pionex prices for display. The relay in workers/pionex-relay joins this page to
// Pionex's public trade stream. No key, account or order message exists here, and
// nothing reaches the simulated account.
(() => {
  const ENDPOINT = "wss://qookey-pionex-relay.q-oo109.workers.dev/v2/pionex/stream";
  // The hourly coin list supplies the pairs, their earlier prices and the turnover.
  const LIST = "./data/coin-plans/market.json";
  // The same for the coins that trade on Binance spot. TradingView shows that market, so it
  // comes first on the page. A coin without it shows Pionex.
  const BINANCE_LIST = "./data/coin-plans/binance.json";
  const BINANCE = "binance:";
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

  function readBinance(index) {
    if (index?.schema !== "qookey-binance-spot-prices-v0.1" || index.authority !== false || index.source !== "BINANCE_SPOT_PUBLIC"
      || index.status !== "READY" || !Number.isSafeInteger(index.pricesAtMs) || !Array.isArray(index.coins)) return new Map();
    return new Map(index.coins.filter(coin => /^[A-Z0-9]{1,30}USDT$/.test(coin?.symbol) && positive(coin.price)
      && Array.isArray(coin.recent) && Array.isArray(coin.week)).map(coin => [coin.id, { ...coin, atMs: index.pricesAtMs }]));
  }

  function readList(index, binance = new Map()) {
    if (index?.schema !== "qookey-coin-market-v0.1" || index.authority !== false || index.source !== "PIONEX_PUBLIC"
      || index.status !== "READY" || !Number.isSafeInteger(index.pricesAtMs) || !Array.isArray(index.coins)) return null;
    // Old Binance prices do not stand beside new ones of Pionex.
    const other = ({ id }) => {
      const coin = binance.get(id);
      return coin && index.pricesAtMs - coin.atMs < LIST_OLD_MS ? coin : null;
    };
    const coins = index.coins.filter(coin => SYMBOL.test(coin?.symbol) && typeof coin.id === "string"
      && positive(coin.price) && Array.isArray(coin.recent) && Array.isArray(coin.week))
      .map(coin => ({ total: positive(coin.turnover24h) ?? positive(coin.amount24h) ?? 0, kind: coin.class,
        source: other(coin) ? "binance" : coin.market === "SPOT" ? "spot" : "perp", atMs: index.pricesAtMs, ...(other(coin) ?? coin) }))
      .map(coin => ({
        // total: what Pionex turned over in every market of the coin. It gives the rank.
        id: coin.id, symbol: coin.source === "binance" ? `${BINANCE}${coin.symbol}` : coin.symbol,
        source: coin.source, kind: coin.kind, total: coin.total, atMs: coin.atMs,
        price: coin.price, open: positive(coin.open24h), turnover: positive(coin.amount24h) ?? 0, week: coin.week,
        points: [
          ...coin.week.map((price, place) => [coin.weekEndMs - (coin.week.length - 1 - place) * 4 * HOUR_MS, price]),
          ...coin.recent.map(([minute, price]) => [minute * 60_000, price]),
          [coin.atMs, coin.price]
        ]
      }))
      .sort((left, right) => right.total - left.total);
    return coins.length ? { coins, atMs: index.pricesAtMs, withoutPrice: index.withoutPrice } : null;
  }

  // Returns the changes in percent up to this price, or null where no earlier price is known.
  function changes(coin, price, atMs, listMs, open = null) {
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
      day: since(open ?? (atMs - listMs > LIST_OLD_MS ? null : coin.open)),
      week: since(before(WINDOWS.week))
    };
  }

  const SHORT_LIST = 50;
  const TICKER_COINS = 20;
  const MOVERS = 3;
  // A change of this size has the deepest colour.
  const DEEPEST_PCT = 25;
  const CHANGE_COLUMNS = ["hour", "fourHours", "day", "week"];
  const STATES = {
    CONNECTING: ["連線中", "neutral"],
    LIVE: ["即時", "pass"],
    WAITING: ["看到表格時更新", "neutral"],
    PAUSED: ["已暫停", "neutral"],
    OFFLINE: ["網路離線", "pending"],
    UNAVAILABLE: ["連不上即時價格", "danger"]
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

  // The sign carries the direction. The colour only repeats it, deeper for a larger change.
  function showChange(tag, value) {
    const size = value === null ? "" : Math.abs(value).toFixed(2);
    const direction = value === null || Number(size) === 0 ? "" : value < 0 ? "fall" : "rise";
    tag.textContent = value === null ? "—" : `${{ rise: "+", fall: "−" }[direction] ?? ""}${size}%`;
    tag.className = `change ${direction}`;
    const depth = Math.min(Math.abs(value ?? 0) / DEEPEST_PCT, 1);
    tag.style.setProperty("--depth", (0.1 + depth * 0.2).toFixed(2));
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
  function weekLine(coin, change) {
    const values = [...coin.week, coin.price];
    const shape = (name, attributes) => {
      const element = document.createElementNS("http://www.w3.org/2000/svg", name);
      Object.entries(attributes).forEach(([key, value]) => element.setAttribute(key, value));
      return element;
    };
    const svg = shape("svg", { viewBox: "0 0 120 32", preserveAspectRatio: "none", "aria-hidden": "true" });
    if (values.length < 3) return svg;
    const low = Math.min(...values);
    const height = Math.max(...values) - low;
    const path = values.map((value, place) => {
      const x = (place / (values.length - 1)) * 118 + 1;
      const y = height ? 30 - ((value - low) / height) * 28 : 16;
      return `${place ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`;
    }).join("");
    svg.setAttribute("class", `week-line ${change === null ? "" : change < 0 ? "fall" : "rise"}`);
    svg.append(shape("path", { class: "area", d: `${path}L119 32L1 32Z`, fill: "url(#dots)" }),
      shape("path", { class: "line", d: path }));
    return svg;
  }

  // The page of trading plans shows live prices too. One connection serves the whole site, so
  // every other part names the pairs that it shows, and reads the last trade of each.
  const trades = new Map();
  const followed = new Map();
  let follow = () => {};
  const followPairs = (name, symbols) => { followed.set(name, [...symbols]); follow(); };
  const livePrice = symbol => trades.get(symbol) ?? null;
  // What the table knows about one coin now, for the details that a click opens.
  let quote = () => null;
  const coinAddress = id => `#market/${encodeURIComponent(id)}`;

  // Coins with a plan in any period that has not ended. Read only when the reader asks for them.
  async function plannedCoins() {
    await loadCoinPlans();
    return planView.index && new Set(planView.index.coins.filter(coin => Object.values(coin.plans)
      .some(plan => ["long", "short"].includes(planState(plan, coin.price).tone))).map(coin => coin.id));
  }

  function mount(panel) {
    const badge = panel.querySelector(".badge");
    const body = panel.querySelector("tbody");
    const headers = [...panel.querySelectorAll("th[data-sort]")];
    const search = panel.querySelector("input");
    const tabs = [...panel.querySelectorAll("[data-kind]")];
    const scroller = panel.querySelector(".coin-scroll");
    const share = document.getElementById("live-market-share");
    const all = panel.querySelector(".live-market-all");
    const count = panel.querySelector(".live-market-count");
    const updated = panel.querySelector(".live-market-time");
    const rows = new Map();
    // The ticker and the movers show some coins of the table once more.
    const copies = new Map();
    const visible = new Set();
    // The figures at the top of the overview. While they are on the screen, the page also
    // follows the coins of the ticker, which make up nearly all of the turnover.
    const overview = document.getElementById("market-cells");
    let overviewSeen = false;
    let binanceWanted = false;
    let streamStatus = "WAITING";
    const statuses = { binance: null, pionex: "WAITING" };
    let list = null;
    let sort = { by: "rank", down: false };
    let kind = "crypto";
    let planned = null;
    let expanded = false;
    let newestMs = null;
    let watchTimer;
    let changed = new Set();

    const stream = start({
      onStatus(status) {
        statuses.pionex = status;
        showStatus();
      },
      onTrade(symbol, value, timeMs, id) {
        const known = trades.get(symbol);
        if (known && (timeMs < known.timeMs || (timeMs === known.timeMs && String(id) < known.id))) return;
        trades.set(symbol, { price: value, timeMs, id: String(id) });
        newestMs = Math.max(newestMs ?? 0, timeMs);
        changed.add(symbol);
      }
    });
    // Binance sends the price and the figures of the last day together.
    const binance = globalThis.QookeyBinanceSpot.prices({
      onStatus(status) {
        statuses.binance = status;
        showStatus();
      },
      onDay(pairName, { price: value, open, turnover, timeMs }) {
        const symbol = `${BINANCE}${pairName}`;
        trades.set(symbol, { price: value, timeMs, open: positive(open), turnover });
        newestMs = Math.max(newestMs ?? 0, timeMs);
        changed.add(symbol);
      }
    });

    // Most coins come from Binance, so its connection speaks for the table while it is in use.
    function showStatus() {
      const status = navigator.onLine === false ? "OFFLINE" : binanceWanted ? statuses.binance ?? "CONNECTING" : statuses.pionex;
      const [label, tone] = STATES[status];
      // The badge is announced to screen readers, so it changes only with the status.
      if (badge.textContent !== label) badge.textContent = label;
      badge.className = `badge ${tone}`;
      panel.classList.toggle("is-old", status !== "LIVE");
      streamStatus = status;
      showTime();
      showOverview();
    }

    function showTime() {
      if (!list) return;
      const live = !panel.classList.contains("is-old");
      const hourly = `每小時價格是 ${minute.format(list.atMs)} 的資料`;
      updated.textContent = newestMs === null ? `${hourly}（台北）。`
        : `${live ? "最新成交" : "即時價格停在"} ${second.format(newestMs)}，${hourly}（台北）。`;
      showPageTime(`${minute.format(list.atMs)} 更新`, "market");
    }

    // A trade can be older than the hourly list when a pair was off the screen.
    function now(coin) {
      const trade = trades.get(coin.symbol);
      const live = trade !== undefined && trade.timeMs > coin.atMs;
      const last = live ? trade.price : coin.price;
      return { live, price: last, ...changes(coin, last, live ? trade.timeMs : coin.atMs, coin.atMs, live ? trade.open : null), turnover: (live && trade.turnover) || coin.turnover };
    }

    quote = id => {
      const coin = list?.coins.find(item => item.id === id);
      if (!coin) return null;
      const alike = list.coins.filter(({ kind: other }) => (other === "crypto") === (coin.kind === "crypto"));
      return { ...coin, closes: coin.week, ...now(coin), rank: alike.indexOf(coin) + 1, listAtMs: coin.atMs };
    };

    function fill(coin) {
      const state = now(coin);
      for (const tag of copies.get(coin.symbol) ?? []) showChange(tag, state.day);
      const row = rows.get(coin.symbol);
      if (!row) return;
      row.classList.toggle("is-hourly", !state.live);
      for (const cell of row.querySelectorAll(".coin-price")) cell.textContent = price(state.price);
      row.querySelectorAll(".change").forEach((tag, place) => showChange(tag, state[CHANGE_COLUMNS[place]]));
    }

    function copy(coin, ...parts) {
      const item = document.createElement("li");
      const name = document.createElement("strong");
      const tag = document.createElement("span");
      name.textContent = coin.id;
      copies.set(coin.symbol, [...copies.get(coin.symbol) ?? [], tag]);
      item.append(...parts, name, tag);
      return item;
    }

    function showOverview() {
      if (!list) return;
      const coins = list.coins.filter(coin => coin.kind === "crypto");
      const states = new Map(coins.map(coin => [coin.symbol, now(coin)]));
      const figure = id => {
        const state = states.get(coins.find(coin => coin.id === id)?.symbol);
        return state && { price: `$${price(state.price)}`, day: state.day };
      };
      const days = [...states.values()].map(({ day }) => day).filter(day => day !== null);
      const count = wanted => days.filter(day => Math.sign(Number(day.toFixed(2))) === wanted).length;
      const live = streamStatus === "LIVE" && newestMs !== null;
      QookeyMarketOverview.showPionex({
        btc: figure("BTC"), eth: figure("ETH"), rise: count(1), fall: count(-1), flat: count(0),
        average: days.length ? days.reduce((total, day) => total + day, 0) / days.length : null,
        turnover: coins.reduce((total, coin) => total + coin.total, 0)
      }, `上排是 Pionex 全部 ${coins.length} 個加密貨幣的 1 天漲跌，${live
        ? `成交額前 ${TICKER_COINS} 個即時，其他是` : "目前是"} ${minute.format(list.atMs)} 的價格。價格依序用 Binance 現貨、派網現貨、派網合約。成交額是派網合約加現貨的總和。`);
    }

    // The order of both lists follows the hourly prices, so nothing jumps while the page is read.
    function drawCopies() {
      copies.clear();
      const top = list.coins.filter(coin => coin.kind === "crypto").slice(0, SHORT_LIST);
      // The coins stand twice in the ticker, so the end of its loop meets the start.
      const [first, again] = [0, 1].map(() => top.slice(0, TICKER_COINS).map(coin => copy(coin)));
      for (const item of again) item.setAttribute("aria-hidden", "true");
      document.querySelector("#ticker ul").replaceChildren(...first, ...again);
      const moved = top.map(coin => ({ coin, day: now(coin).day })).filter(({ day }) => day !== null)
        .sort((left, right) => right.day - left.day);
      const show = (id, picked, empty) => {
        const none = document.createElement("li");
        none.textContent = empty;
        document.getElementById(id).replaceChildren(...picked.length
          ? picked.map(({ coin }) => {
            const item = copy(coin, coinMark(coin.id));
            const link = document.createElement("a");
            link.href = coinAddress(coin.id);
            link.append(...item.childNodes);
            item.append(link);
            return item;
          }) : [none]);
      };
      show("gainers", moved.filter(({ day }) => day > 0).slice(0, MOVERS), "今天沒有上漲的幣種。");
      show("losers", moved.filter(({ day }) => day < 0).slice(-MOVERS).reverse(), "今天沒有下跌的幣種。");
      for (const coin of top) fill(coin);
    }

    const sight = new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (isIntersecting) visible.add(target.dataset.symbol);
        else visible.delete(target.dataset.symbol);
      }
      follow();
    });

    // The rows on the screen come first when there is no room for every pair.
    follow = () => {
      clearTimeout(watchTimer);
      watchTimer = setTimeout(() => {
        const top = overviewSeen && list ? list.coins.filter(coin => coin.kind === "crypto").slice(0, TICKER_COINS) : [];
        const symbols = [...new Set([...visible, ...[...followed.values()].flat(), ...top.map(coin => coin.symbol)])];
        const pairs = symbols.filter(symbol => symbol.startsWith(BINANCE)).map(symbol => symbol.slice(BINANCE.length));
        binanceWanted = pairs.length > 0;
        binance.watch(pairs);
        stream.watch(symbols.filter(symbol => !symbol.startsWith(BINANCE)));
        showStatus();
      }, 300);
    };
    new IntersectionObserver(([entry]) => {
      overviewSeen = entry.isIntersecting;
      follow();
    }).observe(overview);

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
      const wanted = search.value.trim().toUpperCase();
      // A search covers every coin, whatever the tab.
      const ranked = wanted ? list.coins : list.coins.filter(coin => (kind === "planned"
        ? planned?.has(coin.id) : (kind === "crypto") === (coin.kind === "crypto")));
      const ranks = new Map(ranked.map((coin, place) => [coin, place + 1]));
      const found = sorted(ranked.filter(coin => coin.id.toUpperCase().includes(wanted)));
      const shown = expanded ? found : found.slice(0, SHORT_LIST);
      sight.disconnect();
      visible.clear();
      rows.clear();
      body.replaceChildren(...shown.map(coin => {
        const row = document.createElement("tr");
        const cells = Array.from({ length: 7 }, () => document.createElement("td"));
        cells[0].textContent = String(ranks.get(coin)).padStart(2, "0");
        cells[1].className = "coin-price";
        for (const cell of cells.slice(2, 6)) {
          const tag = document.createElement("span");
          tag.className = "change";
          cell.append(tag);
        }
        cells[6].append(weekLine(coin, now(coin).week));
        const name = document.createElement("th");
        name.scope = "row";
        const label = document.createElement("a");
        label.className = "coin-name";
        label.href = coinAddress(coin.id);
        const id = document.createElement("span");
        id.textContent = coin.id;
        label.append(coinMark(coin.id), id);
        if (coin.source !== "binance") {
          const tag = document.createElement("small");
          tag.textContent = coin.source === "spot" ? "派網" : "合約";
          id.append(tag);
        }
        // A phone has no room for a price column, so the price stands under the name.
        const below = document.createElement("small");
        below.className = "coin-price";
        label.append(below);
        name.append(label);
        row.dataset.symbol = coin.symbol;
        // The whole row opens the details of the coin, unless the reader is selecting text.
        row.addEventListener("click", event => {
          if (!event.target.closest("a") && window.getSelection().isCollapsed) label.click();
        });
        row.append(cells[0], name, ...cells.slice(1));
        rows.set(coin.symbol, row);
        fill(coin);
        return row;
      }));
      for (const row of rows.values()) sight.observe(row);
      follow();
      for (const header of headers) {
        const active = header.dataset.sort === sort.by;
        if (active) header.setAttribute("aria-sort", sort.down ? "descending" : "ascending");
        else header.removeAttribute("aria-sort");
      }
      const unit = wanted || kind === "traditional" ? "個" : "個幣種";
      share.textContent = found.length ? ` · ${shown.length} / ${found.length} ${unit}` : "";
      scroller.setAttribute("aria-label", `行情清單，可以往下滑看 ${shown.length} ${unit}`);
      count.textContent = found.length
        ? `價格是 Binance 現貨，和 TradingView 的 BINANCE 相同。標「派網」的是派網現貨，標「合約」的是派網永續合約。粗體是即時價格，細字每小時更新。名次依派網的 24 小時成交額。${list.withoutPrice ? `另有 ${list.withoutPrice} 個在 Pionex 沒有報價，沒有列出。` : ""}`
        : wanted ? "找不到這個幣種。"
          : kind !== "planned" ? "目前沒有符合的幣種。"
            : planned ? "目前沒有幣種有合格的方案。" : "目前讀不到交易方案，稍後再試。";
      all.hidden = found.length <= SHORT_LIST;
      all.textContent = expanded ? `只看前 ${SHORT_LIST} 個` : `顯示全部 ${found.length} 個`;
      all.setAttribute("aria-expanded", String(expanded));
    }

    async function load() {
      let next = null;
      try {
        const read = path => fetch(path, { cache: "no-cache" }).then(response => (response.ok ? response.json() : null));
        // Without the Binance file the page shows Pionex.
        const [own, other] = await Promise.all([read(LIST), read(BINANCE_LIST).catch(() => null)]);
        next = readList(own, readBinance(other));
      } catch { /* The list on the page still applies. */ }
      if (next && next.atMs !== list?.atMs) {
        list = next;
        draw();
        drawCopies();
        showOverview();
        // Other parts of the page can read the new prices now.
        document.dispatchEvent(new CustomEvent("qookey-prices", { detail: new Set() }));
      }
      if (list) {
        showTime();
        return;
      }
      updated.textContent = "目前讀不到幣種清單，稍後會再試。";
      showPageTime("無法核對", "market");
      QookeyMarketOverview.showPionex(null, "目前讀不到 Pionex 行情，稍後會再試。");
      for (const target of document.querySelectorAll("#ticker ul, .movers")) {
        const none = document.createElement("li");
        none.textContent = "目前讀不到行情。";
        target.replaceChildren(none);
      }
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
    for (const tab of tabs) {
      tab.addEventListener("click", async () => {
        kind = tab.dataset.kind;
        expanded = false;
        search.value = "";
        for (const other of tabs) other.setAttribute("aria-pressed", String(other === tab));
        if (kind === "planned") planned = await plannedCoins();
        if (!list || kind !== tab.dataset.kind) return;
        draw();
        scroller.scrollTop = 0;
      });
    }
    all.addEventListener("click", () => {
      expanded = !expanded;
      draw();
      if (!expanded) scroller.scrollTop = 0;
    });
    setInterval(() => {
      if (!changed.size) return;
      const symbols = changed;
      changed = new Set();
      for (const coin of list?.coins ?? []) if (symbols.has(coin.symbol)) fill(coin);
      showTime();
      showOverview();
      document.dispatchEvent(new CustomEvent("qookey-prices", { detail: symbols }));
    }, 1_000);
    setInterval(() => { if (!document.hidden) load(); }, LIST_RELOAD_MS);
    load();
  }

  globalThis.QookeyLiveMarket = Object.freeze({ ENDPOINT, start, readList, readBinance, changes, coinMark, showChange, formatPrice: price, quote: id => quote(id), follow: followPairs, livePrice });
  // Deferred scripts finish before this event, so the panel is in the page by then.
  globalThis.document?.addEventListener("DOMContentLoaded", () => {
    const panel = document.getElementById("live-market");
    if (panel) mount(panel);
  });
})();
