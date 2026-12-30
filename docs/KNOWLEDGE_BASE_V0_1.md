# 交易知識庫

[總目錄](../knowledge/README.md) · 2026-12-30 台北時間 · 僅供研究 · 不增加付費服務

四類可計算的規則與六類研究筆記分開維護。原有規則尚無通過專案歷史驗證的紀錄，筆記也不會觸發策略、模型訓練或模擬交易。

## 研究筆記

[研究索引](../knowledge/research/index.json) 是六類問題的唯一來源。每個問題包含方法、可核算的案例、核對方式及引用。從總目錄進入各主題，或直接查 [失敗案例與既有未通過紀錄](../knowledge/research/failures.md)。

- 先在 [規則索引](../knowledge/index.json) 及 [策略研究索引](STRATEGY_INDEX_V0_1.md) 查找同義項。既有方法只引用條目 ID 或研究紀錄。不同參數、方向、交易所與測試期間要明確標示。
- 新增問題只改 `knowledge/research/index.json`。`refs` 連到原始規則 ID 或 `sources` 中的來源。不得放入交易規則或變更原始證據。案例中的教學數字與既有歷史紀錄分開標示。
- [模型欄位設定](../knowledge/research/features.json) 逐函式記錄輸入順序、參數、啟用的輸出和縮放方式。參見 [完整對照](../knowledge/research/features.md)。同一函式可有多個輸出，不能把 43 欄當成 43 個新增指標。
- `load_research(root, entries)` 驗證兩份 JSON。`feature_columns(bars, features)` 用已收盤、同一市場的資料計算排序後的欄位，暖機缺值保留為 `None`。只有計算欄位需要 TA-Lib，不抓行情、不建立模型。成交與風險算例不覆寫現有參數。

維護時使用原本的 `python scripts/build_knowledge_base.py` 重建頁面，再以 `python scripts/build_knowledge_base.py --check` 和 `python -m pytest tests -q -k knowledge` 驗證。檢查涵蓋重複識別碼、正規化後的標題與方法、失效的內部引用、重複欄位和過期頁面。語意相近但措辭不同的提案仍需逐項比對。

## 按主題查研究問題

[研究實例導讀](../knowledge/research/paths.md) 將分散在原六類筆記中的 60 題，整理成十個主題。包含主力行為、SMC、訂單流、選幣、預測、專案失敗案例、威科夫、市場廣度、選擇權及總體事件。公式與假設採示範口徑，交易所或資料供應者有不同定義時，先查該題引用。

[主題索引](../knowledge/research/paths.json) 保存主題範圍、整組示例與每題的判讀限制。問題、方法、算例、核對方式和資料來源只存於研究索引。讀取時以 `sections[].items[].topic` 連到研究索引 `groups[].topics[].id`，再將 `refs` 解析成來源名稱和路徑或原規則 ID。原本未納入導讀的研究問題仍可由六類索引直接查詢。

| 證據代碼 | 讀法 | 限制 |
| --- | --- | --- |
| `definition` | 已寫明的欄位定義、公式或研究慣例 | 能驗算數字，不代表具有預測能力 |
| `hypothesis` | 可以被反例推翻的解釋 | 需對照其他機制，不能據此確認參與者身分 |
| `record` | 既有研究保存的結果 | 僅適用於原資料、版本和判定標準 |

每題的 `invalid_if` 指出何時不能採用該解釋。多個條目可共用同一份來源。導讀的 60 題包含在研究問題總數中，不另計為規則。歷史資料連結固定在研究版本或既有文件的章節，維持未通過和未開啟的原判定。

修改主題歸屬時只調整主題索引。重建前會核對重複標籤和不存在的問題。測試另核對來回連結、算術範例和歷史回執，不會發動新試驗。

## 圖解、對照與證據

從 [102 種圖解](../knowledge/atlas/README.md) 和 [42 套策略對照](../knowledge/atlas/strategies.md) 查易混淆條件。沿用完整的規則 ID。原規則、教材行情、合成路徑與歷史結果四者分開，圖中確認收盤不當作成交價。由先前趨勢補方向的十字類保留原始中性訊號。

- [圖例資料](../knowledge/atlas/index.json) 的 `bar` 從 1 起算，`signal` 是單純辨識，`side` 是包含背景條件的計畫方向。無方向時保留空值。`plot` 為截至確認時的最後十根 OHLC 或整段收盤序列。顯示資料四捨五入到小數六位，計算用原始合成資料。
- [策略比較](../knowledge/atlas/strategies.json) 只補關聯、辨別條件、比較欄位和來源指標。行情與判定取自原條目。[歷史摘要](../knowledge/atlas/study_results.json) 由兩份歷史回執的三個相關家族重建。報酬與回撤以百分點表示到小數四位，期間右端不含。驗證未開啟時為空，未報告的統計不推算。閱讀[證據頁](../knowledge/atlas/evidence.md)時請按原版、近似版及方向分開。
- 由既有建置指令重建圖表、頁面和歷史摘要。人工撰寫的證據頁另有數值與來源核對。測試用 `tests/knowledge_atlas_examples.py` 重新產生合成資料，在確認時截斷並驗算。完整 61 個 TA-Lib 形態在專屬測試工作中核對，其餘檢查沿用一般 CI。過程不連交易所，不跑新歷史試驗。

## 規則條目

| 類別 | 數量 | 說明 |
| --- | --- | --- |
| K 線型態 | 66 | TA-Lib 的 61 種，加上 5 種本專案替沒有跳空的市場放寬的版本 |
| 圖表型態 | 36 | 自己寫的判斷程式。諧波、流動性掃單、FVG 和訂單塊沿用[既有定義](DETERMINISTIC_TECHNICAL_DETECTORS_V0_1.md) |
| 基底策略 | 42 | 每套都有進場、出場、停損和適合的行情，做多和放空都有 |
| 指標 | 127 | 只有讀數條件，沒有進場和停損 |

## 三個會影響分類的發現

1. **61 種 K 線裡有 35 種要靠跳空。** 加密貨幣全天交易，開盤通常等於前一根收盤。在 30 萬根這樣的合成 K 線裡，這 35 種各出現不到 4 次，晨星、夜星、刺透和烏雲都在內。這就是另外寫 5 種無跳空版的原因。重算：`python scripts/count_knowledge_candlesticks.py`。真實行情的次數還沒有算過。
2. **有些型態的股票統計和教科書相反。** 例如三線打擊，教科書說續勢，Bulkowski 的統計有 65% 到 84% 反轉。目錄的備註欄有標。
3. **12 套策略和 1 種圖表型態是 crypto 測過、不合格的想法，或它們的近親。** 每條都寫了測過什麼、哪裡不同，並連到紀錄。

## 一條長什麼樣子

`knowledge/entries/<類別>/<名稱>.json` 是唯一的來源，同名的 `.md` 和總目錄由程式產生。

| 欄位 | 用途 |
| --- | --- |
| `tags` | 類型、方向、用到的指標、幾根 K、要不要跳空 |
| `talib` | 對應的 TA-Lib 函式，沒有就是 `null` |
| `text` | 給人看的說明 |
| `suited_market` | `textbook` 是教科書說的行情，`tested` 是實測。沒測過就是 `null`，檢查程式不允許亂填 |
| `evidence` | 有沒有用加密貨幣歷史測過、紀錄在哪裡，以及來源的統計 |
| `sources` | 網址。`read` 是寫這條時有沒有真的讀過那一頁 |
| `rule.detect` | 什麼時候算出現 |
| `rule.setups` | 進場條件、停損、停利、出場條件、最長持有。`added_by_us` 列出來源沒寫、由本專案補上的部分 |

條件是資料，不是程式碼，可以自由組合：

```json
{"all": [
  {"candle": {"function": "CDLENGULFING", "sign": 1}},
  {">": ["close", {"series": "sma", "params": {"period": 200}}]}
]}
```

- 比較：`>`、`>=`、`<`、`<=`、`crosses_above`、`crosses_below`
- 組合：`all`、`any`、`first`（剛成立的那一根）、`within`（最近 N 根內）、`before`（N 根前）
- 型態：`candle`（TA-Lib）、`chart`（圖表型態）
- 數值：價格、`series`（本專案算的）、`talib`（TA-Lib 算的），可以加 `shift`、`multiply`、`plus`

名稱打錯、參數不對或 `shift` 是負數（會偷看未來）都會直接報錯。

## 怎麼用

```python
from pathlib import Path
from crypto_autopilot.knowledge.entries import load_entries
from crypto_autopilot.knowledge.rules import plans, replay, signals

entry = load_entries(Path("."))["chart_pattern.double_bottom"]
signals(entry, candles)  # 哪幾根出現了
plans(entry, candles)    # 每次的方向、停損、停利；進場是下一根開盤
replay(entry, candles)   # 照規則走一遍，結果用 R 表示，已扣手續費和滑價
```

- 只用已收盤的 K 線。測試會在四個位置把資料截斷，確認每一條的訊號都不會因為後面的 K 線而改變。
- `Plan.long_trade_plan()` 可以轉成既有回測引擎的格式，只限做多而且有停利價的。
- `replay()` 沒有算資金費率，也只看單一幣種、一次一個部位。它是研究用的快速檢查，不能取代既有的驗證流程。

改了某條之後執行 `python scripts/build_knowledge_base.py`，網頁和目錄才會更新。CI 會檢查有沒有忘記。

## TA-Lib

- 版本固定在 [requirements/knowledge-base.txt](../requirements/knowledge-base.txt)，只有[知識庫自己的 workflow](../.github/workflows/knowledge-base-v0-1.yml) 會安裝。
- 沒有放進 `pyproject.toml` 和 `ci-constraints.txt`，因為那兩個檔受凍結保護，而且模擬交易的工作都靠它們安裝。
- 目錄的 `needs_talib` 標出哪些規則要 TA-Lib。42 套策略、36 種圖表型態和 5 種無跳空版都不需要。
- 沒裝 TA-Lib 時，要用到它的規則會報錯，不會默默給出空的結果。
- 本專案自己算的 31 項數值（RSI、MACD、ADX、超級趨勢等）都和 TA-Lib 比對過，結果相同。

## 來源

全部用自己的話寫，沒有複製文章或圖片。

| 網站 | 怎麼用 |
| --- | --- |
| ThePatternSite | K 線和圖表型態的認法與統計，幾乎每種都讀了 |
| StockCharts ChartSchool | 圖表型態、策略和指標的主要來源 |
| TradingView 說明中心 | 20 個內建策略全部讀過。圖表型態和指標只讀了少數幾頁，其餘標成延伸閱讀 |
| TA-Lib | 函式清單和 25 頁函式說明 |
| CME Group | 續勢型態、反轉型態、震盪指標三課 |
| Fidelity | 指標說明的 PDF。原本給的指標總覽頁打開是空的 |
| CMT Association | 讀了，但只有考試範圍，沒有可以寫成規則的內容 |
| 永豐金豐雲學堂 | 兩篇只有標題打得開，一篇沒有數字，所以沒有採用。吞噬型態的量化文章沒讀到內文 |

ThePatternSite 的插入線（Thrusting）和鑽石底交易頁打不開，前者改用 TA-Lib 的說明，後者只有達標率。

## 未列入可執行規則的內容

研究筆記可以引用下列方法，這些方法不因此成為可交易的規則。

- **需要很多幣一起比的 crypto 策略：** 強弱輪動、多空、資金費率、對沖、新幣放空、網格。規則檔只看單一幣種，它們的結果在[策略索引](STRATEGY_INDEX_V0_1.md)。
- **只適用美股的策略：** VIX 擇時、類股輪動、興登堡凶兆、節日效應、六個月週期。
- **沒有客觀畫法的型態：** 艾略特波浪、沃爾夫波浪、扇貝。
- **鏈上、ETF 和未平倉數據：** TradingView 另外有一批這類說明，但它們不是從 K 線算得出來的。
- **TA-Lib 的數學運算和重複變形：** 例如 `ROCP`、`MACDEXT`、`MA`，以及需要兩條輸入序列的 `BETA`、`CORREL`。教材的 `BETA` 用同一商品的高低價，詳見模型欄位對照。

## 還沒做的事

- **用真實歷史測試。** 歷史 K 線在 Cloudflare R2，讀取需要新的授權，不在這次範圍。多套策略一起測，可能有些結果只是運氣好，所以要先定好總次數和門檻，和[策略生成](STRATEGY_GENERATION_V0_1.md)的做法一樣。

## 權限

不讀 R2、不連交易所、不下單、不改任何策略參數、不推進任何模型。
