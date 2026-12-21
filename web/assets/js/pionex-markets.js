'use strict';
const endpoint='https://api.pionex.com/api/v1/market/tickers?type=SPOT';
const key='pionex-spot-view-v1', lock=key, min=10000, staleLimit=30000, maxBody=2000000;
const $=s=>document.getElementById(s);
const blank=()=>({next:0,time:0,attempts:0,bytes:0,fail:0,message:'等待第一次更新',rows:[]});
let storageOK=true,timer,busy=false;
function get(){
 try {return JSON.parse(localStorage.getItem(key))||blank();}
 catch {storageOK=false;return blank();}
}
function put(state){
 try {localStorage.setItem(key,JSON.stringify(state));return true;}
 catch {storageOK=false;return false;}
}
function number(s){return typeof s==='string'&&s.trim()!==''&&Number.isFinite(Number(s))&&Number(s)>=0?Number(s):null;}
function decode(raw){
 const d=JSON.parse(raw);
 if(d.result!==true||!Array.isArray(d.data?.tickers)||!d.data.tickers.length||d.data.tickers.length>10000)throw Error('format');
 const seen=new Set();
 return d.data.tickers.map(row=>{
  const symbol=row?.symbol, close=number(row?.close);
  if(typeof symbol!=='string'||!/^[A-Z0-9_\-]{3,100}$/.test(symbol)||seen.has(symbol)||close===null)throw Error('format');
  seen.add(symbol);
  const open=number(row.open), vol=number(row.volume);
  return {symbol,close,change:open>0?(close/open-1)*100:null,vol,high:number(row.high),low:number(row.low)};
 });
}
const fmt=new Intl.NumberFormat('zh-TW',{maximumSignificantDigits:10});
const show=x=>Number.isFinite(x)?fmt.format(x):'—';
const timestamp=new Intl.DateTimeFormat('zh-TW',{timeZone:'Asia/Taipei',dateStyle:'short',timeStyle:'medium'});
function render(){
 const s=get();const old=s.time&&Date.now()-s.time>=staleLimit;
 const status=!storageOK?'網站儲存不可用，已停止更新':!navigator.locks?'此瀏覽器不支援跨分頁去重，已停止更新':!navigator.onLine?'網路離線，已暫停':document.hidden?'背景分頁，已暫停':s.message;
 $('status').textContent=status+(old?'｜快照已過期':'');
 $('updated').textContent=s.time?timestamp.format(new Date(s.time))+'（台灣）':'尚未取得';
 $('attempts').textContent=String(s.attempts);
 $('bytes').textContent=fmt.format(s.bytes)+' B';
 const search=$('search').value.trim().toUpperCase(), by=$('sort').value;
 const all=s.rows||[], list=all.filter(row=>row.symbol.includes(search));
 list.sort((a,b)=>(by==='symbol'?0:(b[by]??-Infinity)-(a[by]??-Infinity))||a.symbol.localeCompare(b.symbol));
 $('summary').textContent=all.length?'顯示 '+list.length+'／'+all.length+' 個交易對':'尚未取得交易對。';
 const rows=document.createDocumentFragment();
 for(const x of list){
  const tr=document.createElement('tr');
  for(const value of [x.symbol,show(x.close),x.change===null?'—':x.change.toFixed(2)+'%',show(x.high),show(x.low),show(x.vol)]){
   const cell=document.createElement('td');cell.textContent=value;tr.append(cell);
  }
  rows.append(tr);
 }
 $('rows').replaceChildren(rows);
}
async function boundedText(response){
 const r=response.body?.getReader();
 if(!r)throw Error('missing body');
 const dec=new TextDecoder(), pieces=[];let n=0;
 try {for(;;){const x=await r.read();if(x.done)break;n+=x.value.byteLength;if(n>maxBody){await r.cancel();throw Error('too large');}pieces.push(dec.decode(x.value,{stream:true}));}
 pieces.push(dec.decode());return {text:pieces.join(''),n};}
 finally {r.releaseLock();}
}
function retryDelay(v,now){
 if(!v)return 60000;
 const ms=/^\s*\d+\s*$/.test(v)?Number(v)*1000:Date.parse(v)-now;
 return Number.isFinite(ms)?Math.max(10000,ms):60000;
}
function schedule(){
 clearTimeout(timer);
 if(!storageOK||!navigator.locks||document.hidden||!navigator.onLine)return;
 const s=get();
 if(s.blocked)return;
 timer=setTimeout(tick,Math.max(250,Math.min(10000,s.next-Date.now())));
}
async function tick(){
 clearTimeout(timer);
 if(busy||document.hidden||!navigator.onLine||!navigator.locks||!storageOK){render();return;}
 busy=true;
 try{
  await navigator.locks.request(lock,{ifAvailable:true},async held=>{
   if(!held||document.hidden||!navigator.onLine)return;
   const s=get(), now=Date.now();
   if(!storageOK||s.blocked||s.next>now)return;
   s.attempts++;s.next=now+min;
   if(!put(s))return;
   const ac=new AbortController(), timeout=setTimeout(()=>ac.abort(),8000);
   try{
    const res=await fetch(endpoint,{credentials:'omit',mode:'cors',cache:'no-store',redirect:'error',signal:ac.signal});
    if(res.status===429){
      s.next=Date.now()+retryDelay(res.headers.get('Retry-After'),Date.now());
      s.message='來源限流，依 Retry-After 等待（無標頭時至少 60 秒）';return;
    }
    if(res.status===403){s.blocked=true;s.message='來源拒絕存取，已停止更新；不切換代理或資料源';return;}
    if(!res.ok)throw Error('HTTP '+res.status);
    const b=await boundedText(res);
    s.bytes+=b.n;s.rows=decode(b.text);s.fail=0;s.time=Date.now();s.message='已更新公開現貨行情';
   }catch{
    s.fail++;s.next=Date.now()+Math.min(300000,30000*2**Math.min(s.fail-1,4));
    s.message='無法取得或驗證資料（連線、跨網域或內容錯誤）；保留上次成功資料並退避';
   }finally{clearTimeout(timeout);put(s);}
  });
 }catch{storageOK=false;}
 finally{busy=false;render();schedule();}
}
$('search').addEventListener('input',render);
$('sort').addEventListener('change',render);
$('retry').addEventListener('click',tick);
document.addEventListener('visibilitychange',()=>document.hidden?(clearTimeout(timer),render()):tick());
window.addEventListener('storage',e=>{if(e.key===key){render();schedule();}});
window.addEventListener('online',tick);
window.addEventListener('offline',()=>{clearTimeout(timer);render();});
render();tick();
