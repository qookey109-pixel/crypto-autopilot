// Which tested strategy fits the situation a coin is in now, or that none does. A reference
// only: no strategy has passed validation.
globalThis.QookeyStrategyFit = (() => {
  const SITUATIONS = {
    UP: "多頭排列", DOWN: "空頭排列", MIXED: "方向不明",
    ACTIVE: "波動比平常大", QUIET: "波動比平常小"
  };
  // Best first. A high average of a few trades says little, so it stands below the others.
  const VERDICTS = {
    FIT: "合格", UNCERTAIN: "不合格", TOO_FEW: "次數太少", LOSS: "平均虧錢"
  };
  const CHECKS = {
    enough_trades: "有一年不到 30 筆", profit_every_year: "有一年虧錢", clear_of_chance: "分不出是不是運氣",
    most_settings_profit: "換個參數多半虧錢", profit_after_stress_costs: "成本高一點就虧錢",
    profit_with_delisted_coins: "加入已下市的幣就虧錢"
  };
  let table = null;
  let loading = null;

  const situationName = name => name.split("_").map(part => SITUATIONS[part]).join("、");
  const strategyName = key => Object.values(table?.periods ?? {})
    .find(row => row.strategies[key])?.strategies[key].name ?? key;
  const count = value => value.toLocaleString("en-US");
  // Two digits with a sign. A value that rounds to zero has none.
  const signed = value => {
    if (!Number.isFinite(value)) return "—";
    const size = Math.abs(value).toFixed(2);
    return `${size === "0.00" ? "" : value > 0 ? "+" : "−"}${size}`;
  };
  const share = value => (Number.isFinite(value) ? `${Math.round(value * 100)}%` : "—");
  const tone = value => (Math.abs(value) < 0.005 ? "" : value > 0 ? "long" : "short");

  function safe(value) {
    return value?.schema === "qookey-strategy-fit-table-v0.1" && value.authority === false
      && value.validated === false && value.periods && typeof value.periods === "object";
  }
  // How many pairs of time frame and situation have a strategy that fits.
  function coverage() {
    const cells = Object.values(table?.periods ?? {}).flatMap(row => Object.values(row.situations));
    return { all: cells.length, fitting: cells.filter(cell => cell.choice).length };
  }
  // Reads the table once. A failed read is tried again the next time.
  function load() {
    loading ??= fetch("./data/strategy-fit.json", { cache: "no-cache" })
      .then(response => (response.ok ? response.json() : null))
      .then(value => { table = safe(value) ? value : null; return table; })
      .catch(() => null)
      .finally(() => { if (!table) loading = null; });
    return loading;
  }

  const failed = cell => Object.keys(CHECKS).filter(name => cell.checks[name] === false).map(name => CHECKS[name]);

  function ranked(row, situation) {
    const { closest, results } = row.situations[situation];
    const order = Object.keys(VERDICTS);
    return Object.entries(results).sort(([key, left], [other, right]) =>
      order.indexOf(left.status) - order.indexOf(right.status) || (other === closest) - (key === closest)
      || (right.mean_r ?? -99) - (left.mean_r ?? -99));
  }

  // The answer for one coin and time frame, for the dark box of the plans page and beside the chart.
  function sentence(period, plan) {
    const { fit } = plan;
    if (!fit?.situation) return "";
    const now = `眼前狀況是${situationName(fit.situation)}。`;
    if (fit.reason === "NO_TABLE") return `${now}這裡沒有測試過任何策略，先不要交易。`;
    const row = table?.periods[period];
    if (!row) return "";
    const { closest, results } = row.situations[fit.situation];
    const past = key => `過去 ${count(results[key].trades)} 筆交易，扣掉成本後平均每筆 ${signed(results[key].mean_r)}R`;
    if (!fit.strategy) {
      return `${now}測試過的 ${Object.keys(results).length} 個策略，在這種狀況下都不合格，先不要交易。${closest
        ? `最接近的是「${strategyName(closest)}」：${past(closest)}，但${failed(results[closest]).join("、")}。` : ""}`;
    }
    const answer = `${now}適合的是「${strategyName(fit.strategy)}」：${past(fit.strategy)}。`;
    if (plan.status !== "PLAN") return `${answer}現在還沒有進場訊號，先等。`;
    return plan.barsAgo
      ? `${answer}訊號出現在 ${plan.barsAgo} 根 K 線前，那時的進場價是 ${planPrice(plan.entry)}，現在才進場和測試的條件不同。`
      : `${answer}最新收盤的 K 線剛出現訊號。`;
  }

  function signalText({ direction, barsAgo, entry, stop, target }) {
    return `${barsAgo ? `${barsAgo} 根 K 線前` : "剛"}出現${direction === "LONG" ? "做多" : "做空"}訊號：進場 ${
      planPrice(entry)}、停損 ${planPrice(stop)}、目標 ${planPrice(target)}`;
  }

  function head(...names) {
    return homeNode("thead", "", homeNode("tr", "", ...names.map(name => homeNode("th", "", name))));
  }

  const record = cell => [homeNode("td", "", `${count(cell.trades)} 筆`),
    homeNode("td", cell.status === "TOO_FEW" ? "" : tone(cell.mean_r), cell.trades ? `${signed(cell.mean_r)}R` : "—")];

  // The first lines of the comparison, for the narrow column beside the chart.
  function brief(period, plan) {
    const fit = plan?.fit;
    const row = table?.periods[period];
    if (!fit?.signals || !row) return [];
    const rows = ranked(row, fit.situation).slice(0, 5);
    return [
      homeNode("h3", "", "這種狀況下的前 5 名"),
      homeNode("table", "fit-table", head("策略", "過去交易", "平均每筆"),
        homeNode("tbody", "", ...rows.map(([key, cell]) => homeNode("tr", key === fit.strategy ? "chosen" : "",
          homeNode("td", "", row.strategies[key].name,
            ...(cell.status === "TOO_FEW" ? [homeNode("small", "", VERDICTS.TOO_FEW)] : [])), ...record(cell))))),
      homeNode("p", "", `已扣成本。${rows.some(([, cell]) => cell.status === "FIT") ? "" : "這幾個都不合格。"}1R 是停損時會虧的金額。`)
    ];
  }

  // The comparison for one coin and time frame. Empty when there is nothing to compare.
  function panel(coin, period, plan) {
    const fit = plan?.fit;
    const row = table?.periods[period];
    if (!fit?.signals || !row) return [];
    const { closest } = row.situations[fit.situation];
    const rows = ranked(row, fit.situation);
    const signals = Object.fromEntries(fit.signals.map(signal => [signal.strategy, signal]));
    const years = row.learning_years.slice(0, -1).map(start =>
      `${start.slice(0, 7).replace("-", "/")} 起`);
    const compared = homeNode("table", "fit-table", head("策略", "過去交易", "平均每筆", "結果"),
      homeNode("tbody", "", ...rows.map(([key, cell]) => {
        const chosen = key === fit.strategy;
        return homeNode("tr", chosen ? "chosen" : "",
          homeNode("td", "", homeNode("strong", "", row.strategies[key].name),
            ...(signals[key] ? [homeNode("small", "", signalText(signals[key]))] : [])),
          ...record(cell),
          homeNode("td", cell.status === "FIT" ? "long" : "", VERDICTS[cell.status] ?? "—",
            ...(key === closest ? [homeNode("small", "", "最接近")] : [])));
      })));
    const byYear = homeNode("table", "", head("策略", ...years, "勝率", "成本提高後", `${coin.id} 自己`, "每個幣每月", "每筆成本", "沒通過的項目"),
      homeNode("tbody", "", ...rows.map(([key, cell]) => {
        const own = fit.ownTrades?.[key];
        const strategy = row.strategies[key];
        return homeNode("tr", "", homeNode("td", "", strategy.name),
          ...cell.years.map(([trades, mean]) => homeNode("td", tone(mean), trades ? `${signed(mean)}R（${count(trades)} 筆）` : "沒有交易")),
          homeNode("td", "", share(cell.win_rate)),
          homeNode("td", tone(cell.stress_mean_r), `${signed(cell.stress_mean_r)}R`),
          homeNode("td", own ? tone(own[1]) : "", own ? `${signed(own[1])}R（${count(own[0])} 筆）` : "沒有紀錄"),
          homeNode("td", "", `${strategy.trades_per_coin_month.toFixed(1)} 筆`),
          homeNode("td", "", `${strategy.mean_cost_r.toFixed(2)}R`),
          homeNode("td", "", failed(cell).join("、") || "全部通過"));
      })));
    const wrap = element => {
      const box = homeNode("div", "table-wrap", element);
      box.tabIndex = 0;
      return box;
    };
    const more = homeNode("details", "fit-more", homeNode("summary", "", `看每一年、成本和 ${coin.id} 自己的紀錄`), wrap(byYear));
    return [
      homeNode("h4", "", "這種狀況下，各策略過去的成績"),
      homeNode("p", "fit-now", homeNode("strong", "", situationName(fit.situation)),
        `，過去有 ${share(row.bars_share[fit.situation])} 的時間是這種狀況。`),
      wrap(compared), more,
      homeNode("p", "chart-source", `${row.provider.startsWith("pionex") ? `Pionex 的 ${row.coins} 個幣種` : "幣安的 BTC、ETH、SOL"}，${
        row.learning_years[0].slice(0, 7).replace("-", "/")} 到 ${row.learning_years.at(-1).slice(0, 7).replace("-", "/")}，已扣手續費、滑價和資金費。1R 是停損時會虧的金額，+0.10R 是平均賺到它的一成。這是研究參考，沒有策略通過驗證。`)
    ];
  }

  return Object.freeze({ load, panel, brief, sentence, situationName, strategyName, coverage });
})();
