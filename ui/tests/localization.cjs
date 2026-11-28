'use strict';
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const root = path.resolve(__dirname, '../static');
const output = path.resolve(process.env.UI_SCREENSHOTS || 'ui/test-results');
const catalogs = Object.fromEntries(['en','fr'].map(lang => [lang, JSON.parse(fs.readFileSync(path.join(root, `locales/ai-${lang}.json`)))]));
function flatten(value, prefix = '') {
  return Object.fromEntries(Object.entries(value).flatMap(([key,item]) => typeof item === 'string' ? [[prefix+key,item]] : Object.entries(flatten(item,prefix+key+'.'))));
}
const en = flatten(catalogs.en), fr = flatten(catalogs.fr);
assert.deepEqual(Object.keys(fr).sort(), Object.keys(en).sort());
for (const key of Object.keys(en)) assert.deepEqual([...fr[key].matchAll(/{{(.*?)}}/g)].map(x=>x[1]).sort(), [...en[key].matchAll(/{{(.*?)}}/g)].map(x=>x[1]).sort(), key);
const server = http.createServer((req,res) => {
  const filename = req.url === '/' ? 'index.html' : req.url === '/logs' ? 'logs.html' : req.url.slice(1);
  if (!/^[\w/.-]+$/.test(filename) || filename.includes('..')) return res.writeHead(404).end();
  const file = path.join(root,filename);
  if (!fs.existsSync(file) || !fs.statSync(file).isFile()) return res.writeHead(404).end();
  res.setHeader('Content-Type', {'.js':'application/javascript','.json':'application/json','.html':'text/html','.css':'text/css'}[path.extname(file)] || 'text/plain');
  res.end(fs.readFileSync(file));
});
async function main() {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const browser = await chromium.launch({headless:true, ...(process.env.CHROMIUM_EXECUTABLE ? {executablePath:process.env.CHROMIUM_EXECUTABLE} : {})});
  try {
    for (const width of [1440,390]) {
      const page = await browser.newPage({locale:'fr-FR',viewport:{width,height:900}});
      const errors=[]; page.on('pageerror',e=>errors.push(e.message));
      let mutations=0;
      const id='a'.repeat(64);
      await page.route('**/v1/**',route=>{
        if (route.request().method() !== 'GET') mutations++;
        const pathname=new URL(route.request().url()).pathname;
        if (pathname==='/v1/auth/info') return route.fulfill({status:404});
        if (pathname==='/v1/status') return route.fulfill({json:{api_version:1,ready:true,agent_version:'2.0.3',audit_enabled:true,cycles_total:2,errors_total:2,actions:{executed:0},containers:[{id,name:'original-container',status:'running',health:'healthy',cpu_percent:1.5,mem_usage:1024,mem_limit:2048,mem_percent:50}],manual_actions:{enabled:true,allowed_states:{restart:['running']},recent:[]}}});
        if(pathname==='/v1/audit') return route.fulfill({json:{records:[{timestamp:'2026-11-28T12:00:00Z',event_id:'event1',category:'action',action:'restart',event:'completed',result:'succeeded',source:'manual',container_id:id,container_name:'original-container',actor:'operator',reason:'original_raw_reason',correlation_id:'correlation'}],page_cursor:'first',next_cursor:null}});
        return route.fulfill({status:404});
      });
      const origin=`http://127.0.0.1:${server.address().port}`;
      await page.goto(origin);
      await page.waitForFunction(()=>document.querySelector('.container-row'));
      assert.equal(await page.locator('html').getAttribute('lang'),'fr');
      assert.match(await page.locator('#page-title').textContent(),/Une vue claire/);
      assert.match(await page.locator('#errors').textContent(),/2 échecs/);
      assert.match(await page.locator('.container-row').textContent(),/original-container.*En cours.*Santé : sain/s);
      assert.match(await page.locator('.metric-value').first().textContent(),/1,5/);
      fs.mkdirSync(output,{recursive:true});
      await page.screenshot({path:path.join(output,`overview-fr-${width}.png`),fullPage:true});
      await page.locator('[data-action=restart]').click();
      await page.locator('#web-language').evaluate(e=>window.MonitAIText.select('en'));
      assert.match(await page.locator('#confirm-title').textContent(),/Restart container/);
      await page.locator('#confirm button[value=cancel]').click();
      assert.equal(mutations,0);
      await page.reload();
      await page.waitForFunction(()=>document.querySelector('#web-language')?.value==='en');
      assert.equal(await page.locator('html').getAttribute('lang'),'en');
      await page.goto(origin+'/logs');
      await page.waitForFunction(()=>document.querySelector('.log-event'));
      await page.locator('#log-filters select[name=result]').selectOption('succeeded');
      await page.locator('#log-filters button[type=submit]').click();
      await page.waitForFunction(()=>document.querySelector('.log-event'));
      await page.locator('#web-language').selectOption('fr');
      assert.match(await page.locator('.log-event h3').textContent(),/Redémarrer.*Terminé/);
      assert.equal(await page.locator('#log-filters select[name=result]').inputValue(),'succeeded');
      assert.match(await page.locator('#active-log-filters').textContent(),/Résultat.*Réussi/);
      assert.match(await page.locator('.log-reason').textContent(),/original_raw_reason/);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      if (width<720) {
        const title=await page.locator('.log-event h3').boundingBox();
        const details=await page.locator('.log-event summary').boundingBox();
        assert.ok(details.y >= title.y + title.height, 'journal details must not overlap the translated title');
      }
      await page.screenshot({path:path.join(output,`journal-fr-${width}.png`),fullPage:true});
      assert.equal(mutations,0);
      assert.deepEqual(errors,[]);
      await page.close();
    }
    const page=await browser.newPage({locale:'de-DE'});
    await page.goto(`http://127.0.0.1:${server.address().port}/logs`);
    await page.waitForFunction(()=>window.MonitAIText?.available);
    assert.equal(await page.evaluate(()=>window.MonitAIText.language),'en');
    assert.equal(await page.evaluate(()=>window.MonitAIText.t(['missing.key','auth.language'])),catalogs.en.auth.language);
    await page.close();
    const fallback=await browser.newPage({locale:'fr-FR'});
    await fallback.route('**/locales/ai-fr.json',route=>route.fulfill({status:503}));
    await fallback.goto(`http://127.0.0.1:${server.address().port}/logs`);
    await fallback.waitForFunction(()=>window.MonitAIText?.available);
    assert.equal(await fallback.locator('html').getAttribute('lang'),'en');
    await fallback.close();
    console.log(`Localization: ${Object.keys(en).length} matching keys; desktop/mobile FR/EN, persistence, filters, raw data and zero mutations passed.`);
  } finally { await browser.close(); server.close(); }
}
main().catch(error=>{console.error(error);server.close();process.exitCode=1;});
