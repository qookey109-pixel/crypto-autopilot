# 雙底（W 底）（Double bottom）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** 圖表型態，反轉
- **方向：** 做多
- **用到的指標：** ATR
- **TA-Lib：** 沒有對應函式，用本專案的程式
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

下跌後出現兩個差不多深的低點，中間隔一個反彈高點（頸線）。StockCharts 的說法是兩個低點相差約 3% 以內、中間反彈 10% 以上。我們的程式改用比例：兩個低點的差距不超過型態高度的 20%，高度至少 3 倍 ATR，而且跌進來的起點要高於頸線。收盤站上頸線才算完成。

## 代表什麼

同一個價位兩次都跌不破，賣壓用完，視為看漲反轉。目標價是頸線加上型態高度。

## 什麼時候失效

收盤跌破較低的那個低點。頸線沒突破之前，型態不成立。

## 規則檔怎麼做

- **做多：** 訊號收盤後的下一根開盤進場，停損在型態本身的失效價位，停利在型態高度推算的目標價，最多 60 根。

來源沒有寫、由本專案補上的部分：最長持有。

## 適合的行情

- **教科書說法：** 下跌。需要先有一段下跌。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：向上突破後約 65% 到 73% 走到型態高度的目標價；整體表現排 5 到 26（共 39，1 最好）。名次依兩個底的寬窄分成四種。
- 數字來自股票的多頭行情，不是加密貨幣。達標率不等於獲利，也沒說停損先到的情況。

## 用在加密貨幣要注意

**待驗證的變化版：搭配布林帶的 W 底。** 第一個低點碰到或跌破下軌，反彈到中軌附近；第二個低點可以更低，但收在下軌之上，之後收盤突破中間的反彈高點才算完成。低點要等後面幾根走完才能確認，不能把進場點回填到低點。StockCharts 用股票舉例，沒有附加密貨幣的成績。規則檔沒有這個變化版。

## 來源

- ThePatternSite：<https://thepatternsite.com/measure.html>
- ThePatternSite：<https://thepatternsite.com/id75.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/double-bottom-reversal.md>
- TradingView：<https://tw.tradingview.com/support/solutions/43000690659/>（延伸閱讀，寫這條時沒有讀這一頁）
- CME Group：<https://www.cmegroup.com/education/courses/technical-analysis/technical-patterns-reversals>
