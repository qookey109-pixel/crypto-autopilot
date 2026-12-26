// Simulated books of the qualified strategies that trade many coins. Each strategy has its own
// virtual money, because the shared account holds one basket of long positions at a time.

// A book gains one day each morning.
const BOOKS_LATE_MS = 40 * 60 * 60 * 1000;
const BOOK_MARKETS = { SPOT: "現貨", PERP: "合約" };
const BOOK_ENDINGS = { new_quarter: "每季重新開始", drawdown_limit: "回撤到上限" };

const booksSafe = data => data?.schema === "qookey-paper-books-projection-v0.1" && data.authority === false
  && data.mode === "PAPER_ONLY" && Array.isArray(data.books) && Array.isArray(data.registered)
  && Array.isArray(data.unverified)
  && Object.values(data.safetyBoundary || { missing: true }).every(value => value === false);

const bookLegs = row => row.legs.map(leg =>
  `${paperLabel(BOOK_MARKETS, leg.market)}${paperLabel(PAPER_SIDES, leg.side)} ${paperUsd(leg.notionalUsd)}`).join("＋");
const bookGain = value => homeNode("span", value < 0 ? "cell-loss" : "cell-pass", paperUsd(value, { signed: true }));

function bookTable(heads, rows, empty) {
  if (!rows.length) return homeNode("p", "", empty);
  return homeNode("div", "table-wrap", homeNode("table", "",
    homeNode("thead", "", homeNode("tr", "", ...heads.map(head => homeNode("th", "", head)))),
    homeNode("tbody", "", ...rows.map(cells => homeNode("tr", "", ...cells.map(cell => homeNode("td", "", cell)))))));
}

function bookDetail(book, capital) {
  const chart = homeNode("div", "line-chart");
  renderLineChart(chart, {
    points: [{ atMs: book.startMs, value: capital }, ...book.days.map(day => ({ atMs: day.atMs, value: day.equityUsd }))],
    label: `${book.name} 的虛擬淨值，從 ${paperUsd(capital)} 到 ${paperUsd(book.equityUsd)}。可用左右方向鍵查看每天的數字。`,
    describe: point => [paperUsd(point.value),
      `${formatTradeTime(point.atMs)}　與起始資金相差 ${paperUsd(point.value - capital, { signed: true })}`],
    axisTime: value => formatTradeTime(value).slice(5, 10),
    reference: capital,
    note: `虛線是起始資金 ${paperUsd(capital)}。`
  });
  const late = book.state === "ACTIVE" && Date.now() - book.dataThroughMs > BOOKS_LATE_MS;
  return [
    homeNode("h3", "", book.name),
    homeNode("p", "", (book.state === "ACTIVE" ? "" : "回撤到上限，已全部平倉並停止交易，等待檢查。")
      + `行情算到 ${formatTrustedTime(book.dataThroughMs)}。${late ? "超過一天沒有更新，排程可能延遲。" : ""}`),
    pickerFacts([
      ["淨值", paperUsd(book.equityUsd)],
      ["報酬率", paperPercent(book.returnPct, { signed: true })],
      ["最大回撤", paperPercent(book.maxDrawdownPct)],
      ["持倉總額", paperUsd(book.grossExposureUsd)]
    ]),
    chart,
    homeNode("h5", "", "持倉中"),
    bookTable(["幣種", "進場時間", "部位", "損益"], book.holdings.map(row => [
      row.coin, formatTradeTime(row.enteredAtMs), bookLegs(row), bookGain(row.netPnlUsd)
    ]), "目前沒有持倉。"),
    homeNode("h5", "", "已平倉"),
    bookTable(["幣種", "進場時間", "出場時間", "部位", "損益", "出場原因"], book.closed.map(row => [
      row.coin, formatTradeTime(row.enteredAtMs), formatTradeTime(row.exitedAtMs), bookLegs(row),
      bookGain(row.netPnlUsd), row.reason ? paperLabel(BOOK_ENDINGS, row.reason) : "策略出場"
    ]), "還沒有平倉的交易。"),
    homeNode("p", "chart-source", (book.closedCount > book.closed.length
      ? `共 ${number(book.closedCount, 0)} 筆，只列最近 ${book.closed.length} 筆。` : "")
      + "損益已扣手續費、滑價和資金費，持倉用當天收盤價估算。")
  ];
}

function booksStatus(data) {
  const capital = paperUsd(data.initialEquityUsd);
  const broken = data.unverified.length ? `有 ${data.unverified.length} 個子帳戶沒有通過核對，暫不顯示數字。` : "";
  if (data.books.length) return `通過驗證的多幣策略各用 ${capital} 虛擬資金交易，和上面的帳戶分開計算。${broken}`;
  if (broken) return broken;
  if (data.registered.length) return `「${data.registered.join("」、「")}」已通過驗證，第一個完整交易日結束後會顯示成績。`;
  return `還沒有多幣策略通過驗證，所以沒有交易。通過後會自動開一個 ${capital} 的虛擬子帳戶，可以做多、放空，或同時持有現貨和合約。`;
}

function renderPaperBooks(data) {
  const safe = booksSafe(data);
  const ready = safe && data.status === "READY";
  const books = ready ? data.books : [];
  document.getElementById("books-status").textContent = ready ? booksStatus(data)
    : safe && data.status === "NOT_BUILT" ? "這個版本沒有帶入子帳戶的紀錄。" : "目前讀不到可以核對的子帳戶紀錄。";
  const list = document.getElementById("books-list");
  const detail = document.getElementById("books-detail");
  list.hidden = books.length < 2;
  detail.hidden = !books.length;
  renderPicker(list, detail, books.map(book => [book.id, book]),
    book => [homeNode("strong", "", book.name), homeNode("span", "plan-row-price", paperPercent(book.returnPct, { signed: true }))],
    book => bookDetail(book, data.initialEquityUsd));
}

async function loadPaperBooks() {
  let data = null;
  try {
    data = await fetchJson("./data/paper-books.json");
  } catch (error) {
    console.warn("Simulated books unavailable", error);
  }
  renderPaperBooks(data);
}
