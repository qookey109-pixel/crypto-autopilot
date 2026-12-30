# 43 欄模型輸入對照

<!-- 由 scripts/build_knowledge_base.py 產生，請修改研究索引或特徵對照檔。 -->

[回總目錄](../README.md) · [預測方法](prediction.md) · [欄位設定](features.json)

下表對照固定版本公開教材的 BTC/JPY 15 分鐘範例。每個函式只列一次，多輸出按函式順序排列。最後按欄名排序後才是完整輸入。這是研究用的特徵清單，與模型權重、進場訊號分開。

- H、L、C、V 分別是最高價、最低價、收盤價和成交量，M = (H + L) / 2，X 代表該欄原始輸出。
- 每列只使用當時已收盤的資料，暖機期缺值保留為空。STOCHF 只取第一欄。ATR 用於計算掛單距離，未列入這 43 欄。
- 同名只表示能查回相關概念。週期、輸出和縮放仍以此處的欄位設定為準。表中「補充」只解釋模型如何取值，不會新增同義指標。

| 教材欄位 | 輸入 | TA-Lib 與參數 | 轉換 | 知識庫 |
| --- | --- | --- | --- | --- |
| `ADX` | H L C | `ADX(timeperiod=14)` | 原值 | [平均趨向指標](../entries/indicator/adx.md) |
| `ADXR` | H L C | `ADXR(timeperiod=14)` | 原值 | [平均趨向評級](../entries/indicator/adxr.md) |
| `APO` | C | `APO(fastperiod=12, slowperiod=26, matype=0)` | X/C | [絕對價格震盪](../entries/indicator/apo.md) |
| `AROON_aroondown`、`AROON_aroonup` | H L | `AROON(timeperiod=14)` | 原值 | [阿隆指標](../entries/indicator/aroon.md) |
| `AROONOSC` | H L | `AROONOSC(timeperiod=14)` | 原值 | [阿隆震盪](../entries/indicator/aroon_oscillator.md) |
| `BBANDS_upperband`、`BBANDS_middleband`、`BBANDS_lowerband` | C | `BBANDS(timeperiod=5, nbdevup=2, nbdevdn=2, matype=0)` | (X−M)/C | [布林帶](../entries/indicator/bollinger_bands.md) |
| `BETA` | H L | `BETA(timeperiod=5)` | 原值 | 補充 |
| `CCI` | H L C | `CCI(timeperiod=14)` | 原值 | [順勢指標](../entries/indicator/cci.md) |
| `DEMA` | C | `DEMA(timeperiod=30)` | (X−M)/C | [雙指數移動平均](../entries/indicator/dema.md) |
| `DX` | H L C | `DX(timeperiod=14)` | 原值 | 補充 |
| `EMA` | C | `EMA(timeperiod=30)` | (X−M)/C | [指數移動平均](../entries/indicator/ema.md) |
| `HT_DCPERIOD` | C | `HT_DCPERIOD()` | 原值 | [主導週期長度](../entries/indicator/dominant_cycle.md) |
| `HT_DCPHASE` | C | `HT_DCPHASE()` | 原值 | 補充 |
| `HT_PHASOR_inphase`、`HT_PHASOR_quadrature` | C | `HT_PHASOR()` | X/C | 補充 |
| `HT_TRENDLINE` | C | `HT_TRENDLINE()` | (X−M)/C | [希爾伯特趨勢線](../entries/indicator/ht_trendline.md) |
| `HT_TRENDMODE` | C | `HT_TRENDMODE()` | 原值 | [趨勢／週期模式](../entries/indicator/trend_mode.md) |
| `KAMA` | C | `KAMA(timeperiod=30)` | (X−M)/C | [考夫曼自適應平均](../entries/indicator/kama.md) |
| `LINEARREG` | C | `LINEARREG(timeperiod=14)` | (X−C)/C | [線性迴歸線](../entries/indicator/linear_regression.md) |
| `LINEARREG_ANGLE` | C | `LINEARREG_ANGLE(timeperiod=14)` | 原值 | 補充 |
| `LINEARREG_INTERCEPT` | C | `LINEARREG_INTERCEPT(timeperiod=14)` | (X−C)/C | 補充 |
| `LINEARREG_SLOPE` | C | `LINEARREG_SLOPE(timeperiod=14)` | X/C | [線性迴歸斜率](../entries/indicator/linear_slope.md) |
| `MA` | C | `MA(timeperiod=30, matype=0)` | (X−M)/C | 補充 |
| `MACD_macd`、`MACD_macdsignal`、`MACD_macdhist` | C | `MACD(fastperiod=12, slowperiod=26, signalperiod=9)` | X/C | [MACD](../entries/indicator/macd.md) |
| `MFI` | H L C V | `MFI(timeperiod=14)` | 原值 | [資金流量指標](../entries/indicator/mfi.md) |
| `MIDPOINT` | C | `MIDPOINT(timeperiod=14)` | (X−M)/C | 補充 |
| `MOM` | C | `MOM(timeperiod=10)` | X/C | [動量](../entries/indicator/momentum.md) |
| `RSI` | C | `RSI(timeperiod=14)` | 原值 | [相對強弱指標](../entries/indicator/rsi.md) |
| `STDDEV` | C | `STDDEV(timeperiod=5, nbdev=1)` | X/C | [標準差](../entries/indicator/standard_deviation.md) |
| `STOCH_slowk`、`STOCH_slowd` | H L C | `STOCH(fastk_period=5, slowk_period=3, slowk_matype=0, slowd_period=3, slowd_matype=0)` | 原值 | [慢速隨機指標](../entries/indicator/stochastic.md) |
| `STOCHF_fastk` | H L C | `STOCHF(fastk_period=5, fastd_period=3, fastd_matype=0)` | 原值 | [快速隨機指標](../entries/indicator/stochastic_fast.md) |
| `T3` | C | `T3(timeperiod=5, vfactor=0)` | (X−M)/C | [T3 平均](../entries/indicator/t3.md) |
| `TEMA` | C | `TEMA(timeperiod=30)` | (X−M)/C | [三重指數移動平均](../entries/indicator/tema.md) |
| `TRIMA` | C | `TRIMA(timeperiod=30)` | (X−M)/C | [三角移動平均](../entries/indicator/trima.md) |
| `ULTOSC` | H L C | `ULTOSC(timeperiod1=7, timeperiod2=14, timeperiod3=28)` | 原值 | [終極震盪](../entries/indicator/ultimate_oscillator.md) |
| `WILLR` | H L C | `WILLR(timeperiod=14)` | 原值 | [威廉指標](../entries/indicator/williams_r.md) |
| `WMA` | C | `WMA(timeperiod=30)` | (X−M)/C | [加權移動平均](../entries/indicator/wma.md) |

## 容易混淆的輸入

- **BETA**　用同一商品的高價與低價兩條序列，順序固定，並非相對其他大盤的風險值。
- **DX**　方向性指數。保留當期方向強度，不能用平滑後的 ADX 代替。
- **HT_DCPHASE**　主導週期相位以角度表示，跨過一圈時要注意數值跳變。
- **HT_PHASOR**　同相與正交分量各占一欄，兩者都除以收盤。
- **LINEARREG_ANGLE**　迴歸線角度保留原值。量尺改變也會影響角度。
- **LINEARREG_INTERCEPT**　取擬合直線的截距，與期末擬合值分欄。
- **MA**　matype=0 對應簡單移動平均，沿用 SMA 概念，僅保留教材欄名 MA。
- **MIDPOINT**　取收盤序列的區間中點。現有 MIDPRICE 取最高價與最低價，不能互換。

[簡單移動平均](../entries/indicator/sma.md)、[區間中點](../entries/indicator/midprice.md)

來源　[限價模型公開教材](https://github.com/richmanbtc/mlbot_tutorial/blob/227af4bb3b29e756752f83fa9184904224f7cd15/work/tutorial.ipynb) · [TA-Lib 函式表](https://ta-lib.org/functions/)
