# 長腳十字（Long-legged doji）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，觀望
- **方向：** 不分方向
- **用到的指標：** 無
- **TA-Lib：** `CDLLONGLEGGEDDOJI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

十字線，至少一邊的影線很長。

## 代表什麼

波動大但沒有結果，表示強烈猶豫。

## 什麼時候失效

單獨出現不構成訊號。

## 規則檔怎麼做

只當背景訊息：提醒目前沒有方向。規則檔不提供進場。

## 適合的行情

- **教科書說法：** 不限。任何行情都會出現，沒有特別適合的。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：不限先前走勢，51% 繼續往上；整體表現排 37（共 103 種，1 最好）。接近丟硬幣。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 28,239 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdllongleggeddoji.html>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://www.thepatternsite.com/LongLegDoji.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
