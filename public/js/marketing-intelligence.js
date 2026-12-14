/* Real agent and review UI. No simulated actions. */
(function () {
  let generation = 0;
  let controller,selector,modelOpt,dialog,progress;let mode='analysis',caps={};
  const human=x=>String(x||'').replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = String(text);
    if (cls) node.className = cls;
    return node;
  };
  function message(sender, text) {
    const list = document.querySelector('#page-ai-agent .chat-messages');
    if (!list) return;
    const row = el('div', undefined, 'chat-msg');
    row.append(el('div', sender === 'You' ? 'U' : 'A', 'chat-avatar'));
    const bubble = el('div', undefined, 'chat-bubble');
    bubble.append(el('div', sender, 'name'));
    const body = el('div', text, 'text');
    body.style.whiteSpace = 'pre-wrap';
    bubble.append(body);
    row.append(bubble);
    list.append(row);
    row.scrollIntoView({block:'end', behavior:'smooth'});
    return bubble;
  }

  function button(label,callback,primary=false){const b=el('button',label,'btn '+(primary?'btn-primary':'btn-secondary')+' btn-sm');b.type='button';b.onclick=callback;return b;}
  function number(v){return typeof v==='number'&&Number.isFinite(v)?new Intl.NumberFormat(undefined,{maximumFractionDigits:2}).format(v):'Not measured';}
  function money(v,c){return typeof v==='number'&&Number.isFinite(v)?c+' '+number(v):'Not measured';}
  function resultCard(title,desc){const c=el('section',undefined,'chat-result-card');c.append(el('h3',title),el('p',desc,'t-meta'));return c;}
  function table(headers,rows){const wrap=el('div',undefined,'record-table-wrap'),t=el('table',undefined,'record-table'),h=el('thead'),tr=el('tr');for(const k of headers){const th=el('th',k);th.scope='col';tr.append(th);}h.append(tr);const body=el('tbody');for(const cells of rows){const r=el('tr');for(const v of cells)r.append(el('td',v));body.append(r);}t.append(h,body);wrap.append(t);return wrap;}
  function exportJSON(value,name){const url=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'})),a=el('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
  function renderEvidence(result){
    const ev=result.evidence,d=ev?.dataset,bubble=message('Atom',d?'Here is the recorded performance for your selected evidence.':result.reply);
    if(d){
      const c=resultCard('Campaign performance',human(d.provider)+' · '+d.start_date+' – '+d.end_date+' · '+human(d.source)),kpis=el('div',undefined,'chat-kpis'),tot=ev.totals||{};
      const roas=typeof tot.conversion_value==='number'&&tot.spend>0?tot.conversion_value/tot.spend:null;
      for(const [label,value] of [['Spend',money(tot.spend,d.currency)],['Conversions',number(tot.conversions)],['Reported value',money(tot.conversion_value,d.currency)],['Reported ROAS',roas===null?'Not measured':number(roas)+'×']]){const stat=el('div',undefined,'chat-kpi');stat.append(el('span',label,'t-meta'),el('strong',value));kpis.append(stat);}c.append(kpis);
      const campaigns=(ev.included_campaigns||[]).slice(0,12);if(campaigns.length)c.append(table(['Campaign','Spend','Conversions','ROAS'],campaigns.map(r=>[r.campaign_name,money(r.metrics?.spend,d.currency),number(r.metrics?.conversions),r.metrics?.roas==null?'Not measured':number(r.metrics.roas)+'×'])));
      c.append(el('p','Showing '+campaigns.length+' of '+ev.campaign_count+' campaigns ordered by spend. Attribution: '+d.attribution+'.','t-meta'));
      const actions=el('div',undefined,'growth-actions');actions.append(button('Audit this dataset',()=>{if(!Array.from(selector.options).some(o=>o.value===d.id)){message('Atom','Refresh the evidence list and select this dataset before auditing.');return;}selector.value=d.id;dialog.showModal();},true),button('Export evidence',()=>exportJSON(ev,'campaign-evidence.json')),button('Open advertising',()=>window.AtomGrowthSelect('ads')));c.append(actions);bubble.append(c);
    }else if(ev?.included_campaigns?.length){const c=resultCard('Stored campaign records','Unverified period and provider provenance. Not live account observations.');c.append(table(['Campaign','Platform','ROAS','CPA'],ev.included_campaigns.slice(0,12).map(r=>[r.name||r.campaign_id,r.platform||'Unknown',r.roas==null?'Not measured':number(r.roas)+'×',money(r.cpa,r.currency||'')])));bubble.append(c);}
    else bubble.append(button('Connect or select evidence',()=>dialog.showModal()));
    if(result.model_commentary){const c=resultCard('Model analysis','Advisory interpretation. Verify against the evidence.');c.append(el('p',result.model_commentary,'chat-advisory'));bubble.append(c);}
    else if(result.model_status&&result.model_status!=='not_requested')bubble.append(el('p','Model interpretation unavailable: '+human(result.model_status)+'.','field-help'));
    else if(ev)bubble.append(el('p','Evidence summary only. Enable configured model analysis for question-specific interpretation.','t-meta'));
    bubble.append(el('p','No external actions executed.','t-meta'));
  }
  function renderResearch(record){
    const report=record.report||{},bubble=message('Atom',report.answer||'Crowther Search returned evidence but no validated answer.'),c=resultCard('Research sources','Crowther Search · '+human(report.answer_status)+(report.partial?' · Partial results':''));
    for(const r of report.results||[]){const source=el('article',undefined,'research-source');let link;try{const u=new URL(r.url);if(!['http:','https:'].includes(u.protocol)||u.username||u.password)throw Error();link=el('a',r.title||u.hostname,'record-source-link');link.href=u.href;link.target='_blank';link.rel='noopener noreferrer';}catch(_){link=el('strong','Source unavailable');}source.append(link,el('p',r.url,'record-source-domain'),el('p',r.snippet||'','chat-advisory'),el('p',r.id+' · '+human(r.evidence)+(report.citation_ids?.includes(r.id)?' · Cited in answer':''),'t-meta'));c.append(source);}
    c.append(el('p','A citation links to a returned page, not independent factual verification.','t-meta'));const actions=el('div',undefined,'growth-actions');actions.append(button('Open research library',()=>window.AtomGrowthSelect('research')),button('Export research',()=>exportJSON(record,'research-evidence.json')));c.append(actions);bubble.append(c);
  }

  const agent = {
    async send(value) {
      const input = document.querySelector('#page-ai-agent textarea');
      const prompt = (value === undefined ? input.value : String(value)).trim();
      if (!prompt) return;
      if (value === undefined) input.value = '';
      if (controller) controller.abort();
      const id = ++generation;
      controller = new AbortController();
      message('You', prompt);
      if (!window.AtomState?.apiConnected) {
        message('Atom', 'Authenticate to your workspace before requesting analysis. No data was analysed.');
        return;
      }
      if(progress?.isConnected)progress.parentElement.remove();
      progress=message('Atom',mode==='research'?'Collecting public web evidence through Crowther Search…':'Reading selected workspace evidence…');
      try{
        const path=mode==='research'?'/api/research/answer':'/api/agent/chat';
        if(mode==='research'&&!caps.research_available)throw Error('Crowther Search unavailable for this workspace');
        const body=mode==='research'?{query:prompt,confirm_search:true}:{prompt,dataset_id:selector?.value||null,use_model:Boolean(modelOpt?.checked)};
        const result=await window.AtomAPI.request(path,{method:'POST',body:JSON.stringify(body),signal:controller.signal});
        if(id===generation){progress.parentElement.remove();progress=null;if(path.endsWith('/answer'))renderResearch(result);else renderEvidence(result);}
      }catch(error){if(id===generation){progress?.parentElement.remove();progress=null;if(error.name!=='AbortError')message('Atom',(error.message||'Analysis unavailable')+(error.requestId?' · Ref '+error.requestId:'')+'. No external action was performed.');}}

    },
    stopTask() {
      ++generation;
      if (controller) controller.abort();
      if(progress?.isConnected)progress.parentElement.remove();progress=null;
      message('Atom', 'Request cancelled.');
    }
  };
  async function refreshReviews(host) {
    host.replaceChildren(el('p','Loading review records...'));
    try {
      const result = await window.AtomAPI.request('/api/intelligence/recommendations?limit=50');
      host.replaceChildren();
      if (!result.items.length) host.append(el('p','No review records.'));
      for (const item of result.items) {
        const row = el('div',undefined,'insight-card');
        const body = el('div',undefined,'insight-text');
        body.append(el('strong',item.kind + ' — ' + item.status),el('p',item.reason),
                    el('small','Campaign: ' + item.campaign_id + ' · Evidence: ' + item.evidence.source + ' · External execution: not supported'));
        row.append(body);
        if (item.status === 'pending' && window.AtomState?.roles?.includes('app_admin')) {
          for (const decision of ['approved','dismissed']) {
            const button = el('button',decision === 'approved' ? 'Approve review' : 'Dismiss','btn btn-secondary btn-sm');
            button.type = 'button';
            button.onclick = async () => {
              button.disabled = true;
              try {
                await window.AtomAPI.request('/api/intelligence/recommendations/' + encodeURIComponent(item.id) + '/decision',{
                  method:'POST',body:JSON.stringify({decision})
                });
                await refreshReviews(host);
              } catch (_) { button.disabled = false; window.AtomUI.toast('Could not save decision'); }
            };
            row.append(button);
          }
        }
        host.append(row);
      }
    } catch (_) { host.replaceChildren(el('p','Review records unavailable. Sign in first.')); }
  }
  function setup() {
    const page = document.getElementById('page-ai-agent');
    if (!page) return;
    window.AtomAgent = agent;
    const send = page.querySelector('.composer-tools .btn-primary');
    if (send) send.onclick = () => agent.send();
    const stop = el('button','Stop','btn btn-secondary btn-sm');
    stop.onclick = () => agent.stopTask();
    send?.before(stop);
    // Existing key listener captures the legacy agent; replace the textarea node.
    const previous = page.querySelector('textarea');
    const input = previous.cloneNode(true);
    previous.replaceWith(input);
    input.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); agent.send(); }
    });
    page.querySelectorAll('.suggestion-chip').forEach(chip => chip.onclick = () => chip.dataset.module?window.AtomGrowthSelect(chip.dataset.module):agent.send(chip.textContent.trim()));
    window.askAtom = prompt => { window.showPage?.('ai-agent'); agent.send(prompt); };
    const panel = document.getElementById('atom-intelligence-controls');
    if (!panel) return;
    const controls = el('div',undefined,'record-dialog-body');
    controls.append(el('h2','Evidence-backed campaign audit'));
    const auditHelp=el('a','Learn more about audits and evidence','atom-doc-link');auditHelp.href='/docs/guides/assistant/#audit';auditHelp.target='_blank';auditHelp.rel='noopener noreferrer';controls.append(auditHelp);
    selector = el('select',undefined,'input'); selector.id = 'atom-evidence-dataset';
    selector.setAttribute('aria-label','Dated marketing evidence dataset');
    const placeholder = el('option','Select dated evidence'); placeholder.value = ''; selector.append(placeholder);
    const load = el('button','Refresh datasets','btn btn-secondary btn-sm'); load.type='button';
    const importer = el('input'); importer.type='file'; importer.accept='.json,application/json'; importer.setAttribute('aria-label','Import normalized campaign evidence JSON');
    const importButton = el('button','Import evidence JSON','btn btn-secondary btn-sm'); importButton.type='button';
    const resultArea = el('div');
    async function loadDatasets() {
      const previousValue=selector.value;
      try {
        const result=await window.AtomAPI.request('/api/data/datasets');
        selector.replaceChildren(placeholder);
        for(const item of result.items) {
          const option=el('option',item.provider+' · '+item.account_id+' · '+item.start_date+' to '+item.end_date+' · '+item.source);
          option.value=item.id; selector.append(option);
        }
        if(Array.from(selector.options).some(o=>o.value===previousValue)) selector.value=previousValue;
      } catch(_) { resultArea.replaceChildren(el('p','Could not load evidence. Sign in and refresh.')); }
    }
    load.onclick=loadDatasets;
    importButton.onclick=async()=>{
      const file=importer.files?.[0]; if(!file || file.size>16*1024*1024) { resultArea.replaceChildren(el('p','Select a JSON file smaller than 16 MB.')); return; }
      importButton.disabled=true;
      try {
        const payload=JSON.parse(await file.text());
        const result=await window.AtomAPI.request('/api/data/datasets',{method:'POST',body:JSON.stringify(payload)});
        await loadDatasets(); selector.value=result.id;
        resultArea.replaceChildren(el('p','Imported '+result.row_count+' rows. Source: '+result.source+'.'));
      } catch(_) { resultArea.replaceChildren(el('p','Import rejected. Check the evidence schema and reconciliation totals.')); }
      finally {importButton.disabled=false;}
    };
    controls.append(load,importer,importButton,resultArea);
    const form = el('form');
    const target = el('input'); target.type = 'number'; target.min = '0.01'; target.step = '0.01'; target.max = '1000'; target.placeholder = 'Optional target ROAS (x)'; target.className = 'field-input'; target.setAttribute('aria-label','Target ROAS');
    const run = el('button','Run audit','btn btn-primary btn-sm'); run.type = 'submit';
    const refresh = el('button','Review queue','btn btn-secondary btn-sm'); refresh.type = 'button';
    form.append(target,run,refresh);
    const status = el('p','Audit uses stored metrics; provider provenance and measurement periods may be unavailable.');
    const reviews = el('div');
    form.onsubmit = async event => {
      event.preventDefault(); run.disabled = true;
      try {
        const payload = target.value ? {target_roas: Number(target.value)} : {};
        if(selector.value) {
          const report=await window.AtomAPI.request('/api/data/datasets/'+encodeURIComponent(selector.value)+'/audit',{method:'POST',body:JSON.stringify(payload)});
          status.textContent=report.row_count+' rows · '+report.source+' · '+report.reconciliation+' · evidence coverage '+(report.coverage.fraction===null?'unknown':Math.round(report.coverage.fraction*100)+'%');
          resultArea.replaceChildren();
          for(const finding of report.findings.filter(x=>x.state!=='not_applicable').slice(0,100)) {
            const row=el('div',undefined,'insight-card');
            row.append(el('strong',finding.evidence.campaign_name+' · '+finding.check+' · '+finding.state),el('p',finding.reason));
            resultArea.append(row);
          }
          if(report.findings.length>100) resultArea.append(el('p','Display limited; use the API for the complete report.'));
          return;
        }
        const result = await window.AtomAPI.request('/api/intelligence/audits',{method:'POST',body:JSON.stringify(payload)});
        status.textContent = result.report.campaigns.length + ' campaigns audited; ' + result.recommendations.length + ' review recommendations. Source: ' + result.report.source + '.';
        await refreshReviews(reviews);
      } catch (_) { status.textContent = 'Audit failed. Admin permission and a valid session are required.'; }
      finally { run.disabled = false; }
    };
    refresh.onclick = () => refreshReviews(reviews);
    controls.append(form,status,reviews);
    dialog=el('dialog',undefined,'record-dialog');dialog.setAttribute('aria-label','Campaign evidence and audit');const header=el('div',undefined,'record-dialog-head');header.append(el('h2','Campaign evidence & audit'),button('Close',()=>dialog.close()));dialog.append(header,controls);page.append(dialog);
    const toolbar=document.getElementById('atom-chat-toolbar');toolbar.className='atom-chat-toolbar';const modes=el('div',undefined,'record-segments'),analysis=button('Campaign analysis',()=>setMode('analysis')),research=button('Web research',()=>setMode('research'));
    const settings=el('div',undefined,'chat-source-settings'),evidence=el('div',undefined,'chat-evidence-selector');evidence.append(selector,button('Evidence & audit',()=>{loadDatasets();dialog.showModal();}));
    modelOpt=el('input');modelOpt.type='checkbox';modelOpt.disabled=true;const modelLabel=el('label',undefined,'chat-model-label');modelLabel.append(modelOpt,el('span','Use configured model analysis'));
    const sourceStatus=el('p','Checking available sources…','t-meta');modes.append(analysis,research);settings.append(evidence,modelLabel);toolbar.append(modes,settings,sourceStatus);
    function setMode(next){mode=next;analysis.setAttribute('aria-pressed',String(next==='analysis'));research.setAttribute('aria-pressed',String(next==='research'));settings.hidden=next==='research';sourceStatus.textContent=next==='research'?(caps.research_available?'Powered by Crowther Search. The public question is sent to the configured service.':'Crowther Search unavailable for this workspace.'):(caps.model_available?'Dated evidence · optional '+caps.model:'Dated evidence · no model commentary configured');input.placeholder=next==='research'?'Ask a public market or competitor question…':'Ask about your selected marketing evidence…';}
    async function refreshSources(){if(!window.AtomState?.apiConnected)return;try{caps=await window.AtomAPI.request('/api/agent/capabilities');modelOpt.disabled=!caps.model_available;research.disabled=!caps.research_available;setMode(mode);await loadDatasets();}catch(_){sourceStatus.textContent='Source status unavailable.';}}
    setMode('analysis');document.addEventListener('atom:session',refreshSources);document.addEventListener('atom:page',e=>{if(e.detail==='ai-agent')refreshSources();});if(window.AtomState?.apiConnected)refreshSources();
  }
  document.addEventListener('DOMContentLoaded',setup);
})();
