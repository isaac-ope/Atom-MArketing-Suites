const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const origin='http://127.0.0.1:3000';
const root=path.resolve('public');
const docs=path.join(root,'docs');
const dirs=fs.readdirSync(path.join(docs,'guides'),{withFileTypes:true}).filter(x=>x.isDirectory()).map(x=>x.name);
const routes=['/docs/',...dirs.map(id=>'/docs/guides/'+id+'/')];
const htmlByRoute=new Map(routes.map(route=>[route,fs.readFileSync(path.join(root,route,'index.html'),'utf8')]));
function assertTarget(href){
  const url=new URL(href,origin);
  if(url.origin!==origin||!url.pathname.startsWith('/docs/'))return;
  const html=htmlByRoute.get(url.pathname);assert.ok(html,'Missing article '+url.pathname);
  if(url.hash)assert.ok(html.includes('id="'+url.hash.slice(1)+'"'),'Missing anchor '+href);
}
for(const [route,html] of htmlByRoute){
  assert.equal((html.match(/<h1>/g)||[]).length,1,route+' should have one h1');
  for(const href of html.matchAll(/href="([^"]+)"/g)){
    if(href[1].startsWith('/docs/')&&!href[1].startsWith('/docs/assets/'))assertTarget(href[1]);
    if(href[1].startsWith('#'))assertTarget(route+href[1]);
  }
}
const ctx=vm.createContext({});vm.runInContext(fs.readFileSync('public/js/docs-links.js','utf8'),ctx);
for(const target of [...Object.values(ctx.AtomDocs.modules),...Object.values(ctx.AtomDocs.cards)])assertTarget(ctx.AtomDocs.url(target));
(async()=>{
  fs.mkdirSync('docs-browser-artifacts',{recursive:true});
  const browser=await chromium.launch({headless:true});
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  await context.grantPermissions(['clipboard-read','clipboard-write'],{origin});
  const page=await context.newPage(),errors=[],external=[],policyErrors=[];
  page.on('console',msg=>{if(msg.type()==='error'&&/Content Security Policy|Refused to (load|execute|apply|connect)/i.test(msg.text()))policyErrors.push(msg.text());});
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{const u=new URL(r.url());if(u.protocol.startsWith('http')&&!['127.0.0.1','localhost'].includes(u.hostname))external.push(u.hostname);});
  try{
    for(const route of routes){const res=await fetch(origin+route);assert.equal(res.status,200,route);}
    for(const href of fs.readFileSync('public/index.html','utf8').matchAll(/href="(\/docs\/[^"\s]*)"/g))assertTarget(href[1]);
    if(process.env.DOCS_VERIFY_NGINX==='1'){
      const h=await fetch(origin+'/docs/');assert.ok(h.headers.get('content-security-policy')?.includes("script-src 'self'"));
      assert.equal((await fetch(origin+'/docs/does-not-exist/')).status,404);
      const vendor=await fetch(origin+'/docs/assets/vendor/mermaid.esm.min.mjs');assert.equal(vendor.status,200);assert.match(vendor.headers.get('content-type')||'',/javascript/);
      const spec=await fetch(origin+'/openapi.json');assert.equal(spec.status,200);assert.ok((await spec.json()).paths['/api/operations/overview']);
    }
    const noJS=await browser.newContext({javaScriptEnabled:false});const staticPage=await noJS.newPage();await staticPage.goto(origin+'/docs/guides/quickstart/');await staticPage.getByRole('heading',{name:'Your first marketing workflow',level:1}).waitFor();await staticPage.getByText('Mermaid source',{exact:true}).waitFor();await noJS.close();
    await page.goto(origin+'/docs/');
    await page.getByRole('heading',{name:'Marketing documentation',level:1}).waitFor();
    await page.evaluate(()=>document.fonts.ready);
    assert.equal(await page.evaluate(()=>document.fonts.check('400 15px Jost')),true);
    await page.screenshot({path:'docs-browser-artifacts/home-desktop.png',fullPage:true});
    await page.keyboard.press('Control+k');
    await page.locator('#docs-query').fill('reconcile campaign');
    await page.locator('.docs-search-result').first().waitFor();
    const found=await page.locator('.docs-search-result').allTextContents();
    assert.ok(found.some(x=>/Advertising controls/.test(x)),found.join(' | '));
    await page.keyboard.press('ArrowDown');await page.keyboard.press('ArrowUp');
    await page.keyboard.press('Enter');
    await page.waitForURL('**/docs/guides/advertising/**');
    await page.locator('.diagram-view svg').waitFor();
    await page.screenshot({path:'docs-browser-artifacts/advertising-desktop.png',fullPage:true});
    await page.goto(origin+'/docs/guides/self-host/#accounts');
    await page.locator('#accounts [data-copy-code]').click();
    assert.ok((await page.evaluate(()=>navigator.clipboard.readText())).includes('app.local_admin create'));
    await page.screenshot({path:'docs-browser-artifacts/self-host-desktop.png',fullPage:true});
    // All diagrams must render from the local vendored bundle.
    for(const [route,html] of htmlByRoute){
      const n=(html.match(/class="docs-diagram"/g)||[]).length;if(!n)continue;
      await page.goto(origin+route);
      await page.waitForFunction(count=>document.querySelectorAll('.diagram-view:not([hidden]) svg').length===count,n);
    }
    await page.goto(origin+'/docs/guides/api-reference/#endpoint-browser');
    await page.getByRole('searchbox',{name:'Filter API endpoints'}).waitFor();
    await page.getByRole('searchbox',{name:'Filter API endpoints'}).fill('operations/overview');
    await page.locator('.api-operation summary').first().click();
    await page.getByText('/api/operations/overview',{exact:true}).waitFor();
    await page.screenshot({path:'docs-browser-artifacts/api-desktop.png',fullPage:true});
    await page.goto(origin+'/docs/guides/agents/');
    await page.locator('.diagram-view svg').waitFor();
    await page.getByRole('button',{name:'Toggle documentation theme'}).click();
    await page.waitForFunction(()=>document.documentElement.dataset.theme==='dark'&&document.querySelector('.diagram-view svg'));
    await page.screenshot({path:'docs-browser-artifacts/agents-dark-desktop.png',fullPage:true});
    await page.setViewportSize({width:390,height:844});
    await page.goto(origin+'/docs/guides/agents/#builder');
    await page.locator('.docs-mobile-nav summary').click();
    await page.getByRole('navigation',{name:'Mobile documentation'}).getByRole('link',{name:'Your first marketing workflow',exact:true}).click();
    await page.getByRole('heading',{name:'Your first marketing workflow',level:1}).waitFor();
    await page.locator('.diagram-view svg').waitFor();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.screenshot({path:'docs-browser-artifacts/quickstart-mobile-dark.png',fullPage:true});
    await page.setViewportSize({width:1440,height:1000});
    await page.goto(origin+'/docs/guides/agents/');
    await page.getByRole('link',{name:'Open in app'}).click();
    await page.waitForFunction(()=>window.AtomState?.apiConnected===true);
    await page.getByRole('heading',{name:'Create a marketing agent',exact:true}).waitFor();
    const moduleHelp=page.locator('#growth-module-help');
    assert.equal(await moduleHelp.getAttribute('href'),'/docs/guides/agents/');
    const [newTab]=await Promise.all([context.waitForEvent('page'),page.getByRole('link',{name:'Learn more about Create a marketing agent (opens in new tab)',exact:true}).click()]);
    await newTab.waitForURL('**/docs/guides/agents/#builder');
    await newTab.getByRole('heading',{name:'Marketing agents',level:1}).waitFor();
    await newTab.close();
    await page.screenshot({path:'docs-browser-artifacts/app-contextual-help.png',fullPage:true});
    const [help]=await Promise.all([context.waitForEvent('page'),page.getByRole('link',{name:'Help — documentation (opens in new tab)',exact:true}).click()]);
    await help.waitForURL('**/docs/');await help.close();
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert.deepEqual(policyErrors,[]);
    console.log('Documentation checks passed: '+routes.length+' static pages, all links and contextual anchors, rendered local Mermaid, keyboard search, clipboard, live API reference, dark/mobile, app deep links, no external requests.');
  }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
