# 型態與策略知識庫 V0.1

2026-12-29 台北時間 · 只供研究 · 每月額外費用 USD 0

Q 要讓 crypto 裡的分析師查得到、也讀得懂型態和策略。現有的分析師是照固定規則跑的程式，不會讀文章，所以每條都有說明、規則檔和測試過的程式碼。總目錄在 [knowledge/README.md](../knowledge/README.md)。

**收錄不代表會賺錢。** 沒有任何一條通過本專案的歷史驗證。現有的分析師、固定策略和模擬交易都沒有改，也沒有用到這裡的程式。

## 內容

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

## 沒有收錄

- **需要很多幣一起比的 crypto 策略：** 強弱輪動、多空、資金費率、對沖、新幣放空、網格。規則檔只看單一幣種，它們的結果在[策略索引](STRATEGY_INDEX_V0_1.md)。
- **只適用美股的策略：** VIX 擇時、類股輪動、興登堡凶兆、節日效應、六個月週期。
- **沒有客觀畫法的型態：** 艾略特波浪、沃爾夫波浪、扇貝。
- **鏈上、ETF 和未平倉數據：** TradingView 另外有一批這類說明，但它們不是從 K 線算得出來的。
- **TA-Lib 的數學運算和重複變形：** 例如 `ROCP`、`MACDEXT`、`MA`，以及需要第二個標的的 `BETA`、`CORREL`。

## 還沒做的事

- **用真實歷史測試。** 歷史 K 線在 Cloudflare R2，讀取需要新的授權，不在這次範圍。42 套策略一起測，一定有幾套只是運氣好，所以要先定好總次數和門檻，和[策略生成](STRATEGY_GENERATION_V0_1.md)的做法一樣。
- **指定給分析師。** 等 Q 分類之後再做，每次都要有自己的版本和授權。

## 權限

不讀 R2、不連交易所、不下單、不改任何策略參數、不推進任何模型。
