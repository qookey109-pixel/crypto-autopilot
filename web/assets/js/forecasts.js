// The forecast page: how two outside models did against "the price stays the same".
// Research display only. Nothing here reaches the simulated account.

const FORECAST_SCHEMA = "qookey-forecast-trial-projection-v0.1";

function forecastPercent(value, { signed = false } = {}) {
  if (!Number.isFinite(value)) return "—";
  const sign = value < 0 ? "−" : signed && value > 0 ? "+" : "";
  return `${sign}${Math.abs(value).toFixed(1)}%`;
}

const forecastPrice = value => value.toLocaleString("en-US", {
  maximumFractionDigits: Math.max(0, 5 - Math.ceil(Math.log10(value)))
});

function forecastSafe(data) {
  return data?.schema === FORECAST_SCHEMA && data.authority === false
    && data.mode === "RESEARCH_DISPLAY_ONLY"
    && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);
}

function forecastSummary(data) {
  const passed = data.models.flatMap(model => model.horizons
    .filter(row => row.passed || row.rangePassed)
    .map(row => `${model.name} 的 ${row.hours} 小時${row.passed ? "價格" : "區間"}預測`));
  return passed.length
    ? `${passed.join("、")}通過這次測試。下一步是用新資料觀察，還不能用來交易。`
    : "兩個模型都沒有穩定贏過「假設價格不變」，所以不會用在交易上。";
}

function renderForecastTable(data) {
  document.getElementById("forecast-table").innerHTML = data.models.flatMap(model =>
    model.horizons.map(row => `<tr>
      <th scope="row">${escapeHtml(model.name)}</th><td>${row.hours} 小時</td>
      <td>${forecastPercent(row.errorVsUnchangedPct, { signed: true })}</td>
      <td>${row.passed ? "通過" : "未通過"}</td>
      <td>${row.coveragePct === null ? "不提供" : forecastPercent(row.coveragePct)}</td>
      <td>${row.rangePassed === null ? "—" : row.rangePassed ? "通過" : "未通過"}</td>
      <td>${forecastPercent(row.failedPct)}</td></tr>`)).join("");
}

function renderForecastCharts(data) {
  const root = document.getElementById("forecast-charts");
  root.replaceChildren();
  for (const chart of data.charts) {
    const name = chart.symbol.replace(/USDT$/, "");
    const points = [
      ...chart.history.map(([atMs, value]) => ({ atMs, value })),
      ...chart.forecast.map(([atMs, value, middle, low, high]) => ({
        atMs, value, reference: middle, band: [low, high]
      }))
    ];
    const time = value => formatTradeTime(value).slice(5);
    appendLineChart(root, `${name}　${chart.model}`, {
      points,
      label: `${name} 實際價格與 ${chart.model} 的 ${chart.forecast.length} 小時預測，從 ${formatTrustedTime(chart.forecastStartMs)} 開始預測。可用左右方向鍵查看各小時。`,
      describe: point => [`實際 US$${forecastPrice(point.value)}`, point.band
        ? `${time(point.atMs)}　預測 ${forecastPrice(point.reference)}，區間 ${forecastPrice(point.band[0])} 到 ${forecastPrice(point.band[1])}`
        : `${time(point.atMs)}　預測開始前`],
      axisTime: time,
      note: `${time(chart.forecastStartMs)} 開始預測。平均誤差 ${chart.forecastErrorPct.toFixed(2)}%，假設價格不變是 ${chart.unchangedErrorPct.toFixed(2)}%。`
    });
  }
}

function renderForecasts(data) {
  const status = document.getElementById("forecast-status");
  const ready = forecastSafe(data) && data.status === "READY";
  document.querySelectorAll("[data-forecast-result]").forEach(part => { part.hidden = !ready; });
  document.getElementById("forecast-sample").hidden = !(ready && data.synthetic);
  if (!ready) {
    status.textContent = forecastSafe(data) && data.status === "WAITING_RESULT"
      ? "真實價格的比較還沒有結果，完成後會顯示在這裡。"
      : "目前讀不到可以核對的預測結果。";
    return;
  }
  status.textContent = forecastSummary(data);
  renderForecastTable(data);
  renderForecastCharts(data);
  const source = document.getElementById("forecast-source");
  source.textContent = `${data.symbols.map(symbol => symbol.replace(/USDT$/, "")).join("、")}，每個模型 ${data.forecastsPerModel} 次預測，${formatTradeTime(data.firstForecastMs).slice(0, 10)} 到 ${formatTradeTime(data.lastPriceMs).slice(0, 10)}。資料來源：${data.provider}。`;
  if (/^https:\/\/github\.com\/qookey109-pixel\/crypto-autopilot\/actions\/runs\/\d+$/.test(data.runUrl)) {
    const link = document.createElement("a");
    link.href = data.runUrl;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "查看執行紀錄 ↗";
    source.append(link);
  }
}

async function loadForecasts() {
  try {
    renderForecasts(await fetchJson("./data/forecasts.json"));
  } catch (error) {
    console.warn("Forecast projection unavailable", error);
    renderForecasts(null);
  }
}
