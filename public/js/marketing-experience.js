/* Crowther workspace experience. No external fonts, charts, scripts or fabricated telemetry. */
(function(){
  'use strict';
  const create=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined&&text!==null)n.textContent=String(text);if(cls)n.className=cls;return n;};
  const human=k=>String(k).replaceAll('_',' ').replace(/^./,x=>x.toUpperCase());
  const number=x=>typeof x==='number'&&Number.isFinite(x)?new Intl.NumberFormat(undefined,{maximumFractionDigits:6}).format(x):x===null||x===undefined?'Not measured':String(x);
  const time=x=>x?new Date(x*1000).toLocaleString():'Not recorded';
  const good=new Set(['accepted','verified','succeeded','success','ready','completed','observed_recently','active','confirmed','reachable']);
  const warn=new Set(['pending_review','queued','running','partial','stale','uncertain','not_observed','reconciliation_required','interrupted']);
  const bad=new Set(['failed','server_error','failed_preflight','denied']);
  const chip=v=>create('span',human(v),'ops-state '+(good.has(v)?'good':warn.has(v)?'warn':bad.has(v)?'bad':''));
  const plain=x=>x===null||['string','number','boolean','undefined'].includes(typeof x);
  function display(value,key=''){
    if(value===null||value===undefined)return 'Not measured';
    if(typeof value==='boolean')return value?'Yes':'No';
    if(typeof value==='number'&&/(?:_rate|_share|_coverage|probability_positive)$/.test(key)&&value>=0&&value<=1)return new Intl.NumberFormat(undefined,{style:'percent',maximumFractionDigits:1}).format(value);
    return number(value);
  }
  function scalar(value,key){
    if(typeof value==='string'&&/^https?:\/\//i.test(value)){
      try{const u=new URL(value);if(!u.username&&!u.password){const a=create('a',u.hostname+u.pathname,'report-link');a.href=u.href;a.target='_blank';a.rel='noopener noreferrer';return a;}}catch(_){}
    }
    return create('span',display(value,key));
  }
  function table(headers,rows){
    const outer=create('div',null,'ops-table'),t=create('table'),h=create('thead'),tr=create('tr');
    for(const x of headers){const th=create('th',x);th.scope='col';tr.append(th);}h.append(tr);t.append(h);
    const body=create('tbody');for(const row of rows){const r=create('tr');for(const x of row){const cell=create('td');cell.append(x instanceof Node?x:document.createTextNode(String(x??'—')));r.append(cell);}body.append(r);}t.append(body);outer.append(t);return outer;
  }
  const svgns='http://www.w3.org/2000/svg';
  function svg(tag,attrs={},text){const n=document.createElementNS(svgns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==undefined)n.textContent=text;return n;}
  function seriesChart(points,{name='Observed values',secondary=null,band=false}={}){
    const values=points.flatMap(p=>[p.actual,...(secondary?[p.mean]:[]),...(band&&p.predictive_95?p.predictive_95:[])]).filter(v=>typeof v==='number'&&Number.isFinite(v));
    if(points.length<2||!values.length)return create('p','At least two dated observations are needed for a trend.','t-meta');
    const w=680,h=240,left=58,right=18,top=16,bottom=34,pw=w-left-right,ph=h-top-bottom;
    const min=Math.min(0,...values),max=Math.max(...values),range=Math.max(max-min,Math.abs(max)*.05,1);
    const y=v=>top+ph-(v-min)/range*ph,x=i=>left+pw*i/(points.length-1);
    const s=svg('svg',{viewBox:'0 0 '+w+' '+h,class:'overview-chart',role:'img','aria-label':name+' over '+points.length+' dated observations'});
    s.append(svg('title',{},name));
    const split=points.findIndex(p=>p.holdout);
    if(split>=0)s.append(svg('rect',{x:x(split),y:top,width:w-right-x(split),height:ph,class:'holdout'}));
    for(let i=0;i<=4;i++){const v=min+range*i/4,yy=y(v);s.append(svg('line',{x1:left,y1:yy,x2:w-right,y2:yy,class:'axis'}),svg('text',{x:left-8,y:yy+4,'text-anchor':'end'},new Intl.NumberFormat(undefined,{notation:'compact',maximumFractionDigits:1}).format(v)));}
    if(band&&points.every(p=>Array.isArray(p.predictive_95)&&p.predictive_95.every(Number.isFinite))){
      const path=points.map((p,i)=>x(i)+','+y(p.predictive_95[1])).concat(points.map((p,i)=>x(i)+','+y(p.predictive_95[0])).reverse()).join(' ');
      s.append(svg('polygon',{points:path,class:'band'}));
    }
    function draw(key,cls){let path='',open=false;
      points.forEach((p,i)=>{const v=p[key];if(typeof v!=='number'||!Number.isFinite(v)){open=false;return;}path+=(open?' L':' M')+x(i)+','+y(v);open=true;});
      s.append(svg('path',{d:path,class:cls}));}
    draw('actual','line');if(secondary)draw('mean','prediction');
    for(const i of [...new Set([0,Math.floor((points.length-1)/2),points.length-1])])s.append(svg('text',{x:x(i),y:h-9,'text-anchor':i===0?'start':i===points.length-1?'end':'middle'},String(points[i].week||points[i].day||'').slice(0,10)));
    const wrap=create('div');wrap.append(s,create('p',secondary?'Solid: observed · dashed: posterior prediction · shaded: predictive interval and holdout region.':'Dated observations only. Missing dates or values are not fabricated.','t-meta'));return wrap;
  }
  function renderObject(host,obj,depth=0){
    if(depth>3){host.append(create('p','See technical details for nested evidence.','t-meta'));return;}
    if(plain(obj)){host.append(scalar(obj,''));return;}
    if(Array.isArray(obj)){
      if(!obj.length){host.append(create('p','No records.','t-meta'));return;}
      if(obj.every(plain)){const list=create('ul',null,'report-array');for(const item of obj.slice(0,20)){const li=create('li');li.append(scalar(item,''));list.append(li);}host.append(list);}
      else if(obj.every(x=>x&&typeof x==='object'&&!Array.isArray(x))){
        const keys=[...new Set(obj.slice(0,20).flatMap(x=>Object.keys(x)))].filter(k=>obj.slice(0,20).every(x=>plain(x[k]))).slice(0,7);
        if(keys.length)host.append(table(keys.map(human),obj.slice(0,20).map(x=>keys.map(k=>scalar(x[k],k)))));
        else for(const item of obj.slice(0,10)){const d=create('details');d.append(create('summary','Record'));renderObject(d,item,depth+1);host.append(d);}
      }else host.append(create('p','Nested evidence is available in technical details.','t-meta'));
      if(obj.length>20)host.append(create('p','Showing a preview of '+obj.length+' records. Export or inspect the complete evidence.','t-meta'));
      return;
    }
    const fields=create('div',null,'report-fields');
    for(const [k,v] of Object.entries(obj)){if(!plain(v))continue;const cell=create('div',null,'report-field');cell.append(create('span',human(k)),scalar(v,k));fields.append(cell);}
    if(fields.children.length)host.append(fields);
    for(const [k,v] of Object.entries(obj)){if(plain(v)||k==='model_input'||k==='predictions')continue;const block=create('details');block.append(create('summary',human(k)+(Array.isArray(v)?' · '+v.length:'')));renderObject(block,v,depth+1);host.append(block);}
  }
  window.AtomMarketingReport=(host,value)=>{
    const root=create('div',null,'report-view');
    const model=value?.report?.predictions?value.report:value?.predictions?value:null;
    if(model){root.append(create('h3','Observed and predicted outcomes','report-title'),seriesChart(model.predictions,{name:'Weekly outcome and posterior prediction',secondary:'mean',band:true}));}
    renderObject(root,value);
    const raw=create('details');raw.append(create('summary','Technical details · complete JSON'),create('pre',JSON.stringify(value,null,2),'growth-code'));root.append(raw);host.replaceChildren(root);
  };

  window.AtomMarketingExperience=({api,e,btn,card,status,field,formIn,submit,empty,fail,loading,row,lines,dateText,pct,readJSON,jsonDownload,download,draw,select})=>{
    const enc=encodeURIComponent,options=(items,label)=>[['','Select'],...items.map(x=>[x.id,label(x)])];
    const notify=(host,callback)=>async()=>{try{await callback();}catch(err){status(host,(err.message||'Request failed')+(err.requestId?' · Ref '+err.requestId:''),true);}};
    const choose=(form,label,name)=>{const w=e('label',null,'field-label'),n=e('input');n.type='checkbox';n.name=name;w.append(n,document.createTextNode(' '+label));form.append(w);return n;};
    function open(key){window.AtomGrowthSelect(key);}
    function money(x,currency){if(x===null||x===undefined)return 'Not measured';try{return new Intl.NumberFormat(undefined,{style:'currency',currency,maximumFractionDigits:2}).format(x);}catch(_){return currency+' '+number(x);}}
    function sectionTitle(title,description){const h=e('div',null,'growth-section-title'),body=e('div');body.append(e('h2',title));if(description)body.append(e('p',description,'t-meta'));h.append(body);return h;}
    function metric(label,value,meta,click){
      const c=e(click?'button':'div',null,'overview-metric');if(click){c.type='button';c.onclick=click;}
      c.append(e('span',label,'label'),e('strong',number(value),'value'),e('span',meta,'meta'));return c;
    }
    async function settingsOverview(host){
      const key=Symbol();host._summaryToken=key;
      const root=e('div',null,'growth-overview'),head=e('div',null,'page-head'),left=e('div'),actions=e('div',null,'growth-actions');
      left.append(e('div','Marketing operations','eyebrow'),e('h1','Overview','page-title'),e('p','Your campaigns, content and customer journey in one workspace.','page-desc'));
      actions.append(btn('Ask Atom',()=>window.showPage('ai-agent')),btn('Create content',()=>open('drafts'),true));head.append(left,actions);root.append(head);host.replaceChildren(root);
      let result;try{result=await api('/api/operations/overview');}catch(err){if(host._summaryToken===key)root.append(e('p','Workspace overview unavailable'+(err.requestId?' · Ref '+err.requestId:''),'field-error'),btn('Try again',()=>settingsOverview(host)));return;}
      if(host._summaryToken!==key)return;
      if(result.demo)root.append(e('p','Development workspace · recorded test/sample data. External delivery is disabled.','field-help'));
      const m=result.metrics;
      const metrics=e('div',null,'overview-grid');
      for(const [title,value,meta,k] of [['Contacts',m.contacts,'All saved contact stages','crm'],['Published pages',m.published_pages,'Active public releases','pages'],['Content drafts',m.content_drafts,'Saved creative records','drafts'],['Evidence datasets',m.datasets,'Immutable advertising reports','operations'],['Active agents',m.agents,'Enabled workflow definitions','agents'],['Needs review',m.attention,'Retained exceptions and pending ad reviews','observability']])metrics.append(metric(title,value,meta,()=>open(k)));
      root.append(sectionTitle('Workspace activity','Counts from this organisation, refreshed '+time(result.as_of)+'.'),metrics);
      const performance=card('Advertising performance',result.latest_dataset?'Latest saved evidence, not a blended account total.':'No saved advertising evidence yet.');
      if(result.latest_dataset){
        const d=result.latest_dataset,kpis=e('div',null,'overview-kpis');
        for(const [label,value] of [['Spend',money(d.totals.spend,d.currency)],['Clicks',number(d.totals.clicks)],['Reported conversions',number(d.totals.conversions)],['Reported ROAS',d.roas===null?'Not measured':number(d.roas)+'×']]){
          const cell=e('div');cell.append(e('span',label,'label'),e('div',value,'value'));kpis.append(cell);}
        performance.append(e('p',human(d.provider)+' · '+d.start_date+' – '+d.end_date+' · '+human(d.source),'t-meta'),kpis,
          seriesChart(d.daily.map(x=>({day:x.day,actual:x.spend})),{name:'Recorded daily spend ('+d.currency+')'}),
          e('p','Attribution: '+d.attribution+'. Only dates present in the dataset are displayed.','t-meta'),btn('Open evidence and monitoring',()=>open('operations')));
      }else performance.append(e('p','Connect a verified account or import a completed reporting period to see real metrics.','t-meta'),btn('Connect evidence',()=>open('operations'),true));
      const attention=card('Next steps','Complete the foundations of a repeatable growth workflow.');
      const steps=[['Brand context',result.brand_saved?'Saved':'Not set up','brand'],['Evidence',m.datasets?'Available':'Connect an account or import','operations'],['Content',m.content_drafts?'Drafts available':'Create your first draft','drafts'],['Automation',m.agents?'Agents configured':'Create a read-only agent','agents']];
      for(const [title,desc,k] of steps)attention.append(row(title,desc,btn('Open',()=>open(k))));
      const columns=e('div',null,'overview-columns');columns.append(performance,attention);root.append(columns);
      const grid=e('div',null,'overview-workflow');
      for(const [title,desc,k] of [['Discover','Collect market, competitor and search evidence.','research'],['Create','Build content and media with your brand context.','drafts'],['Distribute','Review campaign, publishing and customer journeys.','delivery'],['Measure','Compare experiments, attribution and model predictions.','measurement']]){
        const tile=e('button',null,'workflow-tile');tile.type='button';tile.onclick=()=>open(k);tile.append(e('strong',title),e('span',desc,'hint'));grid.append(tile);}
      root.append(sectionTitle('Marketing workflows'),grid);
    }

    async function agents(host){
      const [caps,definitions,runs,datasets,pages,watches]=await Promise.all([api('/api/agents/capabilities'),api('/api/agents'),api('/api/agents/runs'),api('/api/data/datasets'),api('/api/lifecycle/pages'),api('/api/research/competitors')]);if(!host.isConnected)return;
      const builder=card('Create a marketing agent','Choose bounded tools and evidence sources. The model cannot publish, send messages, or change ad budgets.');
      builder.append(chip(caps.worker_enabled?'active':'not_enabled'),e('p',caps.worker_enabled?'Agent execution is enabled in instance configuration.':'Definitions can be saved. An operator must start and enable the agent worker before queued runs execute.','t-meta'));
      const {modal,action,admin}=window.AtomWorkspacePrimitives;
      function openBuilder(){modal(host,'Build marketing workflow','Arrange read-only tools in execution order, then save the workflow.',(body,d)=>{
      const form=formIn(body),name=field(form,'Agent name','agent-name',{maxLength:160}),cadence=field(form,'Cadence','agent-cadence',{options:[['','Manual only'],['60','Hourly'],['1440','Daily'],['10080','Weekly']],required:false}),failure=field(form,'If a step fails','agent-failure',{options:[['stop','Stop and preserve results'],['continue','Continue remaining steps']]}),list=e('div',null,'growth-panel');
      form.append(list);
      const all=[];
      function reorder(){all.forEach((x,i)=>{x.title.textContent='Step '+(i+1);x.up.disabled=i===0;x.down.disabled=i===all.length-1;list.append(x.box);});}
      const types=[['ads_audit','Advertising evidence audit'],['page_report','Landing page report'],['attribution','Observed attribution'],['competitor','Competitor snapshot'],['visibility','AI visibility check'],['summary','Summarize previous evidence']];
      function add(){
        if(all.length>=6)return;
        const box=e('section',null,'agent-step workflow-step'),head=e('div',null,'growth-actions'),title=e('h3','Step '+(all.length+1),'report-title');const move=delta=>{const i=all.indexOf(item),j=i+delta;if(j<0||j>=all.length)return;[all[i],all[j]]=[all[j],all[i]];reorder();};const up=btn('Move up',()=>move(-1)),down=btn('Move down',()=>move(1)),remove=btn('Remove step',()=>{all.splice(all.indexOf(item),1);box.remove();reorder();});head.append(title,up,down,remove);box.append(head);
        const kind=field(box,'Tool','agent-step-kind',{options:types,value:'attribution'}),specific=e('div',null,'growth-form');box.append(specific);const item={title,box,kind,up,down,read:null};all.push(item);reorder();
        function configure(){
          specific.replaceChildren();const k=kind.value;
          if(k==='ads_audit'){const dataset=field(specific,'Evidence dataset','agent-dataset',{options:options(datasets.items,x=>human(x.provider)+' · '+x.end_date)});item.read=()=>({kind:k,dataset_id:dataset.value});}
          if(k==='page_report'){const page=field(specific,'Landing release','agent-page',{options:options(pages.items,x=>x.title)});item.read=()=>({kind:k,page_id:page.value});}
          if(k==='attribution'){const days=field(specific,'Reporting days','agent-days',{type:'number',min:1,max:90,value:30}),look=field(specific,'Lookback days','agent-lookback',{type:'number',min:1,max:90,value:30});item.read=()=>({kind:k,days:Number(days.value),lookback_days:Number(look.value)});}
          if(k==='competitor'){const watch=field(specific,'Enabled watch','agent-watch',{options:options(watches.items.filter(x=>x.enabled),x=>x.name)});item.read=()=>({kind:k,watch_id:watch.value});}
          if(k==='visibility'){
            const source=field(specific,'Source','agent-provider',{options:caps.visibility_providers.map(x=>[x,human(x)])}),brand=field(specific,'Brand','agent-brand'),domain=field(specific,'Brand domain','agent-domain',{required:false}),prompt=field(specific,'Question','agent-prompt',{multiline:true,maxLength:500}),locale=field(specific,'Locale label','agent-locale',{value:'en-NG'}),confirm=choose(specific,'Allow a provider call for every execution','agent-model-confirm');
            item.read=()=>{if(!confirm.checked)throw Error('Confirm provider calls for the AI step.');return {kind:k,provider:source.value,brand:{name:brand.value,domains:domain.value?[domain.value]:[]},prompt:{id:'p1',text:prompt.value,intent:'discovery'},locale:locale.value,confirm_model_call:true};};}
          if(k==='summary'){const use=choose(specific,'Use configured model for advisory summary','agent-use-model'),confirm=choose(specific,'Allow sending previous step evidence to the configured model','agent-evidence-confirm');use.disabled=!caps.model_summary;confirm.disabled=!caps.model_summary;item.read=()=>({kind:k,use_model:use.checked,confirm_evidence_transfer:confirm.checked});}
        }
        kind.onchange=configure;configure();
      }
      add();form.append(btn('Add step',add));
      submit(form,'Save agent',async msg=>{if(!all.length)throw Error('Add at least one step.');await api('/api/agents','POST',{name:name.value,interval_minutes:cadence.value?Number(cadence.value):null,on_failure:failure.value,steps:all.map(x=>x.read())});status(msg,'Agent saved.');d.close();draw();});
      });}
      const build=action('New agent',openBuilder,'btn btn-primary');build.hidden=!admin();builder.append(build);
      const agents=card('Configured agents','Manual runs use a stable request key. Scheduled runs avoid duplicate slots.');
      function inspectDefinition(item){modal(host,item.name+' · '+item.configuration.steps.length+' steps','Saved workflow definition. Each step has a bounded tool contract.',(body,d)=>{
        body.append(chip(item.enabled?'active':'cancelled'),e('p',item.interval_minutes?'Every '+item.interval_minutes+' minutes · next '+time(item.next_run):'Manual execution','t-meta'));
        const receipt=e('div',null,'ops-timeline');item.configuration.steps.forEach((s,i)=>{const r=e('div'),detail=e('div');detail.append(e('strong',human(s.kind)));const report=e('div');window.AtomMarketingReport(report,s);detail.append(report);r.append(e('span',i+1,'ops-step-index'),detail);receipt.append(r);});body.append(receipt);
        const key=crypto.randomUUID(),msg=e('p',null,'field-help'),actions=e('div',null,'growth-actions');
        if(item.enabled&&admin()){actions.append(btn('Queue run',notify(msg,async()=>{await api('/api/agents/'+enc(item.id)+'/run','POST',{request_key:key});d.close();draw();}),true),btn('Stop agent',notify(msg,async()=>{if(!confirm('Stop future runs and cancel queued work? A request already sent cannot be recalled.'))return;await api('/api/agents/'+enc(item.id)+'/stop','POST',{});d.close();draw();})));}body.append(actions,msg);
      });}
      if(definitions.items.length)agents.append(table(['Workflow','Cadence','State',''],definitions.items.map(item=>[item.name,item.interval_minutes?'Every '+item.interval_minutes+' min':'Manual',chip(item.enabled?'active':'cancelled'),action(item.name+' · '+item.configuration.steps.length+' steps',()=>inspectDefinition(item),'btn btn-secondary btn-sm')])));
      else agents.append(e('p','No agents configured. Start with an attribution report or a page report.','t-meta'));
      const history=card('Run history','Inspect individual step receipts, outcomes and evidence. Interrupted calls are not automatically replayed.');
      history.append(btn('Refresh runs',()=>draw()));
      function inspectRun(r){modal(host,'Run '+r.id,'Saved execution receipts. Explicitly review an interrupted or failed run before queuing another.',(body,d)=>{
        const rr=e('div');body.append(rr);loading(rr);
        api('/api/agents/runs/'+enc(r.id)).then(data=>{if(!d.isConnected)return;rr.replaceChildren(chip(data.run.status));const timeline=e('div',null,'ops-timeline');
          for(const step of data.steps){const line=e('div'),detail=e('div');detail.append(e('strong',human(step.kind)),chip(step.status),e('p',time(step.started_at)+' – '+time(step.finished_at),'t-meta'));
            if(step.result){const report=e('div');window.AtomMarketingReport(report,step.result);detail.append(report);}line.append(e('span',step.step_index+1,'ops-step-index'),detail);timeline.append(line);}
          rr.append(timeline,btn('Export run receipt',()=>jsonDownload(data,'agent-run.json')));
        }).catch(err=>status(rr,err.message,true));
      });}
      if(runs.items.length)history.append(table(['Workflow','Created','Outcome',''],runs.items.map(r=>[definitions.items.find(x=>x.id===r.agent_id)?.name||r.agent_id,time(r.created_at),chip(r.status),action('Inspect run',()=>inspectRun(r),'btn btn-secondary btn-sm')])));
      else history.append(e('p','No runs recorded.','t-meta'));
      host.replaceChildren(builder,agents,history);
    }

    async function observability(host){
      const [summary,first]=await Promise.all([api('/api/operations/summary'),api('/api/operations/events?limit=50')]);if(!host.isConnected)return;
      const h=card('Service activity','Workspace record counts and last-observed worker heartbeats, not inferred uptime.');
      const grid=e('div',null,'overview-grid ops-service-grid');const db=e('div',null,'overview-metric');db.append(e('span','Database','label'),chip(summary.database==='reachable'?'reachable':summary.database),e('span','Readiness query','meta'));grid.append(db);
      for(const w of summary.workers){const c=e('div',null,'overview-metric');c.append(e('span',human(w.service)+' worker','label'),chip(w.state),e('span',w.last_seen?'Last seen '+time(w.last_seen):'No heartbeat recorded','meta'));grid.append(c);}
      h.append(grid,e('p','Observed at '+time(summary.as_of)+'. HTTP operation history: '+(summary.history_enabled?'enabled':'disabled')+' · retention '+summary.retention_days+' days.','t-meta'),e('div',null,'ops-refresh'));h.lastChild.append(btn('Refresh status',()=>draw()));
      const queue=card('Workflow outcomes','Counts reflect the current status of durable records in this organisation.');
      const states=Object.entries(summary.records_by_status).flatMap(([k,v])=>Object.entries(v).map(([s,n])=>[human(k),chip(s),number(n)]));
      queue.append(states.length?table(['Workflow','Status','Records'],states):e('p','No workflow records yet.','t-meta'));
      const log=card('Operation history','Filter route outcomes and worker transitions. Request IDs and trace IDs help correlate application logs and exported traces; no message or credential contents are shown.');
      const form=formIn(log),kind=field(form,'Workflow','ops-kind',{options:[['','All workflows'],...['http','agent','advertising','delivery','monitoring','competitor','visibility','media'].map(x=>[x,human(x)])],required:false}),request=field(form,'Request ID','ops-request-id',{required:false,maxLength:32}),entity=field(form,'Entity ID','ops-entity-id',{required:false,maxLength:100}),trace=field(form,'Trace ID','ops-trace-id',{required:false,maxLength:32}),results=e('div'),msg=e('p',null,'field-help');
      const copy=(value)=>btn('Copy',async()=>{try{await navigator.clipboard.writeText(value);status(msg,'Copied.');}catch(_){status(msg,'Select the identifier to copy.',true);}});
      function render(data){
        results.replaceChildren();const entries=data.items;
        if(!entries.length){results.append(e('p','No matching operation events. Execute a workflow to generate traceable history.','t-meta'));return;}
        const lines=entries.map(x=>{
          const ref=e('div');if(x.request_id)ref.append(e('div',x.request_id,'ops-id'),copy(x.request_id));else if(x.entity_id)ref.append(e('div',x.entity_id,'ops-id'),copy(x.entity_id));
          if(x.trace_id){const d=e('details');d.append(e('summary','Trace ID'),e('div',x.trace_id,'ops-id'),copy(x.trace_id));ref.append(d);}
          const op=e('div');op.append(e('strong',x.route?x.method+' '+x.route:human(x.kind)),e('p',x.entity_id||'','ops-id'));
          return [time(x.created_at),op,chip(x.outcome),x.status_code??'—',x.elapsed_ms===null?'—':number(x.elapsed_ms)+' ms',ref];
        });
        results.append(table(['Time','Operation','Outcome','HTTP','Duration','Correlation'],lines),btn('Export matching events',()=>jsonDownload(data,'operation-history.json')));
      }
      submit(form,'Filter events',async info=>{const params=new URLSearchParams({limit:'50'});if(kind.value)params.set('kind',kind.value);if(request.value)params.set('request_id',request.value);if(entity.value)params.set('entity_id',entity.value);if(trace.value)params.set('trace_id',trace.value);
        render(await api('/api/operations/events?'+params));status(info,'Showing up to 50 matching events.');});
      log.append(msg,results);render(first);host.replaceChildren(h,log,queue);
    }
    return {settingsOverview,agents,observability};
  };
})();
