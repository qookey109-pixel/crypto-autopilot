// The overview: what is running now and how it is going. Loaded before app.js,
// which supplies the time formats, QUALIFICATION_STATES and the safety checks.

const HOME_JOBS = {
  "github-paper-continuous-v0-1.yml": ["模擬帳戶決策", "每 2 小時", "讀公開行情，決定要不要交易，並把理由寫進帳本。"],
  "coin-plans-v0-1.yml": ["交易方案更新", "每小時", "讀 Pionex 公開行情，更新每個幣種的價格和交易方案。"],
  "research-automation-health-v0-2.yml": ["排程健康檢查", "每 2 小時", "檢查其他排程有沒有準時完成。"],
  "prospective-shadow-collection-v0-1.yml": ["研究行情收集", "每 4 小時", "保存公開行情，之後用來驗證策略。"],
  "research-signal-layer-v0-2.yml": ["研究訊號", "每日", "收集研究用的市場訊號，不會觸發交易。"],
  "research-signal-quality-v0-1.yml": ["訊號品質檢查", "每日", "檢查研究訊號的來源是否完整。"],
  "resource-hub-supply-chain-v0-2.yml": ["資源庫更新檢查", "每日", "看共用資源庫有沒有新內容，不會自動安裝。"],
  "dashboard-github-pages.yml": ["網站更新", "每日", "把最新紀錄發布到這個網站。"],
  "binance-usdm-detailed-training-v0-1.yml": ["模型訓練檢查", "每週", "看訓練資料有沒有變化，沒有變化就不重新訓練。"]
};
const HOME_RUN_STATES = {
  WORKFLOW_SUCCESS: ["成功", "ok"],
  WORKFLOW_FAILED: ["失敗", "bad"],
  TIMED_OUT: ["逾時", "bad"],
  RUNNING: ["執行中", "active"],
  CANCELLED: ["已取消", "idle"],
  SKIPPED: ["已略過", "idle"]
};
// One failure can be chance. From two in a row the overview shows a warning.
const HOME_ALERT_STREAK = 2;
const HOME_LATE = "比預期晚";
const HOME_ALERT_NOTES = {
  "research-automation-health-v0-2.yml": "它負責監看其他排程，有任何一項異常就會回報失敗。"
};
const HOME_TONE_ORDER = ["ok", "active", "idle", "bad"];
const HOME_TONE_BADGES = { ok: "pass", bad: "danger", active: "neutral", idle: "neutral" };
const HOME_STRATEGY_TONES = {
  RESEARCH_QUALIFIED: "ok",
  IN_RESEARCH: "active",
  PENDING_VERIFICATION: "idle",
  REJECTED: "bad"
};

// Month, day and Taipei time. The year is dropped because these runs are recent.
const homeTime = value => formatTradeTime(value).replace(/^\d{4}\//, "");
const homeRunState = state => (Object.hasOwn(HOME_RUN_STATES, state) ? HOME_RUN_STATES[state] : ["無法核對", "idle"]);

// The time beside the page name. Each section of the menu shows the time of its own records.
const PAGE_TIMES = {};
let pageGroup = "overview";
function showPageTime(text, ...groups) {
  for (const group of groups) PAGE_TIMES[group] = text;
  document.getElementById("page-time").textContent = PAGE_TIMES[pageGroup] ?? "讀取中";
}

function homeNode(name, className, ...children) {
  const element = document.createElement(name);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

// Cells run from oldest to newest. Each holds a label for its tooltip.
function renderRunStrip(root, cells, summary) {
  root.setAttribute("role", "img");
  root.setAttribute("aria-label", summary);
  root.replaceChildren(...cells.map(({ tone, label }) => {
    const cell = homeNode("i", `run-cell ${tone}`);
    cell.title = label;
    return cell;
  }));
}

// A list on the left and the chosen entry on the right, as on the trading plans page.
// Entries are [key, value]. The choice survives a refresh.
function renderPicker(list, detail, entries, row, show) {
  const rows = entries.map(([, entry]) => {
    const button = homeNode("button", "plan-row picker-row", ...row(entry));
    button.type = "button";
    return button;
  });
  const choose = chosen => {
    list.dataset.chosen = entries[chosen][0];
    rows.forEach((button, index) => button.setAttribute("aria-pressed", String(index === chosen)));
    detail.replaceChildren(...show(entries[chosen][1]));
  };
  rows.forEach((button, index) => button.addEventListener("click", () => {
    choose(index);
    if (detail.getBoundingClientRect().top > window.innerHeight * 0.6) detail.scrollIntoView({ block: "start" });
  }));
  list.replaceChildren(...rows.map(button => homeNode("li", "", button)));
  if (entries.length) choose(Math.max(0, entries.findIndex(([key]) => key === list.dataset.chosen)));
}

const pickerFacts = facts => homeNode("dl", "plan-facts", ...facts.map(([label, ...value]) =>
  homeNode("div", "", homeNode("dt", "", label), homeNode("dd", "", ...value))));

function homeLink(text, url) {
  const link = homeNode("a", "", text);
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function renderRunLegend(root, entries) {
  const seen = new Map(entries.map(([label, tone]) => [label, tone]).sort(([, left], [, right]) =>
    HOME_TONE_ORDER.indexOf(left) - HOME_TONE_ORDER.indexOf(right)));
  root.replaceChildren(...[...seen].map(([label, tone]) =>
    homeNode("span", "", homeNode("i", `run-cell ${tone}`), label)));
}

function homeJobStatus(item) {
  const latest = item.latestAutomaticRun?.state;
  const streak = item.failureStreak?.count ?? 0;
  if (streak >= HOME_ALERT_STREAK) return [`連續失敗 ${streak} 次`, "danger"];
  if (streak) return ["上次失敗", "danger"];
  if (item.freshnessState === "WAITING_FIRST_SCHEDULE") return ["等待第一次排程", "neutral"];
  if (["STALE", "STALLED", "NO_AUTOMATIC_RUN"].includes(item.freshnessState)) return [HOME_LATE, "pending"];
  if (item.freshnessState === "FRESH" && latest === "WORKFLOW_SUCCESS") return ["正常", "pass"];
  const [label, tone] = homeRunState(latest);
  return [label, HOME_TONE_BADGES[tone]];
}

const HOME_RUN_URL = /^https:\/\/github\.com\/qookey109-pixel\/crypto-autopilot\/actions\/runs\/\d+$/;
const homeJobName = item => HOME_JOBS[item.workflow]?.[0] ?? String(item.title);

// The red bar on top: every job whose last runs all failed, and since when.
function renderHomeAlert(jobs) {
  const failing = jobs.filter(item => (item.failureStreak?.count ?? 0) >= HOME_ALERT_STREAK);
  const day = value => homeTime(value).slice(0, 5);
  document.getElementById("home-alert").hidden = !failing.length;
  document.getElementById("home-alert-title").textContent = `${failing.length} 項雲端排程連續失敗`;
  document.getElementById("home-alert-list").replaceChildren(...failing.map(item => {
    const { count, sinceUtc, mayBeLonger } = item.failureStreak;
    return homeNode("li", "", homeNode("strong", "", homeJobName(item)),
      `：${mayBeLonger ? "至少" : ""}連續 ${count} 次，從 ${day(sinceUtc)} 起。`, homeAlertNote(item));
  }));
}

const homeAlertNote = ({ workflow, failureStreak }) => `${HOME_ALERT_NOTES[workflow] ?? ""}${
  failureStreak?.laterManualSuccessUtc
    ? `${homeTime(failureStreak.laterManualSuccessUtc).slice(0, 5)} 手動執行已經成功，等下一次排程確認。` : ""}`;

function homeRunStrip(item) {
  const runs = (item.recentAutomaticRuns || []).slice().reverse();
  const strip = homeNode("span", "run-strip");
  const succeeded = runs.filter(run => run.state === "WORKFLOW_SUCCESS").length;
  renderRunStrip(strip, runs.map(run => {
    const [text, tone] = homeRunState(run.state);
    return { tone, label: `${homeTime(run.startedAtUtc)}　${text}` };
  }), runs.length ? `最近 ${runs.length} 次執行，${succeeded} 次成功` : "還沒有自動執行紀錄");
  return strip;
}

const homeBadge = ([label, className]) => homeNode("span", `badge ${className}`, label);

// The system page: one job at a time in plain words, the ones that need attention first.
function renderSystemJobs(jobs) {
  const order = ["danger", "pending", "neutral", "pass"];
  const urgency = item => order.indexOf(homeJobStatus(item)[1]);
  renderPicker(document.getElementById("system-jobs"), document.getElementById("system-job"),
    jobs.slice().sort((left, right) => urgency(left) - urgency(right)).map(item => [item.workflow, item]),
    item => [homeNode("strong", "", homeJobName(item)), homeBadge(homeJobStatus(item))],
    item => {
      const [, cadence, purpose] = HOME_JOBS[item.workflow] ?? [];
      const latest = item.latestAutomaticRun || {};
      const runs = item.recentAutomaticRuns || [];
      const { count = 0, sinceUtc, mayBeLonger } = item.failureStreak ?? {};
      const note = homeAlertNote(item);
      return [
        homeNode("div", "plan-detail-header", homeNode("h3", "", homeJobName(item)), homeBadge(homeJobStatus(item))),
        ...(purpose ? [homeNode("p", "", purpose)] : []),
        ...(count >= HOME_ALERT_STREAK && note ? [homeNode("p", "plan-alert", note)] : []),
        pickerFacts([
          ...(cadence ? [["多久一次", cadence]] : []),
          ["最近一次", latest.evidenceTimeUtc
            ? `${homeTime(latest.evidenceTimeUtc)}　${homeRunState(latest.state)[0]}` : "還沒有執行紀錄"],
          ...(count ? [["連續失敗", `${mayBeLonger ? "至少 " : ""}${count} 次，從 ${homeTime(sinceUtc)} 起`]] : [])
        ]),
        homeNode("h4", "", runs.length
          ? `最近 ${runs.length} 次，成功 ${runs.filter(run => run.state === "WORKFLOW_SUCCESS").length} 次`
          : "還沒有自動執行紀錄"),
        homeRunStrip(item),
        homeNode("p", "panel-intro", "最右邊是最新一次。成功只代表工作跑完，不代表策略有效。",
          ...(HOME_RUN_URL.test(latest.sourceUrl) ? [homeLink("在 GitHub 查看最近一次 ↗", latest.sourceUrl)] : []))
      ];
    });
}

function renderHomeJobs(report) {
  const status = document.getElementById("home-status");
  const list = document.getElementById("home-jobs");
  const research = document.getElementById("home-research-runs");
  const legend = document.getElementById("home-jobs-legend");
  const summary = document.getElementById("home-jobs-summary");
  const value = document.getElementById("home-system-value");
  legend.replaceChildren();
  if (!cloudRunReportIsSafe(report)) {
    status.textContent = "雲端執行紀錄暫時無法核對。";
    value.textContent = "—";
    document.getElementById("bar-jobs").textContent = "—";
    showPageTime("無法核對", "overview", "strategy", "system");
    summary.textContent = "無法核對";
    renderHomeAlert([]);
    list.replaceChildren(homeNode("li", "", "暫時無法核對排程紀錄，請稍後重新整理。"));
    document.getElementById("system-summary").textContent = "暫時無法核對雲端執行紀錄。";
    document.getElementById("system-jobs").replaceChildren();
    document.getElementById("system-job").replaceChildren(homeNode("p", "", "請稍後重新整理。"));
    research.replaceChildren(homeNode("li", "", "暫時無法核對研究執行紀錄。"));
    return;
  }

  const order = Object.keys(HOME_JOBS);
  const rank = item => (order.indexOf(item.workflow) + order.length + 1) % (order.length + 1);
  const jobs = report.items
    .filter(item => item.freshnessState !== "EXPIRED_WINDOW")
    .sort((left, right) => rank(left) - rank(right));
  renderHomeAlert(jobs);
  const shown = [];
  const counts = { danger: 0, pending: 0 };
  list.replaceChildren(...jobs.map(item => {
    const [name, cadence] = [homeJobName(item), HOME_JOBS[item.workflow]?.[1] ?? ""];
    const [label, className] = homeJobStatus(item);
    if (className === "danger" || label === HOME_LATE) counts[className] += 1;
    const strip = homeRunStrip(item);
    shown.push(...(item.recentAutomaticRuns || []).map(run => homeRunState(run.state)));
    const latest = item.latestAutomaticRun?.evidenceTimeUtc;
    return homeNode("li", "",
      homeNode("span", "job-name", homeNode("strong", "", name),
        homeNode("small", "", [cadence, latest ? `最近 ${homeTime(latest)}` : ""].filter(Boolean).join("，"))),
      strip,
      homeNode("span", `badge ${className}`, label));
  }));
  renderRunLegend(legend, shown);

  const old = Date.now() - Date.parse(report.observedAtUtc) > 30 * 60 * 60 * 1000;
  const troubles = [counts.danger ? `${counts.danger} 項失敗` : "", counts.pending ? `${counts.pending} 項比預期晚` : ""]
    .filter(Boolean).join("，");
  const share = `${jobs.length - counts.danger - counts.pending} / ${jobs.length}`;
  document.getElementById("bar-jobs").textContent = `${share} 正常`;
  showPageTime(`${homeTime(report.observedAtUtc)} 更新`, "overview", "strategy", "system");
  value.replaceChildren(share,
    homeNode("small", "", "項排程正常"));
  summary.textContent = troubles || `${jobs.length} 項都正常`;
  status.textContent = `${troubles ? `${troubles}。` : "沒有失敗或延遲。"}${old ? "這是較舊的紀錄，" : ""}${
    homeTime(report.observedAtUtc)} 核對。`;
  document.getElementById("system-summary").textContent = `${jobs.length} 項排程，${
    jobs.length - counts.danger - counts.pending} 項正常。${status.textContent}`;
  renderSystemJobs(jobs);

  const runs = Array.isArray(report.researchRuns) ? report.researchRuns : [];
  research.replaceChildren(...runs.map(row => {
    const latest = row.latestRun || {};
    const [label, tone] = latest.state === "NO_RUN" ? ["尚未執行", "idle"] : homeRunState(latest.state);
    const detail = homeNode("small", "", latest.createdAtUtc ? `${homeTime(latest.createdAtUtc)} 開始` : "還沒有執行紀錄");
    if (HOME_RUN_URL.test(latest.sourceUrl)) detail.append("　", homeLink("執行紀錄 ↗", latest.sourceUrl));
    return homeNode("li", "", homeNode("span", "job-name", homeNode("strong", "", String(row.title)), detail),
      homeNode("span", `badge ${HOME_TONE_BADGES[tone]}`, tone === "ok" ? "已完成" : label));
  }));
  if (!runs.length) research.append(homeNode("li", "", "還沒有研究執行紀錄。"));
}

// One bar split by research state. Returns the states that hold a strategy, or null.
function renderStrategyShare(bar, qualification) {
  const states = Object.entries(qualification?.summary?.latestResearchCounts || {});
  bar.replaceChildren();
  bar.hidden = true;
  if (!qualificationIsSafe(qualification)
      || !states.every(([state, count]) => Object.hasOwn(HOME_STRATEGY_TONES, state) && Number.isInteger(count))
      || states.reduce((total, [, count]) => total + count, 0) !== qualification.summary.strategyCount) return null;
  const present = states.filter(([, count]) => count).sort(([, left], [, right]) => right - left)
    .map(([state, count]) => ({ label: QUALIFICATION_STATES[state][0], tone: HOME_STRATEGY_TONES[state], count }));
  const text = `${qualification.summary.strategyCount} 個策略：${
    present.map(({ label, count }) => `${count} ${label}`).join("、")}`;
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", text);
  bar.append(...present.map(({ label, tone, count }) => {
    const segment = homeNode("i", `run-cell ${tone}`);
    segment.style.flexGrow = count;
    segment.title = `${label} ${count}`;
    return segment;
  }));
  bar.hidden = false;
  return { present, text };
}

function renderHomeStrategy(strategy) {
  const counts = document.getElementById("home-strategy-counts");
  const note = document.getElementById("home-strategy-note");
  const summary = document.getElementById("home-strategy-summary");
  const share = renderStrategyShare(document.getElementById("home-strategy-bar"), strategy?.qualification);
  counts.replaceChildren();
  if (!share) {
    note.textContent = "暫時無法核對策略資格。";
    summary.textContent = "無法核對";
    return;
  }
  const { shadowPassedCount, paperAdmittedCount } = strategy.qualification.summary;
  counts.replaceChildren(...share.present.map(({ label, tone, count }) => homeNode("div", "",
    homeNode("dt", "", homeNode("i", `run-cell ${tone}`), label), homeNode("dd", "", String(count)))));
  summary.textContent = share.text;
  note.textContent = `另計：影子觀察（Shadow）通過 ${shadowPassedCount} 個，獲准進入模擬帳戶 ${paperAdmittedCount} 個。${
    paperAdmittedCount ? "" : "沒有獲准的策略時，帳戶只記錄決策，不交易。"}`;
}

// A phone starts with the one-line summaries. A tap opens a section.
if (window.matchMedia("(max-width: 760px)").matches) {
  for (const section of document.querySelectorAll(".home-section")) section.open = false;
}
