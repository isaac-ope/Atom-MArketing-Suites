/* First-party lifecycle, publishing, media and research. Crowther token primitives. */
window.AtomGrowthExtension=({api,e,btn,card,status,field,formIn,submit,empty,fail,loading,row,lines,dateText,pct,readJSON,jsonDownload,download,draw,select})=>{
  const id=x=>encodeURIComponent(x);
  const options=(items,label)=>[['','Select'],...items.map(x=>[x.id,label(x)])];
  const check=(form,label,name)=>{const w=e('label',null,'field-label'),n=e('input');n.type='checkbox';n.name=name;w.append(n,document.createTextNode(' '+label));form.append(w);return n;};
  const json=(host,value)=>window.AtomMarketingReport(host,value);
  const action=(label,callback,host)=>btn(label,async()=>{try{await callback();}catch(error){status(host,error.message,true);}});
  const safeKey=()=>crypto.randomUUID();
  function importCard(title,desc,endpoint,template){
    const c=card(title,desc),f=formIn(c),file=field(f,'JSON input','json-file',{type:'file'});file.accept='.json,application/json';
    const result=e('div');
    submit(f,'Run analysis',async msg=>{const r=await api(endpoint,'POST',await readJSON(file.files[0]));status(msg,'Analysis complete.');json(result,r);result.append(btn('Export result',()=>jsonDownload(r,'marketing-report.json')));});
    c.append(btn('Download input template',()=>jsonDownload(template,'input-template.json')),result);return c;
  }
  async function settingsOverview(host){
    const token=Symbol();host._summaryToken=token;
    const header=e('div',null,'page-head');header.append(e('div','Marketing operations','eyebrow'),e('h1','Overview','page-title'),e('p','Manage marketing using saved workspace records.','page-desc'));
    const overview=card('Your workspace',window.AtomState.demo?'Development sample workspace. External campaigns are not dispatched.':'Counts below are from recent saved records, not marketing estimates.');
    const grid=e('div',null,'growth-grid');overview.append(grid);
    const links=card('Get started','Choose a workflow. Unconfigured providers remain unavailable.');
    for(const [key,label,desc] of [['brand','Set brand context','Positioning and voice'],['drafts','Create content','Drafts and approved pages'],['crm','Manage contacts','Leads and consent'],['research','Measure organic search','Google reporting and competitor watches'],['ads','Review advertising','Evidence and controlled actions'],['operations','Configure monitoring','Recurring checks']]){
      links.append(row(label,desc,btn('Open',()=>window.AtomGrowthSelect(key))));
    }
    host.replaceChildren(header,overview,links);
    const sources=[['Saved datasets','/api/data/datasets'],['Saved drafts','/api/growth/drafts'],['Recent contacts','/api/lifecycle/contacts'],['Published page records','/api/lifecycle/pages'],['Monitoring schedules','/api/monitoring/schedules'],['Delivery plans','/api/delivery/plans']];
    const values=await Promise.allSettled(sources.map(x=>api(x[1])));
    if(host._summaryToken!==token)return;
    values.forEach((x,i)=>{const c=e('div',null,'card growth-card');c.append(e('div',sources[i][0],'t-meta'),e('strong',x.status==='fulfilled'?String(x.value.items?.length??0):'Unavailable','stat-value'));grid.append(c);});
  }
  async function crm(host){
    const d=await api('/api/lifecycle/contacts');if(!host.isConnected)return;
    const c=card('Contacts','Consent is recorded separately. New contacts are not automatically subscribed.');
    const f=formIn(c),email=field(f,'Email','crm-email',{type:'email'}),name=field(f,'Name','crm-name',{required:false,maxLength:160}),tags=field(f,'Tags (one per line)','crm-tags',{multiline:true,required:false});
    submit(f,'Add contact',async msg=>{await api('/api/lifecycle/contacts','POST',{email:email.value,name:name.value,tags:lines(tags.value)});status(msg,'Contact saved.');await draw();});
    const list=card('Pipeline','Edit stages and retain evidence of marketing permission.');
    for(const item of d.items){
      const detail=e('details');detail.append(e('summary',item.name?item.name+' · '+item.email:item.email),e('p',item.stage+' · '+item.consent,'t-meta'));
      const ef=formIn(detail),n=field(ef,'Contact name','contact-name',{value:item.name,required:false}),stage=field(ef,'Stage','contact-stage',{options:['lead','qualified','opportunity','customer','lost'].map(x=>[x,x]),value:item.stage}),tg=field(ef,'Tags','contact-tags',{multiline:true,value:item.tags.join('\n'),required:false});
      submit(ef,'Save contact',async msg=>{await api('/api/lifecycle/contacts/'+id(item.id),'PUT',{expected_revision:item.revision,name:n.value,stage:stage.value,tags:lines(tg.value)});status(msg,'Saved.');await draw();});
      const cf=formIn(detail),choice=field(cf,'Marketing permission','consent-decision',{options:[['confirmed','Confirm documented permission'],['withdrawn','Withdraw permission']]}),evidence=field(cf,'Permission evidence','consent-evidence',{multiline:true,maxLength:1000});
      submit(cf,'Record permission',async msg=>{await api('/api/lifecycle/contacts/'+id(item.id)+'/consent','POST',{expected_revision:item.revision,decision:choice.value,evidence:evidence.value});status(msg,'Consent event recorded.');await draw();});
      const history=e('div');detail.append(action('View consent history',async()=>json(history,await api('/api/lifecycle/contacts/'+id(item.id)+'/consent')),history),history);list.append(detail);
    }
    if(!d.items.length)list.append(e('p','No contacts yet.','t-meta'));host.replaceChildren(c,list);
  }
  async function pages(host){
    const [data,drafts]=await Promise.all([api('/api/lifecycle/pages'),api('/api/growth/drafts')]);if(!host.isConnected)return;
    const c=card('Publish landing pages','Publish a current approved draft. Optional second variant receives randomly selected page renders. No visitor cookies are used.');
    const approved=drafts.items.filter(x=>x.kind==='landing_page'&&x.status==='approved');
    const f=formIn(c),first=field(f,'Approved landing page','publish-draft',{options:options(approved,x=>x.title+' · r'+x.revision)}),second=field(f,'Second variant (optional)','publish-variant',{options:[['','None'],...approved.map(x=>[x.id,x.title+' · r'+x.revision])],required:false}),privacy=field(f,'Privacy notice URL','publish-privacy',{type:'url'});
    if(data.enabled)submit(f,'Publish page',async msg=>{
      const a=approved.find(x=>x.id===first.value),b=approved.find(x=>x.id===second.value);if(!a)throw new Error('Select an approved page.');
      const r=await api('/api/lifecycle/pages','POST',{draft_id:a.id,expected_revision:a.revision,variant_draft_id:b?.id||null,variant_revision:b?.revision||null,privacy_url:privacy.value});status(msg,'Published at '+r.path);await draw();
    });else c.append(e('p','Public page hosting is disabled by the instance administrator.','t-meta'));
    const list=card('Published releases','Submission rates are per observed render, not unique-user conversion rates.');
    for(const item of data.items){
      const actions=e('div',null,'growth-actions'),report=e('div');
      if(item.active){const a=e('a','Open page','btn btn-secondary');a.href=item.path;a.target='_blank';a.rel='noopener noreferrer';actions.append(a,action('Unpublish',async()=>{await api('/api/lifecycle/pages/'+id(item.id)+'/state','POST',{expected_revision:item.revision,active:false});await draw();},report));}
      actions.append(action('Report',async()=>{const r=await api('/api/lifecycle/pages/'+id(item.id)+'/report');report.replaceChildren();for(const v of r.variants)report.append(row('Variant '+(v.variant+1),v.renders+' renders · '+v.submissions+' submissions · '+pct(v.submission_rate)));report.append(e('p',r.limitations.join(' '),'t-meta'));},report));
      list.append(row(item.title,(item.active?'Published':'Unpublished')+' · '+item.variants+' variant(s)',actions),report);
    }
    if(!data.items.length)list.append(e('p','No published releases.','t-meta'));host.replaceChildren(c,list);
  }
  async function delivery(host){
    const [caps,drafts,contacts,connections,plans,jobs]=await Promise.all([api('/api/delivery/capabilities'),api('/api/growth/drafts'),api('/api/lifecycle/contacts'),api('/api/delivery/connections'),api('/api/delivery/plans'),api('/api/delivery/jobs')]);if(!host.isConnected)return;
    const c=card('Publishing accounts',caps.dispatch_enabled?'External dispatch enabled.':'External dispatch disabled. Draft and review workflows remain available.');
    const f=formIn(c),provider=field(f,'Provider','social-provider',{options:[['facebook_page','Facebook Page'],['mastodon','Mastodon']]}),account=field(f,'Account ID','social-account'),token=field(f,'Scoped access token','social-token',{type:'password'});
    submit(f,'Verify account',async msg=>{try{await api('/api/delivery/connections','POST',{provider:provider.value,account_id:account.value,access_token:token.value});status(msg,'Account verified.');await draw();}finally{token.value='';}});
    for(const item of connections.items)c.append(row(item.name,item.provider+' · '+(item.enabled?'Verified':'Disconnected'),item.enabled?btn('Disconnect',async()=>{try{await api('/api/delivery/connections/'+id(item.id)+'/disconnect','POST',{});await draw();}catch(err){window.AtomUI.toast(err.message);}}):null));
    const emails=drafts.items.filter(x=>x.kind==='email_sequence'&&x.status==='approved'),posts=drafts.items.filter(x=>x.kind==='social_post'&&x.status==='approved');
    const journey=card('Email journeys','Select confirmed contacts and create up to five steps. '+(caps.smtp_configured?'SMTP configured.':'SMTP not configured.'));
    const jf=formIn(journey),title=field(jf,'Journey name','journey-title'),draft=field(jf,'Approved email draft','journey-draft',{options:options(emails,x=>x.title)}),recipients=field(jf,'Recipients with confirmed permission','journey-contacts',{options:contacts.items.filter(x=>x.consent==='confirmed').map(x=>[x.id,x.name||x.email])});recipients.multiple=true;
    const steps=e('div'),fields=[];jf.append(steps);
    const add=()=>{if(fields.length>=5)return;const section=e('div',null,'growth-panel');steps.append(section);
      const subject=field(section,'Subject','journey-subject-'+fields.length),body=field(section,'Body','journey-body-'+fields.length,{multiline:true}),delay=field(section,'Hours after approval','journey-delay-'+fields.length,{type:'number',min:0,max:720,value:fields.length*24});fields.push({subject,body,delay});};
    add();jf.append(btn('Add email step',add));
    submit(jf,'Create review plan',async msg=>{
      const d=emails.find(x=>x.id===draft.value);if(!d)throw new Error('Select an approved email draft.');
      await api('/api/delivery/journeys','POST',{title:title.value,draft_id:d.id,draft_revision:d.revision,contact_ids:[...recipients.selectedOptions].map(x=>x.value),steps:fields.map(x=>({subject:x.subject.value,body:x.body.value,delay_hours:Number(x.delay.value)}))});status(msg,'Plan awaiting approval.');await draw();
    });
    const social=card('Schedule a social post','Text publishing through a verified account. No automatic retry after ambiguous acceptance.');
    const sf=formIn(social),sd=field(sf,'Approved social draft','social-draft',{options:options(posts,x=>x.title)}),sc=field(sf,'Publishing account','social-connection',{options:options(connections.items.filter(x=>x.enabled),x=>x.name)}),text=field(sf,'Post text','social-text',{multiline:true,maxLength:3000}),delay=field(sf,'Hours after approval','social-delay',{type:'number',min:0,max:168,value:0});
    submit(sf,'Create review plan',async msg=>{const d=posts.find(x=>x.id===sd.value);if(!d)throw new Error('Select an approved social draft.');
      await api('/api/delivery/social','POST',{draft_id:d.id,draft_revision:d.revision,connection_id:sc.value,text:text.value,delay_hours:Number(delay.value)});status(msg,'Plan awaiting approval.');await draw();});
    const review=card('Delivery review queue','Review exact content and recipients. Approval authorizes the worker to dispatch at the listed delay.');
    for(const p of plans.items){const detail=e('details');detail.append(e('summary',p.title+' · '+p.status),e('pre',JSON.stringify(p.payload,null,2),'growth-code'));
      const msg=e('p',null,'field-help'),actions=e('div',null,'growth-actions');
      if(p.status==='pending_review')actions.append(action('Approve plan',async()=>{if(!confirm('Approve this exact plan for external delivery?'))return;await api('/api/delivery/plans/'+id(p.id)+'/review','POST',{decision:'approve',fingerprint:p.fingerprint});await draw();},msg));
      if(['pending_review','approved'].includes(p.status))actions.append(action('Cancel pending delivery',async()=>{await api('/api/delivery/plans/'+id(p.id)+'/review','POST',{decision:'cancel',fingerprint:p.fingerprint});await draw();},msg));detail.append(actions,msg);review.append(detail);}
    if(!plans.items.length)review.append(e('p','No delivery plans.','t-meta'));
    const receipts=card('Scheduled and completed delivery','SMTP acceptance does not prove inbox delivery.');
    for(const x of jobs.items)receipts.append(row(x.status,'Step '+(x.step+1)+' · '+new Date(x.due_at*1000).toLocaleString(),x.receipt?btn('Export receipt',()=>jsonDownload(x,'delivery-receipt.json')):null));
    if(!jobs.items.length)receipts.append(e('p','No delivery jobs.','t-meta'));host.replaceChildren(c,journey,social,review,receipts);
  }
  async function research(host){
    const [records,watches,crowther]=await Promise.all([api('/api/research/records'),api('/api/research/competitors'),api('/api/research/crowther/capabilities')]);if(!host.isConnected)return;
    const c=card('Search Console & Analytics','Read reports from an authorised Google property. Tokens are used for this request and not saved.');
    const f=formIn(c),source=field(f,'Source','google-source',{options:[['search_console','Search Console'],['ga4','Google Analytics 4']]}),property=field(f,'Property','google-property',{placeholder:'sc-domain:example.com or numeric GA4 ID'}),token=field(f,'Scoped access token','google-token',{type:'password'}),start=field(f,'Start date','google-start',{type:'date'}),end=field(f,'End date','google-end',{type:'date'});
    submit(f,'Fetch report',async msg=>{try{await api('/api/research/google','POST',{source:source.value,property_id:property.value,access_token:token.value,start_date:start.value,end_date:end.value});status(msg,'Observed report saved.');await draw();}finally{token.value='';}});
    const watch=card('Competitor observations','Recurring public-page title, description and heading checks, not estimated traffic or revenue.');
    const wf=formIn(watch),name=field(wf,'Competitor','watch-name'),url=field(wf,'Public website URL','watch-url',{type:'url'}),cadence=field(wf,'Hours between checks','watch-hours',{type:'number',min:12,max:168,value:24});
    submit(wf,'Create watch',async msg=>{await api('/api/research/competitors','POST',{name:name.value,url:url.value,interval_hours:Number(cadence.value)});status(msg,'Watch saved.');await draw();});
    for(const w of watches.items)watch.append(row(w.name,w.url+' · '+(w.enabled?'Enabled':'Stopped'),w.enabled?btn('Stop',async()=>{try{await api('/api/research/competitors/'+id(w.id)+'/stop','POST',{});await draw();}catch(err){window.AtomUI.toast(err.message);}}):null));
    for(const r of watches.runs.slice(0,20))watch.append(row(r.status,dateText(r.started_at)));
    const list=card('Saved research','Inspect observed data and limitations.');
    const result=e('div');
    for(const r of records.items)list.append(row(r.title,r.kind.replaceAll('_',' ')+' · '+dateText(r.created_at),action('Open',async()=>{const v=await api('/api/research/records/'+id(r.id));json(result,v);result.append(btn('Export JSON',()=>jsonDownload(v,'research-report.json')));},result)));
    const market=card('Market & competitor research','Search public sources through Crowther Search. Source failures and citations are retained.');
    if(crowther.configured){const mf=formIn(market),title=field(mf,'Research title','market-title'),category=field(mf,'Category','market-category',{options:crowther.categories.map(x=>[x,x])}),question=field(mf,'Research question','market-query',{multiline:true,maxLength:500});
      submit(mf,'Collect research',async msg=>{await api('/api/research/crowther','POST',{title:title.value,category:category.value,query:question.value,confirm_search:true});status(msg,'Evidence saved.');await draw();});
    }else market.append(e('p','Crowther Search is not configured for this organisation.','t-meta'));
    list.append(result);if(!records.items.length)list.append(e('p','No saved research reports.','t-meta'));host.replaceChildren(market,c,watch,list);
  }
  async function measurement(host){
    const d=await api('/api/lifecycle/contacts');const {modal,action:uiAction,table,human,admin}=window.AtomWorkspacePrimitives;if(!host.isConnected)return;
    const event=card('Record attribution events','Record first-party touchpoints or observed conversions using stable unique event IDs.');
    const f=formIn(event),contact=field(f,'Contact','event-contact',{options:options(d.items,x=>x.name||x.email)}),kind=field(f,'Event','event-kind',{options:[['touch','Marketing touch'],['conversion','Business conversion']]}),key=field(f,'External event ID','event-key'),when=field(f,'When (local time)','event-when',{type:'datetime-local'}),source=field(f,'Source (touch)','event-source',{required:false}),medium=field(f,'Medium (touch)','event-medium',{required:false}),campaign=field(f,'Campaign (touch)','event-campaign',{required:false}),value=field(f,'Value in currency minor units (conversion)','event-value',{type:'number',min:0,required:false}),currency=field(f,'Currency (conversion)','event-currency',{maxLength:3,required:false});
    submit(f,'Record event',async msg=>{const common={contact_id:contact.value,event_key:key.value,occurred_at:Math.floor(new Date(when.value).getTime()/1000)};
      await api('/api/lifecycle/'+(kind.value==='touch'?'touches':'conversions'),'POST',kind.value==='touch'?{...common,source:source.value,medium:medium.value,campaign:campaign.value}:{...common,value_minor:Number(value.value),currency:currency.value.toUpperCase()});status(msg,'Event recorded.');});
    const attrib=card('Cross-channel attribution','First touch, last touch and linear allocation describe observed journeys, not causal incrementality.');
    const af=formIn(attrib),days=field(af,'Reporting days','attribution-days',{type:'number',min:1,max:365,value:30}),lookback=field(af,'Lookback days','attribution-lookback',{type:'number',min:1,max:90,value:30}),ar=e('div');
    submit(af,'Generate attribution report',async msg=>{const r=await api('/api/measurement/reports/attribution','POST',{days:Number(days.value),lookback:Number(lookback.value)});json(ar,r.report);ar.append(btn('Export report',()=>jsonDownload(r,'attribution.json')));status(msg,'Report saved.');refreshReports();});attrib.append(ar);
    const exp=card('Binary experiment analysis','Use independent randomized groups, completed fixed horizon and a prespecified outcome.');
    const ef=formIn(exp),reference=field(ef,'Experiment reference','exp-ref'),cv=field(ef,'Control units','exp-cv',{type:'number',min:1}),cc=field(ef,'Control conversions','exp-cc',{type:'number',min:0}),tv=field(ef,'Treatment units','exp-tv',{type:'number',min:1}),tc=field(ef,'Treatment conversions','exp-tc',{type:'number',min:0}),rand=check(ef,'Independent randomized groups','exp-random'),fixed=check(ef,'Fixed horizon completed','exp-fixed'),single=check(ef,'Single prespecified outcome','exp-single'),er=e('div');
    submit(ef,'Analyze experiment',async msg=>{const r=await api('/api/measurement/reports/experiment','POST',{reference:reference.value,randomized:rand.checked,fixed_horizon_complete:fixed.checked,single_prespecified_outcome:single.checked,control:{visitors:Number(cv.value),conversions:Number(cc.value)},treatment:{visitors:Number(tv.value),conversions:Number(tc.value)}});json(er,r.report);status(msg,'Report saved.');refreshReports();});exp.append(er);
    const mmm=importCard('Bayesian marketing mix model','Fit at least 40 contiguous weekly observations with chronological holdout and user-defined carryover and saturation.','/api/research/mmm',
      {title:'',currency:'USD',outcome_name:'revenue',evidence_reference:'',channels:[{name:'search',adstock:0.2,half_saturation:1000},{name:'social',adstock:0.5,half_saturation:1000}],control_names:[],weeks:[{week:'YYYY-MM-DD',outcome:0,spend:{search:0,social:0},controls:{}}],holdout_weeks:8,prior_scale:1});
    const budget=importCard('Constrained budget scenarios','Use externally calibrated response curves. This does not change campaigns.','/api/measurement/reports/budget-scenario',
      {currency:'USD',total_budget_minor:400,quantum_minor:100,evidence_reference:'',method:'external_calibrated_model',confidence_level:.95,horizon_days:30,channels:[]});
    const library=card('Saved measurement reports','Reopen actual analysis results and export their source inputs. Reports do not execute ad changes.');
    const reportKind=e('select',null,'input'),results=e('div'),pager=e('div',null,'record-pagination'),info=e('span',null,'t-meta');reportKind.setAttribute('aria-label','Filter report type');
    for(const [k,label] of [['','All reports'],['attribution_report','Attribution'],['experiment_report','Experiments'],['bayesian_mmm','Marketing mix model'],['budget_scenario','Budget scenarios']])reportKind.append(new Option(label,k));
    let offset=0,seq=0;const prev=uiAction('Previous',()=>{offset=Math.max(0,offset-25);refreshReports();}),next=uiAction('Next',()=>{offset+=25;refreshReports();});pager.append(info,prev,next);library.append(reportKind,uiAction('Refresh reports',()=>refreshReports()),results,pager);
    function inspect(item){modal(host,item.title,'Saved analysis · '+human(item.kind),(body,d)=>{const content=e('div');body.append(content);loading(content);api('/api/measurement/reports/'+id(item.id)).then(r=>{if(!d.isConnected)return;content.replaceChildren();json(content,r.report);body.append(uiAction('Export report',()=>jsonDownload(r,'measurement-report.json')));}).catch(err=>status(content,err.message,true));});}
    async function refreshReports(){const serial=++seq;try{const params=new URLSearchParams({limit:'25',offset:String(offset)});if(reportKind.value)params.set('kind',reportKind.value);const data=await api('/api/measurement/reports?'+params);if(serial!==seq||!library.isConnected)return;results.replaceChildren(data.items.length?table(['Report','Type','Created',''],data.items.map(r=>[r.title,human(r.kind),dateText(r.created_at),uiAction('Open report',()=>inspect(r),'btn btn-secondary btn-sm')])):e('p','No saved reports for this filter. Run an analysis to create one.','t-meta'));info.textContent=data.total?(offset+1)+'–'+Math.min(offset+25,data.total)+' of '+data.total:'0 reports';prev.disabled=offset===0;next.disabled=offset+25>=data.total;}catch(err){if(serial===seq)status(results,err.message,true);}}
    reportKind.onchange=()=>{offset=0;refreshReports();};
    // Keep the dashboard record-first: move each creation form into a deliberate dialog.
    for(const [c,label,title] of [[event,'Record event','Record attribution event'],[attrib,'Run attribution','Attribution report'],[exp,'Analyze experiment','Experiment analysis'],[mmm,'Fit model','Fit marketing mix model'],[budget,'Run scenario','Budget scenario']]){
      const form=c.querySelector('form');if(!form)continue;form.remove();
      const button=uiAction(label,()=>modal(host,title,'Use validated inputs and review the saved outcome.',(body,d)=>{body.append(form);d.addEventListener('close',()=>refreshReports(),{once:true});}),'btn btn-primary');button.hidden=c===event&&!admin();c.append(button);
    }
    host.replaceChildren(library,event,attrib,exp,mmm,budget);refreshReports();
  }
  async function media(host){
    const [caps,data]=await Promise.all([api('/api/media/capabilities'),api('/api/media/jobs')]);if(!host.isConnected)return;
    const c=card('Generate creative media','Run an approved image or video workflow. Generated media is private until exported.');
    if(caps.configured_kinds.length){const f=formIn(c),kind=field(f,'Media type','media-kind',{options:caps.configured_kinds.map(x=>[x,x])}),prompt=field(f,'Creative prompt','media-prompt',{multiline:true,maxLength:2500}),key=safeKey();
      submit(f,'Generate media',async msg=>{const r=await api('/api/media/jobs','POST',{kind:kind.value,prompt:prompt.value,request_key:key,confirm_generation:true});status(msg,r.status);await draw();});}
    else c.append(e('p','No ComfyUI workflows configured. Contact your administrator.','t-meta'));
    const list=card('Generated assets','Refresh queued jobs to retrieve their output.');
    for(const item of data.items){const result=e('div'),actions=e('div',null,'growth-actions');
      if(item.status==='queued')actions.append(action('Refresh',async()=>{await api('/api/media/jobs/'+id(item.id)+'/refresh','POST',{});await draw();},result));
      if(item.status==='ready')actions.append(action('Preview',async()=>{const blob=await api('/api/media/jobs/'+id(item.id)+'/content','GET',undefined,{responseType:'blob'}),url=URL.createObjectURL(blob);
        const n=e(blob.type.startsWith('video/')?'video':'img',null,'growth-media');n.src=url;if(n.tagName==='VIDEO')n.controls=true;else n.alt='Generated marketing asset';result.replaceChildren(n);
        const a=e('a','Download asset','btn btn-secondary');a.href=url;a.download='generated.'+({'image/jpeg':'jpg','image/png':'png','image/webp':'webp','image/gif':'gif','video/mp4':'mp4','video/webm':'webm'}[blob.type]||'bin');result.append(a);},result));
      if(!['queued','submitting','deleted'].includes(item.status))actions.append(action('Delete asset',async()=>{await api('/api/media/jobs/'+id(item.id),'DELETE');await draw();},result));
      list.append(row(item.kind+' · '+item.status,item.prompt,actions),result);
    }
    if(!data.items.length)list.append(e('p','No generated media yet.','t-meta'));host.replaceChildren(c,list);
  }
  async function ads(host){
    const [p,d,intents]=await Promise.all([api('/api/execution/policy'),api('/api/data/datasets'),api('/api/execution/intents')]);if(!host.isConnected)return;
    const c=card('Advertising controls','Fresh native evidence, current provider state and separate administrator approval are required.');
    c.append(e('p','Global gate: '+(p.global_gate?'enabled':'disabled')+' · tenant policy: '+(p.enabled?'enabled':'disabled'),'t-meta'));
    const f=formIn(c),enabled=check(f,'Enable tenant execution policy','ad-policy');enabled.checked=p.enabled;const limit=field(f,'Daily operation limit','ad-limit',{type:'number',min:1,max:20,value:p.daily_limit});
    submit(f,'Save policy',async msg=>{await api('/api/execution/policy','POST',{enabled:enabled.checked,expected_revision:p.revision,daily_limit:Number(limit.value)});status(msg,'Policy saved.');await draw();});
    const formCard=card('Preview campaign change','Budget units: Google micros; Meta account minor units. Operator ceilings apply. Daily budgets are not hard daily spending caps.');
    const pf=formIn(formCard),dataset=field(pf,'Native dataset','ad-dataset',{options:options(d.items.filter(x=>x.source==='provider_api'),x=>x.provider+' · '+x.account_id+' · '+x.end_date)}),campaign=field(pf,'Campaign ID','ad-campaign'),op=field(pf,'Operation','ad-operation',{options:[['pause_campaign','Pause'],['resume_campaign','Resume'],['set_daily_budget','Set daily budget']]}),budget=field(pf,'Budget provider units (budget change only)','ad-budget',{type:'number',min:1,required:false}),reason=field(pf,'Reason','ad-reason',{multiline:true,maxLength:1000}),key=safeKey();
    submit(pf,'Prepare preview',async msg=>{await api('/api/execution/intents','POST',{dataset_id:dataset.value,campaign_id:campaign.value,operation:op.value,budget_provider_units:op.value==='set_daily_budget'?Number(budget.value):null,request_key:key,reason:reason.value});status(msg,'Preview ready for independent review.');await draw();});
    const queue=card('Campaign approvals','Inspect exact current and proposed state.');
    for(const x of intents.items){const detail=e('details'),msg=e('p',null,'field-help'),actions=e('div',null,'growth-actions');detail.append(e('summary',x.campaign_id+' · '+x.status),e('pre',JSON.stringify(x.preview,null,2),'growth-code'),e('p',x.reason,'t-meta'));
      if(x.status==='pending_review')for(const decision of ['approve','dismiss'])actions.append(action(decision==='approve'?'Approve preview':'Dismiss',async()=>{await api('/api/execution/intents/'+id(x.id)+'/review','POST',{decision,preview_fingerprint:x.preview_fingerprint});await draw();},msg));
      if(x.status==='approved'&&p.global_gate)actions.append(action('Execute approved change',async()=>{if(!confirm('Execute the exact approved campaign operation?'))return;await api('/api/execution/intents/'+id(x.id)+'/execute','POST',{confirm:x.preview.operation,preview_fingerprint:x.preview_fingerprint});await draw();},msg));
      if(['executing','reconciliation_required'].includes(x.status))actions.append(action('Reconcile provider state',async()=>{await api('/api/execution/intents/'+id(x.id)+'/reconcile','POST',{});await draw();},msg));
      if(x.result)detail.append(e('pre',JSON.stringify(x.result,null,2),'growth-code'));detail.append(actions,msg);queue.append(detail);
    }
    if(!intents.items.length)queue.append(e('p','No campaign change intents.','t-meta'));host.replaceChildren(c,formCard,queue);
  }
  async function ecosystem(host){
    const cap=await api('/api/ecosystem/capabilities');if(!host.isConnected)return;
    const c=card('Atom Connect','Short-lived Crowther leases are verified for user, organisation and tenancy. Read results are not saved to the workspace.');
    if(!cap.configured){c.append(e('p','Atom Connect is not configured for this instance or session.','t-meta'));host.replaceChildren(c);return;}
    const f=formIn(c),lease=field(f,'Crowther access lease','atom-lease',{type:'password'}),provider=field(f,'Provider','atom-provider',{options:Object.keys(cap.read_actions).map(x=>[x,x.replaceAll('_',' ')])}),act=field(f,'Read action','atom-action',{options:[]}),input=field(f,'Action input (JSON)','atom-input',{multiline:true,value:'{}'}),result=e('div');
    const setActions=()=>{act.replaceChildren(...cap.read_actions[provider.value].map(x=>{const o=e('option',x);o.value=x;return o;}));};provider.onchange=setActions;setActions();
    submit(f,'Run read action',async msg=>{try{const r=await api('/api/ecosystem/read','POST',{lease:lease.value,provider_id:provider.value,action_id:act.value,input:JSON.parse(input.value)});json(result,r);status(msg,'Read completed.');}finally{lease.value='';}});
    c.append(btn('List my connected accounts',async()=>{try{json(result,await api('/api/ecosystem/connections','POST',{lease:lease.value}));}catch(err){status(result,err.message,true);}finally{lease.value='';}}),result);host.replaceChildren(c);
  }
  async function settings(host){
    const [delivery,media,ecosystem]=await Promise.all([api('/api/delivery/capabilities'),api('/api/media/capabilities'),api('/api/ecosystem/capabilities')]);if(!host.isConnected)return;
    const c=card('Workspace configuration','Instance-level secrets and deployment configuration are managed by your administrator.');
    for(const [label,value] of [['Account',window.AtomState.user.name],['Authentication',window.AtomState.demo?'Development session':'Authenticated organisation'],['SMTP',delivery.smtp_configured?'Configured':'Not configured'],['External delivery',delivery.dispatch_enabled?'Enabled':'Disabled'],['Media generation',media.configured_kinds.join(', ')||'Not configured'],['Atom Connect',ecosystem.configured?'Configured':'Not configured'],['Billing','No in-app billing provider configured']])c.append(row(label,value));
    host.replaceChildren(c);
  }
  return {crm,pages,delivery,research,measurement,media,ads,ecosystem,settings,settingsOverview};
};
