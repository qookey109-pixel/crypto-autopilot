const {test,expect}=require('@playwright/test');
const url='https://api.pionex.com/api/v1/market/tickers?type=SPOT';
const create=(time)=>({result:true,data:{tickers:[
 {symbol:'BTC_USDT',time,open:'80000',close:'82000',volume:'4',amount:'300000',high:'83000',low:'78000'},
 {symbol:'ETH_USDT',time,open:'2000',close:'1900',volume:'11',amount:'21000',high:'2100',low:'1800'},
 {symbol:'ETH_USDC',time,open:'2000',close:'1900',volume:'11',amount:'21000',high:'2100',low:'1800'}
]}});
test('read-only market shows batch entries, searches, and refreshes at ten seconds',async({page,context})=>{
 let calls=0;
 await context.route(url,route=>{calls++;return route.fulfill({json:create(Date.now()),headers:{'access-control-allow-origin':'*'}});});
 await page.clock.install();
 await page.goto('./pionex-markets.html');
 await expect(page.getByRole('heading',{name:'Pionex 全市場行情'})).toBeVisible();
 await expect(page.getByRole('row')).toHaveCount(4);
 await expect(page.getByTestId('attempts')).toHaveText('1');
 await page.getByRole('searchbox').fill('USDC');
 await expect(page.getByRole('row')).toHaveCount(2);
 await expect(page.getByRole('cell',{name:'ETH_USDC'})).toBeVisible();
 await page.clock.fastForward(10000);
 await expect.poll(()=>calls).toBe(2);
 expect(calls).toBe(2);
});
test('429 Retry-After stops early requests, then a valid batch recovers',async({page,context})=>{
 let calls=0;
 await context.route(url,route=>{calls++;const headers={'access-control-allow-origin':'*','access-control-expose-headers':'retry-after','retry-after':'35'};
 return calls===1?route.fulfill({status:429,headers,body:''}):route.fulfill({json:create(Date.now()),headers});});
 await page.clock.install();
 await page.goto('./pionex-markets.html');
 await expect(page.getByRole('status')).toContainText('限流');
 await page.clock.fastForward(20000);
 expect(calls).toBe(1);
 await page.clock.fastForward(20000);
 await expect(page.getByRole('cell',{name:'BTC_USDT'})).toBeVisible();
 expect(calls).toBe(2);
});
test('hidden tab stops and resumes without requests while hidden',async({page,context})=>{
 let calls=0;
 await context.route(url,route=>{calls++;return route.fulfill({json:create(Date.now()),headers:{'access-control-allow-origin':'*'}});});
 await page.addInitScript(()=>{let h=false;Object.defineProperty(document,'hidden',{get:()=>h});window.setTestHidden=(x)=>{h=x;document.dispatchEvent(new Event('visibilitychange'));};});
 await page.clock.install();
 await page.goto('./pionex-markets.html');
 await expect(page.getByRole('cell',{name:'BTC_USDT'})).toBeVisible();
 await page.evaluate(()=>window.setTestHidden(true));
 await page.clock.fastForward(30000);
 expect(calls).toBe(1);
 await page.evaluate(()=>window.setTestHidden(false));
 await expect.poll(()=>calls).toBe(2);
});
test('two visible tabs share a single ten-second budget and snapshot',async({page,context})=>{
 let calls=0;
 await context.addInitScript(()=>Object.defineProperty(document,'hidden',{get:()=>false}));
 await context.route(url,route=>{calls++;return route.fulfill({json:create(Date.now()),headers:{'access-control-allow-origin':'*'}});});
 const other=await context.newPage();
 await Promise.all([page.goto('./pionex-markets.html'),other.goto('./pionex-markets.html')]);
 await expect(page.getByRole('cell',{name:'BTC_USDT'})).toBeVisible();
 await expect(other.getByRole('cell',{name:'BTC_USDT'})).toBeVisible();
 expect(calls).toBe(1);
 await other.getByRole('button',{name:'檢查更新'}).click();
 expect(calls).toBe(1);
 await other.close();
});
test('provider denial shows a stop, does not use fallback or issue a second call',async({page,context})=>{
 const hosts=[];
 await context.route('https://**/*',route=>{if(new URL(route.request().url()).hostname==='qookey109-pixel.github.io')return route.continue();
  hosts.push(route.request().url());return route.fulfill({status:403,headers:{'access-control-allow-origin':'*'},body:''});
 });
 await page.clock.install();
 await page.goto('./pionex-markets.html');
 await expect(page.getByRole('status')).toContainText('已停止更新');
 await page.clock.fastForward(300000);
 expect(hosts).toEqual([url]);
});
