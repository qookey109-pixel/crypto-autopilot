# 十字線（Doji）

<!-- 由 scripts/build_knowledge_base.py 產生。請改同名的 .json，不要改這個檔。 -->

- **類別：** K 線型態，猶豫
- **方向：** 不分方向
- **用到的指標：** 無
- **TA-Lib：** `CDLDOJI`
- **加密貨幣歷史測試：** 還沒用加密貨幣歷史測過

## 怎麼認

開盤和收盤幾乎一樣，實體極小，影線長短不限。

## 代表什麼

買賣雙方打平，表示猶豫，本身沒有方向。

## 什麼時候失效

單獨出現不構成訊號。要看下一根收在十字線的哪一邊。

## 規則檔怎麼做

只當背景訊息：提醒目前沒有方向。規則檔不提供進場。

## 適合的行情

- **教科書說法：** 不限。任何行情都會出現，沒有特別適合的。
- **實測：** 還沒有。

## 證據

- Bulkowski 的歷史統計：上升中出現，51% 繼續往上；整體表現排 83（共 103 種，1 最好）。接近丟硬幣。
- Bulkowski 的數字來自股票歷史，不是加密貨幣，而且是方向的比例，不是獲利。

## 用在加密貨幣要注意

不靠跳空也會出現：30 萬根開盤等於前收的合成 K 線裡出現 42,082 次。這是次數，和賺不賺無關。

## 來源

- TA-Lib：<https://ta-lib.org/functions/cdldoji.html>（延伸閱讀，寫這條時沒有讀這一頁）
- ThePatternSite：<https://thepatternsite.com/NorthernDoji.html>
- StockCharts ChartSchool：<https://chartschool.stockcharts.com/table-of-contents/chart-analysis/candlestick-charts/candlestick-pattern-dictionary.md>
