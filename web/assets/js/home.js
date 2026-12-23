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
const HOME_REPAIRED = "已修好，等下次執行";
const HOME_FOUND = "檢查到別的問題";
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
function renderPicker(list, detail, entries, row, show, rowClass = "") {
  const rows = entries.map(([, entry]) => {
    const button = homeNode("button", `plan-row picker-row ${rowClass}`, ...row(entry));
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

// A job that failed, one that is repaired and one that only reports trouble elsewhere
// all end red at GitHub. Only the first of them is broken now.
function homeJobStatus(item) {
  const latest = item.latestAutomaticRun?.state;
  const { laterManualSuccessUtc: repaired, foundTroubleElsewhere: found } = item.failureStreak ?? {};
  const streak = found === true ? 0 : item.failureStreak?.count ?? 0;
  if (repaired) return [HOME_REPAIRED, "pending"];
  if (streak >= HOME_ALERT_STREAK) return [`連續失敗 ${streak} 次`, "danger"];
  if (streak) return ["上次失敗", "danger"];
  if (item.freshnessState === "WAITING_FIRST_SCHEDULE") return ["等待第一次排程", "neutral"];
  if (["STALE", "STALLED", "NO_AUTOMATIC_RUN"].includes(item.freshnessState)) return [HOME_LATE, "pending"];
  if (found === true) return [HOME_FOUND, "pending"];
  if (item.freshnessState === "FRESH" && latest === "WORKFLOW_SUCCESS") return ["正常", "pass"];
  const [label, tone] = homeRunState(latest);
  return [label, HOME_TONE_BADGES[tone]];
}

const HOME_RUN_URL = /^https:\/\/github\.com\/qookey109-pixel\/crypto-autopilot\/actions\/runs\/\d+$/;
const homeJobName = item => HOME_JOBS[item.workflow]?.[0] ?? String(item.title);

function homeAlertNote(item, jobs) {
  const [label] = homeJobStatus(item);
  if (label === HOME_REPAIRED) {
    return `${homeTime(item.failureStreak.laterManualSuccessUtc).slice(0, 5)} 手動執行已經成功。下一次自動執行也成功，這裡就會變回正常。`;
  }
  if (label !== HOME_FOUND) return "";
  const others = jobs.filter(other => other !== item && homeNeedsCare(other)).map(homeJobName);
  return `這個檢查本身正常，它發現有別的排程沒有成功。${others.length ? `目前要注意的是：${others.join("、")}。` : ""}`;
}

// The check that found trouble elsewhere does its own work well, so it counts as normal.
const homeNeedsCare = item => {
  const [label, tone] = homeJobStatus(item);
  return tone === "danger" || label === HOME_LATE || label === HOME_REPAIRED;
};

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
      const note = homeAlertNote(item, jobs);
      const found = item.failureStreak?.foundTroubleElsewhere === true;
      return [
        homeNode("div", "plan-detail-header", homeNode("h3", "", homeJobName(item)), homeBadge(homeJobStatus(item))),
        ...(purpose ? [homeNode("p", "", purpose)] : []),
        ...(note ? [homeNode("p", "plan-alert", note)] : []),
        pickerFacts([
          ...(cadence ? [["多久一次", cadence]] : []),
          ["最近一次", latest.evidenceTimeUtc
            ? `${homeTime(latest.evidenceTimeUtc)}　${found ? HOME_FOUND : homeRunState(latest.state)[0]}` : "還沒有執行紀錄"],
          ...(count ? [[found ? "連續發現問題" : "連續失敗", `${mayBeLonger ? "至少 " : ""}${count} 次，從 ${homeTime(sinceUtc)} 起`]] : [])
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

const HOME_HEALTH_JOB = "research-automation-health-v0-2.yml";

function setHomeFigure(id, text, warn = false) {
  const element = document.getElementById(id);
  element.textContent = text;
  element.classList.toggle("warn", warn);
}

function renderHomeJobs(report) {
  const research = document.getElementById("home-research-runs");
  const show = (title, subtitle, note, ...facts) => {
    document.getElementById("system-title").textContent = title;
    document.getElementById("system-subtitle").textContent = subtitle;
    document.getElementById("system-summary").textContent = note;
    ["system-failed", "system-late", "system-updated"]
      .forEach((id, index) => { document.getElementById(id).textContent = facts[index] ?? "—"; });
  };
  if (!cloudRunReportIsSafe(report)) {
    setHomeFigure("home-jobs-share", "無法核對", true);
    setHomeFigure("home-health", "無法核對", true);
    document.getElementById("bar-jobs").textContent = "—";
    showPageTime("無法核對", "overview", "strategy", "system");
    show("系統狀態，", "暫時無法核對。", "雲端執行紀錄沒有通過核對，暫不顯示數字。");
    drawStateBar(document.getElementById("system-share"), []);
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
  const named = wanted => jobs.filter(item => wanted(homeJobStatus(item))).map(homeJobName);
  const failed = named(([, tone]) => tone === "danger");
  const [late, repaired, found] = [HOME_LATE, HOME_REPAIRED, HOME_FOUND].map(name => named(([label]) => label === name));
  const good = jobs.filter(item => !homeNeedsCare(item)).length;
  setHomeFigure("home-jobs-share", `${good} / ${jobs.length} 正常`, good < jobs.length);
  const health = jobs.find(item => item.workflow === HOME_HEALTH_JOB);
  const [healthLabel, healthTone] = health ? homeJobStatus(health) : ["沒有紀錄", "pending"];
  setHomeFigure("home-health", healthLabel, ["danger", "pending"].includes(healthTone));
  document.getElementById("bar-jobs").textContent = `${good} / ${jobs.length} 正常`;
  showPageTime(`${homeTime(report.observedAtUtc)} 更新`, "overview", "strategy", "system");

  const old = Date.now() - Date.parse(report.observedAtUtc) > 30 * 60 * 60 * 1000;
  const troubles = [["失敗", failed], [HOME_LATE, late], [HOME_REPAIRED, repaired], [HOME_FOUND, found]]
    .map(([title, names]) => (names.length ? `${title}：${names.join("、")}。` : "")).join("");
  show(`${jobs.length} 項排程，`, good === jobs.length ? "全部正常。" : `${good} 項正常。`,
    `${troubles}${old ? "這是較舊的紀錄，請重新整理。" : ""}`,
    `${failed.length} 項`, `${late.length} 項`, homeTime(report.observedAtUtc));
  drawStateBar(document.getElementById("system-share"), [
    { label: "正常", tone: "ok", count: good }, { label: HOME_LATE, tone: "active", count: late.length },
    { label: "已修好", tone: "idle", count: repaired.length }, { label: "失敗", tone: "bad", count: failed.length }
  ], `${jobs.length} 項排程，${good} 項正常。${troubles}`);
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

// One bar with a part for each state, as wide as its count.
function drawStateBar(bar, parts, label = "") {
  const present = parts.filter(({ count }) => count);
  bar.hidden = !present.length;
  bar.setAttribute("role", "img");
  bar.setAttribute("aria-label", label);
  bar.replaceChildren(...present.map(({ label: name, tone, count }) => {
    const segment = homeNode("i", `run-cell ${tone}`);
    segment.style.flexGrow = count;
    segment.title = `${name} ${count}`;
    segment.dataset.count = count;
    return segment;
  }));
}

// The bar of research states. Returns the states that hold a strategy, or null.
function renderStrategyShare(bar, qualification) {
  const states = Object.entries(qualification?.summary?.latestResearchCounts || {});
  drawStateBar(bar, []);
  if (!qualificationIsSafe(qualification)
      || !states.every(([state, count]) => Object.hasOwn(HOME_STRATEGY_TONES, state) && Number.isInteger(count))
      || states.reduce((total, [, count]) => total + count, 0) !== qualification.summary.strategyCount) return null;
  const present = states.filter(([, count]) => count).sort(([, left], [, right]) => right - left)
    .map(([state, count]) => ({ label: QUALIFICATION_STATES[state][0], tone: HOME_STRATEGY_TONES[state], count }));
  const text = `${qualification.summary.strategyCount} 個策略：${
    present.map(({ label, count }) => `${count} ${label}`).join("、")}`;
  drawStateBar(bar, present, text);
  return present;
}

function renderHomeStrategy(strategy) {
  const share = renderStrategyShare(document.getElementById("home-strategy-bar"), strategy?.qualification);
  document.getElementById("home-strategy-total").textContent =
    share ? `${strategy.qualification.summary.strategyCount} 個策略` : "策略";
  document.getElementById("home-strategy-states").textContent =
    share ? share.map(({ label, count }) => `${count} ${label}`).join(" · ") : "暫時無法核對";
}
