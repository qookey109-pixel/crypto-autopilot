// The overview: what is running now and how it is going. Loaded before app.js,
// which supplies the time formats, QUALIFICATION_STATES and the safety checks.

const HOME_JOBS = {
  "github-paper-continuous-v0-1.yml": ["模擬帳戶決策", "每 2 小時"],
  "coin-plans-v0-1.yml": ["交易方案更新", "每小時"],
  "research-automation-health-v0-2.yml": ["排程健康檢查", "每 2 小時"],
  "prospective-shadow-collection-v0-1.yml": ["研究行情收集", "每 4 小時"],
  "research-signal-layer-v0-2.yml": ["研究訊號", "每日"],
  "research-signal-quality-v0-1.yml": ["訊號品質檢查", "每日"],
  "resource-hub-supply-chain-v0-2.yml": ["資源庫更新檢查", "每日"],
  "dashboard-github-pages.yml": ["網站更新", "每日"],
  "binance-usdm-detailed-training-v0-1.yml": ["模型訓練檢查", "每週"]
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
const HOME_TONE_BADGES = { ok: "pass", bad: "danger", active: "pending", idle: "neutral" };
const HOME_STRATEGY_TONES = {
  RESEARCH_QUALIFIED: "ok",
  IN_RESEARCH: "active",
  PENDING_VERIFICATION: "idle",
  REJECTED: "bad"
};

// Month, day and Taipei time. The year is dropped because these runs are recent.
const homeTime = value => formatTradeTime(value).replace(/^\d{4}\//, "");
const homeRunState = state => (Object.hasOwn(HOME_RUN_STATES, state) ? HOME_RUN_STATES[state] : ["無法核對", "idle"]);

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

const homeJobName = item => HOME_JOBS[item.workflow]?.[0] ?? String(item.title);

// The red bar on top: every job whose last runs all failed, and since when.
function renderHomeAlert(jobs) {
  const failing = jobs.filter(item => (item.failureStreak?.count ?? 0) >= HOME_ALERT_STREAK);
  const day = value => homeTime(value).slice(0, 5);
  document.getElementById("home-alert").hidden = !failing.length;
  document.getElementById("home-alert-title").textContent = `${failing.length} 項雲端排程連續失敗`;
  document.getElementById("home-alert-list").replaceChildren(...failing.map(item => {
    const { count, sinceUtc, mayBeLonger, laterManualSuccessUtc: repaired } = item.failureStreak;
    return homeNode("li", "", homeNode("strong", "", homeJobName(item)),
      `：${mayBeLonger ? "至少" : ""}連續 ${count} 次，從 ${day(sinceUtc)} 起。`,
      HOME_ALERT_NOTES[item.workflow] ?? "",
      repaired ? `${day(repaired)} 手動執行已經成功，等下一次排程確認。` : "");
  }));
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
    summary.textContent = "無法核對";
    renderHomeAlert([]);
    list.replaceChildren(homeNode("li", "", "暫時無法核對排程紀錄，請稍後重新整理。"));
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
    const runs = (item.recentAutomaticRuns || []).slice().reverse();
    const strip = homeNode("span", "run-strip");
    const succeeded = runs.filter(run => run.state === "WORKFLOW_SUCCESS").length;
    renderRunStrip(strip, runs.map(run => {
      const [text, tone] = homeRunState(run.state);
      shown.push([text, tone]);
      return { tone, label: `${homeTime(run.startedAtUtc)}　${text}` };
    }), runs.length ? `最近 ${runs.length} 次執行，${succeeded} 次成功` : "還沒有自動執行紀錄");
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
  value.replaceChildren(`${jobs.length - counts.danger - counts.pending} / ${jobs.length}`,
    homeNode("small", "", "項排程正常"));
  summary.textContent = troubles || `${jobs.length} 項都正常`;
  status.textContent = `${troubles ? `${troubles}。` : "沒有失敗或延遲。"}${old ? "這是較舊的紀錄，" : ""}${
    homeTime(report.observedAtUtc)} 核對。`;

  const runs = Array.isArray(report.researchRuns) ? report.researchRuns : [];
  research.replaceChildren(...runs.map(row => {
    const latest = row.latestRun || {};
    const [label, tone] = latest.state === "NO_RUN" ? ["尚未執行", "idle"] : homeRunState(latest.state);
    const detail = homeNode("small", "", latest.createdAtUtc ? `${homeTime(latest.createdAtUtc)} 開始` : "還沒有執行紀錄");
    if (/^https:\/\/github\.com\/qookey109-pixel\/crypto-autopilot\/actions\/runs\/\d+$/.test(latest.sourceUrl)) {
      const link = homeNode("a", "", "執行紀錄 ↗");
      link.href = latest.sourceUrl;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      detail.append("　", link);
    }
    return homeNode("li", "", homeNode("span", "job-name", homeNode("strong", "", String(row.title)), detail),
      homeNode("span", `badge ${HOME_TONE_BADGES[tone]}`, tone === "ok" ? "已完成" : label));
  }));
  if (!runs.length) research.append(homeNode("li", "", "還沒有研究執行紀錄。"));
}

function renderHomeStrategy(strategy) {
  const bar = document.getElementById("home-strategy-bar");
  const counts = document.getElementById("home-strategy-counts");
  const note = document.getElementById("home-strategy-note");
  const summary = document.getElementById("home-strategy-summary");
  const qualification = strategy?.qualification;
  const states = Object.entries(qualification?.summary?.latestResearchCounts || {});
  bar.replaceChildren();
  counts.replaceChildren();
  bar.hidden = true;
  if (!qualificationIsSafe(qualification)
      || !states.every(([state, count]) => Object.hasOwn(HOME_STRATEGY_TONES, state) && Number.isInteger(count))
      || states.reduce((total, [, count]) => total + count, 0) !== qualification.summary.strategyCount) {
    note.textContent = "暫時無法核對策略資格。";
    summary.textContent = "無法核對";
    return;
  }
  const { strategyCount, shadowPassedCount, paperAdmittedCount } = qualification.summary;
  const label = state => QUALIFICATION_STATES[state][0];
  bar.hidden = false;
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", `${strategyCount} 個策略：${states.map(([state, count]) => `${label(state)} ${count}`).join("、")}`);
  for (const [state, count] of states) {
    const tone = HOME_STRATEGY_TONES[state];
    if (count) {
      const segment = homeNode("i", `run-cell ${tone}`);
      segment.style.flexGrow = count;
      segment.title = `${label(state)} ${count}`;
      bar.append(segment);
    }
    counts.append(homeNode("div", "",
      homeNode("dt", "", homeNode("i", `run-cell ${tone}`), label(state)), homeNode("dd", "", String(count))));
  }
  summary.textContent = `${strategyCount} 個策略：${states.filter(([, count]) => count)
    .map(([state, count]) => `${count} ${label(state)}`).join("、")}`;
  note.textContent = `另計：影子觀察（Shadow）通過 ${shadowPassedCount} 個，獲准進入模擬帳戶 ${paperAdmittedCount} 個。${
    paperAdmittedCount ? "" : "沒有獲准的策略時，帳戶只記錄決策，不交易。"}`;
}

// A phone starts with the one-line summaries. A tap opens a section.
if (window.matchMedia("(max-width: 760px)").matches) {
  for (const section of document.querySelectorAll(".home-section")) section.open = false;
}
