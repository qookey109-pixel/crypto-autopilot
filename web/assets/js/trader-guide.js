// When each analyst and fixed strategy enters and leaves, in plain words. The numbers are the
// parameters of the candidate that the name of each entry gives, so the text changes only with
// the candidate. Loaded before research-traders.js.

const TRADER_GUIDES = (() => {
  const day = "每天早上 8 點（台北時間）";
  const atr = "倍平均波幅（ATR14）";
  const exits = (stop, reward) => `停損設在訊號收盤價下方 ${stop} ${atr}，停利是停損距離的 ${reward} 倍。`;
  const trend = (bar, fast, slow, bars) => [
    `${bar} K 線的 EMA${fast} 由下往上穿過 EMA${slow}，並維持 ${bars} 根收盤，下一根開盤買進。`, exits(2.5, 2)];
  const breakout = (bar, window, volume, stop) => [
    `${bar} K 線的收盤第一次高過前 ${window} 根的最高價，而且成交量${volume ? "明顯高於" : "不低於"}最近 20 根的平均，下一根開盤買進。`,
    exits(stop, 2)];
  const reversion = (bar, z) => [
    `${bar} K 線的收盤突然跌到最近 40 根平均的 ${z} 個標準差以下，下一根開盤買進，等它彈回來。`,
    `停損設在訊號收盤價下方 2.5 ${atr}，回到訊號當時的平均價就停利，最多等 5 根。`];
  const trendline = (bar, share) => [
    `${bar} K 線的高點和低點都越來越低時，畫出連接兩個高點的下降趨勢線，收盤突破這條線就在下一根開盤買進。`,
    `停損設在最近的低點，停利抓前一段跌幅的 ${share}%。`];
  const strongest = (coins, days, more) => [
    `${day}找出過去 ${days} 天漲最多的 ${coins} 個幣，分 7 天慢慢換進。只在比特幣高於 50 日平均時持有${more}。`,
    "掉出名單後分 7 天慢慢換掉。比特幣跌破 50 日平均就全部賣出，改持有現金。"];

  const thrust = ["1 小時 K 線出現一根大漲的 K 棒（漲幅至少 1 倍平均波幅），成交量明顯放大，而且價格在 EMA200 之上，下一根開盤買進。", exits(3, 3)];
  const bounce = ["4 小時 K 線的價格原本在最近 20 根區間最低的 20% 裡，收盤回到這一區上方，下一根開盤買進。", exits(2.5, 1)];
  const plunge = reversion("1 小時", 2.5);
  const rise = breakout("1 小時", 55, true, 2);
  return {
    // The analysts that follow the public methods of known traders: first the ones with several
    // methods, then the single methods that they are compared with.
    "cryptocred-full-23703292467a": [
      "先看 4 小時均線：上漲只做多，下跌只做空，方向不明時只用第 1、3、4 招。1. 暴跌兩成以上後，等 4 小時收盤站回前一天高點才買。2. 跌破昨天低點又收回今天開盤價，掛單買。3. 小時收盤跌破日線低點，3 小時內乾脆地站回就買。4. 收盤突破前高後，掛單等七成的深回檔。5. 強趨勢中回碰 20 小時均線後轉強，而且 7 天內比比特幣強，就買。做空相反，第 1 招只做多。",
      "停損都放在這一招的最低點下方。目標多半是前一個日線高點；強趨勢那招分兩半，在賺到停損的 2 倍和 4 倍時出場，走出一倍後停損跟著上移。最久從 1 天到 5 天，看用哪一招。"],
    "aoa-full-5428bd1cc1e4": [
      "只做比特幣和以太幣。價格離 24 小時平均超過 2 倍平均波幅時，在更便宜的地方掛三張一樣大的限價單；上漲時只做多，下跌時只做空，盤整有波動才兩邊都做。另外，連跌三天後分三張反向買，連漲三天後分三張放空，這時風險減半。",
      "三張單共用一個停損，第一張成交前就固定，不再加碼。價格回到平均的一半先出一份，回到平均再出其餘。前一種最多抱 24 小時，後一種最多 48 小時。"],
    "brandt-full-c51fed192d62": [
      "大箱子：價格整理 70 天以上，日線收盤突破箱頂，就在早上 8 點（台北時間）買進。小箱子：已經有一段漲勢，中途整理 28 天後再突破，也買進。跌破時相反，改成放空。其他時候不交易。",
      "連續兩天收盤都在虧就出場；星期五收盤還在虧，也在星期六早上 8 點（台北時間）出場。有賺的分成兩半：一半在第一個壓力停利或轉弱時出場，另一半目標是箱子高度的距離。最多抱 30 天。"],
    "cryptocred-84442b4a4627": [
      "日線的高點和低點都墊高時找做多的機會。價格先跌破昨天低點，又在 4 根 15 分鐘 K 線內收回到昨天低點和今天開盤價之上，就在今天開盤價掛單買進，等 1 小時，沒成交就撤掉。做空相反。",
      "停損放在今天最低點再低一格，停利抓最近的日線高點。早上 8 點（台北時間）換日前沒到價也會平倉。先走出一倍風險後，停損才會跟著上移。"],
    "aoa-1fe1e250a100": [
      "把過去 20 小時的最高和最低價當成箱子。某個小時放量刺破箱底又收回箱內，接下來 30 分鐘內的 15 分鐘 K 線再轉強，就在下一根開盤買進。刺破箱頂時相反，改成放空。",
      "停損放在刺破的最低點再低一格。走到箱子中間先出一半，另一半在接近對面時出場，最多抱 6 小時。"],
    "brandt-cf0c55b3fd6d": [
      "價格在 70 天以上的大箱子裡整理，日線收盤突破箱頂，就在早上 8 點（台北時間）買進。跌破箱底時相反，改成放空。",
      "分成兩半。一半在第一個壓力停利，或創新高後轉弱就出場。另一半目標是箱子高度的距離，8 日平均轉弱後再跌破就出場。最多抱 30 天。"],
    // The earlier analysts.
    "sr-v0-1-0020-42f1bc197121": trend("4 小時", 20, 100, 1),
    "sr-v0-1-0080-db342e6b888e": rise,
    "sr-v0-1-0090-78a250614bee-1d": breakout("日", 20, true, 2),
    "sr-v0-1-0006-be66addde5be-1d": trendline("日", 100),
    "sg-v0-1-b95f15ff712d5994": thrust,
    "sr-v0-1-0042-554ed08fa4f5": plunge,
    "sg-v0-1-c71597865b6116cb": bounce,
    "sr-v0-1-0001-2cc723c70499": [
      "4 小時 K 線的收盤突破前一個高點，但 5 根內又收回到高點下方，代表突破失敗，下一根開盤放空。",
      "停損設在這次突破的最高價，停利抓突破前那段漲幅的 78.6%。"],
    "ranking-28d-10": strongest(10, 28, ""),
    "ranking-14d-5": strongest(5, 14, "，並用 2 倍槓桿"),
    "ranking-14d-10": [
      `${day}比較過去 14 天的漲跌，買漲最多的 10 個，放空漲最少的 10 個，兩邊各用一半的錢，分 7 天慢慢換進。`,
      "掉出名單後分 7 天慢慢換掉，沒有停損和停利。"],
    "fr-d78274c056ec": [
      `${day}比較過去 7 天的資金費率，買最低的三分之一，放空最高的三分之一，分 7 天慢慢換進。`,
      "掉出名單後分 7 天慢慢換掉，沒有停損和停利。"],
    "hedged-funding-10-slots": [
      `${day}檢查一次。最近 3 或 7 天的資金費率換算成一年至少 10% 或 20% 時，買現貨並放空同樣數量的合約。`,
      "換算成一年的費率降到 0% 或 5% 以下時，兩邊一起平倉。價格漲跌大致互相抵銷，主要賺資金費。"],
    "nl-53173c6065ae": [
      "Pionex 上市新的合約時，等第一個完整交易日結束，成交額有 10 萬美元就在早上 8 點（台北時間）放空，同時買進同樣金額的 100 個舊幣。",
      "放空滿 14 天就平倉，沒有停損，所以新幣大漲時會虧損很多。"],
    // The fixed strategies.
    "sr-v0-1-0006-c3d4951cb3af": trend("15 分鐘", 10, 100, 2),
    "sr-v0-1-0014-06261edeeae4": trend("1 小時", 10, 100, 2),
    "sr-v0-1-0021-e10ec762bb8d": trend("4 小時", 10, 50, 2),
    "sr-v0-1-0072-2996e703801b": breakout("15 分鐘", 55, true, 2.5),
    "sr-v0-1-0087-462618ba7e58": breakout("4 小時", 55, false, 1.5),
    "sr-v0-1-0030-b6e5e8694c3e": reversion("15 分鐘", 2.5),
    "sr-v0-1-0053-edffbd3fccad": reversion("4 小時", 2),
    "sg-v0-1-5bea5b95fecb1433": ["1 小時 K 線的 EMA10 在 EMA50 之上時，價格拉回後收盤重新站上 EMA10，下一根開盤買進。", exits(2.5, 2)],
    "sg-v0-1-743ae9c9206508d5": ["4 小時 K 線的價格比 48 根前高出超過 2 倍平均波幅，而且在 EMA200 之上，下一根開盤買進。", exits(2.5, 1)],
    "sg-v0-1-c89c40b2f2d00748": ["1 小時 K 線的布林通道縮到最近 100 根中最窄的 10%，之後收盤突破上緣，而且波動低於平常，下一根開盤買進。", exits(3, 3)],
    "sg-v0-1-3858e7574ff5091b": ["4 小時 K 線的價格比 24 根前高出超過 3 倍平均波幅，而且波動低於平常，下一根開盤買進。", exits(2.5, 1)],
    "sr-v0-1-0001-ca2f68628656": [
      "4 小時 K 線的低點越來越低，但 RSI 的低點變高，代表跌勢變弱。收盤突破連接兩個高點的下降趨勢線，就在下一根開盤買進。",
      "停損設在最近的低點，停利抓前一段跌幅的 78.6%。"]
  };
})();

// The names and characters of the analysts and head traders, by account. They only describe the
// rules above. The records keep the account's own id.
const TRADER_PEOPLE = {
  // Real names, as the owner chose. The page says beside each one that it is a simulated strategy
  // and not that person, so the words here describe the strategy.
  "cryptocred-full": ["CryptoCred", "這套策略先看大方向，再從五招裡挑一招，沒有適合的就不動。"],
  "aoa-full": ["AOA", "這套策略只做兩種大幣，便宜就分批買，太貴就分批空。"],
  "brandt-full": ["Peter Brandt", "這套策略只做圖形突破，看錯就趕快認錯。"],
  "cryptocred": ["CryptoCred（單招版）", "這套策略很有耐心，等別人被掃出場才動手，不追價。"],
  "aoa": ["AOA（單招版）", "這套策略看量說話，進出快，不戀戰。"],
  "brandt": ["Peter Brandt（單招版）", "這套策略沉得住氣，等大型態完成才進場。"],
  "sam": ["Sam", "這套策略在區間裡來回，一格一格慢慢賺。"],
  "hayes": ["Arthur Hayes", "這套策略不猜漲跌，像收房租一樣收資金費。"],
  "gcr": ["GCR", "這套策略在大家太興奮時懷疑，大家恐慌時才撿。"],
  "richmanbtc": ["richmanbtc", "這套策略只相信算得出來的期望值，不憑感覺。"],
  "trend-4h": ["阿順", "順著趨勢走，漲勢確定才跟上，不急著下車。"],
  "breakout-1h": ["小衝", "急性子，價格創新高又放量就追，看錯就停損。"],
  "breakout-1d": ["大山", "沉得住氣，只看日線，等到大突破才動。"],
  "trendline-1d": ["阿線", "愛畫線，跌勢的那條線沒被突破就不出手。"],
  "volume-thrust-1h": ["大聲", "只相信成交量，市場喊得夠大聲才跟著買。"],
  "mean-reversion-1h": ["阿撿", "專撿突然暴跌的便宜貨，彈回來就走。"],
  "range-bounce-4h": ["阿彈", "守在區間底部等反彈，賺一小段就收手。"],
  "failed-breakout-short-4h": ["小疑", "疑心重，專門放空撐不住的假突破。"],
  "strongest-10": ["班長", "只收前十名，大盤不好就全班休息。"],
  "strongest-5-double": ["阿猛", "只押最強的五個，還開 2 倍槓桿，賺賠都大。"],
  "long-short-10": ["天秤", "買強的、空弱的，兩邊放一樣重。"],
  "funding-rank": ["阿算", "精打細算，比誰的資金費率便宜。"],
  "hedged-funding": ["穩穩", "不猜漲跌，兩邊對沖，只想收資金費。"],
  "new-listing-short": ["冷水", "新幣上市大家最熱的時候，專門潑冷水。"],
  "head-strict": ["鐵面", "標準很硬，沒有合格的策略就絕不出手。"],
  "head-bold": ["敢敢", "沒有合格的策略，也敢用最接近的試試看。"]
};

function traderGuide(row) {
  if (row.coinsNow) return [
    "1 小時、4 小時、日 K 線收盤時，先判斷這個幣是上漲、下跌還是方向不明，再從對照表選出過去在同樣狀況下最好的策略。那個策略出現訊號，就在下一根開盤進場。",
    "停損和停利照所選策略的規則。每筆交易下面都寫著當時的狀況和選了哪個策略。"];
  return TRADER_GUIDES[row.candidateId] ?? null;
}
