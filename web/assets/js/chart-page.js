// The chart page: candles, indicators and drawing tools for each coin. KLineChart draws them.
// Display only. The lines a reader draws stay in the browser, and nothing here can place an order.
(() => {
  const LIBRARY = "./assets/vendor/klinecharts-10.1.1.min.js";
  const BARS_SCHEMA = "qookey-coin-bars-v0.1";
  const SETTINGS_KEY = "qookey-chart";
  const LINES_KEY = "qookey-chart-lines";
  const DRAWN = "drawn";
  // 3D has no file of its own. It is joined from the daily bars.
  const PERIODS = {
    "1H": { type: "hour", span: 1, label: "1 小時" },
    "4H": { type: "hour", span: 4, label: "4 小時" },
    "1D": { type: "day", span: 1, label: "日線" },
    "3D": { type: "day", span: 3, label: "三日線", from: "1D" },
    "1W": { type: "week", span: 1, label: "週線" }
  };
  // numbers: the settings a reader can change. pane: the indicator has its own area below the candles.
  const INDICATORS = {
    ema: { label: "EMA 均線", numbers: [20, 50, 200] },
    sma: { label: "SMA 均線", numbers: [50, 100, 200] },
    boll: { label: "布林通道", numbers: [20, 2], names: ["長度", "寬度"] },
    nine: { label: "九轉" },
    volume: { label: "成交量", pane: true },
    rsi: { label: "RSI", numbers: [14], pane: true },
    macd: { label: "MACD", numbers: [12, 26, 9], names: ["快線", "慢線", "訊號"], pane: true }
  };
  const TOOLS = {
    segment: { label: "趨勢線", clicks: 2 },
    rayLine: { label: "射線", clicks: 2 },
    horizontalStraightLine: { label: "水平線", clicks: 1 },
    parallelStraightLine: { label: "平行線", clicks: 3 },
    qookeyFibonacci: { label: "斐波那契", clicks: 2 },
    qookeyBox: { label: "方框", clicks: 2 },
    qookeyMeasure: { label: "量尺", clicks: 2 }
  };
  const FIBONACCI = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
  const math = globalThis.QookeyChartMath;
  const element = id => document.getElementById(id);

  // Without storage the page still works for this visit.
  function read(key) {
    try { return JSON.parse(window.localStorage.getItem(key)) ?? {}; } catch { return {}; }
  }
  function write(key, value) {
    try { window.localStorage.setItem(key, JSON.stringify(value)); } catch { return false; }
    return true;
  }

  const saved = read(SETTINGS_KEY);
  const validNumbers = (name, numbers) => Array.isArray(numbers)
    && numbers.length === INDICATORS[name].numbers?.length
    && numbers.every(value => Number.isFinite(value) && value >= 1 && value <= 400)
    && (name === "boll" ? Number.isInteger(numbers[0]) : numbers.every(Number.isInteger));
  const state = {
    coin: null,
    period: Object.hasOwn(PERIODS, saved.period) ? saved.period : "4H",
    shown: new Set((Array.isArray(saved.shown) ? saved.shown : ["ema", "boll", "volume", "rsi"])
      .filter(name => Object.hasOwn(INDICATORS, name))),
    numbers: Object.fromEntries(Object.entries(INDICATORS).filter(([, item]) => item.numbers).map(([name, item]) =>
      [name, validNumbers(name, saved.numbers?.[name]) ? saved.numbers[name] : item.numbers])),
    log: saved.log === true,
    magnet: saved.magnet === true,
    planLines: saved.planLines !== false
  };
  let index = null;
  let chart = null;
  let opening = null;
  let drawing = null;
  let selected = null;
  let cleared = null;
  let wanted = 0;
  let planShown = "";
  // The own file of a coin says which strategy fits its situation. The list does not.
  let details = { coin: null, periods: null };

  const saveSettings = () => write(SETTINGS_KEY, {
    period: state.period, shown: [...state.shown], numbers: state.numbers, log: state.log, magnet: state.magnet,
    planLines: state.planLines
  });
  const say = text => { element("chart-message").textContent = text; };

  function loadLibrary() {
    return globalThis.klinecharts ? Promise.resolve() : new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = LIBRARY;
      script.addEventListener("load", resolve);
      script.addEventListener("error", () => { script.remove(); reject(new Error("chart library")); });
      document.head.append(script);
    });
  }

  // Lines need three colours that differ in every theme, so they come from the theme.
  const colour = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const lineColours = () => [colour("--ema"), colour("--warn-text"), colour("--short-text")];

  function chartStyles() {
    const [ink, muted, line, card, rise, fall, drawn, onDrawn] = ["--ink", "--muted", "--line", "--card", "--rise", "--fall", "--ink", "--card"].map(colour);
    const family = colour("--font-mono");
    const text = { color: muted, family, size: 12 };
    const label = { color: colour("--inverse-text"), backgroundColor: colour("--inverse"), borderColor: colour("--inverse"), family, size: 12 };
    const axis = { axisLine: { color: line }, tickLine: { color: line }, tickText: text };
    const cross = { line: { color: muted }, text: label };
    // A phone has no room for the figures of every line, so they show while a finger holds the chart.
    const showRule = window.matchMedia("(max-width: 760px)").matches ? "follow_cross" : "always";
    const bars = { upColor: rise, downColor: fall, noChangeColor: muted };
    return {
      grid: { horizontal: { color: line }, vertical: { show: false } },
      candle: {
        // A rising candle is hollow and a falling one is solid, as in the trading plans.
        type: "candle_up_stroke",
        bar: { ...bars, upBorderColor: rise, downBorderColor: fall, noChangeBorderColor: muted, upWickColor: rise, downWickColor: fall, noChangeWickColor: muted },
        priceMark: { high: { color: ink, textFamily: family }, low: { color: ink, textFamily: family }, last: { show: false, line: { show: false } } },
        tooltip: { showRule, title: { show: false }, legend: text }
      },
      indicator: {
        ohlc: bars,
        bars: [{ style: "fill", ...bars }],
        lines: [...lineColours(), ink, muted].map(tone => ({ color: tone, size: 1.5 })),
        lastValueMark: { show: false },
        tooltip: { showRule, title: text, legend: text }
      },
      xAxis: axis,
      yAxis: axis,
      separator: { color: line, activeBackgroundColor: colour("--hover") },
      crosshair: { horizontal: cross, vertical: cross },
      overlay: {
        point: { color: drawn, borderColor: card, activeColor: drawn, activeBorderColor: colour("--lavender") },
        line: { color: drawn, size: 1.5 },
        rect: { color: "transparent", borderColor: drawn },
        polygon: { color: drawn, borderColor: drawn },
        text: { color: onDrawn, backgroundColor: drawn, borderColor: drawn, family, size: 12 }
      }
    };
  }

  function registerParts(library) {
    library.registerLocale("zh-TW", {
      time: "時間 ", open: "開 ", high: "高 ", low: "低 ", close: "收 ", volume: "量 ", change: "漲跌 ", turnover: "額 ",
      second: "秒", minute: "分", hour: "時", day: "日", week: "週", month: "月", year: "年"
    });
    const closes = bars => bars.map(bar => bar.close);
    const average = name => ({
      name: `qookey-${name}`, shortName: name.toUpperCase(), series: "price", calcParams: INDICATORS[name].numbers,
      figures: [],
      regenerateFigures: numbers => numbers.map((number, place) => ({ key: `line${place}`, title: `${number} `, type: "line" })),
      calc: (bars, { calcParams }) => {
        const lines = calcParams.map(number => math[name](closes(bars), number));
        return bars.map((_, at) => Object.fromEntries(lines.map((line, place) => [`line${place}`, line[at]])));
      }
    });
    library.registerIndicator(average("ema"));
    library.registerIndicator({
      ...average("sma"),
      // Dashed, so a simple average is not mistaken for an exponential one.
      regenerateFigures: numbers => numbers.map((number, place) => ({
        key: `line${place}`, title: `${number} `, type: "line", styles: () => ({ style: "dashed", dashedValue: [5, 4] })
      }))
    });
    library.registerIndicator({
      name: "qookey-boll", shortName: "布林", series: "price", calcParams: INDICATORS.boll.numbers,
      figures: [["upper", "上 "], ["middle", "中 "], ["lower", "下 "]].map(([key, title]) => ({
        key, title, type: "line", styles: () => ({ color: colour("--long-text"), ...(key === "middle" ? { style: "dashed", dashedValue: [2, 3] } : {}) })
      })),
      calc: (bars, { calcParams: [length, width] }) => math.bollinger(closes(bars), length, width)
    });
    library.registerIndicator({
      name: "qookey-nine", shortName: "九轉", series: "price", figures: [],
      calc: bars => math.nineCount(closes(bars)).map(count => ({ count })),
      createTooltipDataSource: () => ({ name: "", calcParamsText: "", features: [], legends: [] }),
      draw: ({ ctx, chart: owner, indicator, xAxis, yAxis }) => {
        const bars = owner.getDataList();
        const { from, to } = owner.getVisibleRange();
        ctx.textAlign = "center";
        for (let at = from; at < to; at += 1) {
          const count = indicator.result[at]?.count;
          if (!count) continue;
          const up = count > 0;
          ctx.fillStyle = colour(up ? "--rise" : "--fall");
          ctx.font = `${Math.abs(count) === 9 ? "700 14px" : "11px"} ${colour("--font-mono")}`;
          ctx.textBaseline = up ? "bottom" : "top";
          ctx.fillText(String(Math.abs(count)), xAxis.convertToPixel(at),
            yAxis.convertToPixel(up ? bars[at].high : bars[at].low) + (up ? -4 : 4));
        }
        return true;
      }
    });
    // The entry, stop and target of the plan, from the bar that gave it. The three values are
    // figures as well, so that the price axis always leaves room for them.
    library.registerIndicator({
      name: "qookey-plan", shortName: "方案", series: "price",
      figures: ["entry", "stop", "target"].map(key => ({ key, type: "line" })),
      calc: (bars, { extendData: plan }) => {
        const start = planStart(bars, plan);
        return bars.map((_, at) => (at < start ? {} : { entry: plan.entry, stop: plan.stop, target: plan.target }));
      },
      createTooltipDataSource: () => ({ name: "", calcParamsText: "", features: [], legends: [] }),
      draw: ({ ctx, chart: owner, indicator: { extendData: plan }, bounding, xAxis, yAxis }) => {
        const left = Math.max(xAxis.convertToPixel(planStart(owner.getDataList(), plan)), 0);
        if (left >= bounding.width) return true;
        const y = Object.fromEntries(["entry", "stop", "target"].map(key => [key, yAxis.convertToPixel(plan[key])]));
        for (const [key, tint] of [["target", "--rise-tint"], ["stop", "--fall-tint"]]) {
          ctx.fillStyle = `rgba(${colour(tint)}, .14)`;
          ctx.fillRect(left, Math.min(y.entry, y[key]), bounding.width - left, Math.abs(y[key] - y.entry));
        }
        ctx.font = `12px ${colour("--font-mono")}`;
        ctx.textAlign = "right";
        for (const [key, label, tone] of [["target", "目標", "--rise"], ["entry", plan.strategy ? "進場" : "未驗證 進場", "--ink"], ["stop", "停損", "--fall"]]) {
          ctx.strokeStyle = colour(tone);
          ctx.lineWidth = 1.5;
          // Dashed and named, unless a tested strategy gave the plan. The rest only fits the shape of the chart.
          ctx.setLineDash(plan.strategy ? [] : [6, 4]);
          ctx.beginPath();
          ctx.moveTo(left, y[key]);
          ctx.lineTo(bounding.width, y[key]);
          ctx.stroke();
          // Away from the target or stop area it belongs to, on a plain ground over the candles.
          const above = key === "entry" ? y.target > y.entry : y[key] < y.entry;
          const text = `${label} ${price(plan[key])}`;
          const width = ctx.measureText(text).width;
          const top = y[key] + (above ? -17 : 2);
          ctx.fillStyle = `${colour("--card")}cc`;
          ctx.fillRect(bounding.width - width - 8, top, width + 6, 15);
          ctx.fillStyle = colour(tone);
          ctx.textBaseline = "middle";
          ctx.fillText(text, bounding.width - 5, top + 8);
        }
        ctx.setLineDash([]);
        return true;
      }
    });
    library.registerIndicator({
      name: "qookey-volume", shortName: "成交量", series: "volume", shouldFormatBigNumber: true, precision: 2, minValue: 0,
      figures: [{
        key: "volume", title: "", type: "bar", baseValue: 0,
        styles: ({ data: { current } }) => ({ color: colour(current?.rising ? "--rise" : "--fall") })
      }],
      calc: bars => bars.map(({ volume, open, close }) => ({ volume, rising: close >= open }))
    });
    library.registerIndicator({
      name: "qookey-rsi", shortName: "RSI", precision: 1, calcParams: INDICATORS.rsi.numbers, minValue: 0, maxValue: 100,
      figures: [
        { key: "rsi", title: "", type: "line" },
        ...["high", "low"].map(key => ({ key, type: "line", styles: () => ({ color: colour("--muted"), style: "dashed", dashedValue: [3, 3], size: 1 }) }))
      ],
      calc: (bars, { calcParams: [length] }) => math.rsi(closes(bars), length).map(rsi => ({ rsi, high: 70, low: 30 }))
    });
    library.registerIndicator({
      name: "qookey-macd", shortName: "MACD", calcParams: INDICATORS.macd.numbers,
      figures: [
        { key: "bar", title: "柱 ", type: "bar", baseValue: 0,
          styles: ({ data: { current } }) => ({ color: colour(current?.bar >= 0 ? "--rise" : "--fall") }) },
        { key: "line", title: "快 ", type: "line" }, { key: "signal", title: "慢 ", type: "line" }
      ],
      calc: (bars, { calcParams }) => math.macd(closes(bars), ...calcParams)
    });

    const twoPoints = { totalStep: 3, needDefaultPointFigure: true, needDefaultXAxisFigure: true, needDefaultYAxisFigure: true };
    const frame = ([first, second]) => ({
      x: Math.min(first.x, second.x), y: Math.min(first.y, second.y),
      width: Math.abs(first.x - second.x), height: Math.abs(first.y - second.y)
    });
    // From the first point to the second. 0% is the second point, so a pullback is read upwards from it.
    library.registerOverlay({
      ...twoPoints, name: "qookeyFibonacci",
      createPointFigures: ({ coordinates, overlay: { points }, bounding, yAxis }) => {
        if (coordinates.length < 2) return [];
        const left = Math.min(coordinates[0].x, coordinates[1].x);
        return [
          { type: "line", attrs: { coordinates }, styles: { style: "dashed", dashedValue: [4, 4], size: 1 } },
          ...FIBONACCI.flatMap(level => {
            const value = points[1].value + (points[0].value - points[1].value) * level;
            const y = yAxis.convertToPixel(value);
            return [
              { type: "line", attrs: { coordinates: [{ x: left, y }, { x: bounding.width, y }] }, styles: { size: level === 0.618 ? 2 : 1 } },
              { type: "text", ignoreEvent: true, attrs: { x: left, y, text: `${level}  ${price(value)}`, baseline: "bottom" },
                styles: { color: colour("--ink"), backgroundColor: `${colour("--card")}cc`, borderColor: "transparent" } }
            ];
          })
        ];
      }
    });
    library.registerOverlay({
      ...twoPoints, name: "qookeyBox",
      createPointFigures: ({ coordinates }) => (coordinates.length < 2 ? []
        : [{ type: "rect", attrs: frame(coordinates), styles: { style: "stroke_fill", color: `${colour("--lavender")}40` } }])
    });
    library.registerOverlay({
      ...twoPoints, name: "qookeyMeasure",
      createPointFigures: ({ chart: owner, coordinates, overlay: { points } }) => {
        if (coordinates.length < 2) return [];
        const [first, second] = points;
        const rising = second.value >= first.value;
        const box = frame(coordinates);
        const bars = Math.round(box.width / owner.getBarSpace().bar);
        const percent = (second.value / first.value - 1) * 100;
        return [
          { type: "rect", attrs: box, styles: { style: "stroke_fill", color: `rgba(${colour(rising ? "--rise-tint" : "--fall-tint")}, .18)`, borderColor: colour(rising ? "--rise" : "--fall") } },
          { type: "text", ignoreEvent: true, attrs: {
            x: box.x + box.width / 2, y: rising ? box.y - 6 : box.y + box.height + 6, align: "center", baseline: rising ? "bottom" : "top",
            text: `${percent >= 0 ? "+" : "−"}${Math.abs(percent).toFixed(2)}%  ${bars} 根`
          } }
        ];
      }
    });
    // The latest price, because the last candle on the chart has already closed.
    library.registerOverlay({
      name: "qookeyPrice", totalStep: 2, lock: true,
      createPointFigures: ({ coordinates: [at], bounding }) => ({
        type: "line", ignoreEvent: true, attrs: { coordinates: [{ x: 0, y: at.y }, { x: bounding.width, y: at.y }] },
        styles: { style: "dashed", dashedValue: [4, 3], size: 1, color: colour("--accent") }
      }),
      createYAxisFigures: ({ coordinates: [at], overlay }) => ({
        type: "text", ignoreEvent: true, attrs: { x: 0, y: at.y, text: price(overlay.points[0].value), align: "left", baseline: "middle" },
        styles: { color: colour("--on-accent"), backgroundColor: colour("--accent"), borderColor: colour("--accent") }
      })
    });
  }

  // As many decimals as the prices on the chart have. Very small prices read like 1.2e-7.
  let decimals = 2;
  const price = value => value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  const countDecimals = bars => Math.max(...bars.slice(-60).map(bar => {
    const [number, exponent = "0"] = String(bar.close).split("e-");
    return (number.split(".")[1]?.length ?? 0) + Number(exponent);
  }));

  async function json(path) {
    const response = await fetch(path, { cache: "no-cache" });
    if (response.status === 404) return null;
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  // A coin has a chart file once the cloud has read it again. Until then the plan's 90 bars are used.
  async function readBars(coin, period) {
    const file = PERIODS[period].from ?? period;
    const stored = coin.charts?.includes(file) ? await json(`./data/coin-plans/bars/${coin.file}-${file}.json`) : null;
    let bars;
    if (stored?.schema === BARS_SCHEMA && stored.authority === false && stored.source === "PIONEX_PUBLIC") {
      bars = stored.bars.map(([open, high, low, close, volume], at) =>
        ({ timestamp: stored.startMs + at * stored.stepMs, open, high, low, close, volume }));
    } else {
      const plan = (await json(`./data/coin-plans/${coin.file}.json`))?.periods?.[file];
      bars = (plan?.candles ?? []).map(([timestamp, open, high, low, close]) => ({ timestamp, open, high, low, close, volume: 0 }));
    }
    return { bars: PERIODS[period].from ? math.joinBars(bars, PERIODS[period].span) : bars, short: !stored };
  }

  function drawnLines() {
    return chart.getOverlays({ groupId: DRAWN }).filter(line => line.id !== drawing?.id)
      .map(({ name, points }) => ({ name, points: points.map(({ timestamp, value }) => ({ timestamp, value })) }));
  }
  function saveLines() {
    const all = read(LINES_KEY);
    const lines = drawnLines();
    if (lines.length) all[state.coin.id] = lines;
    else delete all[state.coin.id];
    if (!write(LINES_KEY, all)) say("這個瀏覽器不能保存畫線，關閉頁面後線會消失。");
    showButtons();
  }

  const lineEvents = {
    onSelected: ({ overlay }) => { selected = overlay.id; showButtons(); },
    onDeselected: ({ overlay }) => { if (selected === overlay.id) selected = null; showButtons(); },
    onPressedMoveEnd: () => saveLines(),
    // A right click deletes in the library. The page has a button for that.
    onRightClick: event => event.preventDefault?.()
  };
  function restoreLines(lines) {
    for (const line of Array.isArray(lines) ? lines : []) {
      if (Object.hasOwn(TOOLS, line?.name) && line.points?.length === TOOLS[line.name].clicks
        && line.points.every(point => Number.isFinite(point?.timestamp) && Number.isFinite(point?.value))) {
        chart.createOverlay({ name: line.name, points: line.points, groupId: DRAWN, mode: magnetMode(), ...lineEvents });
      }
    }
  }

  const magnetMode = () => (state.magnet ? "strong_magnet" : "normal");

  function stopDrawing() {
    if (!drawing) return;
    const { id } = drawing;
    drawing = null;
    chart.removeOverlay({ id });
    say("");
  }
  function startDrawing(name) {
    const again = drawing?.name === name;
    stopDrawing();
    if (!again) {
      const { label, clicks } = TOOLS[name];
      const id = chart.createOverlay({
        name, groupId: DRAWN, mode: magnetMode(), ...lineEvents,
        onDrawEnd: () => { drawing = null; say(""); saveLines(); }
      });
      drawing = { id, name };
      cleared = null;
      say(`${label}：在圖上依序點 ${clicks} 個位置。按 Esc 取消。`);
    }
    showButtons();
  }
  function removeSelected() {
    if (!selected) return;
    chart.removeOverlay({ id: selected });
    selected = null;
    saveLines();
  }
  // The same button brings the lines back until the next line is drawn.
  function clearOrRestore() {
    stopDrawing();
    if (cleared) {
      restoreLines(cleared);
      cleared = null;
      say("");
    } else {
      cleared = drawnLines();
      chart.removeOverlay({ groupId: DRAWN });
      selected = null;
      say(`已清除 ${cleared.length} 條線。按「復原」可以找回來。`);
    }
    saveLines();
  }

  function showButtons() {
    for (const button of document.querySelectorAll("#chart-tools [data-tool]")) {
      button.setAttribute("aria-pressed", String(button.dataset.tool === drawing?.name));
    }
    element("chart-magnet").setAttribute("aria-pressed", String(state.magnet));
    element("chart-delete").disabled = !selected;
    element("chart-clear").disabled = !cleared && !chart?.getOverlays({ groupId: DRAWN }).length;
    element("chart-clear").querySelector("span").textContent = cleared ? "復原" : "清除";
    element("chart-log").setAttribute("aria-pressed", String(state.log));
    for (const button of document.querySelectorAll("#chart-periods button")) {
      button.setAttribute("aria-pressed", String(button.dataset.period === state.period));
    }
    for (const button of document.querySelectorAll("#chart-indicators button")) {
      button.setAttribute("aria-pressed", String(state.shown.has(button.dataset.indicator)));
    }
  }

  function showIndicators() {
    chart.removeIndicator();
    for (const [name, item] of Object.entries(INDICATORS)) {
      if (!state.shown.has(name)) continue;
      chart.createIndicator({
        name: `qookey-${name}`, paneId: item.pane ? `pane-${name}` : "candle_pane",
        ...(item.numbers ? { calcParams: state.numbers[name] } : {})
      }, true);
      if (item.pane) chart.setPaneOptions({ id: `pane-${name}`, height: 92, minHeight: 60 });
    }
    // The plan went with the others.
    planShown = "";
    showPrice();
  }

  function showScale() {
    chart.overrideYAxis({ paneId: "candle_pane", name: state.log ? "logarithm" : "normal" });
  }

  // The bar whose close gave the plan. An old plan can start before the first bar.
  const planStart = (bars, plan) => Math.max(bars.findLastIndex(bar => bar.timestamp < plan.barCloseMs), 0);

  // The plan of this coin and period, beside the chart and as three prices on it. A plan
  // whose stop or target has been passed is only named.
  function showPlan(value) {
    const { coin, period } = state;
    const own = details.coin === coin ? details.periods?.[period] : null;
    const plan = coin.plans[period] && { ...coin.plans[period], ...own };
    const live = plan?.status === "PLAN" && !planEnding(plan, value);
    const lines = live && state.planLines;
    const now = [coin.id, period, index.generatedAtMs, live, lines, Boolean(own)].join();
    if (now === planShown) return;
    planShown = now;
    element("chart-plan-lines").setAttribute("aria-pressed", String(state.planLines));
    element("chart-plan-lines").disabled = !live;
    chart.removeIndicator({ name: "qookey-plan" });
    if (lines) chart.createIndicator({ name: "qookey-plan", paneId: "candle_pane", extendData: plan }, true);
    const link = homeNode("a", "", "看方案明細");
    link.href = `#plans/${encodeURIComponent(coin.id)}`;
    element("chart-plan").replaceChildren(...(plan
      ? [planJudgement({ ...coin, price: value }, period, plan), ...planSummary(plan), homeNode("p", "", link)]
      : [homeNode("p", "", "三日線沒有交易方案，請選其他週期。")]));
    element("chart-strategy-fit").replaceChildren(...globalThis.QookeyStrategyFit.brief(period, plan));
  }

  // The live price of the shared connection when there is one, otherwise the hourly price.
  function showPrice() {
    if (!state.coin) return;
    const live = globalThis.QookeyLiveMarket.livePrice(state.coin.symbol);
    const isLive = Number.isFinite(live?.price) && !(live.timeMs < index.pricesAtMs);
    const value = isLive ? live.price : state.coin.price;
    const known = Number.isFinite(value);
    element("chart-price").textContent = known ? planPrice(value) : "—";
    element("chart-price-time").textContent = !known ? "目前沒有報價"
      : isLive ? "即時價格" : `${homeTime(index.pricesAtMs)} 的價格`;
    showPlan(value);
    const bars = chart?.getDataList() ?? [];
    if (!known || !bars.length) return;
    const points = [{ timestamp: bars.at(-1).timestamp, value }];
    if (!chart.overrideOverlay({ id: "latest-price", points })) {
      chart.createOverlay({ id: "latest-price", name: "qookeyPrice", points, lock: true });
    }
  }

  async function show() {
    const request = ++wanted;
    const { coin, period } = state;
    stopDrawing();
    selected = null;
    cleared = null;
    element("chart-heading").textContent = `${coin.id} / USDT`;
    element("chart-coin").value = coin.id;
    element("chart-body").setAttribute("aria-busy", "true");
    element("chart-canvas").setAttribute("aria-label", `${coin.id} ${PERIODS[period].label} K 線圖`);
    window.history.replaceState(window.history.state, "", `#chart/${encodeURIComponent(coin.id)}`);
    globalThis.QookeyLiveMarket.follow("chart", [coin.symbol]);
    // A failed read of the bars is null. The message below says so.
    const [result, periods] = await Promise.all([readBars(coin, period).catch(() => null), readPlanPeriods(coin)]);
    if (request !== wanted) return;
    details = { coin, periods };
    const bars = result?.bars ?? [];
    element("chart-body").removeAttribute("aria-busy");
    element("chart-empty").hidden = bars.length > 0;
    element("chart-empty").textContent = result
      ? `Pionex 沒有提供 ${coin.id} 的${PERIODS[period].label} K 線。` : "目前讀不到 K 線，請稍後重新整理。";
    chart.removeOverlay();
    decimals = bars.length ? countDecimals(bars) : 2;
    // Setting the period reads the bars once more. Both calls end with the same bars.
    chart.setDataLoader({ getBars: ({ type, callback }) => callback(type === "init" ? bars : [], false) });
    chart.setSymbol({ ticker: coin.id, pricePrecision: decimals, volumePrecision: 2 });
    chart.setPeriod({ type: PERIODS[period].type, span: PERIODS[period].span });
    if (bars.length) restoreLines(read(LINES_KEY)[coin.id]);
    showPrice();
    showButtons();
    say("");
    const last = bars.at(-1);
    const step = bars.length > 1 ? last.timestamp - bars.at(-2).timestamp : 0;
    element("chart-source").textContent = [
      last ? `${bars.length} 根 K 線（${PERIODS[period].label}），到 ${homeTime(last.timestamp + step)} 收盤。藍色虛線是最新價格，還沒收盤的 K 線不會畫出來。` : "",
      result?.short && last ? "這個幣種的完整歷史還在補，先顯示最近 90 根，也還沒有成交量。" : "",
      period === "3D" ? "三日線由日線合併，分組的起始日可能和其他看盤軟體不同。" : "",
      "台北時間，來源 Pionex 公開行情。"
    ].join("");
  }

  function chooseCoin(text) {
    const name = text.trim().toUpperCase();
    if (!name) return false;
    const coin = index.coins.find(item => item.id.toUpperCase() === name)
      ?? index.coins.find(item => item.id.toUpperCase().startsWith(name));
    if (!coin) return false;
    if (coin !== state.coin) {
      state.coin = coin;
      show();
    } else {
      element("chart-coin").value = coin.id;
    }
    return true;
  }

  function buildControls() {
    const button = (text, data, act) => {
      const item = homeNode("button", "", text);
      item.type = "button";
      Object.assign(item.dataset, data);
      item.addEventListener("click", act);
      return item;
    };
    element("chart-periods").replaceChildren(...Object.keys(PERIODS).map(period => {
      const item = button(period, { period }, () => {
        if (state.period === period) return;
        state.period = period;
        saveSettings();
        show();
      });
      item.setAttribute("aria-label", PERIODS[period].label);
      return item;
    }));
    element("chart-indicators").replaceChildren(...Object.entries(INDICATORS).map(([indicator, { label }]) =>
      button(label, { indicator }, () => {
        if (!state.shown.delete(indicator)) state.shown.add(indicator);
        saveSettings();
        showIndicators();
        showButtons();
      })));
    element("chart-coins").replaceChildren(...index.coins.map(({ id }) => {
      const option = document.createElement("option");
      option.value = id;
      return option;
    }));
    const fields = element("chart-numbers");
    fields.replaceChildren(...Object.entries(INDICATORS).filter(([, item]) => item.numbers).map(([name, item]) =>
      homeNode("fieldset", "", homeNode("legend", "", item.label), ...item.numbers.map((_, place) => {
        const input = document.createElement("input");
        Object.assign(input, { type: "number", min: "1", max: "400", step: name === "boll" && place === 1 ? "0.1" : "1", value: state.numbers[name][place], required: true });
        input.setAttribute("aria-label", `${item.label} ${item.names?.[place] ?? `第 ${place + 1} 條`}`);
        input.addEventListener("change", () => {
          const numbers = state.numbers[name].with(place, input.valueAsNumber);
          if (!validNumbers(name, numbers)) {
            input.value = state.numbers[name][place];
            return;
          }
          state.numbers[name] = numbers;
          saveSettings();
          if (state.shown.has(name)) showIndicators();
        });
        return input;
      }))));
    const coin = element("chart-coin");
    coin.addEventListener("focus", () => coin.select());
    coin.addEventListener("input", event => {
      // Picking from the list is an input event without typed text.
      if (!event.data && index.coins.some(item => item.id === coin.value)) chooseCoin(coin.value);
    });
    coin.closest("form").addEventListener("submit", event => {
      event.preventDefault();
      if (chooseCoin(coin.value)) coin.blur();
      else say("找不到這個幣種。");
    });
    for (const tool of document.querySelectorAll("#chart-tools [data-tool]")) {
      tool.addEventListener("click", () => startDrawing(tool.dataset.tool));
    }
    element("chart-magnet").addEventListener("click", () => {
      state.magnet = !state.magnet;
      saveSettings();
      for (const { id } of chart.getOverlays({ groupId: DRAWN })) chart.overrideOverlay({ id, mode: magnetMode() });
      showButtons();
    });
    element("chart-delete").addEventListener("click", removeSelected);
    element("chart-clear").addEventListener("click", clearOrRestore);
    element("chart-plan-lines").addEventListener("click", () => {
      state.planLines = !state.planLines;
      saveSettings();
      showPrice();
    });
    element("chart-log").addEventListener("click", () => {
      state.log = !state.log;
      saveSettings();
      showScale();
      showButtons();
    });
    const full = element("chart-full");
    const body = element("chart-panel");
    full.hidden = !document.fullscreenEnabled;
    full.addEventListener("click", () => (document.fullscreenElement ? document.exitFullscreen() : body.requestFullscreen()));
    document.addEventListener("fullscreenchange", () => {
      full.textContent = document.fullscreenElement === body ? "離開全螢幕" : "全螢幕";
    });
    document.addEventListener("keydown", event => {
      if (!element("view-chart").classList.contains("active") || event.target.closest("input")) return;
      if (event.key === "Escape") { stopDrawing(); showButtons(); }
      if (event.key === "Delete" || event.key === "Backspace") removeSelected();
    });
  }

  // The library takes every touch. A quick swipe up or down belongs to the page instead, unless
  // the reader is drawing, holds a line, or first rests the finger to read the figures.
  function letPageScroll(root) {
    let from = null;
    let owner = null;
    root.addEventListener("touchstart", event => {
      from = { x: event.touches[0].clientX, y: event.touches[0].clientY, at: event.timeStamp };
      owner = event.touches.length > 1 || drawing || selected ? "chart" : null;
    }, { capture: true, passive: true });
    root.addEventListener("touchmove", event => {
      const [across, along] = [Math.abs(event.touches[0].clientX - from.x), Math.abs(event.touches[0].clientY - from.y)];
      if (event.touches.length > 1) owner = "chart";
      if (!owner && across + along > 4) owner = along > across && event.timeStamp - from.at < 240 ? "page" : "chart";
      if (owner === "page") event.stopPropagation();
      if (owner === "chart" && event.cancelable) event.preventDefault();
    }, { capture: true, passive: false });
    // The library's own box refuses every scroll of the page, so allow the vertical one again.
    Object.assign(root.firstElementChild.style, { touchAction: "pan-y", overscrollBehavior: "auto" });
  }

  async function start() {
    await Promise.all([loadCoinPlans(), loadLibrary()]);
    index = planView.index;
    if (!index?.coins.length) throw new Error("coin list");
    registerParts(globalThis.klinecharts);
    buildControls();
    element("chart-body").hidden = false;
    chart = globalThis.klinecharts.init("chart-canvas", {
      locale: "zh-TW", timezone: "Asia/Taipei", styles: chartStyles(), decimalFold: { threshold: 99 }
    });
    showScale();
    showIndicators();
    letPageScroll(element("chart-canvas"));
    new ResizeObserver(() => chart.resize()).observe(element("chart-canvas"));
    new MutationObserver(() => chart.setStyles(chartStyles()))
      .observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    document.addEventListener("qookey-prices", showPrice);
  }

  // app.js calls this each time the page is opened. #chart/BTC opens one coin.
  async function open({ again = false } = {}) {
    const status = element("chart-status");
    try {
      opening ??= start();
      await opening;
      if (again) {
        await loadCoinPlans({ again: true });
        index = planView.index ?? index;
        state.coin = index.coins.find(coin => coin.id === state.coin?.id) ?? null;
      }
    } catch {
      opening = null;
      status.textContent = "圖表暫時打不開，請稍後重新整理。";
      return;
    }
    status.textContent = "";
    if (viewFromLocation() !== "chart") return;
    const id = coinFromLocation();
    const coin = index.coins.find(item => item.id === id) ?? state.coin
      ?? index.coins.find(item => item.id === "BTC") ?? index.coins[0];
    showPageTime(`${homeTime(index.generatedAtMs)} 更新`, "chart");
    if (coin === state.coin && !again) return showPrice();
    state.coin = coin;
    await show();
  }

  globalThis.QookeyChart = Object.freeze({ open, get chart() { return chart; } });
})();
