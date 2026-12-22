// Live Pionex prices for display. The relay in workers/pionex-relay returns every USDT
// perpetual pair in one request. No key, account or order message exists here, and
// nothing reaches the simulated account.
(() => {
  const ENDPOINT = "https://qookey-pionex-relay.relay-subdomain.workers.dev/v1/pionex/usdt-perp";
  const POLL_MS = 10_000;
  // Cloudflare allows the whole account 100,000 free requests a day. After this many
  // from one browser, about eleven hours of an open page, it asks once a minute.
  const DAILY_FAST_REQUESTS = 4_000;
  const SLOW_POLL_MS = 60_000;
  const TIMEOUT_MS = 12_000;
  const RETRY_MS = [30_000, 60_000, 120_000, 300_000];
  const UNAVAILABLE_AFTER = 2;
  const COUNT_KEY = "qookey-live-market-requests-v1";
  const COLUMNS = ["symbol", "last", "open24h", "high24h", "low24h", "turnover24hUsdt", "timeMs"];
  const SYMBOL = /^[\p{L}\p{N}]{1,30}_USDT_PERP$/u;

  // Returns today's count including this request. Storage can be blocked by the browser.
  let memoryCount = { day: "", count: 0 };
  function countRequest() {
    const day = new Date().toISOString().slice(0, 10);
    let saved = memoryCount;
    try {
      saved = JSON.parse(localStorage.getItem(COUNT_KEY)) || memoryCount;
    } catch { /* The count in memory still applies. */ }
    const before = saved.day === day && Number.isSafeInteger(saved.count) ? saved.count : 0;
    memoryCount = { day, count: before + 1 };
    try {
      localStorage.setItem(COUNT_KEY, JSON.stringify(memoryCount));
    } catch { /* The count in memory still applies. */ }
    return memoryCount.count;
  }

  const positive = value => (Number.isFinite(value) && value > 0 ? value : null);

  function decode(body) {
    if (body?.schema !== "qookey-pionex-relay-v0.1" || body.source !== "PIONEX_PUBLIC_REST"
      || body.authority !== false || !Number.isSafeInteger(body.sourceTimeMs)
      || COLUMNS.some((name, index) => body.columns?.[index] !== name)
      || !Array.isArray(body.markets) || !body.markets.length) throw new Error("relay format");
    return body.markets.map(([symbol, last, open, high, low, turnover, timeMs]) => {
      if (!SYMBOL.test(symbol) || positive(last) === null) throw new Error("relay format");
      return {
        symbol, lastPrice: last, change24hPct: positive(open) === null ? null : (last / open - 1) * 100,
        high24h: positive(high), low24h: positive(low), turnover24hUsdt: positive(turnover), timeMs
      };
    }).sort((left, right) => (right.turnover24hUsdt ?? 0) - (left.turnover24hUsdt ?? 0));
  }

  function start({ onUpdate }) {
    let markets = [];
    let sourceTimeMs = null;
    let receivedAtMs = null;
    let interval = POLL_MS;
    let failures = 0;
    let nextAt = 0;
    let timer;
    let request = null;
    let stopped = false;

    function status() {
      if (document.hidden) return "PAUSED";
      if (!navigator.onLine) return "OFFLINE";
      if (receivedAtMs !== null && Date.now() - receivedAtMs < interval + 20_000) return "LIVE";
      if (failures >= UNAVAILABLE_AFTER) return "UNAVAILABLE";
      return receivedAtMs === null ? "CONNECTING" : "STALE";
    }

    const publish = () => onUpdate({
      schema: "qookey-live-market-v0.1",
      source: "PIONEX_USDT_PERP_VIA_RELAY",
      authority: false,
      status: status(),
      sourceTimeMs,
      markets
    });

    async function poll() {
      request = new AbortController();
      interval = countRequest() > DAILY_FAST_REQUESTS ? SLOW_POLL_MS : POLL_MS;
      const timeout = setTimeout(() => request?.abort(), TIMEOUT_MS);
      try {
        const response = await fetch(ENDPOINT, { cache: "no-store", credentials: "omit", signal: request.signal });
        if (!response.ok) throw new Error(`relay HTTP ${response.status}`);
        const body = await response.json();
        const decoded = decode(body);
        // An answer that Pionex has not refreshed does not make old prices look new.
        if (body.sourceTimeMs > (sourceTimeMs ?? 0)) {
          markets = decoded;
          sourceTimeMs = body.sourceTimeMs;
          receivedAtMs = Date.now();
        }
        failures = 0;
        nextAt = Date.now() + interval;
      } catch {
        nextAt = Date.now() + Math.max(interval, RETRY_MS[Math.min(failures, RETRY_MS.length - 1)]);
        failures += 1;
      } finally {
        clearTimeout(timeout);
        request = null;
      }
      resume();
    }

    function resume() {
      if (stopped) return;
      clearTimeout(timer);
      publish();
      if (request || document.hidden || !navigator.onLine) return;
      timer = setTimeout(poll, Math.max(0, nextAt - Date.now()));
    }

    // Shows that prices went old even when no request finishes.
    const ticker = setInterval(publish, 5_000);
    document.addEventListener("visibilitychange", resume);
    window.addEventListener("online", resume);
    window.addEventListener("offline", resume);
    resume();

    return {
      stop() {
        stopped = true;
        clearTimeout(timer);
        clearInterval(ticker);
        request?.abort();
        document.removeEventListener("visibilitychange", resume);
        window.removeEventListener("online", resume);
        window.removeEventListener("offline", resume);
      }
    };
  }

  const SHORT_LIST = 10;
  const STATES = {
    CONNECTING: ["連線中", "neutral"],
    LIVE: ["即時", "pass"],
    STALE: ["暫時沒有新價格", "pending"],
    PAUSED: ["已暫停", "neutral"],
    OFFLINE: ["網路離線", "pending"],
    UNAVAILABLE: ["連不上 Pionex", "danger"]
  };
  const clock = new Intl.DateTimeFormat("zh-TW", {
    timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
  });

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
    let markets = [];
    let expanded = false;

    function draw() {
      const wanted = search.value.trim().toUpperCase();
      const found = wanted ? markets.filter(market => market.symbol.replace(/_USDT_PERP$/, "").includes(wanted)) : markets;
      const shown = expanded ? found : found.slice(0, SHORT_LIST);
      body.replaceChildren(...shown.map(market => {
        const row = document.createElement("tr");
        const name = document.createElement("th");
        name.scope = "row";
        name.textContent = market.symbol.replace(/_USDT_PERP$/, "");
        const moved = market.change24hPct;
        row.append(name, ...[
          [price(market.lastPrice)],
          [change(moved), moved === null ? "" : moved < 0 ? "cell-fall" : "cell-pass"],
          [price(market.high24h)], [price(market.low24h)], [turnover(market.turnover24hUsdt)]
        ].map(([text, className = ""]) => {
          const cell = document.createElement("td");
          cell.textContent = text;
          cell.className = className;
          return cell;
        }));
        return row;
      }));
      count.textContent = !markets.length ? "" : wanted && !found.length ? "找不到這個幣種。"
        : `顯示 ${shown.length}／${found.length} 個，依 24 小時成交額排序。`;
      all.hidden = found.length <= SHORT_LIST;
      all.textContent = expanded ? `只看前 ${SHORT_LIST} 個` : `顯示全部 ${found.length} 個`;
      all.setAttribute("aria-expanded", String(expanded));
    }

    search.addEventListener("input", draw);
    all.addEventListener("click", () => { expanded = !expanded; draw(); });

    return start({ onUpdate(snapshot) {
      const { status, sourceTimeMs } = snapshot;
      const [label, tone] = STATES[status];
      // The badge is announced to screen readers, so it changes only with the status.
      if (badge.textContent !== label) badge.textContent = label;
      badge.className = `badge ${tone}`;
      panel.classList.toggle("is-old", status !== "LIVE");
      if (snapshot.markets !== markets) {
        markets = snapshot.markets;
        draw();
      }
      if (sourceTimeMs === null) {
        updated.textContent = status === "CONNECTING" ? "正在讀取 Pionex 價格。" : "還沒有收到價格。";
      } else {
        const at = `${clock.format(sourceTimeMs)}（台北）`;
        updated.textContent = status === "LIVE" ? `Pionex 資料時間：${at}` : `上面是舊價格，停在 ${at}。`;
      }
    } });
  }

  globalThis.QookeyLiveMarket = Object.freeze({ ENDPOINT, start });
  // Deferred scripts finish before this event, so the panel is in the page by then.
  globalThis.document?.addEventListener("DOMContentLoaded", () => {
    const panel = document.getElementById("live-market");
    if (panel) mount(panel);
  });
})();
