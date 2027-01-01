// The red alert at the top of the overview. Display only.
// Loaded before app.js, which supplies fetchJson, formatTradeTime and the safety checks.
//
// The cloud writes when each source was last updated. This page compares that with the clock,
// because a site that is no longer built cannot report its own silence.

const SITE_CHECK_HOUR_MS = 60 * 60 * 1000;
// Name and the hours without an update after which something is wrong.
const SITE_CHECK_SOURCES = {
  SEVEN: ["分析師 PK", 6], LEAGUE: ["先前的分析師", 6], FIXED: ["固定策略比較", 6],
  PLANS: ["行情和交易方案", 4], PAPER: ["模擬帳戶", 5], SMART: ["聰明錢動態", 6]
};
const SITE_CHECK_BUILD_HOURS = 4;
// A page that stays open reads the check again, so that its own age is not taken for a fault.
const SITE_CHECK_REREAD_MS = 20 * 60 * 1000;
const siteView = { check: null, cloudRuns: null, readAtMs: 0 };

const siteIsSafe = check => check?.schema === "qookey-site-check-v0.1" && check.authority === false
  && Array.isArray(check.sources) && Array.isArray(check.anomalies)
  && Object.values(check.safetyBoundary || { missing: true }).every(value => value === false);

const siteHours = atMs => Math.floor((Date.now() - atMs) / SITE_CHECK_HOUR_MS);
const siteOld = (atMs, hours) => Date.now() - atMs > hours * SITE_CHECK_HOUR_MS;
const siteStopped = atMs => `停止更新，資料停在 ${homeTime(atMs)}（${siteHours(atMs)} 小時前）。`;

function siteAnomaly({ kind, names, sinceMs }) {
  const who = names.slice(0, 3).map(name => `「${name}」`).join("") + (names.length > 3 ? `等 ${names.length} 個` : "");
  const since = `從 ${homeTime(sinceMs)} 起。`;
  if (kind === "RECALCULATED") {
    return `${who}的成績重算後，和當時存下的紀錄不同，從 ${homeTime(sinceMs).slice(0, 5)} 的紀錄起。查清楚前，名次先不要當真。`;
  }
  if (kind === "JUMP") return `${who ? `${who}的` : ""}資金一天變動超過 30%，可能算錯。${since}`;
  if (kind === "MONEY") return `${who ? `${who}的` : ""}資金和交易紀錄加總對不起來。${since}`;
  if (kind === "PRICE") return `${who}用的成交價和真實行情對不起來，可能算錯。${since}`;
  if (kind === "FAILED") return `${who}這次沒有算成功，其他人不受影響。${since}`;
  return `成績有異常。${since}`;
}

// What is broken now, as [where, what]. It is worked out again on every load, so a repaired
// fault leaves by itself.
function siteFaults({ check, cloudRuns }) {
  if (!siteIsSafe(check)) return [["檢查資料", "目前讀不到，無法確認有沒有停更。請重新整理。"]];
  if (check.status !== "READY") return [];
  if (siteOld(check.generatedAtMs, SITE_CHECK_BUILD_HOURS)) return [["整個網站", siteStopped(check.generatedAtMs)]];
  const faults = [];
  for (const { id, state, updatedAtMs, endsAtMs } of check.sources) {
    const [name, hours] = SITE_CHECK_SOURCES[id] ?? [String(id), 24];
    if (state === "UNREADABLE") faults.push([name, "這次更新讀不到資料。"]);
    else if (state === "UNVERIFIED") faults.push([name, "紀錄沒有通過核對，先不要看數字。"]);
    else if (state === "READY" && !(endsAtMs <= Date.now()) && siteOld(updatedAtMs, hours)) {
      faults.push([name, siteStopped(updatedAtMs)]);
    }
  }
  for (const anomaly of check.anomalies) {
    faults.push([(SITE_CHECK_SOURCES[anomaly.source] ?? [String(anomaly.source)])[0], siteAnomaly(anomaly)]);
  }
  if (cloudRunReportIsSafe(cloudRuns)) {
    for (const item of cloudRuns.items) {
      const { count = 0, sinceUtc, laterManualSuccessUtc, foundTroubleElsewhere } = item.failureStreak ?? {};
      if (item.freshnessState === "EXPIRED_WINDOW" || count < HOME_ALERT_STREAK
          || laterManualSuccessUtc || foundTroubleElsewhere) continue;
      faults.push([homeJobName(item), `排程連續失敗 ${count} 次，從 ${homeTime(sinceUtc)} 起。`]);
    }
  }
  return faults;
}

function renderSiteAlert(faults) {
  const alert = document.getElementById("site-alert");
  alert.hidden = !faults.length;
  const rows = faults.map(([where, what]) => homeNode("li", "", homeNode("strong", "", where), homeNode("span", "", what)));
  // The same text is left alone, so that a screen reader does not read it again.
  const list = homeNode("ul", "", ...rows);
  if (alert.querySelector("ul")?.textContent === list.textContent) return;
  alert.replaceChildren(...(faults.length ? [homeNode("h2", "", `有 ${faults.length} 個地方出問題`), list] : []));
}

// Without an argument only the check is read again. The jobs are kept from the last load.
async function loadSiteCheck(cloudRuns) {
  siteView.readAtMs = Date.now();
  const read = async (file, name) => {
    try { return await file; }
    catch (error) {
      console.warn("Site check source unavailable", name, error);
      return null;
    }
  };
  const [check, newRuns] = await Promise.all([
    read(fetchJson("./data/site-check.json"), "site-check"), read(cloudRuns, "cloud-runs")]);
  Object.assign(siteView, { check }, cloudRuns && { cloudRuns: newRuns });
  try { renderSiteAlert(siteFaults(siteView)); }
  catch (error) {
    console.warn("Site check rejected", error);
    siteView.check = null;
    renderSiteAlert(siteFaults(siteView));
  }
}

function rereadSiteCheck() {
  if (document.visibilityState === "visible" && siteView.readAtMs
      && Date.now() - siteView.readAtMs > SITE_CHECK_REREAD_MS) loadSiteCheck();
}
setInterval(rereadSiteCheck, 60_000);
document.addEventListener("visibilitychange", rereadSiteCheck);
