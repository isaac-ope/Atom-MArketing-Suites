// Progressive enhancement: the static guide text remains usable without JavaScript.
const $=id=>document.getElementById(id);
const e=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=String(text);if(cls)n.className=cls;return n;};
const theme=$('docs-theme');
theme.onclick=()=>{
  const mode=document.documentElement.dataset.theme==='dark'?'light':'dark';
  document.documentElement.dataset.theme=mode;try{localStorage.setItem('atom_theme',mode);}catch(_){}
  renderDiagrams();
};
function notify(message){$('docs-toast').textContent=message;}
document.addEventListener('click',async event=>{
  const btn=event.target.closest('[data-copy-code]');if(!btn)return;
  const code=btn.closest('.docs-code')?.querySelector('code');
  if(!code)return;
  try{await navigator.clipboard.writeText(code.textContent);btn.textContent='Copied';notify('Code copied');setTimeout(()=>btn.textContent='Copy',1800);}
  catch(_){const range=document.createRange();range.selectNodeContents(code);const selection=getSelection();selection.removeAllRanges();selection.addRange(range);notify('Code selected. Copy using your keyboard.');}
});

const dialog=$('docs-search'),query=$('docs-query'),results=$('docs-search-results'),status=$('docs-search-status');
let indexPromise,items=[],selected=0,searchGeneration=0;
const tokenize=v=>String(v||'').toLowerCase().normalize('NFKC').match(/[\p{L}\p{N}]+/gu)||[];
const stop=new Set(['how','to','the','a','an','i','can','do','is','of','for','my','and','in']);
function loadIndex(){
  if(!indexPromise)indexPromise=fetch('/docs/assets/search-index.json',{credentials:'same-origin'}).then(r=>{if(!r.ok)throw Error('Search index unavailable');return r.json();}).catch(err=>{indexPromise=null;throw err;});
  return indexPromise;
}
function selectResult(i,scroll=false){
  if(!items.length)return;
  selected=(i+items.length)%items.length;
  [...results.querySelectorAll('a')].forEach((a,j)=>{a.dataset.selected=String(j===selected);a.setAttribute('aria-selected',String(j===selected));if(j===selected){query.setAttribute('aria-activedescendant',a.id);if(scroll)a.scrollIntoView({block:'nearest'});}});
}
async function search(){
  const generation=++searchGeneration;
  status.textContent='Searching…';query.removeAttribute('aria-activedescendant');results.replaceChildren();items=[];
  try{
    const index=await loadIndex();if(generation!==searchGeneration)return;
    const raw=query.value.trim().toLowerCase(),words=tokenize(raw).filter(w=>!stop.has(w));
    if(!words.length){items=index.filter(x=>!x.heading).slice(1,7);status.textContent='Popular starting points';}
    else{
      items=index.map(item=>{
        const title=(item.title+' '+item.heading).toLowerCase(),keywords=item.keywords.toLowerCase(),body=(item.text+' '+item.group).toLowerCase();
        let score=0;
        for(const word of words){let weight=title.includes(word)?8:keywords.includes(word)?4:body.includes(word)?1:0;if(!weight)return {item,score:0};score+=weight;}
        if(title.includes(raw))score+=12;
        if(!item.heading)score+=1;
        return {item,score};
      }).filter(x=>x.score>0).sort((a,b)=>b.score-a.score).slice(0,14).map(x=>x.item);
      status.textContent=items.length?items.length+' matching guides and sections':'No matching documentation. Try a feature name or error code.';
    }
    for(const item of items){
      if(typeof item.href!=='string'||!/^\/docs\/(?:guides\/[a-z0-9-]+\/)?(?:#[a-z0-9-]+)?$/.test(item.href))continue;
      const a=e('a',undefined,'docs-search-result');a.href=item.href;a.id='docs-result-'+results.children.length;a.setAttribute('role','option');a.tabIndex=-1;
      a.append(e('small',item.group),e('strong',item.title+(item.heading?' — '+item.heading:'')),e('small',item.description));
      results.append(a);
    }
    selectResult(0);
  }catch(err){if(generation===searchGeneration)status.textContent='Search index unavailable. You can still browse the navigation.';}
}
function openSearch(){if(!dialog.open)dialog.showModal();query.focus();query.select();search();}
$('docs-search-open').onclick=openSearch;$('docs-search-close').onclick=()=>dialog.close();
query.addEventListener('input',search);
dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close();if(event.target.closest('.docs-search-result'))dialog.close();});
document.addEventListener('keydown',event=>{
  if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();openSearch();}
  if(!dialog.open||!items.length||document.activeElement!==query)return;
  if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();selectResult(selected+(event.key==='ArrowDown'?1:-1),true);}
  if(event.key==='Enter'){event.preventDefault();results.querySelectorAll('a')[selected]?.click();}
});
// Highlight the visible article section without changing the address/history.
const toc=[...document.querySelectorAll('.docs-toc nav a')],sections=[...document.querySelectorAll('.docs-section')];
let scrollFrame=false;
function updateToc(){
  scrollFrame=false;let current=sections[0];
  for(const section of sections)if(section.getBoundingClientRect().top<=150)current=section;
  for(const a of toc){if(a.hash==='#'+current?.id)a.setAttribute('aria-current','location');else a.removeAttribute('aria-current');}
}
window.addEventListener('scroll',()=>{if(!scrollFrame){scrollFrame=true;requestAnimationFrame(updateToc);}},{passive:true});updateToc();
// Keep the selected guide visible in its own scrolling sidebar without moving the article.
const sidebar=document.querySelector('.docs-sidebar'),selectedGuide=sidebar?.querySelector('[aria-current="page"]');
if(sidebar&&selectedGuide){const a=selectedGuide.getBoundingClientRect(),b=sidebar.getBoundingClientRect();if(a.bottom>b.bottom||a.top<b.top)sidebar.scrollTop+=a.top-b.top-(sidebar.clientHeight-a.height)/2;}
for(const link of document.querySelectorAll('.docs-mobile-toc a'))link.addEventListener('click',()=>{link.closest('details').open=false;});

let diagramQueue=Promise.resolve(),mermaidModule,renderSerial=0;
function renderDiagrams(){
  const figures=[...document.querySelectorAll('.docs-diagram')];if(!figures.length)return;
  const generation=++renderSerial;
  diagramQueue=diagramQueue.catch(()=>{}).then(async()=>{
    if(generation!==renderSerial)return;
    try{
      mermaidModule??=(await import('./vendor/mermaid.esm.min.mjs')).default;
      await document.fonts.ready;
      const css=getComputedStyle(document.documentElement),c=k=>css.getPropertyValue(k).trim();
      mermaidModule.initialize({startOnLoad:false,securityLevel:'strict',theme:'base',fontFamily:'Jost, sans-serif',
        themeVariables:{primaryColor:c('--surface-sunken'),primaryTextColor:c('--text'),primaryBorderColor:c('--text-3'),lineColor:c('--text-3'),
          secondaryColor:c('--surface'),tertiaryColor:c('--surface-sunken'),background:c('--surface'),fontFamily:'Jost, sans-serif',
          actorBkg:c('--surface-sunken'),actorBorder:c('--text-3'),actorTextColor:c('--text'),signalColor:c('--text-2'),signalTextColor:c('--text')},
        flowchart:{htmlLabels:false,useMaxWidth:true}});
      for(const [i,figure] of figures.entries()){
        const source=figure.querySelector('.diagram-source code').textContent,view=figure.querySelector('.diagram-view');
        // Only build-authored Mermaid sources are rendered, never API responses or user inputs.
        const rendered=await mermaidModule.render('atom-diagram-'+generation+'-'+i,source);
        if(generation!==renderSerial)return;
        view.innerHTML=rendered.svg;view.hidden=false;figure.querySelector('.diagram-source').open=false;
        figure.querySelector('.diagram-message').hidden=true;
      }
    }catch(_){for(const figure of figures){figure.querySelector('.diagram-view').hidden=true;figure.querySelector('.diagram-source').open=true;figure.querySelector('.diagram-message').hidden=false;}}
  });
}
renderDiagrams();

async function apiBrowser(){
  const host=$('api-browser');if(!host)return;
  let spec,source='/openapi.json';
  const read=async path=>{const r=await fetch(path,{credentials:'omit',headers:{Accept:'application/json'}});if(!r.ok)throw Error('Unavailable');const data=await r.json();if(!data.paths||typeof data.paths!=='object')throw Error('Invalid schema');return data;};
  try{spec=await read(source);}
  catch(_){
    if(['localhost','127.0.0.1'].includes(location.hostname)){
      try{source='http://127.0.0.1:8001/openapi.json';spec=await read(source);}catch(_){}
    }
  }
  if(!spec){host.replaceChildren(e('p','The running API schema is unavailable. Verify that the backend is reachable, then reload this guide.'),e('p','All other documentation remains available.'));return;}
  const bar=e('div',undefined,'api-toolbar'),input=e('input',undefined,'input'),raw=e('a','Open raw schema'),count=e('p',undefined,'t-meta'),list=e('div');
  input.type='search';input.placeholder='Filter by endpoint, method or tag';input.setAttribute('aria-label','Filter API endpoints');raw.href=source;raw.target='_blank';raw.rel='noopener noreferrer';
  bar.append(input,raw);host.replaceChildren(bar,count,list);
  const all=[];
  for(const [path,methods] of Object.entries(spec.paths)){
    for(const [method,operation] of Object.entries(methods)){
      if(!['get','post','put','patch','delete','head','options'].includes(method)||!operation||typeof operation!=='object')continue;
      all.push({path,method:method.toUpperCase(),operation,tag:operation.tags?.[0]||'Other'});
    }
  }
  all.sort((a,b)=>a.tag.localeCompare(b.tag)||a.path.localeCompare(b.path)||a.method.localeCompare(b.method));
  const block=(title,value)=>{
    const box=e('div',undefined,'docs-code'),head=e('div',undefined,'code-bar'),copy=e('button','Copy','code-copy');copy.type='button';copy.dataset.copyCode='';
    const pre=e('pre'),code=e('code',typeof value==='string'?value:JSON.stringify(value,null,2));pre.append(code);head.append(e('span',title),copy);box.append(head,pre);return box;
  };
  function detailsFor(entry,body){
    const op=entry.operation;
    body.append(e('p',op.description||op.summary||op.operationId||''));
    if(op.parameters?.length)body.append(block('Parameters',op.parameters));
    if(op.requestBody)body.append(block('Request body',op.requestBody));
    body.append(block('Responses',op.responses||{}));
    const refs=new Set(),seen=new Set(),definitions=spec.components?.schemas||{};
    function visit(value,depth=0){
      if(depth>25||refs.size>=50||!value||typeof value!=='object'||seen.has(value))return;
      seen.add(value);
      if(typeof value.$ref==='string'&&value.$ref.startsWith('#/components/schemas/')){
        const name=value.$ref.slice(21);if(Object.hasOwn(definitions,name)&&!refs.has(name)){refs.add(name);visit(definitions[name],depth+1);}
      }
      for(const child of Object.values(value))visit(child,depth+1);
    }
    visit(op);
    for(const name of refs)body.append(block('Schema · '+name,definitions[name]));
  }
  function render(){
    const terms=tokenize(input.value);
    const filtered=all.filter(x=>{const text=[x.method,x.path,x.tag,x.operation.summary,x.operation.operationId].join(' ').toLowerCase();return terms.every(t=>text.includes(t));});
    count.textContent=filtered.length+' endpoints from the running API'+(spec.info?.version?' · '+spec.info.version:'');
    list.replaceChildren();let last,group;
    for(const entry of filtered){
      if(last!==entry.tag){last=entry.tag;group=e('section',undefined,'api-group');group.append(e('h3',entry.tag));list.append(group);}
      const d=e('details',undefined,'api-operation'),summary=e('summary'),body=e('div');
      summary.append(e('span',entry.method,'api-method'),e('span',entry.path));d.append(summary,body);d.addEventListener('toggle',()=>{if(d.open&&!body.children.length)detailsFor(entry,body);});group.append(d);
    }
  }
  input.addEventListener('input',render);render();
}
apiBrowser();
