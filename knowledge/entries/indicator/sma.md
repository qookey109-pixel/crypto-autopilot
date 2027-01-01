# 簡單移動平均（Simple moving average）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 指標，趨勢
- **方向：** 做多、放空
- **用到的指標：** 簡單移動平均
- **TA-Lib：** `SMA`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

最近 N 根收盤的平均。常看價格在線上或線下、線往上或往下，以及兩條線交叉。規則檔記錄收盤穿越 SMA20。

## 代表什麼

平均成本的方向。

## 什麼時候失效

落後，盤整時會連續給假訊號。

## 規則檔怎麼做

指標只給讀數。規則檔列出讀數成立的條件，沒有進場、停損和停利，要和策略或型態一起用。

## 適合的行情

- **教科書說法：** 上漲、下跌。有趨勢時比較有用，盤整會來回打臉。
- **實測：** 還沒有。

## 證據

- 原本的來源沒有提供統計數字。均線有效性的量法來自社群圖卡，公式是圖卡作者自己延伸的，沒有回測成績。圖卡的評分權重只是示例，沒有收錄。

## 用在加密貨幣要注意

**先證明這條均線有用（待驗證）：** 均線畫得出來，不代表對這個幣有效。用歷史價格檢查，每個幣、每個週期、每種行情分開算。

- **斜率：** 現在的均線 ÷ k 根前的均線 − 1，看均線往哪走。
- **距離：** （收盤 − 均線）÷ ATR14，看價格離均線多遠。
- **守住率：** 守住次數 ÷ 有效觸及次數。算之前先寫死三件事：離多近算觸及、往後看幾根、怎樣算守住。
- **假跌破率：** 跌破後很快收復的次數 ÷ 跌破次數。盤中跌破和收盤跌破分開算。

次數太少就不下結論。這是使用均線策略前的檢查，不是買賣訊號。本專案另外要求和隨機的價位比較，因為價格碰到任何一條線都可能剛好反彈。

## 來源

- TA-Lib：<https://ta-lib.org/functions/sma.html>（延伸閱讀，寫這條時沒有讀這一頁）
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-overlays/moving-averages-simple-and-exponential.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000696841/>（延伸閱讀，寫這條時沒有讀這一頁）
- Fidelity：<https://www.fidelity.com/bin-public/060_www_fidelity_com/documents/learning-center/Understanding-Indicators-TA.pdf>
- Threads @ken680124 圖卡第 7 張（均線有效性驗證）：<https://www.threads.com/@ken680124/post/DhoO12LD9UD>
