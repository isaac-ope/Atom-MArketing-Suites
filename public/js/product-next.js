/* Purpose-built campaign management and integration workspaces. No simulated writes. */
window.AtomProductNext=({api,e,btn,card,status,field,formIn,submit,empty,fail,loading,row,lines,dateText,pct,readJSON,jsonDownload,download,draw,select})=>{
  const {modal,modalForm,table,pill,action,externalLink,options,human,admin}=window.AtomWorkspacePrimitives;
  const id=encodeURIComponent,num=v=>typeof v==='number'&&Number.isFinite(v)?new Intl.NumberFormat(undefined,{maximumFractionDigits:2}).format(v):'—';
  const currency=(v,c)=>typeof v==='number'&&Number.isFinite(v)?c+' '+num(v):'—';
  const providerLabel=x=>({google_ads:'Google Ads',meta_ads:'Meta Ads',ga4:'Google Analytics 4',facebook_page:'Facebook Pages',mastodon:'Mastodon'}[x]||human(x));
  const platforms=['google_ads','meta_ads','tiktok_ads','linkedin_ads','microsoft_ads','reddit_ads','pinterest_ads','snapchat_ads','youtube_ads','amazon_ads','apple_ads','x_ads'];
  function runButton(label,fn,host,primary=false){const b=action(label,async()=>{b.disabled=true;try{await fn();}catch(err){status(host,err.message+(err.requestId?' · Ref '+err.requestId:''),true);}finally{b.disabled=false;}},'btn '+(primary?'btn-primary':'btn-secondary')+' btn-sm');return b;}
  function stats(items){
    const grid=e('div',null,'record-stat-grid');
    for(const [label,value,note] of items){const box=e('div',null,'card record-stat');box.append(e('span',label,'t-meta'),e('strong',value,'record-stat-value'));if(note)box.append(e('span',note,'t-meta'));grid.append(box);}return grid;
  }
  function selectControl(label,items,value){const s=e('select',null,'input');s.setAttribute('aria-label',label);for(const [v,t] of items){const o=e('option',t);o.value=v;s.append(o);}if(value!==undefined)s.value=value;return s;}
  function toolrow(...nodes){const r=e('div',null,'record-filter-controls');r.append(...nodes);return r;}
  function header(title,description,...actions){const r=e('div',null,'record-workspace-head'),t=e('div'),a=e('div',null,'record-row-actions');t.append(e('h2',title),e('p',description,'t-meta'));a.append(...actions);r.append(t,a);return r;}
  function actualChart(rows,key,label){
    const wrap=e('div',null,'campaign-chart');
    if(!rows.length){wrap.append(e('p','No observed days.','t-meta'));return wrap;}
    const ns='http://www.w3.org/2000/svg',s=document.createElementNS(ns,'svg');s.setAttribute('viewBox','0 0 720 200');s.setAttribute('role','img');s.setAttribute('aria-label',label+' by observed day');
    const svg=(tag,attr,text)=>{const n=document.createElementNS(ns,tag);Object.entries(attr).forEach(([k,v])=>n.setAttribute(k,String(v)));if(text!==undefined)n.textContent=text;return n;};
    const values=rows.map(r=>r[key]),max=Math.max(1,...values.filter(v=>Number.isFinite(v))),x=i=>55+(rows.length===1?315:640*i/(rows.length-1)),y=v=>164-145*v/max;
    for(let i=0;i<=4;i++){const value=max*i/4,yy=y(value);s.append(svg('line',{x1:55,x2:695,y1:yy,y2:yy,stroke:'var(--border)'}),svg('text',{x:47,y:yy+4,'text-anchor':'end',fill:'var(--text-3)','font-size':11},num(value)));}
    let path='',prev=null;rows.forEach((r,i)=>{const v=r[key];if(!Number.isFinite(v)){prev=null;return;}if(prev!==null&&(Date.parse(r.day)-Date.parse(rows[prev].day))===86400000)path+=' L'+x(i)+' '+y(v);else path+=' M'+x(i)+' '+y(v);prev=i;});
    s.append(svg('path',{d:path,stroke:'var(--ink)','stroke-width':2,fill:'none','stroke-linejoin':'round','stroke-linecap':'round'}));
    rows.forEach((r,i)=>{if(Number.isFinite(r[key])){const dot=svg('circle',{cx:x(i),cy:y(r[key]),r:2.5,fill:'var(--ink)'});dot.append(svg('title',{},r.day+': '+num(r[key])));s.append(dot);}});
    for(const i of new Set([0,Math.floor((rows.length-1)/2),rows.length-1]))s.append(svg('text',{x:x(i),y:190,fill:'var(--text-3)','font-size':11,'text-anchor':i===0?'start':i===rows.length-1?'end':'middle'},rows[i].day));
    wrap.append(s,e('p','Observed reporting days only. Gaps are not interpolated.','t-meta'));return wrap;
  }
  async function ads(host){
    const [policy,datasets,intents,plans,drafts]=await Promise.all([api('/api/execution/policy'),api('/api/data/datasets?limit=100'),api('/api/execution/intents'),api('/api/product/campaign-plans?limit=100'),api('/api/growth/drafts?limit=100')]);
    if(!host.isConnected)return;
    const shell=e('div',null,'record-workspace');
    const newPlan=action('New campaign plan',()=>planDialog(),'btn btn-primary');newPlan.hidden=!admin();
    const policyBtn=action('Execution policy',()=>policyDialog(),'btn btn-secondary');policyBtn.hidden=!admin();
    shell.append(header('Campaign manager','Plan campaigns, inspect reported performance and review controlled changes.',policyBtn,newPlan));
    const summary=card('Campaign performance','Choose one dated account dataset. All totals and the trend use that dataset, not mixed accounts.');
    const ds=selectControl('Advertising dataset',[['','Select dataset'],...datasets.items.map(d=>[d.id,providerLabel(d.provider)+' · '+d.account_id+' · '+d.start_date+' – '+d.end_date])],datasets.items.some(x=>x.id===window.AtomPreferredDataset)?window.AtomPreferredDataset:datasets.items[0]?.id||'');window.AtomPreferredDataset=null;
    const compare=selectControl('Compare reporting period',[['','No comparison']]),metric=selectControl('Chart metric',[['spend','Spend'],['conversion_value','Reported value'],['conversions','Conversions'],['clicks','Clicks']]);
    const search=e('input',null,'input record-search');search.type='search';search.placeholder='Find campaign';search.setAttribute('aria-label','Find campaign');
    const state=selectControl('Campaign status',[['','All statuses'],...['active','paused','other','unknown'].map(v=>[v,human(v)])]);
    const order=selectControl('Sort campaigns',[['spend','Spend (highest)'],['conversion_value','Reported value (highest)'],['roas','ROAS (highest)'],['clicks','Clicks (highest)'],['name','Name']]);
    const display=e('div',null,'record-workspace'),notice=e('p',null,'field-help'),pager=e('div',null,'record-pagination'),range=e('span',null,'t-meta');let offset=0,serial=0,timer,last=null;
    const prev=action('Previous',()=>{offset=Math.max(0,offset-25);refresh();}),next=action('Next',()=>{offset+=25;refresh();});pager.append(range,prev,next);pager.hidden=true;
    summary.append(toolrow(ds,compare,metric),toolrow(search,state,order),notice,display,pager);
    function updateComparison(){const current=datasets.items.find(x=>x.id===ds.value);compare.replaceChildren(new Option('No comparison',''));if(current)for(const old of datasets.items.filter(x=>x.provider===current.provider&&x.account_id===current.account_id&&x.currency===current.currency&&x.attribution===current.attribution&&x.end_date<current.start_date))compare.append(new Option(old.start_date+' – '+old.end_date,old.id));}
    function renderReport(report){
      const d=report.dataset,t=report.totals,prior=report.comparison;
      function delta(key){const v=prior?.change_pct?.[key];return prior?((Number.isFinite(v)?(v>=0?'+':'')+num(v)+'% vs earlier period':'Comparison unavailable')+(prior.equal_period_length?'':' · unequal duration')):null;}
      const chart=actualChart(report.trend,metric.value,metric.selectedOptions[0].textContent);
      const rows=report.items.map(c=>{const controls=e('div',null,'record-row-actions');if(admin()&&d.source==='provider_api')controls.append(action('Prepare change',()=>previewDialog(d,c)));return [c.campaign_name,c.campaign_id,pill(human(c.latest_reported_status)),currency(c.metrics.spend,d.currency),num(c.metrics.clicks),num(c.metrics.conversions),c.metrics.roas===null?'—':num(c.metrics.roas)+'×',controls];});
      display.replaceChildren(stats([['Spend',currency(t.spend,d.currency),delta('spend')],['Reported value',currency(t.conversion_value,d.currency),delta('conversion_value')],['Conversions',num(t.conversions),delta('conversions')],['ROAS',t.roas===null?'—':num(t.roas)+'×',delta('roas')]]),chart,e('p',providerLabel(d.provider)+' · '+human(d.source)+' · '+d.attribution+' · '+report.campaign_count+' campaigns','t-meta'),rows.length?table(['Campaign','ID','Status','Spend','Clicks','Conversions','ROAS',''],rows):e('p','No matching campaigns.','t-meta'),e('p',report.limitations.join(' '),'t-meta'));
      pager.hidden=false;range.textContent=report.total?(offset+1)+'–'+Math.min(offset+25,report.total)+' of '+report.total:'0 campaigns';prev.disabled=offset===0;next.disabled=offset+25>=report.total;
    }
    async function refresh(){
      const ticket=++serial;notice.textContent='';pager.hidden=true;if(!ds.value){display.replaceChildren(e('p','Connect an advertising account or import dated campaign evidence to begin.','t-meta'),action('Open monitoring & data',()=>select('operations')));return;}
      display.setAttribute('aria-busy','true');
      const q=new URLSearchParams({offset:String(offset),limit:'25',sort:order.value});if(search.value.trim())q.set('search',search.value.trim());if(state.value)q.set('status',state.value);if(compare.value)q.set('compare_id',compare.value);
      try{const report=await api('/api/product/datasets/'+id(ds.value)+'/report?'+q);if(ticket!==serial||!host.isConnected)return;last=report;renderReport(report);}
      catch(err){if(ticket===serial){display.replaceChildren();status(notice,err.message,true);}}
      finally{if(ticket===serial)display.removeAttribute('aria-busy');}
    }
    ds.onchange=()=>{offset=0;updateComparison();refresh();};compare.onchange=state.onchange=order.onchange=()=>{offset=0;refresh();};metric.onchange=()=>{if(last)renderReport(last);};search.oninput=()=>{clearTimeout(timer);offset=0;timer=setTimeout(refresh,200);};
    function planDialog(existing){
      const p=existing?.plan||{},copies=drafts.items.filter(d=>d.kind==='ad_copy'&&d.status==='approved'),copyOpts=[['','No linked copy'],...copies.map(d=>[d.id,d.title+' · revision '+d.revision])];
      if(p.ad_copy_id&&!copies.some(d=>d.id===p.ad_copy_id))copyOpts.push([p.ad_copy_id,'Previous copy (select a current revision)']);
      modalForm(host,existing?'Edit campaign plan':'New campaign plan','Save an explicit local campaign specification. No external campaign or spend is created.',form=>({
        name:field(form,'Campaign name','plan-name',{value:p.name||'',maxLength:160}),
        provider:field(form,'Advertising platform','plan-provider',{options:platforms.map(x=>[x,providerLabel(x)]),value:p.provider||'google_ads'}),
        objective:field(form,'Objective','plan-objective',{options:['awareness','traffic','leads','sales'].map(x=>[x,human(x)]),value:p.objective||'leads'}),
        audience:field(form,'Audience and targeting brief','plan-audience',{multiline:true,maxLength:2000,value:p.audience||''}),
        destination:field(form,'Destination URL','plan-url',{type:'url',value:p.destination||''}),
        currency:field(form,'Currency (ISO code)','plan-currency',{value:p.currency||'USD',maxLength:3}),
        budget:field(form,'Planned daily budget','plan-budget',{type:'number',min:0.01,step:.01,value:p.daily_budget}),
        start:field(form,'Start date','plan-start',{type:'date',value:p.start_date||''}),
        end:field(form,'End date','plan-end',{type:'date',value:p.end_date||''}),
        copy:field(form,'Approved ad copy','plan-copy',{options:copyOpts,required:false,value:p.ad_copy_id||''}),
        state:existing?field(form,'Planning status','plan-state',{options:[['draft','Draft'],['ready_for_manual_setup','Ready for manual setup'],['archived','Archived']],value:existing.status}):null
      }),v=>{const c=copies.find(x=>x.id===v.copy.value);if(v.copy.value&&!c)throw Error('Select a current approved copy revision');const plan={name:v.name.value,provider:v.provider.value,objective:v.objective.value,audience:v.audience.value,destination:v.destination.value,currency:v.currency.value.toUpperCase(),daily_budget:Number(v.budget.value),start_date:v.start.value,end_date:v.end.value,ad_copy_id:c?.id||null,ad_copy_revision:c?.revision||null};return existing?api('/api/product/campaign-plans/'+id(existing.id),'PUT',{expected_revision:existing.revision,plan,status:v.state.value}):api('/api/product/campaign-plans','POST',plan);},'Save campaign plan',()=>draw());
    }
    function policyDialog(){
      modalForm(host,'Advertising controls','Global gates and provider limits still apply. An independent administrator reviews every change.',f=>({enabled:field(f,'Tenant execution policy','policy-enabled',{options:[['false','Disabled'],['true','Enabled']],value:String(policy.enabled)}),limit:field(f,'Daily operation limit','ad-limit',{type:'number',min:1,max:20,value:policy.daily_limit})}),v=>api('/api/execution/policy','POST',{enabled:v.enabled.value==='true',expected_revision:policy.revision,daily_limit:Number(v.limit.value)}),'Save policy',()=>draw());
    }
    function previewDialog(d,c){
      modalForm(host,'Preview campaign change',c.campaign_name+' · '+d.end_date+'. Provider ownership, current state, freshness and policy are checked on the server.',f=>({
        op:field(f,'Operation','ad-operation',{options:[['pause_campaign','Pause'],['resume_campaign','Resume'],['set_daily_budget','Set daily budget']]}),
        budget:field(f,'Budget provider units (Google micros / Meta minor units)','ad-budget',{type:'number',min:1,required:false}),
        reason:field(f,'Reason','ad-reason',{multiline:true,maxLength:1000})
      }),v=>api('/api/execution/intents','POST',{dataset_id:d.id,campaign_id:c.campaign_id,operation:v.op.value,budget_provider_units:v.op.value==='set_daily_budget'?Number(v.budget.value):null,request_key:crypto.randomUUID(),reason:v.reason.value}),'Prepare preview',()=>draw());
    }
    function inspectIntent(x){modal(host,'Campaign change review','An immutable preview. Approval and execution are separate operations.',(body,dialog)=>{
      body.append(pill(human(x.status)),e('p',x.reason),e('p','Expires: '+dateText(x.expires_at),'t-meta'));const view=e('div');window.AtomMarketingReport(view,x.preview);body.append(view);if(x.result){const v=e('div');window.AtomMarketingReport(v,x.result);body.append(v);}
      const actions=e('div',null,'record-dialog-actions'),msg=e('p',null,'field-help');
      async function request(path,data){await api('/api/execution/intents/'+id(x.id)+'/'+path,'POST',data);dialog.close();await draw();}
      if(admin()&&x.status==='pending_review')actions.append(runButton('Approve preview',()=>request('review',{decision:'approve',preview_fingerprint:x.preview_fingerprint}),msg,true),runButton('Dismiss',()=>request('review',{decision:'dismiss',preview_fingerprint:x.preview_fingerprint}),msg));
      if(admin()&&x.status==='approved'&&policy.global_gate)actions.append(runButton('Execute approved change',async()=>{if(confirm('Execute the exact approved campaign operation?'))await request('execute',{confirm:x.preview.operation,preview_fingerprint:x.preview_fingerprint});},msg,true));
      if(admin()&&['executing','reconciliation_required'].includes(x.status))actions.append(runButton('Reconcile provider state',()=>request('reconcile',{}),msg));body.append(msg,actions);
    });}
    const planCard=card('Campaign plans','Editable specifications and approved copy snapshots. Export or prepare for manual platform setup.');
    planCard.append(plans.items.length?table(['Name','Platform','Objective','Planned total','Status',''],plans.items.map(p=>{const actions=e('div',null,'record-row-actions');if(admin())actions.append(action('Edit',()=>planDialog(p)));actions.append(action('Export',()=>jsonDownload(p,'campaign-plan.json')));return [p.plan.name,providerLabel(p.plan.provider),human(p.plan.objective),currency(p.plan.planned_total_budget,p.plan.currency),pill(human(p.status)),actions];})):e('p','No campaign plans yet.','t-meta'));
    const approvals=card('Campaign approvals','Review current and proposed provider state before execution.');
    approvals.append(intents.items.length?table(['Campaign ID','Operation','Status','Created',''],intents.items.map(x=>[x.campaign_id,human(x.preview.operation),pill(human(x.status)),dateText(x.created_at),action('View preview',()=>inspectIntent(x))])):e('p','No campaign change intents.','t-meta'));
    const gate=card('Advertising controls','Global and tenant policy are enforced on every execution. Daily budgets are not hard spending caps.');
    gate.append(toolrow(pill(policy.global_gate?'Global gate enabled':'Global gate disabled'),pill(policy.enabled?'Tenant policy enabled':'Tenant policy disabled'),pill('Daily limit '+policy.daily_limit)));
    shell.append(summary,planCard,approvals,gate);host.replaceChildren(shell);updateComparison();await refresh();
  }

  async function operations(host){
    const [connections,schedules,runs,datasets,caps]=await Promise.all([api('/api/data/connections'),api('/api/monitoring/schedules'),api('/api/monitoring/runs'),api('/api/data/datasets?limit=100'),api('/api/data/capabilities')]);if(!host.isConnected)return;
    const shell=e('div',null,'record-workspace'),connect=action('Connect account',()=>connectDialog(),'btn btn-primary'),importData=action('Import evidence',()=>importDialog(),'btn btn-secondary');connect.hidden=importData.hidden=!admin();
    shell.append(header('Data connections','Connect provider accounts, sync completed periods and configure monitoring.',importData,connect));
    function connectDialog(existing){
      modalForm(host,existing?'Reconnect advertising account':'Connect advertising account','Use a scoped OAuth credential. Credentials are encrypted and never returned; authorization occurs in the provider console.',form=>{
        const p=field(form,'Provider','provider',{options:[['google_ads','Google Ads'],['meta_ads','Meta Ads']],value:existing?.provider||'google_ads'}),account=field(form,'Account ID','account-id',{value:existing?.account_id||''}),token=field(form,'Access token','access-token',{type:'password',required:false}),refresh=field(form,'Google refresh token','refresh-token',{type:'password',required:false}),manager=field(form,'Google manager account ID','manager-id',{required:false}),conversion=field(form,'Meta conversion action','conversion-action',{required:false,placeholder:'offsite_conversion.fb_pixel_purchase'}),attribution=field(form,'Attribution definition','attribution',{value:existing?.attribution||'',maxLength:300});
        function configure(){const google=p.value==='google_ads';for(const input of [refresh,manager])input.closest('.growth-field').hidden=!google;conversion.closest('.growth-field').hidden=google;conversion.required=!google;token.required=!google;}
        p.onchange=configure;configure();if(existing){p.disabled=true;account.readOnly=true;}return {p,account,token,refresh,manager,conversion,attribution};
      },async v=>{try{return await api('/api/data/connections','POST',{provider:v.p.value,account_id:v.account.value,access_token:v.token.value||null,refresh_token:v.p.value==='google_ads'?v.refresh.value||null:null,manager_account:v.p.value==='google_ads'?v.manager.value||null:null,conversion_action:v.p.value==='meta_ads'?v.conversion.value||null:null,attribution:v.attribution.value});}finally{v.token.value=v.refresh.value='';}},'Verify connection',()=>draw());
    }
    function syncDialog(c){modalForm(host,'Sync advertising evidence',c.account_name+' · completed dates, up to 31 days.',form=>({start:field(form,'Start date','sync-start',{type:'date'}),end:field(form,'End date','sync-end',{type:'date'})}),v=>api('/api/data/connections/'+id(c.id)+'/sync','POST',{start_date:v.start.value,end_date:v.end.value}),'Sync evidence',()=>draw());}
    function importDialog(){modalForm(host,'Import dated evidence','Upload normalized campaign/day JSON. Imports are not verified live provider data.',f=>{const file=field(f,'Evidence JSON','import-evidence',{type:'file'});file.accept='.json,application/json';return {file};},async v=>api('/api/data/datasets','POST',await readJSON(v.file.files[0])),'Import evidence',()=>draw());}
    const accounts=card('Verified connections','Last verified identity is recorded, not a continuous health guarantee.'),accountMsg=e('p',null,'field-help');accounts.append(accountMsg);
    accounts.append(connections.items.length?table(['Account','Platform','Currency','Last verified','State',''],connections.items.map(c=>{const a=e('div',null,'record-row-actions');if(admin()&&c.enabled){a.append(action('Sync',()=>syncDialog(c)),runButton('Check health',async()=>{await api('/api/product/connections/'+id(c.id)+'/verify','POST',{});await draw();},accountMsg),runButton('Disconnect',async()=>{if(confirm('Disconnect this account? Existing evidence is retained.')){await api('/api/data/connections/'+id(c.id)+'/disconnect','POST',{});await draw();}},accountMsg));}else if(admin())a.append(action('Reconnect',()=>connectDialog(c)));return [c.account_name,providerLabel(c.provider),c.currency,new Date(c.verified_at).toLocaleString(),pill(c.enabled?'Connected':'Disconnected',c.enabled?'positive':''),a];})):e('p','No verified advertising accounts.','t-meta'));
    const evidence=card('Evidence library','Immutable reporting datasets retain source, account, dates, currency and attribution.');
    evidence.append(datasets.items.length?table(['Provider','Account','Period','Source','Rows',''],datasets.items.map(d=>[providerLabel(d.provider),d.account_id,d.start_date+' – '+d.end_date,human(d.source),d.row_count,action('View performance',()=>{window.AtomPreferredDataset=d.id;select('ads');})])):e('p','No saved datasets.','t-meta'));
    const monitoring=card('Scheduled monitoring','Recurring read-only checks. Worker and provider configuration must be available.');
    const addSchedule=action('New schedule',()=>modalForm(host,'New monitoring schedule','Choose an authorized source and reporting cadence.',f=>({
      name:field(f,'Schedule name','schedule-name',{maxLength:100}),source:field(f,'Evidence source','schedule-source',{options:[['','Select source'],...connections.items.filter(c=>c.enabled).map(c=>['connection:'+c.id,c.account_name]),...datasets.items.filter(d=>d.source==='user_import').map(d=>['dataset:'+d.id,providerLabel(d.provider)+' · '+d.account_id])]}),
      cadence:field(f,'Cadence','schedule-cadence',{options:[['1440','Daily'],['10080','Weekly'],['60','Hourly']]}),
      roas:field(f,'Target ROAS (optional)','schedule-roas',{type:'number',min:.01,max:1000,step:.01,required:false})
    }),v=>{const [type,key]=v.source.value.split(':');if(!key)throw Error('Select evidence source');return api('/api/monitoring/schedules','POST',{name:v.name.value,...(type==='connection'?{connection_id:key}:{reference_dataset_id:key}),interval_minutes:Number(v.cadence.value),targets:v.roas.value?{target_roas:Number(v.roas.value)}:{}});},'Save schedule',()=>draw()),'btn btn-primary');addSchedule.hidden=!admin();monitoring.append(addSchedule);
    const monitorMsg=e('p',null,'field-help');monitoring.append(monitorMsg,schedules.items.length?table(['Schedule','Cadence','Next run','State',''],schedules.items.map(s=>[s.name,s.interval_minutes+' minutes',dateText(s.next_run),pill(s.enabled?'Enabled':'Disabled'),admin()?runButton(s.enabled?'Disable':'Enable',async()=>{await api('/api/monitoring/schedules/'+id(s.id)+'/state','POST',{enabled:!s.enabled});await draw();},monitorMsg):'—'])):e('p','No monitoring schedules.','t-meta'));
    const history=card('Monitoring runs','Inspect observed worker outcomes and export full receipts.');
    history.append(runs.items.length?table(['Schedule','Status','Started',''],runs.items.map(r=>[schedules.items.find(s=>s.id===r.schedule_id)?.name||r.schedule_id,pill(human(r.status)),dateText(r.started_at),action('View report',()=>modal(host,'Monitoring report','Saved execution receipt.',(body,d)=>{api('/api/monitoring/runs/'+id(r.id)).then(v=>{if(d.isConnected){window.AtomMarketingReport(body,v);body.append(action('Export',()=>jsonDownload(v,'monitoring-report.json')));}}).catch(err=>status(body,err.message,true));}))])):e('p','No monitoring runs recorded.','t-meta'));
    shell.append(accounts,evidence,monitoring,history);host.replaceChildren(shell);
  }

  async function pages(host){
    const [data,drafts]=await Promise.all([api('/api/lifecycle/pages'),api('/api/growth/drafts?limit=100')]);if(!host.isConnected)return;
    const shell=e('div',null,'record-workspace'),approved=drafts.items.filter(x=>x.kind==='landing_page'&&x.status==='approved');
    const publish=action('Publish landing page',openPublish,'btn btn-primary');publish.hidden=!admin();publish.disabled=!data.enabled||!approved.length;
    shell.append(header('Landing page releases','Publish current approved page revisions and inspect recorded leads.',publish));
    const info=card('Publish landing pages','Public hosting uses this instance’s /p/ routes. Custom domains require an operator-managed reverse proxy and TLS; no automatic DNS setup is included.');
    info.append(pill(data.enabled?'Public hosting enabled':'Public hosting disabled'),e('p',approved.length+' approved page drafts are available.','t-meta'),action('Open page editor',()=>select('drafts')));
    function openPublish(){modalForm(host,'Publish landing page','Optional second variant is randomly assigned per render. Verify the privacy notice before publishing.',f=>({
      first:field(f,'Approved landing page','publish-draft',{options:options(approved,x=>x.title+' · r'+x.revision)}),
      second:field(f,'Second variant (optional)','publish-variant',{options:[['','None'],...approved.map(x=>[x.id,x.title+' · r'+x.revision])],required:false}),
      privacy:field(f,'Privacy notice URL','publish-privacy',{type:'url'})
    }),v=>{const a=approved.find(x=>x.id===v.first.value),b=approved.find(x=>x.id===v.second.value);if(!a)throw Error('Select approved content');return api('/api/lifecycle/pages','POST',{draft_id:a.id,expected_revision:a.revision,variant_draft_id:b?.id||null,variant_revision:b?.revision||null,privacy_url:v.privacy.value});},'Publish page',()=>draw());}
    const releases=card('Published releases','Open live releases, inspect conversion reports and unpublish safely.'),notice=e('p',null,'field-help');releases.append(notice);
    function report(x){modal(host,'Landing page report',x.title,(body,d)=>{api('/api/lifecycle/pages/'+id(x.id)+'/report').then(r=>{if(!d.isConnected)return;body.append(table(['Variant','Renders','Submissions','Submission rate'],r.variants.map(v=>[v.variant+1,v.renders,v.submissions,pct(v.submission_rate)])));for(const v of r.variants)body.append(e('p',v.renders+' renders · '+v.submissions+' submissions · '+pct(v.submission_rate),'t-meta'));for(const l of r.limitations)body.append(e('p',l,'t-meta'));body.append(action('Export report',()=>jsonDownload(r,'page-report.json')));}).catch(err=>status(body,err.message,true));});}
    releases.append(data.items.length?table(['Page','State','Variants','Created',''],data.items.map(x=>{const a=e('div',null,'record-row-actions');if(x.active){const link=e('a','Open page','btn btn-secondary btn-sm');link.href=x.path;link.target='_blank';link.rel='noopener noreferrer';a.append(link);if(admin())a.append(runButton('Unpublish',async()=>{if(confirm('Unpublish this release? The current URL will no longer accept submissions.')){await api('/api/lifecycle/pages/'+id(x.id)+'/state','POST',{expected_revision:x.revision,active:false});await draw();}},notice));}a.append(action('Report',()=>report(x)));return [x.title,pill(x.active?'Published':'Unpublished',x.active?'positive':''),x.variants,dateText(x.created_at),a];})):e('p','No published releases yet.','t-meta'));
    shell.append(info,releases);host.replaceChildren(shell);
  }
  async function media(host){
    const [caps,data]=await Promise.all([api('/api/media/capabilities'),api('/api/media/jobs')]);if(!host.isConnected)return;
    const shell=e('div',null,'record-workspace'),create=action('Generate media',generate,'btn btn-primary');create.hidden=!admin();create.disabled=!caps.configured_kinds.length;
    shell.append(header('Creative library','Private images and videos generated through configured ComfyUI workflows.',create));
    const engine=card('Generate creative media','Generated assets are private. Preview and explicitly export them or attach a supported image to a reviewed Facebook post.');
    engine.append(pill(caps.configured_kinds.length?'Workflows configured':'No configured workflows'),e('p',caps.configured_kinds.length?caps.configured_kinds.map(human).join(' · '):'An operator must configure ComfyUI image/video workflows.','t-meta'));shell.append(engine);
    function generate(){modalForm(host,'Generate media','Your prompt will be sent to the configured generation service.',form=>({kind:field(form,'Media type','media-kind',{options:caps.configured_kinds.map(x=>[x,human(x)])}),prompt:field(form,'Creative prompt','media-prompt',{multiline:true,maxLength:2500,rows:5})}),v=>api('/api/media/jobs','POST',{kind:v.kind.value,prompt:v.prompt.value,request_key:crypto.randomUUID(),confirm_generation:true}),'Generate media',()=>draw());}
    const library=card('Generated assets','Search private assets or refresh job receipts.'),search=e('input',null,'input record-search'),kind=selectControl('Filter media type',[['','All media'],['image','Images'],['video','Videos']]),state=selectControl('Filter media state',[['','All states'],...['ready','queued','uncertain','submitting','deleted'].map(x=>[x,human(x)])]),grid=e('div',null,'creative-gallery'),msg=e('p',null,'field-help'),pager=e('div',null,'record-pagination'),range=e('span',null,'t-meta');let offset=0,serial=0;
    search.type='search';search.placeholder='Search creative prompts';search.setAttribute('aria-label','Search media');const prev=action('Previous',()=>{offset=Math.max(0,offset-12);render();}),next=action('Next',()=>{offset+=12;render();});pager.append(range,prev,next);library.append(toolrow(search,kind,state),msg,grid,pager);shell.append(library);host.replaceChildren(shell);
    function preview(item){modal(host,'Creative asset',item.prompt,(body,d)=>{
      const content=e('div');body.append(content);let url;d.addEventListener('close',()=>{if(url)URL.revokeObjectURL(url);});
      api('/api/media/jobs/'+id(item.id)+'/content','GET',undefined,{responseType:'blob'}).then(blob=>{if(!d.isConnected)return;url=URL.createObjectURL(blob);const n=e(blob.type.startsWith('video/')?'video':'img',null,'growth-media');n.src=url;if(n.tagName==='VIDEO')n.controls=true;else n.alt='Generated marketing asset';const a=e('a','Download asset','btn btn-primary');a.href=url;a.download='generated.'+({'image/jpeg':'jpg','image/png':'png','image/webp':'webp','image/gif':'gif','video/mp4':'mp4','video/webm':'webm'}[blob.type]||'bin');content.replaceChildren(n,a);}).catch(err=>status(content,err.message,true));
    });}
    function render(){
      const generation=++serial,items=data.items.filter(x=>(!kind.value||x.kind===kind.value)&&(!state.value||x.status===state.value)&&x.prompt.toLowerCase().includes(search.value.toLowerCase().trim()));grid.replaceChildren();
      const subset=items.slice(offset,offset+12);
      for(const item of subset){const c=e('article',null,'card creative-tile'),thumb=e('div',null,'creative-thumbnail'),placeholder=e('span',item.kind==='image'?'Image':'Video','t-meta');thumb.append(placeholder);
        if(item.status==='ready'&&item.kind==='image'){api('/api/media/jobs/'+id(item.id)+'/thumbnail','GET',undefined,{responseType:'blob'}).then(blob=>{if(generation!==serial||!thumb.isConnected)return;const url=URL.createObjectURL(blob),img=e('img');img.alt='Generated image thumbnail';img.onload=img.onerror=()=>URL.revokeObjectURL(url);img.src=url;thumb.replaceChildren(img);}).catch(()=>{});}
        const title=e('p',item.prompt.slice(0,130),'creative-prompt'),actions=e('div',null,'record-row-actions');if(item.status==='ready')actions.append(action('Preview',()=>preview(item)));if(admin()&&['queued','submitting'].includes(item.status))actions.append(runButton('Refresh',async()=>{await api('/api/media/jobs/'+id(item.id)+'/refresh','POST',{});await draw();},msg));if(admin()&&!['queued','submitting','deleted'].includes(item.status))actions.append(runButton('Delete',async()=>{if(confirm('Delete the asset bytes? The generation receipt is retained.')){await api('/api/media/jobs/'+id(item.id),'DELETE',{});await draw();}},msg));c.append(thumb,pill(human(item.status)),title,e('p',dateText(item.created_at),'t-meta'),actions);grid.append(c);}
      if(!subset.length)grid.append(e('p','No matching creative assets.','t-meta'));range.textContent=items.length?(offset+1)+'–'+Math.min(offset+12,items.length)+' of '+items.length:'0 assets';prev.disabled=offset===0;next.disabled=offset+12>=items.length;
    }
    search.oninput=kind.onchange=state.onchange=()=>{offset=0;render();};render();
  }


  async function ecosystem(host){
    const cap=await api('/api/ecosystem/capabilities');if(!host.isConnected)return;
    const shell=e('section',null,'record-workspace'),heading=header('Atom Connect','Authorize accounts in the connector directory, then inspect their actual status and run approved reads.');
    const c=card('Marketing connectors','Authorization is handled by the Crowther broker. This workspace never stores provider credentials or access leases.');
    shell.append(heading,c);
    if(!cap.configured){c.append(pill('Not configured'),e('p','Your operator must configure Crowther SSO, the Atom Connect endpoint, introspection and your verified organisation tenancy.','t-meta'));host.replaceChildren(shell);return;}
    const grid=e('div',null,'connector-grid'),notice=e('p',null,'field-help'),output=card('Connector results','Only the result of your authorized request is shown here. It is not saved as organisation-wide evidence.'),result=e('div');
    let states={};
    function link(text,url){const a=e('a',text,'btn btn-secondary btn-sm');a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a;}
    function leaseDialog(title,description,build,perform,done){
      modalForm(host,title,description,form=>{const token=field(form,'Crowther access lease','atom-lease',{type:'password'});token.autocomplete='off';return {token,...build(form)};},async v=>{try{return await perform(v);}finally{v.token.value='';}},'Continue',done);
    }
    function inspect(){leaseDialog('Inspect connector accounts','Use a current lease for your own Crowther identity and tenancy. Do not enter a provider API key.',()=>({}),v=>api('/api/ecosystem/states','POST',{lease:v.token.value}),r=>{states=r.connectors||{};render();status(notice,'Connector states refreshed. Missing states are not verified connections.');});}
    function command(p,command){leaseDialog(command==='disconnect'?'Disconnect connector':'Refresh connector',command==='disconnect'?'Disconnecting affects this Crowther connector across apps using the same identity. Remote revocation may be unconfirmed.':'Ask Atom Connect to refresh the selected account.',()=>({}),v=>api('/api/ecosystem/connection-command','POST',{lease:v.token.value,provider_id:p,command}),r=>{states={...states,[p]:{status:r.status}};render();status(notice,r.ok?'Broker returned '+r.status+(r.remote_revocation?' · Remote revocation: '+r.remote_revocation:''):'Broker returned '+r.status+'; inspect accounts again.');});}
    const fields={
      search:[['customer_id','Customer ID'],['query','GAQL report query','text'],['login_customer_id','Manager customer ID','optional']],
      get_property:[['property_id','Property ID']],
      run_report:[['property_id','Property ID'],['body','GA4 report body','json']],
      get_site:[['site_url','Search Console property']],
      query_search_analytics:[['site_url','Search Console property'],['body','Search Analytics report body','json']],
      inspect_url:[['site_url','Search Console property'],['inspection_url','URL to inspect']],
      list_sitemaps:[['site_url','Search Console property']],
      get_advertiser:[['advertiser_id','Advertiser ID']],
      list_campaigns:[['advertiser_id','Advertiser ID']],
      get_report:[['advertiser_id','Advertiser ID'],['body','TikTok report body','json']],
      get_organization:[['organization_id','LinkedIn organization ID']],
      list_posts:[['organization_id','LinkedIn organization ID']],
      get_follower_statistics:[['organization_id','LinkedIn organization ID']],
      get_share_statistics:[['organization_id','LinkedIn organization ID']]
    };
    function read(p){
      modal(host,'Read '+providerLabel(p),'Actions are restricted to the broker’s approved read contract.',(body,d)=>{
        const f=formIn(body),token=field(f,'Crowther access lease','atom-lease',{type:'password'}),act=field(f,'Read action','atom-action',{options:cap.read_actions[p].map(x=>[x,human(x)])}),args=e('div',null,'growth-form');token.autocomplete='off';f.append(args);
        let inputs=[];
        function configure(){args.replaceChildren();inputs=(fields[act.value]||[]).map(([key,label,type])=>[key,type,field(args,label,'atom-'+key,{multiline:type==='json'||type==='text',required:type!=='optional',value:type==='json'?'{}':undefined})]);}
        act.onchange=configure;configure();
        submit(f,'Run read action',async msg=>{try{const input={};for(const [key,type,control] of inputs){if(!control.value&&type==='optional')continue;input[key]=type==='json'?JSON.parse(control.value):control.value;}const r=await api('/api/ecosystem/read','POST',{lease:token.value,provider_id:p,action_id:act.value,input});result.replaceChildren();window.AtomMarketingReport(result,r);result.append(action('Export response',()=>jsonDownload(r,'connector-report.json')));d.close();}finally{token.value='';}});
      });
    }
    function render(){grid.replaceChildren();for(const p of Object.keys(cap.read_actions)){
      const st=states[p],tile=e('article',null,'card connector-tile'),actions=e('div',null,'record-row-actions');
      tile.append(e('h3',providerLabel(p),'report-title'),pill(st?human(st.status):'Not inspected',st&&['ready','connected'].includes(st.status)?'positive':''),e('p',st?.account_label||'Authorize an account in Atom Connect.','t-meta'));
      if(st?.last_checked_at)tile.append(e('p','Broker check: '+st.last_checked_at,'t-meta'));
      actions.append(link(st?'Manage authorization':'Connect account',cap.connect_urls[p]),action('Read data',()=>read(p)));
      if(st){actions.append(action('Refresh',()=>command(p,'refresh')));if(!['disconnected','authorize_account','not_connected'].includes(st.status))actions.append(action('Disconnect',()=>command(p,'disconnect')));}
      tile.append(actions);grid.append(tile);
    }}
    const controls=e('div',null,'record-row-actions');controls.append(link('Open connector directory',cap.directory_url),action('Inspect my accounts',inspect,'btn btn-primary'));c.append(controls,notice,grid);output.append(result);shell.append(output);render();host.replaceChildren(shell);
  }

  return {ads,operations,pages,media,ecosystem};
};
