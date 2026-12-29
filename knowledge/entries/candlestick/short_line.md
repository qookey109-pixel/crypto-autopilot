# 短 K 線（Short line candle）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，猶豫
- **方向：** 不分方向
- **用到的指標：** 無
- **TA-Lib：** `CDLSHORTLINE`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

實體和影線都比最近平均短。

## 代表什麼

市場安靜，沒有方向。主要用來當其他型態的零件。

## 什麼時候失效

單獨出現不構成訊號。

## 規則檔怎麼做

只當背景訊息：提醒目前沒有方向。規則檔不提供進場。

## 適合的行情

- **教科書說法：** 不限。任何行情都會出現，沒有特別適合的。
- **實測：** 還沒有。

## 證據

- 讀到的來源沒有提供統計數字。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 97,849 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdlshortline.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
