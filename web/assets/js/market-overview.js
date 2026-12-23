// The eight market figures at the top of the overview. live-market.js supplies the four from
// Pionex. The other four are market-wide figures that Pionex does not have: the relay's
// Worker reads them from CoinLore and Alternative.me. They are for display only and reach
// neither a strategy nor the simulated account.
(() => {
  const ENDPOINT = "https://qookey-pionex-relay.q-oo109.workers.dev/v1/market";
  // Cloudflare keeps an answer for two minutes, so asking more often brings nothing new.
  const RELOAD_MS = 120_000;
  const CHECK_MS = 5_000;
  const OLD_MS = 15 * 60_000;
  const MOOD_OLD_MS = 2 * 24 * 3_600_000;
  // A bar is full at a day change of this size.
  const FULL_PCT = 10;
  const FULL_VOLUME_PCT = 100;
  const MOODS = {
    "Extreme Fear": "極度恐懼", Fear: "恐懼", Neutral: "中性", Greed: "貪婪", "Extreme Greed": "極度貪婪"
  };
  const clock = new Intl.DateTimeFormat("zh-TW", {
    timeZone: "Asia/Taipei", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23"
  });

  const within = (value, low, high) => Number.isFinite(value) && value >= low && value <= high;

  // Returns the checked answer, or null. Either half can be missing.
  function readMarket(body) {
    if (body?.schema !== "qookey-market-overview-v0.1" || !Number.isSafeInteger(body.readAtMs)) return null;
    const { totals, mood } = body;
    const answer = {
      readAtMs: body.readAtMs,
      totals: totals && within(totals.marketCapUsd, 1, Infinity) && within(totals.volumeUsd, 1, Infinity)
        && [totals.marketCapChangePct, totals.volumeChangePct].every(Number.isFinite)
        && [totals.btcPct, totals.ethPct].every(value => within(value, 0, 100)) ? totals : null,
      mood: mood && within(mood.value, 0, 100) && Object.hasOwn(MOODS, mood.label)
        && Number.isSafeInteger(mood.atMs) ? mood : null
    };
    return answer.totals || answer.mood ? answer : null;
  }

  const usd = value => (value >= 1e12 ? `$${(value / 1e12).toFixed(2)} 兆`
    : `$${(value / 1e8).toLocaleString("en-US", { maximumFractionDigits: value >= 1e10 ? 0 : 1 })} 億`);

  function signed(value) {
    const size = Math.abs(value).toFixed(2);
    return `${Number(size) === 0 ? "" : value < 0 ? "−" : "+"}${size}%`;
  }
  const direction = value => (Number(Math.abs(value).toFixed(2)) === 0 ? "" : value < 0 ? "fall" : "rise");
  const change = (value, full = FULL_PCT) =>
    ({ note: signed(value), tone: direction(value), share: Math.abs(value) / full * 100 });

  function show(name, { value = "—", note = "—", tone = "", share = 0 } = {}) {
    const cell = document.querySelector(`[data-market="${name}"]`);
    const [figure, small] = [cell.querySelector("strong"), cell.querySelector("small")];
    // motion.js may be counting up to this same figure, so it is written only when it changes.
    if (figure.dataset.value !== value) figure.textContent = figure.dataset.value = value;
    if (small.textContent !== note) small.textContent = note;
    small.className = tone;
    cell.querySelector(".cell-bar i").style.width = `${Math.min(100, share)}%`;
  }

  const priced = ({ price, day }) => (day === null ? { value: price } : { value: price, ...change(day) });

  // Called by live-market.js with the figures it has, or with null when it has no coin list.
  function showPionex(figures, note) {
    const { btc, eth, rise = 0, fall = 0, flat = 0, average = null, turnover = 0 } = figures ?? {};
    const known = rise + fall + flat;
    show("btc", btc && priced(btc));
    show("eth", eth && priced(eth));
    show("breadth", known ? {
      value: `${rise} 漲`, note: `${fall} 跌${flat ? `　${flat} 平` : ""}`, share: rise / known * 100
    } : undefined);
    show("average", average === null ? undefined : {
      value: signed(average), note: `成交額 ${usd(turnover)}`, share: Math.abs(average) / FULL_PCT * 100
    });
    const text = document.getElementById("market-note-pionex");
    if (text.textContent !== note) text.textContent = note;
  }

  function showMarket(answer, now) {
    const { totals, mood } = answer ?? {};
    show("cap", totals && { value: usd(totals.marketCapUsd), ...change(totals.marketCapChangePct) });
    show("share", totals && {
      value: `${totals.btcPct.toFixed(1)}%`, note: `ETH ${totals.ethPct.toFixed(1)}%`, share: totals.btcPct
    });
    show("volume", totals && { value: usd(totals.volumeUsd), ...change(totals.volumeChangePct, FULL_VOLUME_PCT) });
    const fresh = mood && now - mood.atMs < MOOD_OLD_MS;
    show("mood", mood && {
      value: String(mood.value), share: mood.value,
      note: `${MOODS[mood.label]}${fresh ? "" : ` · ${clock.format(mood.atMs).slice(0, 5)}`}`
    });
    document.getElementById("market-note-time").textContent = !answer ? "目前讀不到，稍後會再試。"
      : `${now - answer.readAtMs > OLD_MS ? "目前讀不到新的，停在 " : ""}${clock.format(answer.readAtMs)}（台北）。`;
  }

  function mount(cells) {
    let answer = null;
    let askedAt = -Infinity;
    async function check() {
      // Only a reader who has the overview open costs a request.
      if (document.hidden || !navigator.onLine || !cells.offsetParent || Date.now() - askedAt < RELOAD_MS) return;
      askedAt = Date.now();
      let next = null;
      try {
        const response = await fetch(ENDPOINT, { credentials: "omit", signal: AbortSignal.timeout(20_000) });
        if (response.ok) next = readMarket(await response.json());
      } catch { /* The last figures stay, with their time. */ }
      // Half an answer does not remove the other half that is on the page.
      if (next) {
        answer = {
          readAtMs: next.totals ? next.readAtMs : answer?.readAtMs ?? next.readAtMs,
          totals: next.totals ?? answer?.totals ?? null, mood: next.mood ?? answer?.mood ?? null
        };
      }
      showMarket(answer, Date.now());
    }
    setInterval(check, CHECK_MS);
    document.addEventListener("visibilitychange", check);
    check();
  }

  globalThis.QookeyMarketOverview = Object.freeze({ ENDPOINT, readMarket, showPionex, usd });
  // Deferred scripts finish before this event, and app.js has opened the chosen page.
  globalThis.document?.addEventListener("DOMContentLoaded", () => mount(document.getElementById("market-cells")));
})();
