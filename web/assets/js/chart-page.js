// The chart page: candles, indicators and drawing tools for each coin. KLineChart draws them.
// Display only. The lines a reader draws stay in the browser, and nothing here can place an order.
(() => {
  const LIBRARY = "./assets/vendor/klinecharts-10.1.1.min.js";
  const BARS_SCHEMA = "qookey-coin-bars-v0.1";
  const SETTINGS_KEY = "qookey-chart";
  const LINES_KEY = "qookey-chart-lines";
  const WATCHLIST_KEY = "qookey-watchlist";
  const DRAWN = "drawn";
  // file: the bars that Pionex periods are made of. Other periods have a file of their own.
  // binance: the name of the same bars there.
  const PERIODS = {
    "30M": { name: "30m", type: "minute", span: 30, hours: 0.5, label: "30 分鐘", file: "15M", binance: "30m" },
    "1H": { type: "hour", span: 1, hours: 1, label: "1 小時", binance: "1h" },
    "4H": { type: "hour", span: 4, hours: 4, label: "4 小時", binance: "4h" },
    "1D": { type: "day", span: 1, hours: 24, label: "日線", binance: "1d" },
    "3D": { type: "day", span: 3, hours: 72, label: "三日線", file: "1D", binance: "3d" },
    "1W": { type: "week", span: 1, hours: 168, label: "週線", binance: "1w" },
    "1MO": { name: "1M", type: "month", span: 1, hours: 730, label: "月線", file: "1D", binance: "1M" }
  };
  // The owner took two periods away on 2026-12-25. Who had chosen one gets the nearest.
  const FORMER = { "15M": "30M", "3MO": "1MO" };
  const HOUR_MS = 3_600_000;
  // The same name can be another coin on Binance, so the two prices have to agree.
  const SAME_COIN = 0.1;
  // numbers: the settings a reader can change. pane: the indicator has its own area below the candles.
  const INDICATORS = {
    ema: { label: "EMA 均線", numbers: [20, 50, 200] },
    sma: { label: "SMA 均線", numbers: [50, 100, 200] },
    boll: { label: "布林通道", numbers: [20, 2], names: ["長度", "寬度"] },
    nine: { label: "九轉" },
    volume: { label: "成交量" },
    rsi: { label: "RSI", numbers: [14], pane: true },
    macd: { label: "MACD", numbers: [12, 26, 9], names: ["快線", "慢線", "訊號"], pane: true }
  };
  // plain: the tool has colours of its own, so a reader cannot change them.
  const TOOLS = {
    segment: { label: "趨勢線", clicks: 2, key: "KeyT" },
    rayLine: { label: "射線", clicks: 2 },
    straightLine: { label: "延伸線", clicks: 2 },
    horizontalStraightLine: { label: "水平線", clicks: 1, key: "KeyH" },
    verticalStraightLine: { label: "垂直線", clicks: 1, key: "KeyV" },
    parallelStraightLine: { label: "平行通道", clicks: 3 },
    qookeyFibonacci: { label: "斐波那契", clicks: 2, key: "KeyF", plain: true },
    qookeyBox: { label: "方框", clicks: 2 },
    qookeyMeasure: { label: "量尺", clicks: 2, plain: true }
  };
  // Each level has its own colour, and the area up to the level before it has the same one.
  const FIBONACCI = [[0, "grey"], [0.236, "red"], [0.382, "orange"], [0.5, "green"], [0.618, "teal"], [0.786, "cyan"],
    [1, "grey"], [1.618, "blue"], [2.618, "red"], [3.618, "purple"], [4.236, "pink"]];
  const LINE_COLOURS = { blue: "藍色", red: "紅色", orange: "橘色", green: "綠色", purple: "紫色", grey: "灰色" };
  const LINE_SIZES = { 1: "細", 2: "中", 3: "粗" };
  const CANDLES = { candle_solid: "實心 K 線", candle_up_stroke: "空心 K 線", ohlc: "美國線", area: "折線" };
  // bars: how many of the newest bars fill the chart.
  const RANGES = {
    "1天": ["1H", 24], "5天": ["1H", 120], "1月": ["4H", 180], "3月": ["1D", 92], "6月": ["1D", 183], "1年": ["1D", 365], "全部": ["1W", Infinity]
  };
  const KINDS = { crypto: "加密貨幣", stock: "股票", fund: "基金", commodity: "商品" };
  // One live connection carries 40 pairs for the whole site.
  const LIST_LENGTH = 30;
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
  const validStyle = style => Object.hasOwn(LINE_COLOURS, style?.color) && Object.hasOwn(LINE_SIZES, style.size)
    && typeof style.dashed === "boolean";
  const ids = value => (Array.isArray(value) ? value.filter(id => typeof id === "string") : []);
  const state = {
    coin: null,
    period: Object.hasOwn(PERIODS, saved.period) ? saved.period : (Object.hasOwn(FORMER, saved.period) ? FORMER[saved.period] : "4H"),
    shown: new Set((Array.isArray(saved.shown) ? saved.shown : ["ema", "boll", "volume", "rsi"])
      .filter(name => Object.hasOwn(INDICATORS, name))),
    numbers: Object.fromEntries(Object.entries(INDICATORS).filter(([, item]) => item.numbers).map(([name, item]) =>
      [name, validNumbers(name, saved.numbers?.[name]) ? saved.numbers[name] : item.numbers])),
    log: saved.log === true,
    magnet: saved.magnet === true,
    planLines: saved.planLines !== false,
    candles: Object.hasOwn(CANDLES, saved.candles) ? saved.candles : "candle_solid",
    side: typeof saved.side === "boolean" ? saved.side : window.innerWidth >= 1000,
    tab: saved.tab === "plan" ? "plan" : "list",
    // The look of the next line is the last one chosen.
    source: ["spot", "perp"].includes(saved.source) ? saved.source : "binance",
    line: validStyle(saved.line) ? saved.line : { color: "blue", size: 2, dashed: false }
  };
  let watched = ids(read(WATCHLIST_KEY));
  let index = null;
  let chart = null;
  let opening = null;
  let drawing = null;
  let selected = null;
  // Every state of the lines of this coin, as text. place: the one on the chart.
  let history = { states: ["[]"], place: 0 };
  // The closed hourly bars of the last day, for the highest and lowest price.
  let day = { coin: null, high: null, low: null };
  let wanted = 0;
  let planShown = "";
  // The own file of a coin says which strategy fits its situation. The list does not.
  let details = { coin: null, periods: null };
  // What the chart shows now. binance: the last day there, once its stream has sent it.
  let feed = { source: "spot", binance: null };
  // The library gives this function. It replaces the last bar or adds the next one.
  let pushBar = () => {};

  const saveSettings = () => write(SETTINGS_KEY, {
    period: state.period, shown: [...state.shown], numbers: state.numbers, log: state.log, magnet: state.magnet,
    planLines: state.planLines, candles: state.candles, side: state.side, tab: state.tab, line: state.line, source: state.source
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

  // The figures of the bar under the pointer, in the colour of that bar.
  function candleLegend({ prev, current }) {
    const tone = colour(current.close >= current.open ? "--rise" : "--fall");
    const since = prev ? (current.close / prev.close - 1) * 100 : 0;
    return [["開 ", price(current.open)], ["高 ", price(current.high)], ["低 ", price(current.low)], ["收 ", price(current.close)],
      ["", percent(since)]].map(([title, text]) => ({ title, value: { text, color: tone } }));
  }
  const percent = value => `${Number(value.toFixed(2)) > 0 ? "+" : value.toFixed(2).startsWith("-") ? "−" : ""}${Math.abs(value).toFixed(2)}%`;

  // A line keeps the name of its colour, so it follows the theme.
  function lineStyles({ color, size, dashed }) {
    const tone = colour(`--draw-${color}`);
    const stroke = { style: dashed ? "dashed" : "solid", dashedValue: [6, 4] };
    return {
      line: { color: tone, size, ...stroke },
      rect: { color: `${tone}26`, borderColor: tone, borderSize: size, borderStyle: stroke.style, borderDashedValue: stroke.dashedValue },
      polygon: { color: `${tone}1f` }
    };
  }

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
      grid: { horizontal: { color: line }, vertical: { color: line } },
      candle: {
        type: state.candles,
        area: { lineColor: colour("--draw-blue"), value: "close", backgroundColor: `${colour("--draw-blue")}22`, point: { show: false } },
        bar: { ...bars, upBorderColor: rise, downBorderColor: fall, noChangeBorderColor: muted, upWickColor: rise, downWickColor: fall, noChangeWickColor: muted },
        priceMark: { high: { color: ink, textFamily: family }, low: { color: ink, textFamily: family }, last: { show: false, line: { show: false } } },
        tooltip: { showRule, title: { show: false }, legend: { ...text, template: candleLegend } }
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
        point: { color: card, borderColor: colour("--draw-blue"), borderSize: 2, radius: 4, activeColor: card, activeBorderColor: colour("--draw-blue"), activeRadius: 5, activeBorderSize: 3 },
        line: { color: drawn, size: 1.5 },
        rect: { color: "transparent", borderColor: drawn },
        polygon: { color: "transparent", borderColor: "transparent" },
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
    // Behind the candles in the lowest fifth of their area, so it takes no room of its own.
    library.registerIndicator({
      name: "qookey-volume", shortName: "成交量", series: "price", figures: [], zLevel: -1,
      calc: bars => bars.map(({ volume, open, close }) => ({ volume, rising: close >= open })),
      createTooltipDataSource: ({ indicator, crosshair }) => {
        const bar = indicator.result[crosshair.dataIndex];
        return { name: "成交量", calcParamsText: "", features: [], legends: bar
          ? [{ title: "", value: { text: shortNumber(bar.volume), color: colour(bar.rising ? "--rise" : "--fall") } }] : [] };
      },
      draw: ({ ctx, chart: owner, indicator, bounding, xAxis }) => {
        const { from, to } = owner.getVisibleRange();
        const seen = indicator.result.slice(from, to);
        const most = Math.max(...seen.map(bar => bar.volume));
        if (!(most > 0)) return true;
        const width = Math.max(owner.getBarSpace().gapBar, 1);
        const tones = { true: `${colour("--rise")}66`, false: `${colour("--fall")}66` };
        seen.forEach((bar, place) => {
          const height = bar.volume / most * bounding.height * 0.2;
          ctx.fillStyle = tones[bar.rising];
          ctx.fillRect(Math.round(xAxis.convertToPixel(from + place) - width / 2), bounding.height - height, width, height);
        });
        return true;
      }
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
    // 0 is the second point and 1 the first, so a pullback is read from the end of the move.
    library.registerOverlay({
      ...twoPoints, name: "qookeyFibonacci",
      createPointFigures: ({ coordinates, bounding, overlay: { points }, yAxis }) => {
        if (coordinates.length < 2) return [];
        const [left, right] = [Math.min(coordinates[0].x, coordinates[1].x), Math.max(coordinates[0].x, coordinates[1].x)];
        const levels = FIBONACCI.map(([level, name]) => ({
          level, tone: colour(`--draw-${name}`), value: points[1].value + (points[0].value - points[1].value) * level
        })).filter(({ value }) => value > 0).map(item => ({ ...item, y: yAxis.convertToPixel(item.value) }));
        // The names stand on the left, or where there is room.
        const place = left >= 130 ? { x: left - 4, align: "right", baseline: "middle" }
          : bounding.width - right >= 130 ? { x: right + 4, align: "left", baseline: "middle" }
            : { x: left, align: "left", baseline: "bottom" };
        return [
          ...levels.slice(1).map(({ y, tone }, at) => ({
            type: "rect", ignoreEvent: true, styles: { style: "fill", color: `${tone}29` },
            attrs: { x: left, y: Math.min(y, levels[at].y), width: right - left, height: Math.abs(y - levels[at].y) }
          })),
          { type: "line", attrs: { coordinates }, styles: { style: "dashed", dashedValue: [5, 5], size: 1, color: colour("--draw-grey") } },
          ...levels.flatMap(({ level, value, y, tone }) => [
            { type: "line", attrs: { coordinates: [{ x: left, y }, { x: right, y }] }, styles: { size: 1.5, color: tone } },
            { type: "text", ignoreEvent: true, styles: { color: tone, backgroundColor: "transparent", borderColor: "transparent" },
              attrs: { ...place, y, text: `${level} (${price(value)})` } }
          ])
        ];
      }
    });
    // Two equal lines, the middle between them and a ground. The third point sets the width.
    library.registerOverlay({
      ...twoPoints, name: "parallelStraightLine", totalStep: 4,
      createPointFigures: ({ coordinates: [first, second, third] }) => {
        if (!second) return [];
        const line = (shift, styles) => ({ type: "line", styles, attrs: { coordinates: [first, second].map(({ x, y }) => ({ x, y: y + shift })) } });
        if (!third) return [line(0)];
        const slope = second.x === first.x ? 0 : (second.y - first.y) / (second.x - first.x);
        const shift = third.y - first.y - slope * (third.x - first.x);
        return [
          { type: "polygon", ignoreEvent: true, styles: { style: "fill" },
            attrs: { coordinates: [first, second, { x: second.x, y: second.y + shift }, { x: first.x, y: first.y + shift }] } },
          line(0), line(shift), line(shift / 2, { style: "dashed", dashedValue: [5, 5], size: 1 })
        ];
      }
    });
    library.registerOverlay({
      ...twoPoints, name: "qookeyBox",
      createPointFigures: ({ coordinates }) => (coordinates.length < 2 ? []
        : [{ type: "rect", attrs: frame(coordinates), styles: { style: "stroke_fill" } }])
    });
    library.registerOverlay({
      ...twoPoints, name: "qookeyMeasure",
      createPointFigures: ({ chart: owner, coordinates, bounding, overlay: { points } }) => {
        if (coordinates.length < 2) return [];
        const [first, second] = points;
        const rising = second.value >= first.value;
        const box = frame(coordinates);
        const bars = Math.round(box.width / owner.getBarSpace().bar);
        const tone = colour(rising ? "--draw-blue" : "--draw-red");
        const [middle, centre] = [box.x + box.width / 2, box.y + box.height / 2];
        const arrow = (from, to) => {
          const angle = Math.atan2(to.y - from.y, to.x - from.x);
          const wing = turn => ({ x: to.x - 7 * Math.cos(angle + turn), y: to.y - 7 * Math.sin(angle + turn) });
          return [[from, to], [wing(.5), to, wing(-.5)]].map(path => ({ type: "line", ignoreEvent: true, attrs: { coordinates: path }, styles: { color: tone, size: 1 } }));
        };
        const move = second.value - first.value;
        return [
          { type: "rect", attrs: box, styles: { style: "fill", color: `${tone}33` } },
          ...arrow({ x: middle, y: coordinates[0].y }, { x: middle, y: coordinates[1].y }),
          ...arrow({ x: coordinates[0].x, y: centre }, { x: coordinates[1].x, y: centre }),
          { type: "text", ignoreEvent: true, styles: { color: colour("--card"), backgroundColor: tone, borderColor: tone }, attrs: {
            // The text stays on the chart when the box is near an edge.
            x: Math.min(Math.max(middle, 135), bounding.width - 135), y: rising ? box.y - 6 : box.y + box.height + 6, align: "center", baseline: rising ? "bottom" : "top",
            text: `${move < 0 ? "−" : "+"}${price(Math.abs(move))} (${percent((second.value / first.value - 1) * 100)})  ${bars} 根，${timeSpan(bars * PERIODS[state.period].hours)}`
          } }
        ];
      }
    });
    // The latest price, because the last candle on the chart has already closed.
    library.registerOverlay({
      name: "qookeyPrice", totalStep: 2, lock: true,
      createPointFigures: ({ coordinates: [at], bounding, overlay }) => ({
        type: "line", ignoreEvent: true, attrs: { coordinates: [{ x: 0, y: at.y }, { x: bounding.width, y: at.y }] },
        styles: { style: "dashed", dashedValue: [2, 3], size: 1, color: colour(overlay.extendData.rising ? "--rise" : "--fall") }
      }),
      // The price, and below it the time until the bar of this moment closes.
      createYAxisFigures: ({ coordinates: [at], bounding, overlay: { points, extendData: { rising, left } } }) => {
        const tone = colour(rising ? "--rise" : "--fall");
        const styles = { color: colour("--card"), backgroundColor: tone, borderColor: tone, borderRadius: 0 };
        return [price(points[0].value), left].map((text, place) => ({
          type: "text", ignoreEvent: true, styles,
          attrs: { x: 0, y: at.y, width: bounding.width, text, align: "left", baseline: place ? "top" : "bottom" }
        }));
      }
    });
  }

  // As many decimals as the prices on the chart have. Very small prices read like 1.2e-7.
  let decimals = 2;
  const price = value => value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });
  const shortNumber = value => compact.format(value);
  const timeSpan = hours => (hours < 24 ? `${hours} 小時` : `${Number((hours / 24).toFixed(1))} 天`);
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
  // Spot bars never come from a plan, because a plan reads the perpetual.
  async function readFile(coin, file) {
    const stored = coin.charts?.includes(file) ? await json(`./data/coin-plans/bars/${coin.file}-${file}.json`) : null;
    if (stored?.schema === BARS_SCHEMA && stored.authority === false && stored.source === "PIONEX_PUBLIC") {
      return { short: false, bars: stored.bars.map(([open, high, low, close, volume], at) =>
        ({ timestamp: stored.startMs + at * stored.stepMs, open, high, low, close, volume })) };
    }
    if (file.startsWith("SPOT-")) return { short: false, bars: [] };
    const plan = (await json(`./data/coin-plans/${coin.file}.json`))?.periods?.[file];
    return { short: true, bars: (plan?.candles ?? []).map(([timestamp, open, high, low, close]) =>
      ({ timestamp, open, high, low, close, volume: 0 })) };
  }

  // The files hold closed bars. From 4H on, the hourly bars add what came after the last one, so
  // the open bar is on the chart too. It needs hourly bars without a gap up to this hour or the last.
  // market: "SPOT-" for the spot bars of a coin that has a perpetual too. Its weeks are spot anyway.
  async function readPionex(coin, period, hourly, market) {
    const file = PERIODS[period].file ?? period;
    const { bars, short } = await readFile(coin, `${file === "1W" ? "" : market}${file}`);
    if (!bars.length) return { bars, short };
    if (period === "1H") return { bars, short };
    if (period === "30M") return { bars: math.joinBars(bars, period).filter(bar => math.periodEnd(period, bar.timestamp) <= bars.at(-1).timestamp + HOUR_MS / 4), short };
    const add = (known, name, more) => {
      if (!known.length) return known;
      const from = math.periodEnd(name, known.at(-1).timestamp);
      const next = more.filter(bar => bar.timestamp >= from);
      return next[0]?.timestamp === from ? [...known, ...math.joinBars(next, name)] : known;
    };
    const { bars: hours } = await hourly;
    const fresh = hours.length && Date.now() - hours.at(-1).timestamp < 3 * HOUR_MS ? hours : [];
    if (period === "4H") return { bars: add(bars, "4H", fresh), short };
    const days = add(file === "1D" ? bars : (await readFile(coin, `${market}1D`)).bars, "1D", fresh);
    const joined = period === "1W" ? add(bars, "1W", days) : math.joinBars(days, period);
    // Without the newest hours, the highest and lowest price of the open bar are not known.
    return { bars: fresh.length ? joined : joined.filter(bar => math.periodEnd(period, bar.timestamp) <= Date.now()), short };
  }

  // Binance sends pages of 1,000 bars, and older ones when the reader goes back in time.
  async function readBinance(coin, period) {
    if (coin.class !== "crypto") return null;
    const { binance, hours } = PERIODS[period];
    const page = await globalThis.QookeyBinanceSpot.read(coin.id, binance, hours * HOUR_MS);
    const last = page?.bars.at(-1);
    if (!last || (coin.price > 0 && Math.abs(last.close / coin.price - 1) > SAME_COIN)) return null;
    return page;
  }

  function drawnLines() {
    return chart.getOverlays({ groupId: DRAWN }).filter(line => line.id !== drawing?.id)
      .map(({ name, points, extendData }) => ({ name, style: extendData, points: points.map(({ timestamp, value }) => ({ timestamp, value })) }));
  }
  // undoable: false when the lines come from the history itself.
  function saveLines({ undoable = true } = {}) {
    const all = read(LINES_KEY);
    const lines = drawnLines();
    if (lines.length) all[state.coin.id] = lines;
    else delete all[state.coin.id];
    if (!write(LINES_KEY, all)) say("這個瀏覽器不能保存畫線，關閉頁面後線會消失。");
    const now = JSON.stringify(lines);
    if (undoable && now !== history.states[history.place]) {
      history.states = [...history.states.slice(0, history.place + 1), now].slice(-100);
      history.place = history.states.length - 1;
    }
    showButtons();
  }
  function goBack(steps) {
    const lines = history.states[history.place + steps];
    if (lines === undefined || drawing) return;
    history.place += steps;
    chart.removeOverlay({ groupId: DRAWN });
    selected = null;
    restoreLines(JSON.parse(lines));
    saveLines({ undoable: false });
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
        const style = validStyle(line.style) ? line.style : state.line;
        chart.createOverlay({ name: line.name, points: line.points, groupId: DRAWN, mode: magnetMode(), extendData: { ...style }, styles: lineStyles(style), ...lineEvents });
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
        name, groupId: DRAWN, mode: magnetMode(), extendData: { ...state.line }, styles: lineStyles(state.line), ...lineEvents,
        onDrawEnd: () => { drawing = null; say(""); saveLines(); }
      });
      drawing = { id, name };
      selected = null;
      say(`${label}：在圖上依序點 ${clicks} 個位置。再按一次工具就取消。`);
    }
    showButtons();
  }
  function removeSelected() {
    if (!selected) return;
    chart.removeOverlay({ id: selected });
    selected = null;
    saveLines();
  }
  function clearLines() {
    stopDrawing();
    const { length } = drawnLines();
    chart.removeOverlay({ groupId: DRAWN });
    selected = null;
    say(`已清除 ${length} 條線。按「復原」可以找回來。`);
    saveLines();
  }
  const selectedLine = () => (selected ? chart.getOverlays({ id: selected })[0] : undefined);
  function changeLine(change) {
    const style = { ...selectedLine().extendData, ...change };
    state.line = style;
    saveSettings();
    chart.overrideOverlay({ id: selected, extendData: style, styles: lineStyles(style) });
    saveLines();
  }

  const press = (button, on) => button.setAttribute("aria-pressed", String(on));
  function showButtons() {
    for (const button of document.querySelectorAll("#chart-tools [data-tool]")) press(button, button.dataset.tool === drawing?.name);
    press(element("chart-magnet"), state.magnet);
    element("chart-delete").disabled = !selected;
    element("chart-clear").disabled = !chart?.getOverlays({ groupId: DRAWN }).length;
    element("chart-undo").disabled = history.place === 0;
    element("chart-redo").disabled = history.place === history.states.length - 1;
    press(element("chart-log"), state.log);
    for (const button of document.querySelectorAll("#chart-periods button")) press(button, button.dataset.period === state.period);
    for (const box of document.querySelectorAll("#chart-indicators [data-indicator]")) box.checked = state.shown.has(box.dataset.indicator);
    const line = drawing ? undefined : selectedLine();
    element("line-bar").hidden = !line;
    for (const button of line ? document.querySelectorAll("#line-bar [data-change]") : []) {
      const { change, value } = button.dataset;
      button.hidden = TOOLS[line.name].plain === true;
      press(button, change === "dashed" ? line.extendData.dashed : String(line.extendData[change]) === value);
    }
    press(element("chart-side-toggle"), state.side);
    document.querySelector(".chart-stage").classList.toggle("no-side", !state.side);
    for (const button of document.querySelectorAll("#chart-side-tabs button")) press(button, button.dataset.side === state.tab);
    for (const part of document.querySelectorAll("[data-side-part]")) part.hidden = part.dataset.sidePart !== state.tab;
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
    // The prices of a plan belong to the perpetual of Pionex. The spot markets are close enough
    // to draw them, and the plan says so.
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
      ? [planJudgement({ ...coin, price: value }, period, plan), ...planSummary(plan), ...(coin.market === "PERP" ? [homeNode("p", "", "方案的價位是派網永續合約的價格。")] : []), homeNode("p", "", link)]
      : [homeNode("p", "", `${PERIODS[period].label}沒有交易方案，請選 1H、4H、1D 或 1W。`)]));
    element("chart-strategy-fit").replaceChildren(...globalThis.QookeyStrategyFit.brief(period, plan));
  }

  // The market whose price stands in the list: spot, unless the coin has none or the reader
  // chose the perpetual.
  const marketOf = coin => (state.source !== "perp" && coin.spot) || coin;
  // With Binance chosen, the list has the prices of the market table: Binance first, then Pionex.
  function listMarket(coin) {
    const quote = state.source === "binance" ? globalThis.QookeyLiveMarket.quote(coin.id) : null;
    if (quote) return { symbol: quote.symbol, source: quote.source, now: { value: quote.price, change: quote.day } };
    const market = marketOf(coin);
    return { symbol: market.symbol, source: market === coin && coin.market === "PERP" ? "perp" : "spot", now: priceOf(market) };
  }
  // The live price of the shared connection when there is one, otherwise the hourly price.
  function priceOf(market) {
    const live = globalThis.QookeyLiveMarket.livePrice(market.symbol);
    const isLive = Number.isFinite(live?.price) && !(live.timeMs < index.pricesAtMs);
    const value = isLive ? live.price : market.price;
    // The price of a day ago is as old as the hourly list. After some hours it says nothing.
    const change = market.open24h > 0 && (!isLive || live.timeMs - index.pricesAtMs < 4 * HOUR_MS) ? (value / market.open24h - 1) * 100 : null;
    return { value, isLive, change: Number.isFinite(value) ? change : null };
  }
  const tone = change => (change === null || Number(change.toFixed(2)) === 0 ? "" : change > 0 ? "rise" : "fall");

  // Every decimal of the market, as common charting sites show it.
  const exact = value => value.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });

  function showPrice() {
    if (!state.coin || !shown()) return;
    const { coin } = state;
    const market = feed.source === "spot" && coin.spot ? coin.spot : coin;
    const own = priceOf(market);
    const other = feed.source === "binance" ? feed.binance ?? { price: chart.getDataList().at(-1)?.close } : null;
    const { value, isLive, change } = other
      ? { value: other.price, isLive: other === feed.binance, change: other.open > 0 ? (other.price / other.open - 1) * 100 : null } : own;
    const known = Number.isFinite(value);
    element("chart-price").textContent = known ? exact(value) : "—";
    element("chart-price").className = tone(change);
    element("chart-price-time").textContent = !known ? "目前沒有報價"
      : isLive ? "即時價格" : other ? "最後一根 K 線的價格" : `${homeTime(index.pricesAtMs)} 的價格`;
    const turnover = other ? other.turnover : market.amount24h;
    const edge = (name, pick) => (other ? (other[name] > 0 ? exact(other[name]) : "—") : day.coin === coin && known && day[name] !== null ? exact(pick(day[name], value)) : "—");
    element("chart-facts").replaceChildren(...[
      ["24 小時漲跌", change === null ? "—" : percent(change), tone(change)],
      ["24 小時最高", edge("high", Math.max)],
      ["24 小時最低", edge("low", Math.min)],
      ["24 小時成交額", turnover > 0 ? globalThis.QookeyMarketOverview.usd(turnover) : "—"],
      ...(other || market !== coin ? [] : [["買賣價差", Number.isFinite(coin.spreadBps) ? `${(coin.spreadBps / 100).toFixed(3)}%` : "—"]])
    ].map(([name, text, side = ""]) => homeNode("div", "", homeNode("dt", "", name), homeNode("dd", side, text))));
    for (const row of document.querySelectorAll("#chart-list li")) {
      // The coin on the chart has one price, whatever its source.
      const now = other && row.dataset.coin === coin.id ? { value, change } : listMarket(index.coins.find(({ id }) => id === row.dataset.coin)).now;
      const [last, move] = row.querySelectorAll(".number");
      last.textContent = !Number.isFinite(now.value) ? "—" : row.dataset.coin === coin.id && other ? exact(now.value) : planPrice(now.value);
      move.textContent = now.change === null ? "—" : percent(now.change);
      move.className = `number ${tone(now.change)}`;
    }
    showPlan(priceOf(coin).value);
    if (isLive) growBar(value);
    showLatest(known ? value : null);
  }

  // The open bar follows the live price, and the next one begins with it.
  function growBar(value) {
    const last = chart.getDataList().at(-1);
    const { period } = state;
    const now = Date.now();
    if (!last || !feed.open || feed.filling) return;
    const start = math.periodStart(period, now);
    if (start === last.timestamp) {
      pushBar({ ...last, close: value, high: Math.max(last.high, value), low: Math.min(last.low, value) });
    } else if (feed.source !== "binance" && start === math.periodEnd(period, last.timestamp) && now - start < 120_000) {
      // Binance sends its next bar itself.
      pushBar({ timestamp: start, open: value, high: value, low: value, close: value, volume: 0 });
    }
  }

  // The price line, its time and the clock at the bottom. This runs every second.
  function showLatest(value) {
    const { period } = state;
    const bars = chart?.getDataList() ?? [];
    const now = Date.now();
    element("chart-clock").textContent = `${clock.format(now)} 台北`;
    if (!bars.length || value === null) return;
    const last = bars.at(-1);
    const left = Math.ceil((math.periodEnd(period, now) - now) / 1000);
    const isOpen = math.periodEnd(period, last.timestamp) > now;
    const parts = [Math.floor(left / 3600) % 24, Math.floor(left / 60) % 60, left % 60].map(part => String(part).padStart(2, "0")).join(":");
    const points = [{ timestamp: last.timestamp, value }];
    const extendData = { rising: value >= (isOpen ? last.open : last.close), left: left >= 86_400 ? `${Math.floor(left / 86_400)}天 ${parts}` : parts };
    if (!chart.overrideOverlay({ id: "latest-price", points, extendData })) {
      chart.createOverlay({ id: "latest-price", name: "qookeyPrice", points, extendData, lock: true });
    }
  }
  const clock = new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
  const shown = () => element("view-chart").classList.contains("active");

  // The reader's own coins first, then the largest turnover. The order stays while prices move.
  function showList() {
    const own = watched.map(id => index.coins.find(coin => coin.id === id)).filter(Boolean);
    const others = index.coins.filter(coin => coin.class === "crypto" && !watched.includes(coin.id))
      .sort((left, right) => (right.amount24h ?? 0) - (left.amount24h ?? 0)).slice(0, Math.max(LIST_LENGTH - own.length, 0));
    element("chart-list-note").textContent = own.length ? "加星號的排在最前面，下面是成交額最大的幣種。" : "按星號加入自選，會排在最前面。";
    element("chart-list-market").textContent = {
      binance: "價格是 Binance 現貨，標「派網」的是派網現貨，標「合約」的是派網永續合約。",
      spot: "價格是派網現貨，標「合約」的是派網永續合約。", perp: "價格是派網永續合約。"
    }[state.source];
    element("chart-list").replaceChildren(...[...own, ...others].map((coin, place) => {
      const star = homeNode("button", "star", watched.includes(coin.id) ? "★" : "☆");
      star.type = "button";
      star.setAttribute("aria-label", `自選 ${coin.id}`);
      press(star, watched.includes(coin.id));
      star.addEventListener("click", () => {
        watched = watched.includes(coin.id) ? watched.filter(id => id !== coin.id) : [...watched, coin.id];
        write(WATCHLIST_KEY, watched);
        showList();
      });
      const open = homeNode("button", "coin-row-button", globalThis.QookeyLiveMarket.coinMark(coin.id), homeNode("b", "", coin.id, ...tagOf(coin)),
        homeNode("span", "number"), homeNode("span", "number"));
      open.type = "button";
      open.addEventListener("click", () => chooseCoin(coin.id));
      const row = homeNode("li", [coin === state.coin && "chosen", place === own.length && place > 0 && "first-other"].filter(Boolean).join(" "), star, open);
      row.dataset.coin = coin.id;
      return row;
    }));
    followPrices();
    showPrice();
  }
  function tagOf(coin) {
    const { source } = listMarket(coin);
    const tag = source === state.source ? "" : { spot: "派網", perp: "合約" }[source];
    return tag ? [homeNode("small", "", tag)] : [];
  }
  function followPrices() {
    if (!index || !state.coin) return;
    const rows = state.side && state.tab === "list" ? [...document.querySelectorAll("#chart-list li")].slice(0, LIST_LENGTH) : [];
    const symbols = [state.coin, marketOf(state.coin), ...rows.map(row => listMarket(index.coins.find(coin => coin.id === row.dataset.coin)))].map(market => market.symbol);
    globalThis.QookeyLiveMarket.follow("chart", shown() ? new Set(symbols) : []);
  }

  async function readDay(coin, market, hourly) {
    const { bars } = await hourly;
    const recent = bars.slice(-24);
    // A file that is hours old does not know the last day.
    const whole = recent.length === 24 && Date.now() - recent.at(-1).timestamp < 4 * 3_600_000;
    if (state.coin !== coin || day.market !== market) return;
    day = { coin, market, high: whole ? Math.max(...recent.map(bar => bar.high)) : null, low: whole ? Math.min(...recent.map(bar => bar.low)) : null };
    showPrice();
  }

  function showRange(count) {
    const bars = Math.min(count, chart.getDataList().length);
    if (!bars) return;
    chart.setBarSpace(Math.min((chart.getSize("candle_pane", "main").width - 40) / bars, 50));
    chart.setOffsetRightDistance(40);
    chart.scrollToRealTime();
  }

  async function show() {
    const request = ++wanted;
    const { coin, period } = state;
    stopDrawing();
    selected = null;
    // The bars of the spot market, once the cloud has them. Otherwise those of the perpetual.
    const file = PERIODS[period].file ?? period;
    const hasSpot = coin.market === "SPOT" || Boolean(coin.spot && [file, "1H"].every(name => name === "1W" || coin.charts?.includes(`SPOT-${name}`)));
    const pionex = hasSpot && (state.source !== "perp" || coin.market === "SPOT") ? "spot" : "perp";
    const market = pionex === "spot" && coin.market === "PERP" ? "SPOT-" : "";
    feed = { source: pionex, binance: null, open: false };
    element("chart-mark").replaceChildren(globalThis.QookeyLiveMarket.coinMark(coin.id));
    element("chart-heading").textContent = `${coin.id} / USDT`;
    element("chart-coin").value = coin.id;
    element("chart-body").setAttribute("aria-busy", "true");
    element("chart-canvas").setAttribute("aria-label", `${coin.id} ${PERIODS[period].label} K 線圖`);
    window.history.replaceState(window.history.state, "", `#chart/${encodeURIComponent(coin.id)}`);
    showList();
    globalThis.QookeyBinanceSpot.stop();
    const hourly = readFile(coin, `${market}1H`).catch(() => ({ bars: [] }));
    if (day.coin !== coin || day.market !== market) {
      day = { coin: null, market };
      readDay(coin, market, hourly);
    }
    // A failed read of the bars is null. The message below says so.
    const [other, periods] = await Promise.all([
      state.source === "binance" ? readBinance(coin, period).catch(() => null) : null, readPlanPeriods(coin)]);
    const result = other ?? await readPionex(coin, period, hourly, market).catch(() => null);
    if (request !== wanted) return;
    details = { coin, periods };
    const now = Date.now();
    feed = { source: other ? "binance" : pionex, binance: null,
      open: result?.bars.length > 0 && math.periodEnd(period, result.bars.at(-1).timestamp) > now };
    showSource(coin);
    const bars = result?.bars ?? [];
    element("chart-body").removeAttribute("aria-busy");
    element("chart-empty").hidden = bars.length > 0;
    element("chart-empty").textContent = result
      ? `Pionex 沒有提供 ${coin.id} 的${PERIODS[period].label} K 線。` : "目前讀不到 K 線，請稍後重新整理。";
    chart.removeOverlay();
    decimals = bars.length ? countDecimals(bars) : 2;
    // The loader, the coin and the period each start the chart anew with the same bars. Older bars
    // are asked for after the last start only. An answer to an earlier start would add them twice.
    let ready = false;
    let starts = 0;
    chart.setDataLoader({
      getBars: async ({ type, timestamp, callback }) => {
        if (type === "init") {
          starts += 1;
          return callback(bars, { forward: ready && other?.more === true, backward: false });
        }
        const start = starts;
        const { binance, hours } = PERIODS[period];
        const page = await globalThis.QookeyBinanceSpot.read(coin.id, binance, hours * HOUR_MS, timestamp).catch(() => undefined);
        // The chart asks again when it is moved, but not at once.
        if (page === undefined) await new Promise(resolve => { setTimeout(resolve, 10_000); });
        if (request !== wanted || start !== starts) return undefined;
        const older = (page?.bars ?? []).filter(bar => bar.timestamp < chart.getDataList()[0].timestamp);
        return callback(older, { forward: page === undefined || (older.length > 0 && page.more), backward: false });
      },
      subscribeBar: ({ callback }) => { pushBar = callback; },
      unsubscribeBar: () => { pushBar = () => {}; }
    });
    chart.setSymbol({ ticker: coin.id, pricePrecision: decimals, volumePrecision: 2 });
    ready = true;
    chart.setPeriod({ type: PERIODS[period].type, span: PERIODS[period].span });
    if (bars.length) restoreLines(read(LINES_KEY)[coin.id]);
    if (history.coin !== coin.id) history = { coin: coin.id, states: [JSON.stringify(drawnLines())], place: 0 };
    if (other) followBinance(coin, period, request);
    showPrice();
    showButtons();
    say(state.source === "binance" && !other ? `Binance 現貨沒有 ${coin.id}，或是現在讀不到，顯示${pionex === "spot" ? "派網現貨" : "派網永續合約"}。`
      : state.source !== "spot" || pionex === "spot" ? ""
        : coin.spot !== null ? "派網現貨的 K 線還在補，先顯示永續合約。" : `派網沒有 ${coin.id} 的現貨，顯示永續合約。`);
    const last = bars.at(-1);
    const end = last && Math.min(math.periodEnd(period, last.timestamp), now);
    element("chart-source").textContent = [
      last ? `${formatTradeTime(bars[0].timestamp).split(" ")[0]} 起，${bars.length} 根 K 線（${PERIODS[period].label}），到 ${homeTime(end)}。${feed.open ? "最後一根還沒收盤。" : ""}虛線是最新價格，下面的時間是離這根收盤還有多久。` : "",
      other ? "來源 Binance 現貨公開行情，往左拖會讀更早的 K 線。8 月 28 日到 9 月 3 日比日線短的 K 線保留給策略測試，所以不顯示。只用來看圖，方案、策略和模擬帳戶都只用派網。"
        : [
          result?.short && last ? "這個幣種的完整歷史還在補，先顯示最近 90 根，也還沒有成交量。" : "",
          period === "1W" ? "週線優先用歷史較長的現貨。" : "",
          PERIODS[period].hours < 4 ? "派網的短週期由雲端每小時更新一次，最多會慢一個多小時。要看即時的 K 線，請把來源換成 Binance 現貨。" : "",
          `來源 Pionex ${pionex === "spot" ? "現貨" : "永續合約"}公開行情。`
        ].join(""),
      "時間是台北時間，日線以上的 K 線從早上 8 點開始。"
    ].join("");
  }

  function showSource(coin) {
    const names = { spot: "派網現貨", perp: "派網永續合約", binance: "Binance 現貨" };
    const choice = element("chart-exchange");
    choice.replaceChildren(...["binance", "spot", "perp"].map(source => [source, names[source]]).map(([source, name]) => new Option(name, source)));
    choice.options[0].disabled = coin.class !== "crypto";
    choice.options[1].disabled = coin.market === "PERP" && !coin.spot;
    choice.options[2].disabled = coin.market === "SPOT";
    choice.value = feed.source;
    element("chart-kind").textContent = [names[feed.source], KINDS[coin.class]].filter(Boolean).join(" · ");
  }

  // Binance sends the open bar itself. After a break, the newest page fills what was missed.
  function followBinance(coin, period, request) {
    const { binance, hours } = PERIODS[period];
    const isShown = () => request === wanted && shown();
    // The last trade. It is newer than the bar and the day that Binance sends once in a while.
    let trade = null;
    let due = false;
    const follow = () => {
      due = false;
      if (trade === null || !isShown()) return;
      if (feed.binance) feed.binance = { ...feed.binance, price: trade };
      element("chart-price").textContent = exact(trade);
      const own = document.querySelector(`#chart-list li[data-coin="${CSS.escape(coin.id)}"] .number`);
      if (own) own.textContent = exact(trade);
      growBar(trade);
      showLatest(trade);
    };
    // After a break the bars that were missed come first. Until then the chart takes no newer one,
    // because it cannot put a bar between two others.
    let filledFrom = null;
    const fill = async () => {
      if (feed.filling) return;
      feed.filling = true;
      trade = null;
      const from = chart.getDataList().at(-1).timestamp;
      const page = await globalThis.QookeyBinanceSpot.read(coin.id, binance, hours * HOUR_MS).catch(() => null);
      if (!isShown()) return;
      if (!page?.bars.length) {
        setTimeout(() => {
          if (!isShown()) return;
          feed.filling = false;
          fill();
        }, 10_000);
        return;
      }
      // More was missed than one page holds.
      if (page.bars[0].timestamp > math.periodEnd(period, from)) {
        show();
        return;
      }
      feed.filling = false;
      filledFrom = from;
      for (const bar of page.bars) if (bar.timestamp >= from) pushBar(bar);
    };
    globalThis.QookeyBinanceSpot.follow({
      id: coin.id, interval: binance,
      onBar: bar => {
        if (!isShown() || feed.filling) return;
        const newest = chart.getDataList().at(-1).timestamp;
        // Binance itself can lack a bar, so one gap is filled once.
        if (bar.timestamp > math.periodEnd(period, newest) && filledFrom !== newest) {
          fill();
          return;
        }
        pushBar(bar);
        if (trade !== null) growBar(trade);
      },
      onTrade: price => {
        trade = price;
        // Trades can come a hundred times a second. The page draws the last one five times.
        if (!due) setTimeout(follow, 200);
        due = true;
      },
      onDay: now => {
        if (!isShown()) return;
        feed.binance = { ...now, price: trade ?? now.price };
        showPrice();
      },
      onReturn: () => { if (isShown()) fill(); }
    });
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
    const choosePeriod = async period => {
      if (state.period === period) return;
      state.period = period;
      saveSettings();
      await show();
    };
    element("chart-ranges").replaceChildren(...Object.entries(RANGES).map(([range, [period, count]]) =>
      button(range, { range }, async () => {
        await choosePeriod(period);
        if (state.period === period) showRange(count);
      })));
    element("chart-periods").replaceChildren(...Object.keys(PERIODS).map(period => {
      const item = button(PERIODS[period].name ?? period, { period }, () => choosePeriod(period));
      item.setAttribute("aria-label", PERIODS[period].label);
      return item;
    }));
    element("chart-indicators").replaceChildren(...Object.entries(INDICATORS).map(([name, item]) => {
      const box = document.createElement("input");
      box.type = "checkbox";
      box.dataset.indicator = name;
      box.addEventListener("change", () => {
        if (!state.shown.delete(name)) state.shown.add(name);
        saveSettings();
        showIndicators();
        showButtons();
      });
      return homeNode("div", "", homeNode("label", "", box, item.label), ...(item.numbers ?? []).map((_, place) => {
        const input = document.createElement("input");
        Object.assign(input, { type: "number", min: "1", max: "400", step: name === "boll" && place === 1 ? "0.1" : "1", value: state.numbers[name][place], required: true });
        input.setAttribute("aria-label", `${item.label} ${item.names?.[place] ?? `第 ${place + 1} 個數字`}`);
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
      }));
    }));
    element("chart-exchange").addEventListener("change", event => {
      state.source = event.target.value;
      saveSettings();
      show();
    });
    const types = element("chart-type");
    types.replaceChildren(...Object.entries(CANDLES).map(([type, label]) => new Option(label, type, false, type === state.candles)));
    types.addEventListener("change", () => {
      state.candles = types.value;
      saveSettings();
      chart.setStyles(chartStyles());
    });
    element("line-bar").replaceChildren(
      ...Object.entries(LINE_COLOURS).map(([value, label]) => {
        const item = button(homeNode("i"), { change: "color", value }, () => changeLine({ color: value }));
        item.setAttribute("aria-label", label);
        item.title = label;
        item.style.setProperty("--swatch", `var(--draw-${value})`);
        return item;
      }),
      ...Object.entries(LINE_SIZES).map(([value, label]) => button(label, { change: "size", value }, () => changeLine({ size: Number(value) }))),
      button("虛線", { change: "dashed" }, () => changeLine({ dashed: !selectedLine().extendData.dashed })),
      button("刪除", {}, removeSelected));
    element("chart-coins").replaceChildren(...index.coins.map(({ id }) => {
      const option = document.createElement("option");
      option.value = id;
      return option;
    }));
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
    element("chart-clear").addEventListener("click", clearLines);
    element("chart-undo").addEventListener("click", () => goBack(-1));
    element("chart-redo").addEventListener("click", () => goBack(1));
    element("chart-side-toggle").addEventListener("click", () => {
      state.side = !state.side;
      saveSettings();
      showButtons();
      followPrices();
    });
    for (const tab of document.querySelectorAll("#chart-side-tabs button")) {
      tab.addEventListener("click", () => {
        state.tab = tab.dataset.side;
        saveSettings();
        showButtons();
        followPrices();
      });
    }
    element("chart-picture").addEventListener("click", () => {
      const link = document.createElement("a");
      link.download = `${state.coin.id}-${state.period}.png`;
      link.href = chart.getConvertPictureUrl(true, "png", colour("--card"));
      link.click();
    });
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
    const closeMenus = keep => {
      for (const menu of document.querySelectorAll(".chart-menu[open]")) if (!menu.contains(keep)) menu.open = false;
    };
    document.addEventListener("pointerdown", event => closeMenus(event.target));
    document.addEventListener("keydown", event => {
      if (!shown() || event.target.closest("input, select")) return;
      const tool = Object.keys(TOOLS).find(name => TOOLS[name].key === event.code);
      const command = event.ctrlKey || event.metaKey;
      const letter = event.key.toLowerCase();
      if (event.key === "Escape") {
        closeMenus();
        stopDrawing();
        selected = null;
        showButtons();
      } else if (event.key === "Delete" || event.key === "Backspace") {
        removeSelected();
      } else if (command && !event.altKey && (letter === "z" || letter === "y")) {
        event.preventDefault();
        goBack(letter === "y" || event.shiftKey ? 1 : -1);
      } else if (event.altKey && !command && tool) {
        event.preventDefault();
        startDrawing(tool);
      } else if (!command && !event.altKey && /^[a-z]$/.test(letter)) {
        // The letter goes into the field that takes the focus here.
        coin.value = "";
        coin.focus();
      }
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

  // The room that the header above and the bar below leave for the chart.
  function fitScreen() {
    if (!shown() || document.fullscreenElement) return;
    const top = element("chart-panel").getBoundingClientRect().top + window.scrollY;
    const bar = document.querySelector(".status-bar")?.offsetHeight ?? 0;
    element("view-chart").style.setProperty("--chart-chrome", `${Math.round(top + bar)}px`);
  }

  async function start() {
    await Promise.all([loadCoinPlans(), loadLibrary()]);
    index = planView.index;
    if (!index?.coins.length) throw new Error("coin list");
    registerParts(globalThis.klinecharts);
    buildControls();
    element("chart-body").hidden = false;
    chart = globalThis.klinecharts.init("chart-canvas", {
      locale: "zh-TW", timezone: "Asia/Taipei", styles: chartStyles(), decimalFold: { threshold: 99 },
      // A year of daily bars has to fit on a phone.
      layout: { barSpaceLimit: { min: 0.5 } }
    });
    showScale();
    showIndicators();
    letPageScroll(element("chart-canvas"));
    new ResizeObserver(() => chart.resize()).observe(element("chart-canvas"));
    new MutationObserver(() => {
      chart.setStyles(chartStyles());
      for (const { id, extendData } of chart.getOverlays({ groupId: DRAWN })) chart.overrideOverlay({ id, styles: lineStyles(extendData) });
    })
      .observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
    // The other pages need the live connection for their own coins.
    new MutationObserver(() => {
      followPrices();
      if (!shown()) globalThis.QookeyBinanceSpot.stop();
    }).observe(element("view-chart"), { attributes: true, attributeFilter: ["class"] });
    window.addEventListener("resize", fitScreen);
    document.addEventListener("qookey-prices", showPrice);
    setInterval(() => { if (!document.hidden) showPrice(); }, 1000);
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
    fitScreen();
    if (viewFromLocation() !== "chart") return;
    const id = coinFromLocation();
    const coin = index.coins.find(item => item.id === id) ?? state.coin
      ?? index.coins.find(item => item.id === "BTC") ?? index.coins[0];
    showPageTime(`${homeTime(index.generatedAtMs)} 更新`, "chart");
    if (coin === state.coin && !again && feed.source !== "binance") return showPrice();
    state.coin = coin;
    if (again) day = { coin: null };
    await show();
  }

  globalThis.QookeyChart = Object.freeze({ open, get chart() { return chart; } });
})();
