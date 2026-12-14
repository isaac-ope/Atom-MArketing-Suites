/* Crowther growth workspace. User content is always rendered as text. */
(function(){
  'use strict';
  const $=id=>document.getElementById(id);
  const api=(path,method='GET',body,options={})=>window.AtomAPI.request(path,{method,...(body===undefined?{}:{body:JSON.stringify(body)}),...options});
  let panel,tabs,active='brand',generation=0;
  const groups=[['brand','drafts','media','pages'],['research','visibility'],['ads','delivery','crm','tracking'],['measurement','operations','agents','observability'],['ecosystem','settings']];
  const subtitles={brand:'Set the positioning and voice used throughout your workspace.',drafts:'Create, edit and approve brand-grounded marketing content.',media:'Generate and inspect private creative assets.',pages:'Publish approved pages and measure submitted leads.',research:'Collect organic search, market and competitor evidence.',visibility:'Compare observed answers and citations by source.',ads:'Review evidence and govern campaign changes.',delivery:'Prepare, approve and track outbound delivery.',crm:'Manage contact stages and marketing permission.',tracking:'Build consistent campaign tracking links.',measurement:'Analyze outcomes, experiments and allocation scenarios.',operations:'Connect evidence and monitor scheduled checks.',agents:'Build bounded workflows and inspect each run.',observability:'Inspect worker activity, errors and request correlation.',ecosystem:'Connect to authorized Crowther services.',settings:'Review workspace configuration and service availability.'};
  const tabDefs=[['brand','Brand'],['drafts','Content & pages'],['visibility','AI visibility'],['tracking','Campaign links'],['operations','Data & monitoring'],['research','Search & research'],['pages','Published pages'],['crm','Contacts'],['delivery','Delivery & journeys'],['measurement','Measurement'],['media','Media studio'],['ads','Advertising'],['ecosystem','Atom Connect'],['settings','Settings'],['agents','Marketing agents'],['observability','Operations center']];
  const types=[['ad_copy','Ad copy'],['social_post','Social post'],['email_sequence','Email sequence'],['landing_page','Landing page'],['seo_brief','SEO brief'],['launch_plan','Launch plan']];
  function e(tag,text,cls){const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n;}
  function btn(text,action,primary=false){const b=e('button',text,'btn '+(primary?'btn-primary':'btn-secondary'));b.type='button';b.onclick=action;return b;}
  function card(title,desc){const c=e('section',null,'card growth-card');const head=e('div',null,'growth-card-head');head.append(e('h2',title));const help=window.AtomDocs?.cardLink(title);if(help)head.append(help);c.append(head);if(desc)c.append(e('p',desc,'t-meta'));return c;}
  function status(host,text,error=false){host.className=error?'field-error':'field-help';host.setAttribute('role',error?'alert':'status');host.textContent=text;}
  let fieldCounter=0;
  function field(form,label,name,opts={}){
    const wrap=e('div',null,'growth-field'),lab=e('label',label,'field-label');
    const id='growth-'+name+'-'+(++fieldCounter);
    lab.htmlFor=id;
    const input=e(opts.options?'select':opts.multiline?'textarea':'input',null,'input');
    input.id=id;input.name=name;
    if(opts.options){for(const [v,t] of opts.options){const op=e('option',t);op.value=v;input.append(op);}}
    else if(!opts.multiline)input.type=opts.type||'text';
    if(opts.multiline)input.rows=opts.rows||3;
    if(opts.value!==undefined)input.value=opts.value;
    if(opts.required!==false)input.required=true;
    if(opts.maxLength)input.maxLength=opts.maxLength;
    if(opts.placeholder)input.placeholder=opts.placeholder;
    if(opts.min!==undefined)input.min=opts.min;
    if(opts.max!==undefined)input.max=opts.max;
    if(opts.step)input.step=opts.step;
    if(opts.type==='password')input.autocomplete='off';
    wrap.append(lab,input);
    if(opts.help)wrap.append(e('p',opts.help,'field-help'));
    form.append(wrap);return input;
  }
  function formIn(c){const form=e('form',null,'growth-form');c.append(form);return form;}
  function submit(form,label,handler){
    const actions=e('div',null,'growth-actions'),b=e('button',label,'btn btn-primary'),msg=e('p',null,'field-help');
    b.type='submit';actions.append(b);form.append(actions,msg);
    form.onsubmit=async event=>{event.preventDefault();b.disabled=true;form.setAttribute('aria-busy','true');status(msg,'Working…');
      try{await handler(msg);}catch(err){status(msg,(err.message||'Could not complete the request. Try again.')+(err.requestId?' · Ref '+err.requestId:''),true);}
      finally{b.disabled=false;form.removeAttribute('aria-busy');}};
    return {b,msg};
  }
  function empty(host,text,actionText,action){
    const box=e('div',null,'empty growth-empty');box.append(e('p',text));if(action)box.append(btn(actionText,action));host.replaceChildren(box);
  }
  function fail(host,error,retry){empty(host,(error?.status===401?'Sign in to your organisation.':error?.status===403?'Administrator permission is required.':'Could not load this workspace.')+(error?.requestId?' Reference: '+error.requestId:''),'Try again',retry);}
  function loading(host){host.replaceChildren();for(let i=0;i<3;i++)host.append(e('div',null,'skeleton growth-skeleton'));}
  function row(title,meta,action){const r=e('div',null,'row'),body=e('div',null,'grow');body.append(e('div',title,'row-title'),e('div',meta,'row-meta'));r.append(body);if(action)r.append(action);return r;}
  const lines=value=>value.split('\n').map(s=>s.trim()).filter(Boolean);
  const dateText=seconds=>new Date(seconds*1000).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'});
  const pct=n=>n===null||n===undefined?'Not measured':new Intl.NumberFormat('en',{style:'percent',maximumFractionDigits:1}).format(n);
  const readJSON=async file=>{if(!file||file.size>8*1024*1024)throw new Error('Choose a JSON file no larger than 8 MB.');return JSON.parse(await file.text());};
  function jsonDownload(obj,name){download(JSON.stringify(obj,null,2),'application/json',name);}
  function download(text,type,name){const url=URL.createObjectURL(new Blob([text],{type}));const a=e('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  async function brandTab(host){
    const data=await api('/api/growth/brand');if(!host.isConnected)return;
    let revision=data.revision;
    const c=card('Brand context','Set the positioning every content draft uses. Update it as your product evolves.');
    const form=formIn(c),b=data.brand||{};
    const name=field(form,'Brand name','brand-name',{value:b.name||'',maxLength:160});
    const product=field(form,'Product or service','brand-product',{value:b.product||'',maxLength:160});
    const website=field(form,'Website','brand-url',{type:'url',value:b.website||'',placeholder:'https://example.com'});
    const audience=field(form,'Ideal customer','audience',{multiline:true,value:b.audience||'',maxLength:2000});
    const positioning=field(form,'Positioning and value proposition','positioning',{multiline:true,value:b.positioning||'',maxLength:2000});
    const benefits=field(form,'Customer benefits (one per line)','benefits',{multiline:true,value:(b.benefits||[]).join('\n')});
    const tone=field(form,'Brand voice','tone',{value:b.tone||'',placeholder:'Clear, direct and practical',maxLength:160});
    const forbidden=field(form,'Prohibited claims (optional, one per line)','forbidden',{multiline:true,required:false,value:(b.prohibited_claims||[]).join('\n')});
    submit(form,'Save brand',async msg=>{
      const out=await api('/api/growth/brand','PUT',{expected_revision:revision,brand:{name:name.value,product:product.value,website:website.value,audience:audience.value,positioning:positioning.value,benefits:lines(benefits.value),tone:tone.value,prohibited_claims:lines(forbidden.value)}});
      revision=out.revision;status(msg,'Brand context saved · revision '+revision+'.');
    });
    host.replaceChildren(c);
  }
  async function draftsTab(host){
    const [profile,caps,data]=await Promise.all([api('/api/growth/brand'),api('/api/growth/capabilities'),api('/api/growth/drafts?limit=100')]);
    if(!host.isConnected)return;
    const {modalForm,table,pill,action,admin,human}=window.AtomWorkspacePrimitives;
    const shell=e('div',null,'record-workspace'),head=e('div',null,'record-workspace-head'),text=e('div'),newDraft=action('New draft',create,'btn btn-primary');newDraft.hidden=!admin();
    text.append(e('h2','Content studio'),e('p','Write, review and reuse brand-grounded content.','t-meta'));head.append(text,newDraft);shell.append(head);
    if(!profile.brand){const c=card('Set up your brand','Brand context is required for new content.');c.append(btn('Set up brand',()=>select('brand')));shell.append(c);newDraft.disabled=true;}
    function create(){if(!profile.brand)return;
      modalForm(host,'Create a draft','Generate editable content from your brand, offer and objective. Nothing is published.',form=>({
        kind:field(form,'Content type','kind',{options:types}),objective:field(form,'Campaign objective','objective',{maxLength:160,placeholder:'Introduce the new service'}),
        channel:field(form,'Distribution channel','channel',{maxLength:160,placeholder:'Google Ads, newsletter or website'}),
        offer:field(form,'Offer or message','offer',{multiline:true,maxLength:2000}),cta:field(form,'Call to action','cta',{maxLength:160,placeholder:'Book a demo'}),
        destination:field(form,'Destination URL','destination',{type:'url',value:profile.brand.website}),
        method:field(form,'Draft method','draft-method',{options:[['template','Brand template'],...(caps.model_drafts?[['model','Configured AI model']]:[])]})
      }),v=>api('/api/growth/drafts','POST',{kind:v.kind.value,objective:v.objective.value,channel:v.channel.value,offer:v.offer.value,cta:v.cta.value,destination:v.destination.value,use_model:v.method.value==='model'}),'Create draft',item=>openDraft(host,item.id));
    }
    const library=card('Draft library','Recent saved drafts and approved revisions.'),tools=e('div',null,'record-filter-controls'),q=e('input',null,'input record-search'),kind=e('select',null,'input'),state=e('select',null,'input'),rows=e('div');
    q.type='search';q.placeholder='Find content';q.setAttribute('aria-label','Search drafts');kind.setAttribute('aria-label','Filter content type');state.setAttribute('aria-label','Filter draft status');
    for(const [v,t] of [['','All types'],...types])kind.append(new Option(t,v));for(const [v,t] of [['','All statuses'],['draft','Draft'],['approved','Approved']])state.append(new Option(t,v));
    function render(){const items=data.items.filter(d=>(!kind.value||d.kind===kind.value)&&(!state.value||d.status===state.value)&&d.title.toLowerCase().includes(q.value.toLowerCase().trim()));rows.replaceChildren(items.length?table(['Title','Type','Status','Revision','Updated',''],items.map(d=>[d.title,human(d.kind),pill(human(d.status),d.status==='approved'?'positive':''),d.revision,dateText(d.updated_at),action('Open',()=>openDraft(host,d.id))])):e('p','No matching drafts. Create content to start your library.','t-meta'));}
    q.oninput=kind.onchange=state.onchange=render;tools.append(q,kind,state);library.append(tools,rows);render();shell.append(library);host.replaceChildren(shell);
  }
  async function openDraft(host,draftId){
    loading(host);
    try{
      let item=await api('/api/growth/drafts/'+encodeURIComponent(draftId));if(!host.isConnected)return;
      const {modal,table,pill,action,admin,human}=window.AtomWorkspacePrimitives;
      const shell=e('div',null,'record-workspace'),head=e('div',null,'record-workspace-head'),label=e('div'),heading=e('h2',item.title),meta=e('p',null,'t-meta'),headActions=e('div',null,'record-row-actions');
      label.append(heading,meta);head.append(label,headActions);shell.append(head);
      const layout=e('div',null,'studio-editor'),editor=card('Edit content','Arrange sections, refine the copy and save a revision.'),preview=card('Live preview','Unsaved preview; published pages use an immutable approved revision.');
      const form=formIn(editor);form.classList.add('studio-form');
      const content=item.content,title=field(form,'Title','edit-title',{value:content.title,maxLength:160}),headline=field(form,'Headline','edit-headline',{value:content.headline,maxLength:160}),summary=field(form,'Summary','edit-summary',{multiline:true,value:content.summary,maxLength:2000});
      const sections=e('div',null,'studio-sections'),parts=[];form.append(sections);
      const cta=field(form,'Call to action','edit-cta',{value:content.cta,maxLength:160}),destination=field(form,'Destination URL','edit-url',{type:'url',value:content.destination});
      const add=action('Add content section',()=>{if(parts.length<12){addPart({label:'',text:''});markDirty();}},'btn btn-secondary');form.insertBefore(add,cta.closest('.growth-field'));
      let dirty=false,previewMode='desktop';
      const surface=e('div',null,'studio-preview-surface'),frame=e('article',null,'studio-preview-page'),tools=e('div',null,'record-row-actions'),msg=e('p',null,'field-help');
      const desktop=action('Desktop',()=>{previewMode='desktop';renderPreview();}),mobile=action('Mobile',()=>{previewMode='mobile';renderPreview();});tools.append(desktop,mobile);surface.append(frame);preview.append(tools,surface);
      let review;
      function read(){return {title:title.value,headline:headline.value,summary:summary.value,sections:parts.map(x=>({label:x.label.value,text:x.text.value})),cta:cta.value,destination:destination.value};}
      function metaUpdate(){heading.textContent=item.title;meta.textContent=human(item.kind)+' · '+human(item.status)+' · revision '+item.revision+(dirty?' · Unsaved changes':'');if(review)review.disabled=dirty||!admin();}
      function markDirty(){dirty=true;metaUpdate();renderPreview();}
      function renderPreview(){
        const v=read(),article=e('div',null,'studio-preview-content'),hero=e('header',null,'studio-preview-hero');
        desktop.setAttribute('aria-pressed',String(previewMode==='desktop'));mobile.setAttribute('aria-pressed',String(previewMode==='mobile'));surface.dataset.viewport=previewMode;
        hero.append(e('span',v.title||'Untitled','eyebrow'),e('h2',v.headline||'Headline'),e('p',v.summary||'Your summary will appear here.'));
        if(v.cta)hero.append(e('span',v.cta,'studio-preview-cta'));article.append(hero);
        for(const p of v.sections){const section=e('section',null,'studio-preview-section');section.append(e('h3',p.label||'Section heading'),e('p',p.text||'Section content'));article.append(section);}
        if(v.destination)article.append(e('p',v.destination,'t-meta studio-preview-url'));frame.replaceChildren(article);
      }
      function refreshOrder(){parts.forEach((p,i)=>{p.caption.textContent='Section '+(i+1);p.up.disabled=i===0||!admin();p.down.disabled=i===parts.length-1||!admin();p.remove.disabled=parts.length<=1||!admin();sections.append(p.box);});add.disabled=parts.length>=12||!admin();}
      function addPart(part){
        const box=e('section',null,'studio-section'),bar=e('div',null,'record-workspace-head'),caption=e('strong','Section'),actions=e('div',null,'record-row-actions'),key=crypto.randomUUID();
        const p={box,caption};function move(by){const i=parts.indexOf(p),j=i+by;if(j<0||j>=parts.length)return;[parts[i],parts[j]]=[parts[j],parts[i]];refreshOrder();markDirty();}
        p.up=action('↑',()=>move(-1));p.up.setAttribute('aria-label','Move section up');p.down=action('↓',()=>move(1));p.down.setAttribute('aria-label','Move section down');p.remove=action('Remove',()=>{if(parts.length<=1)return;parts.splice(parts.indexOf(p),1);box.remove();refreshOrder();markDirty();});
        actions.append(p.up,p.down,p.remove);bar.append(caption,actions);box.append(bar);p.label=field(box,'Section heading','section-name-'+key,{value:part.label,maxLength:160});p.text=field(box,'Section text','section-text-'+key,{multiline:true,value:part.text,maxLength:2000});parts.push(p);sections.append(box);refreshOrder();
      }
      content.sections.forEach(addPart);form.addEventListener('input',markDirty);
      const save=submit(form,'Save revision',async info=>{item=await api('/api/growth/drafts/'+encodeURIComponent(draftId),'PUT',{expected_revision:item.revision,content:read()});dirty=false;metaUpdate();status(info,'Revision '+item.revision+' saved. Review again before use.');});save.b.disabled=!admin();
      review=action('Approve saved draft',async()=>{if(dirty)return;review.disabled=true;try{item=await api('/api/growth/drafts/'+encodeURIComponent(draftId)+'/review','POST',{expected_revision:item.revision,decision:'approve'});status(msg,'Approved for manual use. No publication performed.');metaUpdate();}catch(err){status(msg,err.message,true);}finally{review.disabled=dirty||!admin();}},'btn btn-primary');
      headActions.append(action('Back to drafts',()=>{if(!dirty||confirm('Discard unsaved edits?'))draw();}),action('Revision history',history),action('Export saved JSON',()=>jsonDownload(item,'marketing-draft.json')),review);
      function history(){modal(host,'Revision history','Inspect immutable saved revisions. Restoring copies an earlier revision into the editor; it does not modify the saved draft until you save.',(body,d)=>{
        const target=e('div');body.append(target);api('/api/growth/drafts/'+encodeURIComponent(draftId)+'/revisions').then(data=>{if(!d.isConnected)return;
          target.replaceChildren(table(['Revision','Status','Saved',''],data.items.map(r=>[r.revision,human(r.status),dateText(r.created_at),action('View',()=>{const detail=e('div',null,'studio-history-preview');detail.append(e('h3',r.content.title),e('strong',r.content.headline),e('p',r.content.summary));for(const s of r.content.sections)detail.append(e('strong',s.label),e('p',s.text));if(admin())detail.append(action('Copy revision to editor',()=>{if(dirty&&!confirm('Replace unsaved changes?'))return;const c=r.content;title.value=c.title;headline.value=c.headline;summary.value=c.summary;cta.value=c.cta;destination.value=c.destination;sections.replaceChildren();parts.length=0;c.sections.forEach(addPart);markDirty();d.close();}));body.querySelector('.studio-history-preview')?.remove();body.append(detail);})])));
        }).catch(err=>status(target,err.message,true));});}
      if(item.kind==='landing_page'){
        const saved=e('div',null,'record-workspace');
        const openSaved=action('Preview saved page',async()=>{openSaved.disabled=true;try{const html=await api('/api/growth/drafts/'+encodeURIComponent(draftId)+'/landing','GET',undefined,{responseType:'text'});const iframe=e('iframe',null,'growth-preview');iframe.title='Landing page preview';iframe.setAttribute('sandbox','');iframe.srcdoc=html;saved.replaceChildren(iframe);status(msg,'Preview of the saved version.');}catch(err){status(msg,err.message,true);}finally{openSaved.disabled=false;}});
        preview.append(openSaved,saved,action('Download saved HTML',async()=>{try{download(await api('/api/growth/drafts/'+encodeURIComponent(draftId)+'/landing','GET',undefined,{responseType:'text'}),'text/html','landing-page.html');}catch(err){status(msg,err.message,true);}}),action('Manage published pages',()=>{if(!dirty||confirm('Discard unsaved changes?'))select('pages');}));
      }
      if(!admin())for(const control of form.elements)control.disabled=true;
      metaUpdate();renderPreview();layout.append(editor,preview);shell.append(msg,layout);host.replaceChildren(shell);
    }catch(err){fail(host,err,()=>draw());}
  }
  async function visibilityTab(host){
    const [data,cap]=await Promise.all([api('/api/growth/visibility/studies'),api('/api/growth/capabilities')]);if(!host.isConnected)return;
    const c=card('Record an AI answer','Record an observed answer and its sources. Consumer, search API and model-only surfaces are not mixed.');
    const form=formIn(c);
    const title=field(form,'Study name','study-title',{maxLength:160});
    const brand=field(form,'Brand name','study-brand',{maxLength:160});
    const domain=field(form,'Brand domain (optional)','study-domain',{required:false,placeholder:'example.com'});
    const competitor=field(form,'Competitor name (optional)','study-competitor',{required:false});
    const competitorDomain=field(form,'Competitor domain (optional)','study-competitor-domain',{required:false});
    const prompt=field(form,'Question asked','study-prompt',{multiline:true,maxLength:1500});
    const intent=field(form,'Question intent','study-intent',{options:[['discovery','Unbranded discovery'],['comparison','Comparison'],['use_case','Use case'],['brand','Branded'],['informational','Informational']]});
    const engine=field(form,'Answer engine','study-engine',{maxLength:160});
    const model=field(form,'Model or version','study-model',{maxLength:160,placeholder:'Unknown if not shown'});
    const surface=field(form,'Observation surface','study-surface',{options:[['consumer','Consumer product'],['search_api','Search-enabled API'],['model_api','Model-only API'],['local_model','Local model']]});
    const locale=field(form,'Locale','study-locale',{placeholder:'en-NG'});
    const observed=field(form,'When was the answer observed? (local time)','study-time',{type:'datetime-local'});
    const answer=field(form,'Observed answer','study-answer',{multiline:true,rows:5,maxLength:12000});
    const citations=field(form,'Citation URLs (optional, one per line)','study-citations',{multiline:true,required:false,help:'Leave blank when citations were not captured.'});
    submit(form,'Save observation',async msg=>{
      const time=new Date(observed.value).toISOString();
      const item=await api('/api/growth/visibility/studies','POST',{title:title.value,brand:{name:brand.value,domains:domain.value?[domain.value]:[]},
        competitors:competitor.value?[{name:competitor.value,domains:competitorDomain.value?[competitorDomain.value]:[]}]:[],
        prompts:[{id:'p1',text:prompt.value,intent:intent.value}],observations:[{prompt_id:'p1',engine:engine.value,model:model.value,surface:surface.value,locale:locale.value,sample:1,observed_at:time,status:'answered',answer:answer.value,citations:citations.value.trim()?lines(citations.value):null}]});
      status(msg,'Observation saved.');await openStudy(host,item.id);
    });
    const imp=card('Import repeated observations','For larger studies, import the normalized JSON contract. Imported evidence is not independently verified.');
    const file=e('input',null,'input');file.type='file';file.accept='.json,application/json';file.setAttribute('aria-label','Visibility study JSON');
    const info=e('p',null,'field-help');
    const upload=btn('Import study',async()=>{upload.disabled=true;try{const item=await api('/api/growth/visibility/studies','POST',await readJSON(file.files[0]));await openStudy(host,item.id);}catch(err){status(info,err.message,true);}finally{upload.disabled=false;}},true);
    const sample=btn('Download import template',()=>jsonDownload({title:'',brand:{name:'',aliases:[],domains:[]},competitors:[],prompts:[{id:'p1',text:'',intent:'discovery'}],observations:[{prompt_id:'p1',engine:'',model:'',surface:'consumer',locale:'',sample:1,observed_at:'',status:'answered',answer:'',citations:null}]},'visibility-import-template.json'));
    imp.append(file,e('div',null,'growth-actions'),info);imp.querySelector('.growth-actions').append(upload,sample);
    const library=card('Observed studies','Compare brand mentions and citations across like-for-like observations.');
    const list=e('div',null,'growth-list');
    for(const item of data.items)list.append(row(item.title,item.observation_count+' observations · '+dateText(item.created_at),btn('View report',()=>openStudy(host,item.id))));
    if(!data.items.length)empty(list,'Saved visibility studies will appear here.','Record an answer',()=>title.focus());
    library.append(list);
    const probe=card('Run an AI visibility check','One actual model or search API response. API evidence is separate from consumer product observations. Only the entered question is sent.');
    if(cap.live_visibility_probes){
      const pf=formIn(probe),provider=field(pf,'Answer source','probe-provider',{options:(cap.visibility_providers||['model_api']).map(x=>[x,x==='openai_search'?'OpenAI web search (metered API)':x==='crowther_search'?'Crowther Search':'Configured model endpoint'])}),name=field(pf,'Study name','probe-title',{maxLength:160}),
        b=field(pf,'Brand name','probe-brand',{maxLength:160}),domain=field(pf,'Brand domain (optional)','probe-domain',{required:false}), competitor=field(pf,'Competitor (optional)','probe-competitor',{required:false}),competitorDomain=field(pf,'Competitor domain (optional)','probe-competitor-domain',{required:false}),
        q=field(pf,'Question to send','probe-prompt',{multiline:true,maxLength:1500}),lang=field(pf,'Locale label','probe-locale',{placeholder:'en-NG'}),
        it=field(pf,'Question intent','probe-intent',{options:[['discovery','Unbranded discovery'],['comparison','Comparison'],['use_case','Use case'],['brand','Branded'],['informational','Informational']]});
      const key=crypto.randomUUID();
      submit(pf,'Run one AI check',async msg=>{
        const r=await api('/api/growth/visibility/probes','POST',{title:name.value,provider:provider.value,brand:{name:b.value,domains:domain.value?[domain.value]:[]},competitors:competitor.value?[{name:competitor.value,domains:competitorDomain.value?[competitorDomain.value]:[]}]:[],prompt:{id:'p1',text:q.value,intent:it.value},locale:lang.value,request_key:key,confirm_model_call:true});
        if(r.study_id)await openStudy(host,r.study_id);else status(msg,'This request is already recorded. Reload studies before starting another check.');
      });
    }else probe.append(e('p','Disabled. Configure a model endpoint and explicitly enable visibility checks.','t-meta'));
    host.replaceChildren(probe,c,imp,library);
  }
  async function openStudy(host,id){
    loading(host);
    try{
      const result=await api('/api/growth/visibility/studies/'+encodeURIComponent(id)+'?include_evidence=true');if(!host.isConnected)return;
      const c=card(result.study.title,(result.study.source==='server_model_observation'?'Server-captured model observation':'User-supplied observations')+' · '+result.study.observation_count+' samples');
      c.append(btn('Back to studies',()=>draw()));
      for(const group of result.report.groups){
        const section=card(group.engine+' · '+group.surface.replaceAll('_',' '),group.model+' · '+group.locale+' · '+group.intent+' · '+group.answered+'/'+group.attempted+' answered');
        const wrap=e('div',null,'growth-table'),table=e('table',null,'table'),thead=e('thead'),tr=e('tr');
        for(const x of ['Brand','Mention rate','Share of tracked mentions','Citation rate'])tr.append(e('th',x,x==='Brand'?'':'n'));
        thead.append(tr);table.append(thead);
        const tbody=e('tbody');for(const x of group.entities){const r=e('tr');r.append(e('td',x.name),e('td',pct(x.mention_rate),'n'),e('td',pct(x.tracked_mention_share),'n'),e('td',pct(x.citation_rate),'n'));tbody.append(r);}
        table.append(tbody);wrap.append(table);section.append(wrap);
        const domains=e('div',null,'growth-list');
        for(const d of group.citation_domains.slice(0,20))domains.append(row(d.domain,d.responses+' responses · '+(d.tracked_brand?'Brand domain':d.tracked_competitor?'Competitor domain':'Other source')));
        if(!group.citation_domains.length)domains.append(e('p','No citation domains captured.','t-meta'));
        section.append(e('h2','Cited domains'),domains);c.append(section);
      }
      const evidence=card('Answer evidence','Inspect exactly what was observed. Provider-captured sources are displayed as links, not inferred from answer text.');
      for(const o of result.evidence?.observations||[]){
        const item=e('details');item.append(e('summary',o.engine+' · '+o.status+' · sample '+o.sample));
        if(o.answer)item.append(e('p',o.answer,'growth-answer'));
        const list=e('div',null,'growth-citations');
        for(const url of o.citations||[]){try{const p=new URL(url);if(!['http:','https:'].includes(p.protocol)||p.username||p.password)continue;const a=e('a',p.hostname+' · '+p.pathname);a.href=p.href;a.target='_blank';a.rel='noopener noreferrer';list.append(a);}catch(_){}}
        if(!list.children.length)list.append(e('p',o.citations===null?'Citations not captured.':'No citations observed.','t-meta'));
        item.append(list);evidence.append(item);
      }
      c.append(evidence,e('p',result.report.limitations.join(' '),'t-meta'),btn('Export report',()=>jsonDownload(result,'ai-visibility-report.json')));
      host.replaceChildren(c);
    }catch(err){fail(host,err,()=>draw());}
  }
  async function trackingTab(host){
    const c=card('Build a campaign link','Create consistent UTM parameters without replacing unrelated query parameters.');
    const form=formIn(c);
    const dest=field(form,'Destination URL','link-destination',{type:'url'});
    const source=field(form,'Source','link-source',{placeholder:'newsletter',maxLength:160});
    const medium=field(form,'Medium','link-medium',{placeholder:'email',maxLength:160});
    const campaign=field(form,'Campaign','link-campaign',{maxLength:160});
    const content=field(form,'Content (optional)','link-content',{required:false,maxLength:160});
    const term=field(form,'Search term (optional)','link-term',{required:false,maxLength:160});
    const result=e('div',null,'growth-result');
    submit(form,'Build link',async msg=>{const out=await api('/api/growth/tracking-link','POST',{destination:dest.value,source:source.value,medium:medium.value,campaign:campaign.value,content:content.value||null,term:term.value||null});
      const code=e('pre',out.url,'growth-code');result.replaceChildren(code,btn('Copy link',async()=>{try{await navigator.clipboard.writeText(out.url);status(msg,'Link copied.');}catch(_){status(msg,'Select and copy the generated link.');}}));status(msg,'Link ready.');});
    c.append(result);host.replaceChildren(c);
  }
  async function operationsTab(host){
    const [connections,schedules,runs,datasets]=await Promise.all([api('/api/data/connections'),api('/api/monitoring/schedules'),api('/api/monitoring/runs'),api('/api/data/datasets')]);
    if(!host.isConnected)return;
    const c=card('Connect advertising data','Native read adapters for Google Ads and Meta Ads. Credentials are stored encrypted and never returned.');
    const form=formIn(c);
    const provider=field(form,'Provider','provider',{options:[['google_ads','Google Ads'],['meta_ads','Meta Ads']]});
    const account=field(form,'Account ID','account-id',{placeholder:'Numeric advertising account ID'});
    const token=field(form,'Access token (optional for Google with refresh token)','access-token',{type:'password',required:false});
    const refresh=field(form,'Google refresh token (optional)','refresh-token',{type:'password',required:false});
    const manager=field(form,'Google manager account ID (optional)','manager-id',{required:false});
    const conversion=field(form,'Meta conversion action (required for Meta)','conversion-action',{required:false,placeholder:'offsite_conversion.fb_pixel_purchase'});
    const attribution=field(form,'Attribution definition','attribution',{placeholder:'Reported purchase conversions',maxLength:300});
    submit(form,'Verify connection',async msg=>{
      const payload={provider:provider.value,account_id:account.value,access_token:token.value||null,refresh_token:provider.value==='google_ads'?(refresh.value||null):null,
        manager_account:provider.value==='google_ads'?(manager.value||null):null,conversion_action:provider.value==='meta_ads'?(conversion.value||null):null,attribution:attribution.value};
      try{await api('/api/data/connections','POST',payload);status(msg,'Connection verified.');await draw();}finally{token.value='';refresh.value='';}
    });
    const listCard=card('Verified connections','Sync completed reporting periods to immutable evidence datasets.');
    const list=e('div',null,'growth-list');for(const item of connections.items)list.append(row(item.account_name,item.provider+' · '+item.account_id+' · '+(item.enabled?'Verified':'Disconnected')));
    if(!connections.items.length)empty(list,'No verified advertising accounts yet.','Connect account',()=>account.focus());
    listCard.append(list);
    const syncForm=formIn(listCard);
    const conn=field(syncForm,'Connection','sync-connection',{options:[['','Select connection'],...connections.items.filter(x=>x.enabled).map(x=>[x.id,x.account_name])]});
    const start=field(syncForm,'Start date','sync-start',{type:'date'});const end=field(syncForm,'End date','sync-end',{type:'date'});
    submit(syncForm,'Sync evidence',async msg=>{const result=await api('/api/data/connections/'+encodeURIComponent(conn.value)+'/sync','POST',{start_date:start.value,end_date:end.value});status(msg,result.row_count+' dated rows saved. Open the marketing agent to analyse the dataset.');});
    const monitor=card('Scheduled monitoring','Read-only recurring checks. The monitoring worker must be running to execute schedules.');
    const mf=formIn(monitor);
    const name=field(mf,'Schedule name','schedule-name',{maxLength:100});
    const options=[['','Select evidence source'],...connections.items.filter(x=>x.enabled).map(x=>['connection:'+x.id,x.account_name+' · live refresh']),...datasets.items.filter(x=>x.source==='user_import').map(x=>['dataset:'+x.id,x.provider+' · '+x.account_id+' · imported evidence'])];
    const ref=field(mf,'Evidence source','schedule-source',{options});
    const interval=field(mf,'Cadence','schedule-cadence',{options:[['1440','Daily'],['10080','Weekly'],['60','Hourly']]});
    const roas=field(mf,'Target ROAS (optional)','schedule-roas',{type:'number',required:false,min:.01,max:1000,step:.01});
    submit(mf,'Create schedule',async msg=>{
      const [kind,id]=ref.value.split(':');if(!id)throw new Error('Select an evidence source.');
      await api('/api/monitoring/schedules','POST',{name:name.value,...(kind==='connection'?{connection_id:id}:{reference_dataset_id:id}),interval_minutes:Number(interval.value),targets:roas.value?{target_roas:Number(roas.value)}:{}});
      status(msg,'Schedule saved.');await draw();
    });
    const scheduleList=e('div',null,'growth-list');for(const item of schedules.items){
      scheduleList.append(row(item.name,(item.enabled?'Enabled':'Disabled')+' · every '+item.interval_minutes+' min',btn(item.enabled?'Disable':'Enable',async()=>{try{await api('/api/monitoring/schedules/'+encodeURIComponent(item.id)+'/state','POST',{enabled:!item.enabled});await draw();}catch(err){window.AtomUI.toast(err.message);}})));
    }
    if(!schedules.items.length)scheduleList.append(e('p','No monitoring schedules yet.','t-meta'));monitor.append(scheduleList);
    const receipts=card('Monitoring runs','Review actual worker receipts. An interrupted or stale run is never marked successful.');
    const rr=e('div',null,'growth-list');for(const item of runs.items)rr.append(row(item.status,dateText(item.started_at),btn('Export receipt',async()=>{try{jsonDownload(await api('/api/monitoring/runs/'+encodeURIComponent(item.id)),'monitoring-receipt.json');}catch(err){window.AtomUI.toast(err.message);}})));
    if(!runs.items.length)rr.append(e('p','No worker runs recorded.','t-meta'));receipts.append(rr);
    host.replaceChildren(c,listCard,monitor,receipts);
  }
  const ui={api,e,btn,card,status,field,formIn,submit,empty,fail,loading,row,lines,dateText,pct,readJSON,jsonDownload,download,draw,select};
  const renderers={brand:brandTab,drafts:draftsTab,visibility:visibilityTab,tracking:trackingTab,operations:operationsTab,...window.AtomGrowthExtension(ui),...window.AtomMarketingExperience(ui),...window.AtomProductWorkspaces(ui),...window.AtomProductNext(ui)};
  function draw(){
    if(!panel)return;
    const id=++generation;const target=e('div',null,'growth-panel');panel.replaceChildren(target);loading(target);panel.setAttribute('aria-busy','true');
    if(!window.AtomState?.apiConnected){panel.removeAttribute('aria-busy');empty(target,'Connect to your organisation before using live growth tools.','Try again',draw);return;}
    Promise.resolve(renderers[active](target)).catch(err=>{if(id===generation)fail(target,err,draw);}).finally(()=>{if(id===generation)panel.removeAttribute('aria-busy');});
  }
  function select(key,render=true){
    if(!renderers[key])return;active=key;
    const group=groups.find(g=>g.includes(key))||[];
    for(const b of tabs.querySelectorAll('button')){const selected=b.dataset.growthTab===key;b.hidden=!group.includes(b.dataset.growthTab);b.setAttribute('aria-selected',String(selected));b.tabIndex=selected?0:-1;}
    tabs.hidden=true;
    panel.removeAttribute('role');panel.setAttribute('aria-labelledby','growth-page-title');
    $('page-growth-workspace').querySelector('.page-title').id='growth-page-title';
    const page=$('page-growth-workspace');page.querySelector('.page-title').textContent=tabDefs.find(x=>x[0]===key)?.[1]||'Marketing';
    page.querySelector('.page-desc').textContent=subtitles[key]||'';
    const help=$('growth-module-help');if(help&&window.AtomDocs){help.href=window.AtomDocs.url(window.AtomDocs.modules[key]);help.setAttribute('aria-label','Learn more about '+page.querySelector('.page-title').textContent+' (opens in new tab)');}
    for(const nav of document.querySelectorAll('[data-growth-module]')){if(page.classList.contains('active')&&nav.dataset.growthModule===key)nav.setAttribute('aria-current','page');else nav.removeAttribute('aria-current');}
    const rootNav=document.querySelector('[data-page="growth-workspace"]');
    if(page.classList.contains('active')&&key==='brand')rootNav?.setAttribute('aria-current','page');else rootNav?.removeAttribute('aria-current');
    if(render)draw();
  }
  function init(){
    panel=$('growth-panel');tabs=$('growth-tabs');if(!panel||!tabs)return;
    tabs.setAttribute('role','tablist');
    for(const [key,label] of tabDefs){const b=e('button',label,'tab');b.type='button';b.dataset.growthTab=key;b.id='growth-tab-'+key;b.setAttribute('role','tab');b.setAttribute('aria-controls','growth-panel');b.setAttribute('aria-selected',String(key===active));b.tabIndex=key===active?0:-1;b.onclick=()=>select(key);tabs.append(b);}
    panel.setAttribute('role','tabpanel');
    window.AtomGrowthSelect=key=>{if(!renderers[key])return;active=key;window.showPage('growth-workspace');};
    const originalPage=window.showPage;
    const aliases={'ads-google':'ads','ads-meta':'ads','ads-tiktok':'ecosystem','ads-linkedin':'ecosystem','social-studio':'drafts','social-calendar':'delivery','social-scheduled':'delivery','social-published':'delivery','social-analytics':'measurement','seo-overview':'research','seo-audit':'research','seo-keywords':'research','seo-rankings':'research','seo-competitors':'research','website-overview':'pages','website-pages':'pages','website-content':'drafts','website-performance':'research','ai-visibility':'visibility','ai-brand':'visibility','ai-competitors':'visibility','ai-citations':'visibility','analytics':'measurement','automations':'operations','integrations':'ecosystem','billing':'settings','settings':'settings'};
    window.showPage=id=>{if(aliases[id]){window.AtomGrowthSelect(aliases[id]);return false;}return originalPage(id);};
    tabs.addEventListener('keydown',event=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();const buttons=[...tabs.querySelectorAll('button:not([hidden])')];const i=buttons.findIndex(x=>x.dataset.growthTab===active);const j=event.key==='Home'?0:event.key==='End'?buttons.length-1:(i+(event.key==='ArrowRight'?1:buttons.length-1))%buttons.length;select(buttons[j].dataset.growthTab);buttons[j].focus();});
    select(active,false);
    document.addEventListener('atom:page',event=>{if(event.detail==='growth-workspace')select(active);else for(const nav of document.querySelectorAll('[data-growth-module]'))nav.removeAttribute('aria-current');});
    document.addEventListener('atom:session',()=>{if($('page-growth-workspace').classList.contains('active'))draw();if(window.AtomState?.apiConnected)renderers.settingsOverview?.($('page-dashboard'));});
    document.addEventListener('atom:page',event=>{if(event.detail==='dashboard'&&window.AtomState?.apiConnected)renderers.settingsOverview?.($('page-dashboard'));});
    if(window.AtomState?.apiConnected)renderers.settingsOverview?.($('page-dashboard'));
    else $('page-dashboard').replaceChildren(e('p','Connecting to workspace…','t-meta'));
    for(const page of document.querySelectorAll('.page')) {
      if(['page-growth-workspace','page-ai-agent','page-website-scan'].includes(page.id))continue;
      const header=page.querySelector('.page-header');
      if(header){const note=e('p','Prototype · sample data. Use Growth workspace or the marketing agent for evidence-backed operations.','legacy-source-note');header.after(note);}
    }
  }
  document.addEventListener('DOMContentLoaded',init);
})();
