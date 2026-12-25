// The daily brief of the overview and the red alert above it. Display only.
// Loaded before app.js, which supplies fetchJson, formatTradeTime and the safety checks.
//
// The cloud writes when each source was last updated. This page compares that with the clock,
// because a site that is no longer built cannot report its own silence.

const BRIEF_HOUR_MS = 60 * 60 * 1000;
// Name and the hours without an update after which something is wrong.
const BRIEF_SOURCES = {
  LEAGUE: ["分析師 PK", 6], SCORES: ["評分模型 PK", 30], FIXED: ["固定策略比較", 6],
  PLANS: ["行情和交易方案", 4], PAPER: ["模擬帳戶", 5], SMART: ["聰明錢動態", 6]
};
const BRIEF_SITE_HOURS = 4;
// A page that stays open reads the brief again, so that its own age is not taken for a fault.
const BRIEF_REREAD_MS = 20 * 60 * 1000;
const briefView = { brief: null, strategy: null, cloudRuns: null, readAtMs: 0 };

const briefIsSafe = brief => brief?.schema === "qookey-daily-brief-v0.1" && brief.authority === false
  && Array.isArray(brief.sources) && Array.isArray(brief.anomalies)
  && Object.values(brief.safetyBoundary || { missing: true }).every(value => value === false);

const briefDay = atMs => formatTradeTime(atMs).slice(0, 10);
const briefHours = atMs => Math.floor((Date.now() - atMs) / BRIEF_HOUR_MS);
const briefOld = (atMs, hours) => Date.now() - atMs > hours * BRIEF_HOUR_MS;
const briefStopped = atMs => `停止更新，資料停在 ${homeTime(atMs)}（${briefHours(atMs)} 小時前）。`;

function briefAnomaly({ kind, names, sinceMs }) {
  const who = names.slice(0, 3).map(name => `「${name}」`).join("") + (names.length > 3 ? `等 ${names.length} 個` : "");
  const since = `從 ${homeTime(sinceMs)} 起。`;
  if (kind === "RECALCULATED") {
    return `${who}的成績重算後，和當時存下的紀錄不同，從 ${homeTime(sinceMs).slice(0, 5)} 的紀錄起。查清楚前，名次先不要當真。`;
  }
  if (kind === "JUMP") return `${who ? `${who}的` : ""}資金一天變動超過 30%，可能算錯。${since}`;
  if (kind === "MONEY") return `${who ? `${who}的` : ""}資金和交易紀錄加總對不起來。${since}`;
  if (kind === "PRICE") return `${who}用的成交價和真實行情對不起來，可能算錯。${since}`;
  return `成績有異常。${since}`;
}

// What is broken now, as [where, what]. It is worked out again on every load, so a repaired
// fault leaves by itself.
function briefFaults({ brief, cloudRuns }) {
  if (!briefIsSafe(brief)) return [["檢查資料", "目前讀不到，無法確認有沒有停更。請重新整理。"]];
  if (brief.status !== "READY") return [];
  if (briefOld(brief.generatedAtMs, BRIEF_SITE_HOURS)) return [["整個網站", briefStopped(brief.generatedAtMs)]];
  const faults = [];
  for (const { id, state, updatedAtMs, endsAtMs } of brief.sources) {
    const [name, hours] = BRIEF_SOURCES[id] ?? [String(id), 24];
    if (state === "UNREADABLE") faults.push([name, "這次更新讀不到資料。"]);
    else if (state === "UNVERIFIED") faults.push([name, "紀錄沒有通過核對，先不要看數字。"]);
    else if (state === "READY" && !(endsAtMs <= Date.now()) && briefOld(updatedAtMs, hours)) {
      faults.push([name, briefStopped(updatedAtMs)]);
    }
  }
  for (const anomaly of brief.anomalies) {
    faults.push([(BRIEF_SOURCES[anomaly.source] ?? [String(anomaly.source)])[0], briefAnomaly(anomaly)]);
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

function renderBriefAlert(faults) {
  const alert = document.getElementById("brief-alert");
  alert.hidden = !faults.length;
  const rows = faults.map(([where, what]) => homeNode("li", "", homeNode("strong", "", where), homeNode("span", "", what)));
  // The same text is left alone, so that a screen reader does not read it again.
  const list = homeNode("ul", "", ...rows);
  if (alert.querySelector("ul")?.textContent === list.textContent) return;
  alert.replaceChildren(...(faults.length ? [homeNode("h2", "", `有 ${faults.length} 個地方出問題`), list] : []));
}

const briefChange = value => homeNode("span", `change ${value < 0 ? "fall" : value > 0 ? "rise" : ""}`,
  paperPercent(value, { signed: true }));
const briefRow = (title, detail, end) => homeNode("li", "",
  homeNode("span", "smart-what", homeNode("strong", "", title), homeNode("small", "", detail)), end);

function renderBriefRanking(brief) {
  const list = document.getElementById("brief-ranking");
  const note = document.getElementById("brief-ranking-note");
  const league = briefIsSafe(brief) ? brief.league : null;
  note.textContent = "";
  if (!league) {
    list.replaceChildren(homeNode("li", "", brief?.status === "NOT_BUILT" ? "這個版本還沒有帶入排名。" : "暫時讀不到排名。"));
    return;
  }
  list.replaceChildren(...league.best.map((row, index) => {
    const day = row.dayPct === null ? "還沒有滿一天" : `前一天 ${paperPercent(row.dayPct, { signed: true })}`;
    const link = homeNode("a", "", ...briefRow(`第 ${index + 1} 名　${TRADER_PEOPLE[row.id]?.[0] ?? row.name}`,
      `${row.name}　${day}`, briefChange(row.returnPct)).childNodes);
    link.href = `#traders/${encodeURIComponent(row.id)}`;
    return homeNode("li", "", link);
  }));
  note.textContent = `從 ${homeTime(league.startMs).slice(0, 5)} 開始累計，一天從早上 8 點算。${league.analysts} 位中有 ${league.aboveControl} 位贏過「平均分給所有人」（${
    paperPercent(league.controlReturnPct, { signed: true })}）。最後一名是${league.last.name}，${paperPercent(league.last.returnPct, { signed: true })}。`
    + (league.tooFewTrades ? `${league.tooFewTrades} 位平倉未滿 ${league.minimumClosedTrades} 筆，名次只是暫定。` : "");
}

// The tests of yesterday and today, by the day of Taipei. Without any, the newest one.
function briefTests(records) {
  const [today, yesterday] = [0, 24].map(hours => briefDay(Date.now() - hours * BRIEF_HOUR_MS).replaceAll("/", "-"));
  const tested = records.filter(record => record.research.evaluatedOn)
    .sort((left, right) => (left.research.evaluatedOn < right.research.evaluatedOn ? -1 : 1));
  return {
    yesterday: tested.filter(record => record.research.evaluatedOn === yesterday),
    today: tested.filter(record => record.research.evaluatedOn === today),
    newest: tested.at(-1)
  };
}

function renderBriefTests(tests) {
  const list = document.getElementById("brief-tests");
  if (!tests) {
    list.replaceChildren(homeNode("li", "", "暫時讀不到測試紀錄。"));
    return;
  }
  const row = (day, { name, research }) =>
    briefRow(name, `${day}：${research.reason}`, homeBadge(QUALIFICATION_STATES[research.state]));
  const rows = [...tests.yesterday.map(record => row("昨天", record)), ...tests.today.map(record => row("今天", record))];
  if (!tests.yesterday.length) rows.unshift(homeNode("li", "", "昨天沒有新的測試結果。"));
  if (rows.length === 1 && tests.newest && !tests.yesterday.length) {
    rows.push(row(`最近一次 ${tests.newest.research.evaluatedOn.slice(5).replace("-", "/")}`, tests.newest));
  }
  list.replaceChildren(...rows);
}

function briefQualified(qualification) {
  const names = qualification.records.filter(record => record.latest && record.research.state === "RESEARCH_QUALIFIED")
    .map(record => record.name);
  const admitted = qualification.summary.paperAdmittedCount;
  return (names.length ? `通過歷史驗證的有 ${names.length} 個：${names.join("、")}。`
    : `${qualification.summary.strategyCount} 個策略中，還沒有一個合格。`)
    + (admitted ? `已有 ${admitted} 個進入模擬帳戶。` : "");
}

function renderBriefSystem({ brief, cloudRuns }, faults) {
  const rows = faults.map(([where, what]) => briefRow(where, what, homeBadge(["異常", "danger"])));
  if (briefIsSafe(brief) && brief.status === "READY") {
    const faulty = new Set(faults.map(([where]) => where));
    const nameOf = ({ id }) => (BRIEF_SOURCES[id] ?? [String(id)])[0];
    const waiting = brief.sources.filter(({ state }) => state === "MISSING").map(nameOf);
    const good = brief.sources.filter(({ state }) => state === "READY").map(nameOf).filter(name => !faulty.has(name));
    if (waiting.length) rows.push(briefRow(waiting.join("、"), "第一次資料還在準備。", homeBadge(["等待", "neutral"])));
    if (good.length && !faulty.has("整個網站")) {
      rows.push(briefRow(`${good.length} 項資料有準時更新`, good.join("、"), homeBadge(["正常", "pass"])));
    }
  }
  if (cloudRunReportIsSafe(cloudRuns)) {
    const jobs = cloudRuns.items.filter(item => item.freshnessState !== "EXPIRED_WINDOW");
    const care = jobs.filter(homeNeedsCare);
    rows.push(briefRow("雲端排程", care.length
      ? care.map(item => `${homeJobName(item)}：${homeJobStatus(item)[0]}`).join("、") : `${jobs.length} 項都正常`,
    homeBadge(care.length ? [`${care.length} 項注意`, "pending"] : ["正常", "pass"])));
  } else rows.push(briefRow("雲端排程", "暫時無法核對。", homeBadge(["未知", "pending"])));
  document.getElementById("brief-system").replaceChildren(...rows);
}

function renderDailyBrief() {
  const { brief, strategy } = briefView;
  const faults = briefFaults(briefView);
  const ready = briefIsSafe(brief) && brief.status === "READY";
  const qualification = qualificationIsSafe(strategy?.qualification) ? strategy.qualification : null;
  const tests = qualification && briefTests(qualification.records);
  renderBriefAlert(faults);
  renderBriefRanking(brief);
  renderBriefTests(tests);
  renderBriefSystem(briefView, faults);
  document.getElementById("brief-time").textContent = ready ? `${homeTime(brief.generatedAtMs)} 更新` : "";
  const passed = tests?.yesterday.filter(record => record.research.state === "RESEARCH_QUALIFIED").length;
  document.getElementById("brief-lead").textContent = [
    !tests ? "暫時讀不到測試紀錄。" : !tests.yesterday.length ? "昨天沒有新的測試結果。"
      : `昨天測了 ${tests.yesterday.length} 個策略，${passed ? `${passed} 個合格` : "沒有一個合格"}。`,
    qualification ? briefQualified(qualification) : "",
    faults.length ? `有 ${faults.length} 個地方出問題。` : ready ? "資料都有更新，沒有發現異常。" : ""
  ].join("");
}

// Without arguments only the brief is read again. The other two are kept from the last load.
async function loadDailyBrief(strategy, cloudRuns) {
  briefView.readAtMs = Date.now();
  const read = async (file, name) => {
    try { return await file; }
    catch (error) {
      console.warn("Daily brief source unavailable", name, error);
      return null;
    }
  };
  const [brief, newStrategy, newRuns] = await Promise.all([
    read(fetchJson("./data/daily-brief.json"), "daily-brief"), read(strategy, "strategy"), read(cloudRuns, "cloud-runs")]);
  Object.assign(briefView, { brief }, strategy && { strategy: newStrategy }, cloudRuns && { cloudRuns: newRuns });
  try { renderDailyBrief(); }
  catch (error) {
    console.warn("Daily brief rejected", error);
    briefView.brief = null;
    renderDailyBrief();
  }
}

function rereadDailyBrief() {
  if (document.visibilityState === "visible" && briefView.readAtMs
      && Date.now() - briefView.readAtMs > BRIEF_REREAD_MS) loadDailyBrief();
}
setInterval(rereadDailyBrief, 60_000);
document.addEventListener("visibilitychange", rereadDailyBrief);
// The first line already sums up the tests and the state, so a phone starts with both lists folded.
if (matchMedia("(max-width: 560px)").matches) {
  for (const fold of document.querySelectorAll(".brief-fold")) fold.open = false;
}
