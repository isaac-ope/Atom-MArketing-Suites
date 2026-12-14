#!/usr/bin/env node
// Static, crawlable documentation. Source is structured, escaped and versioned.
import {mkdirSync,writeFileSync,readFileSync,rmSync,existsSync,cpSync,mkdtempSync} from 'node:fs';
import {resolve,dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {tmpdir} from 'node:os';
import {execFileSync} from 'node:child_process';
import vm from 'node:vm';
import {groups,home} from '../docs/site/content.mjs';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const out=join(root,'public/docs');
const pages=[home,...groups.flatMap(g=>g.pages)];
const byId=new Map(pages.map(p=>[p.id,p]));
const groupOf=id=>groups.find(g=>g.pages.some(p=>p.id===id))?.title||'Documentation';
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const url=id=>id==='index'?'/docs/':'/docs/guides/'+id+'/';
const anchor=(id,section)=>url(id)+(section?'#'+section:'');
const valid=/^[a-z0-9-]+$/;
const ctx=vm.createContext({});vm.runInContext(readFileSync(join(root,'public/js/docs-links.js'),'utf8'),ctx);
const help=ctx.AtomDocs;
const icon=(name)=>'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+({
  search:'<circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 4 4"/>',
  arrow:'<path d="M5 12h14m-6-6 6 6-6 6"/>',
  back:'<path d="M19 12H5m6-6-6 6 6 6"/>',
  sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/>',
  book:'<path d="M4 5h6a2 2 0 0 1 2 2v13a3 3 0 0 0-3-3H4zm16 0h-6a2 2 0 0 0-2 2v13a3 3 0 0 1 3-3h5z"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
  external:'<path d="M13 5h6v6m0-6-9 9"/><path d="M10 5H5v14h14v-5"/>'
}[name]||'')+'</svg>';
function assert(condition,message){if(!condition)throw Error(message);}
assert(byId.size===pages.length,'Duplicate documentation page');
for(const p of pages){
  assert(valid.test(p.id),'Invalid page slug: '+p.id);
  assert(p.title&&p.description&&p.sections.length,'Incomplete guide '+p.id);
  const sections=new Set();
  for(const s of p.sections){
    assert(valid.test(s.id)&&!sections.has(s.id),'Invalid/duplicate heading '+p.id+'#'+s.id);sections.add(s.id);
    for(const b of s.blocks){if(b.type==='links')for(const id of b.ids)assert(byId.has(id),'Unresolved related page '+id);}
  }
  if(p.module)assert(Object.hasOwn(help.modules,p.module),'Unknown app module '+p.module);
}
for(const target of [...Object.values(help.modules),...Object.values(help.cards)]){
  const [id,fragment]=target.split('#'),p=byId.get(id);
  assert(p&&(!fragment||p.sections.some(s=>s.id===fragment)),'Unresolved contextual help '+target);
}
function nav(current){
  return '<a class="docs-nav-link docs-home" href="/docs/"'+(current==='index'?' aria-current="page"':'')+'>'+icon('book')+'Overview</a>'+
    groups.map(g=>'<section class="docs-nav-group"><h2>'+esc(g.title)+'</h2>'+g.pages.map(p=>'<a class="docs-nav-link" href="'+url(p.id)+'"'+(p.id===current?' aria-current="page"':'')+'>'+esc(p.title)+'</a>').join('')+'</section>').join('');
}
function block(b){
  switch(b.type){
    case 'p':return '<p>'+esc(b.text)+'</p>';
    case 'steps':case 'list':{const tag=b.type==='steps'?'ol':'ul';return '<'+tag+' class="docs-list '+(tag==='ol'?'docs-steps':'')+'">'+b.items.map(t=>'<li>'+esc(t)+'</li>').join('')+'</'+tag+'>';}
    case 'note':return '<aside class="docs-note"><strong>'+esc(b.title)+'</strong><p>'+esc(b.text)+'</p></aside>';
    case 'table':return '<div class="docs-table-wrap" tabindex="0" role="region" aria-label="Scrollable comparison table"><table><thead><tr>'+b.headers.map(t=>'<th scope="col">'+esc(t)+'</th>').join('')+'</tr></thead><tbody>'+b.rows.map(row=>'<tr>'+row.map(t=>'<td>'+esc(t)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
    case 'code':return '<div class="docs-code"><div class="code-bar"><span>'+esc(b.language)+'</span><button type="button" class="code-copy" data-copy-code>Copy</button></div><pre><code>'+esc(b.text)+'</code></pre></div>';
    case 'diagram':return '<figure class="docs-diagram"><figcaption>'+esc(b.caption)+'</figcaption><div class="diagram-view" hidden></div><details class="diagram-source" open><summary>Mermaid source</summary><div class="docs-code"><div class="code-bar"><span>mermaid</span><button type="button" class="code-copy" data-copy-code>Copy</button></div><pre><code>'+esc(b.text)+'</code></pre></div></details><p class="diagram-message t-meta" hidden>Diagram renderer unavailable. The source above and the guide remain available.</p></figure>';
    case 'links':return '<div class="docs-related">'+b.ids.map(id=>{const p=byId.get(id);return '<a class="docs-related-card" href="'+url(id)+'"><div class="related-top"><span>'+esc(groupOf(id))+'</span>'+icon('arrow')+'</div><strong>'+esc(p.title)+'</strong><p>'+esc(p.description)+'</p></a>';}).join('')+'</div>';
    case 'api':return '<div id="api-browser" class="api-browser" aria-live="polite"><p>Loading the running API schema…</p><noscript>Enable JavaScript to browse the schema, or open <a href="/openapi.json">OpenAPI JSON</a>.</noscript></div>';
    default:throw Error('Unknown block '+b.type);
  }
}
function render(p){
  const group=groupOf(p.id),index=pages.indexOf(p),prev=pages[index-1],next=pages[index+1];
  const isHome=p.id==='index';
  const links=nav(p.id);
  const header='<header class="docs-header"><div class="docs-header-inner"><a href="/docs/" class="lockup docs-lockup"><span class="docs-mark" aria-hidden="true"></span><span class="name">Marketing</span><span class="docs-label">Docs</span></a><button type="button" class="docs-search-trigger" id="docs-search-open">'+icon('search')+'<span>Search documentation</span><kbd>Ctrl K</kbd></button><div class="docs-header-actions"><button class="icon-btn" id="docs-theme" aria-label="Toggle documentation theme" type="button">'+icon('sun')+'</button><a class="btn btn-secondary docs-app-link" href="/">Open app '+icon('external')+'</a></div></div></header>';
  const main='<main class="docs-main" id="main-content"><div class="docs-breadcrumb"><a href="/docs/">Docs</a><span aria-hidden="true">/</span><span>'+esc(isHome?'Overview':group)+'</span></div>'+
    '<div class="docs-article-head '+(isHome?'docs-home-hero':'')+'"><div class="eyebrow">'+esc(isHome?'ATOM MARKETING SUITE':group)+'</div><h1>'+esc(p.title)+'</h1><p class="docs-intro">'+esc(p.description)+'</p>'+
    (isHome?'<div class="docs-hero-actions"><a class="btn btn-primary" href="/docs/guides/quickstart/">Start the quickstart '+icon('arrow')+'</a><a class="btn btn-secondary" href="/docs/guides/integrations/">Explore capabilities</a></div>':p.module?'<a class="docs-inline-app" href="/?module='+esc(p.module)+'">Open in app '+icon('external')+'</a>':'')+'</div>'+
    '<details class="docs-mobile-toc"><summary>On this page</summary><nav aria-label="Article sections">'+p.sections.map(s=>'<a href="#'+esc(s.id)+'">'+esc(s.title)+'</a>').join('')+'</nav></details>'+
    p.sections.map(s=>'<section class="docs-section" id="'+esc(s.id)+'"><h2>'+esc(s.title)+' <a class="heading-anchor" href="#'+esc(s.id)+'" aria-label="Link to '+esc(s.title)+'">#</a></h2>'+s.blocks.map(block).join('')+'</section>').join('')+
    '<nav class="docs-pagination" aria-label="Adjacent guides">'+(prev?'<a class="docs-pager" href="'+url(prev.id)+'"><span>'+icon('back')+' Previous</span><strong>'+esc(prev.title)+'</strong></a>':'<span></span>')+(next?'<a class="docs-pager next" href="'+url(next.id)+'"><span>Next '+icon('arrow')+'</span><strong>'+esc(next.title)+'</strong></a>':'')+'</nav><footer class="docs-footer"><span>Atom Marketing Suite · Documentation</span><a href="/docs/guides/troubleshooting/#report">Report a problem</a></footer></main>';
  const toc='<aside class="docs-toc" aria-label="On this page"><p>On this page</p><nav>'+p.sections.map(s=>'<a href="#'+esc(s.id)+'">'+esc(s.title)+'</a>').join('')+'</nav><div class="toc-rule"></div><a href="/docs/guides/troubleshooting/">Troubleshooting '+icon('arrow')+'</a></aside>';
  return '<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="'+esc(p.description)+'"><title>'+esc(p.title)+' | Atom Marketing Docs</title><link rel="stylesheet" href="/tokens.css"><link rel="stylesheet" href="/docs/assets/docs.css"><script src="/docs/assets/theme.js"></script></head><body><a class="docs-skip" href="#main-content">Skip to content</a>'+header+
    '<div class="docs-mobile-nav"><details><summary>'+icon('menu')+' Browse documentation</summary><nav aria-label="Mobile documentation">'+links+'</nav></details></div>'+
    '<div class="docs-layout"><aside class="docs-sidebar"><nav aria-label="Documentation">'+links+'</nav></aside>'+main+toc+'</div>'+
    '<dialog id="docs-search" class="docs-search-dialog" aria-labelledby="docs-search-title"><div class="search-dialog-head"><h2 id="docs-search-title">Search documentation</h2><button class="icon-btn" id="docs-search-close" type="button" aria-label="Close search">×</button></div><label class="sr-only" for="docs-query">Search guides and sections</label><div class="docs-search-field">'+icon('search')+'<input id="docs-query" class="input" type="search" role="combobox" aria-autocomplete="list" aria-expanded="true" aria-controls="docs-search-results" placeholder="Search guides, features or errors…" autocomplete="off"></div><p id="docs-search-status" class="t-meta" role="status"></p><div id="docs-search-results" class="docs-search-results" role="listbox" aria-label="Matching documentation"></div><div class="docs-search-foot"><span>↑ ↓ Navigate · Enter Open</span><span>Esc Close</span></div></dialog><div id="docs-toast" class="sr-only" role="status"></div><script type="module" src="/docs/assets/docs.js"></script></body></html>\n';
}
mkdirSync(join(out,'assets'),{recursive:true});
rmSync(join(out,'guides'),{recursive:true,force:true});
const search=[];
for(const p of pages){
  const dir=p.id==='index'?out:join(out,'guides',p.id);mkdirSync(dir,{recursive:true});writeFileSync(join(dir,'index.html'),render(p));
  search.push({title:p.title,group:groupOf(p.id),heading:'',href:url(p.id),description:p.description,keywords:p.keywords||'',text:p.description});
  for(const s of p.sections){
    const body=s.blocks.filter(b=>!['code','diagram','api','links'].includes(b.type)).map(b=>[b.title,b.text,...(b.items||[]),...(b.rows||[]).flat()].filter(Boolean).join(' ')).join(' ');
    search.push({title:p.title,group:groupOf(p.id),heading:s.title,href:anchor(p.id,s.id),description:body.slice(0,220)||p.description,keywords:p.keywords||'',text:body});
  }
}
writeFileSync(join(out,'assets/search-index.json'),JSON.stringify(search));
if(process.argv.includes('--with-mermaid')){
  const tmp=mkdtempSync(join(tmpdir(),'atom-docs-'));
  try{
    const archive=execFileSync('npm',['pack','mermaid@12.4.1','--ignore-scripts','--silent','--pack-destination',tmp],{encoding:'utf8'}).trim().split('\n').pop();
    execFileSync('tar',['-xzf',join(tmp,archive),'-C',tmp]);
    const dist=join(tmp,'package/dist');
    assert(existsSync(join(dist,'mermaid.esm.min.mjs')),'Mermaid bundle missing');
    const vendor=join(out,'assets/vendor');rmSync(vendor,{recursive:true,force:true});mkdirSync(vendor,{recursive:true});
    cpSync(dist,vendor,{recursive:true,filter:src=>!/\.(map|d\.ts)$/.test(src)});
    for(const file of ['LICENSE','LICENSE.md','LICENSE.txt'])if(existsSync(join(tmp,'package',file)))cpSync(join(tmp,'package',file),join(vendor,file));
  }finally{rmSync(tmp,{recursive:true,force:true});}
}
console.log('Built '+pages.length+' documentation pages, '+search.length+' searchable entries, validated '+(Object.keys(help.modules).length+Object.keys(help.cards).length)+' contextual links.');
