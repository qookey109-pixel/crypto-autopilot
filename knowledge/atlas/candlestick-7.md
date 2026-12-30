# K 線型態　55–63

[全部圖例](README.md) · [歷史證據](evidence.md) · [回知識庫](../README.md)

左圖為合成行情，截止於確認收盤。右圖為兩種可能的後續，僅示意高低順序。數字以原規則計算，最多顯示六位小數，未假定成交。回放另看下一根開盤，已越過目標或停損就跳過，持有時同棒雙觸先算停損。點選原規則可查訊號、期限和出場依據。

<a id="three_inside_no_gap"></a>

## 三內部（無跳空版）

[查原規則](../entries/candlestick/three_inside_no_gap.md) · [對照三內部（內困三日）](candlestick-6.md#three_inside)

第二根邊界可貼齊首根，但不能穿出。第三根仍要越過首根開盤，不能在第二根收完就回填確認。

![三內部（無跳空版）的合成行情及判讀](figures/three_inside_no_gap.svg)

第 23 根確認收盤 **80.5**。本例模擬做多，最長持有 10 根。若先達目標 88.226064，則觸及目標價。若先碰停損 76.636968，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過這三根的極值。

<a id="three_line_strike"></a>

## 三線打擊

[查原規則](../entries/candlestick/three_line_strike.md) · [對照三隻烏鴉](candlestick-6.md#three_black_crows)

先找連續三根同向推進，再量第四根是否整段反吞。不要把前三根的方向直接延伸到第四根之後。

![三線打擊的合成行情及判讀](figures/three_line_strike.svg)

第 26 根確認收盤 **150.57**。本例模擬做多，最長持有 10 根。若先達目標 150.962142，則觸及目標價。若先碰停損 150.373929，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過第四根的極值，往反方向走。

<a id="three_methods_no_gap"></a>

## 三法（無跳空版）

[查原規則](../entries/candlestick/three_methods_no_gap.md) · [對照上升／下降三法](candlestick-5.md#rising_falling_three_methods)

先固定 ATR 容許的越界量，再檢查三根修正與第五根收盤。看完結局才放寬邊界會挑到漂亮樣本。

![三法（無跳空版）的合成行情及判讀](figures/three_methods_no_gap.svg)

第 25 根確認收盤 **126**。本例模擬做多，最長持有 10 根。若先達目標 138.765341，則觸及目標價。若先碰停損 119.61733，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過長 K 的另一端。

<a id="three_outside"></a>

## 三外部（外困三日）

[查原規則](../entries/candlestick/three_outside.md) · [對照吞噬](candlestick-2.md#engulfing)

第二根吞噬後，第三根要再往同方向收得更遠。若第三根回到區間，兩根版仍可能成立，三根版則沒有確認。

![三外部（外困三日）的合成行情及判讀](figures/three_outside.svg)

第 26 根確認收盤 **114.61**。本例模擬做多，最長持有 10 根。若先達目標 129.726677，則觸及目標價。若先碰停損 107.051661，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤回到吞噬那根 K 的另一端之外。

<a id="three_outside_no_gap"></a>

## 三外部（無跳空版）

[查原規則](../entries/candlestick/three_outside_no_gap.md) · [對照三外部（外困三日）](candlestick-7.md#three_outside)

連續市場的開收可相接。仍要核對第二根收過首根開盤，第三根再延伸，只有影線突破不夠。

![三外部（無跳空版）的合成行情及判讀](figures/three_outside_no_gap.svg)

第 23 根確認收盤 **82**。本例模擬做多，最長持有 10 根。若先達目標 92.744431，則觸及目標價。若先碰停損 76.627784，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過這三根的極值。

<a id="three_stars_in_the_south"></a>

## 南方三星

[查原規則](../entries/candlestick/three_stars_in_the_south.md) · [對照三隻烏鴉](candlestick-6.md#three_black_crows)

同樣是三根黑 K，這裡低點抬高、振幅縮小，最後一根內縮。三隻烏鴉則是向下推進，不能只數顏色。

![南方三星的合成行情及判讀](figures/three_stars_in_the_south.svg)

第 26 根確認收盤 **97.09**。本例模擬做多，最長持有 10 根。若先達目標 101.314992，則觸及目標價。若先碰停損 94.977504，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤跌破第一根的低點。

<a id="three_white_soldiers"></a>

## 紅三兵（白三兵）

[查原規則](../entries/candlestick/three_white_soldiers.md) · [對照大敵當前（前進受阻）](candlestick-1.md#advance_block)

比較每根收盤和最高價的距離。若第三根小到近乎停滯或上影明顯拉長，檢查是否失去推進力。

![紅三兵（白三兵）的合成行情及判讀](figures/three_white_soldiers.svg)

第 26 根確認收盤 **162.41**。本例模擬做多，最長持有 10 根。若先達目標 176.331942，則觸及目標價。若先碰停損 155.449029，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤跌回第一根白 K 的一半以下。漲完三根才進場，離停損通常很遠。

<a id="thrusting"></a>

## 插入線

[查原規則](../entries/candlestick/thrusting.md) · [對照刺透線](candlestick-5.md#piercing)

畫出第一根黑 K 的實體中點。回升雖進了實體但未過中點，和刺透的收復幅度不同。

![插入線的合成行情及判讀](figures/thrusting.svg)

第 26 根確認收盤 **103.44**。本例模擬放空，最長持有 10 根。若先達目標 89.7237，則觸及目標價。若先碰停損 110.29815，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤漲過黑 K 的一半，這時比較像刺透線。

<a id="tristar"></a>

## 三星

[查原規則](../entries/candlestick/tristar.md) · [對照十字星](candlestick-2.md#doji_star)

要連續三根近乎同價開收，且中間那根位置突出。連著三根低流動性的平價棒不足以確認。

![三星的合成行情及判讀](figures/tristar.svg)

第 26 根確認收盤 **102.73**。本例模擬做多，最長持有 10 根。若先達目標 106.368454，則觸及目標價。若先碰停損 100.910773，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過中間十字線的極值。

[回型態圖解](README.md)
