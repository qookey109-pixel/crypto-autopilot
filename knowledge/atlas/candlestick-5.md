# K 線型態　37–45

[全部圖例](README.md) · [歷史證據](evidence.md) · [回知識庫](../README.md)

左圖為合成行情，截止於確認收盤。右圖為兩種可能的後續，僅示意高低順序。數字以原規則計算，最多顯示六位小數，未假定成交。回放另看下一根開盤，已越過目標或停損就跳過，持有時同棒雙觸先算停損。點選原規則可查訊號、期限和出場依據。

<a id="morning_doji_star"></a>

## 晨星十字

[查原規則](../entries/candlestick/morning_doji_star.md) · [對照晨星（早晨之星）](candlestick-5.md#morning_star)

中間跳低後近乎同價開收，仍要等第三根白 K 深入第一根。單獨的低檔十字不夠。

![晨星十字的合成行情及判讀](figures/morning_doji_star.svg)

第 26 根確認收盤 **87.34**。本例模擬做多，最長持有 10 根。若先達目標 92.806087，則觸及目標價。若先碰停損 84.606957，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤跌破中間十字線的低點。

<a id="morning_star"></a>

## 晨星（早晨之星）

[查原規則](../entries/candlestick/morning_star.md) · [對照晨星十字](candlestick-5.md#morning_doji_star)

中間可有小實體。第三根要量收回第一根實體的比例，教材常用的一半和函式預設值應分開。

![晨星（早晨之星）的合成行情及判讀](figures/morning_star.svg)

第 26 根確認收盤 **111.54**。本例模擬做多，最長持有 10 根。若先達目標 115.79187，則觸及目標價。若先碰停損 109.414065，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤跌破中間小 K 的低點。

<a id="on_neck"></a>

## 頸上線

[查原規則](../entries/candlestick/on_neck.md) · [對照頸內線](candlestick-3.md#in_neck)

反彈只到前低附近。若前一根有明顯下影，前低離前收可能很遠，不能把兩條線視為同價。

![頸上線的合成行情及判讀](figures/on_neck.svg)

第 26 根確認收盤 **113.18**。本例模擬放空，最長持有 10 根。若先達目標 110.096815，則觸及目標價。若先碰停損 114.721592，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤漲進黑 K 的實體。

<a id="piercing"></a>

## 刺透線

[查原規則](../entries/candlestick/piercing.md) · [對照刺透／烏雲（無跳空版）](candlestick-2.md#half_recovery_no_gap)

先查第二根是否開在前低下，再量收回比例。連續開盤恰等於前收時，另查無跳空版。

![刺透線的合成行情及判讀](figures/piercing.svg)

第 26 根確認收盤 **105.2**。本例模擬做多，最長持有 10 根。若先達目標 106.575731，則觸及目標價。若先碰停損 104.512135，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤跌破白 K 的低點。

<a id="rickshaw_man"></a>

## 人力車夫

[查原規則](../entries/candlestick/rickshaw_man.md) · [對照長腳十字](candlestick-4.md#long_legged_doji)

把最高和最低的中點標出，開收接近該中點才有辨別力。若十字偏在一側，對稱性便不足。

![人力車夫的合成行情及判讀](figures/rickshaw_man.svg)

第 26 根確認收盤 **108.9**。只觀察。後續收高、收低或仍在區間內都需另記，原規則沒有方向、停損和目標。

**失效判讀**　單獨出現不構成訊號。

<a id="rising_falling_three_methods"></a>

## 上升／下降三法

[查原規則](../entries/candlestick/rising_falling_three_methods.md) · [對照三法（無跳空版）](candlestick-7.md#three_methods_no_gap)

檢查中間三根的高低是否留在第一根範圍內。允許按波動略微越界的版本，需另外標記。

![上升／下降三法的合成行情及判讀](figures/rising_falling_three_methods.svg)

第 26 根確認收盤 **76.92**。本例模擬做多，最長持有 10 根。若先達目標 78.928123，則觸及目標價。若先碰停損 75.915938，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過第一根長 K 的另一端。

<a id="separating_lines"></a>

## 分離線

[查原規則](../entries/candlestick/separating_lines.md) · [對照反擊線（遭遇線）](candlestick-1.md#counterattack)

對齊開盤價而非收盤價。兩根由相同起點分往不同方向，還要核實第二根順著原趨勢延伸。

![分離線的合成行情及判讀](figures/separating_lines.svg)

第 26 根確認收盤 **176.91**。本例模擬做多，最長持有 10 根。若先達目標 182.239819，則觸及目標價。若先碰停損 174.24509，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤越過第二根的開盤價。

<a id="shooting_star"></a>

## 流星線

[查原規則](../entries/candlestick/shooting_star.md) · [對照倒錘線](candlestick-4.md#inverted_hammer)

先有上升，再有跳高的小實體和長上影。若上影出現在一段跌勢末端，所檢驗的方向完全不同。

![流星線的合成行情及判讀](figures/shooting_star.svg)

第 26 根確認收盤 **102.09**。本例模擬放空，最長持有 10 根。若先達目標 100.366983，則觸及目標價。若先碰停損 102.951509，則風險條件先觸發。到期未碰任一價需另計。

**失效判讀**　收盤站上上影線的高點。

<a id="short_line"></a>

## 短 K 線

[查原規則](../entries/candlestick/short_line.md) · [對照高浪線](candlestick-3.md#high_wave)

實體與兩側影線都要相對短，反映振幅收縮。小實體配上兩根長影，反而是波動劇烈。

![短 K 線的合成行情及判讀](figures/short_line.svg)

第 26 根確認收盤 **107.13**。只觀察。後續收高、收低或仍在區間內都需另記，原規則沒有方向、停損和目標。

**失效判讀**　單獨出現不構成訊號。

[回型態圖解](README.md)
