'use strict';
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const root = path.resolve(__dirname, '../static');
const output = path.resolve(process.env.UI_SCREENSHOTS || 'ui/test-results');
const category = {state:'ok', count:2, active_count:1, unused_count:1, total_bytes:102400,
  active_bytes:null, unused_bytes:null, unique_active_bytes:1024, unique_unused_bytes:2048, reclaimable_bytes:null};
const sample = {enabled:true, state:'ok', collected_at:1796451000, age_seconds:20, stale_after:900,
  host:{state:'ok',cpu_percent:null,memory_percent:40},
  filesystems:[{name:'runner-cache',state:'ok',disk_percent:96,inode_percent:90,disk_total:1024000,disk_available:40960}],
  docker:{state:'ok',categories:{images:category,
      containers:{state:'ok',count:2,active_count:1,unused_count:1,total_bytes:30000,active_bytes:10000,unused_bytes:20000,reclaimable_bytes:null},
      volumes:{state:'ok',count:2,active_count:1,unused_count:1,total_bytes:40000,active_bytes:30000,unused_bytes:10000,reclaimable_bytes:10000,unsupported_driver_count:0},
      build_cache:{state:'ok',count:2,active_count:1,unused_count:1,total_bytes:60000,active_bytes:10000,unused_bytes:50000,shared_bytes:10000,reclaimable_bytes:40000}},
    containers:[{id:'a'.repeat(64),state:'exited',writable_bytes:12000,created_at:1796400000}]},
  trends:{images:{delta_bytes:1024,elapsed_seconds:300}},
  alerts:[{filesystem:'runner-cache',resource:'disk_percent',severity:'critical',value:96}],episodes_total:1};
const server = http.createServer((req,res) => {
  const name = req.url==='/'?'index.html':req.url.slice(1);
  if (!/^[\w/.-]+$/.test(name) || name.includes('..')) return res.writeHead(404).end();
  const file=path.join(root,name);
  if(!fs.existsSync(file)||!fs.statSync(file).isFile()) return res.writeHead(404).end();
  res.setHeader('Content-Type',{'.js':'application/javascript','.json':'application/json','.html':'text/html','.css':'text/css'}[path.extname(file)]||'text/plain');
  res.end(fs.readFileSync(file));
});
async function main() {
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const browser=await chromium.launch({headless:true,...(process.env.CHROMIUM_EXECUTABLE?{executablePath:process.env.CHROMIUM_EXECUTABLE}:{})});
  try {
    for (const width of [1440,390]) {
      let current=structuredClone(sample), mutations=0;
      const page=await browser.newPage({locale:'fr-FR',viewport:{width,height:900}}),errors=[];
      page.on('pageerror',error=>errors.push(error.message));
      await page.route('**/v1/**',route=>{
        if(route.request().method()!=='GET') mutations++;
        if(new URL(route.request().url()).pathname==='/v1/status') return route.fulfill({json:{api_version:1,
          ready:true,agent_version:'2.1.0',cycles_total:4,errors_total:0,actions:{executed:0},containers:[],
          manual_actions:{enabled:false},storage:current}});
        return route.fulfill({status:404});
      });
      await page.goto(`http://127.0.0.1:${server.address().port}/`);
      await page.waitForFunction(()=>!document.querySelector('#storage-panel').hidden);
      await page.locator('#auto').uncheck();
      assert.equal(await page.locator('#storage-title').textContent(),'Stockage Docker');
      assert.match(await page.locator('#storage-alerts').textContent(),/Critique.*runner-cache.*96/);
      assert.match(await page.locator('[data-category="images"]').textContent(),/Inconnu/);
      assert.match(await page.locator('#storage-host').textContent(),/Inconnu/);
      assert.equal(await page.locator('#storage-panel').getAttribute('aria-labelledby'),'storage-title');
      await page.locator('#storage-container-details summary').click();
      assert.match(await page.locator('#storage-containers').textContent(),/Arrêté/);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      fs.mkdirSync(output,{recursive:true});
      await page.screenshot({path:path.join(output,`storage-fr-${width}.png`),fullPage:true});
      await page.locator('#web-language').selectOption('en');
      assert.equal(await page.locator('#storage-title').textContent(),'Docker storage');
      assert.match(await page.locator('#storage-panel').textContent(),/Unique unused layers/);
      assert.match(await page.locator('#storage-panel').textContent(),/1 object/);
      await page.screenshot({path:path.join(output,`storage-en-${width}.png`),fullPage:true});
      // Large text and long object identities must not create horizontal scrolling.
      await page.addStyleTag({content:'html {font-size: 24px}'});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      for (const state of ['permission_denied','unsupported','timeout','response_too_large','stale']) {
        current.state=state;
        await page.locator('#refresh').click();
        await page.waitForFunction(value=>document.querySelector('#storage-state').textContent===value,
          {permission_denied:'Permission denied',unsupported:'Not supported',timeout:'Collection timed out',response_too_large:'Response limit exceeded',stale:'Stale measurement'}[state]);
        assert.equal(await page.locator('#storage-categories article').count(),0);
        assert.equal(await page.locator('#storage-alerts li').count(),0);
      }
      current=structuredClone(sample);current.filesystems[0].name='<img src=x onerror=alert(1)>';
      await page.locator('#refresh').click();
      await page.waitForFunction(()=>document.querySelector('#storage-filesystems').textContent.includes('<img'));
      assert.equal(await page.locator('#storage-filesystems img').count(),0);
      current.enabled=false;await page.locator('#refresh').click();
      await page.waitForFunction(()=>document.querySelector('#storage-panel').hidden);
      assert.equal(mutations,0);assert.deepEqual(errors,[]);
      await page.close();
    }
    console.log('Storage: FR/EN, desktop/mobile, enlarged text, freshness, unknowns, escaping and read-only checks passed');
  } finally {await browser.close();server.close();}
}
main().catch(error=>{console.error(error);server.close();process.exitCode=1;});
