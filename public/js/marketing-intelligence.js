/* Real agent and review UI. No simulated actions. */
(function () {
  let generation = 0;
  let controller,selector,modelOpt,dialog,progress;let mode='analysis',caps={},threadId=null,threadList,threadLabel,threadSerial=0,busy=false,sendControl,historyStatus;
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


  function renderWorkspace(result){
    const bubble=message('Atom',result.reply),c=resultCard('Workspace activity','Current saved records, not marketing forecasts.');
    for(const group of result.workspace||[]){const row=el('div',undefined,'chat-workspace-group');row.append(el('strong',group.title));const counts=el('div',undefined,'record-tags');for(const v of group.counts)counts.append(el('span',human(v.state)+' · '+v.count,'record-tag'));if(!group.counts.length)counts.append(el('span','No records','t-meta'));row.append(counts,button('Open workspace',()=>window.AtomGrowthSelect(group.module)));c.append(row);}
    if(result.model_commentary)c.append(el('p',result.model_commentary,'chat-advisory'));else if(result.model_status&&result.model_status!=='not_requested')c.append(el('p','Model analysis: '+human(result.model_status),'field-help'));
    bubble.append(c);
  }
  function renderTurn(mode,result){if(mode==='research')renderResearch(result);else if(mode==='workspace')renderWorkspace(result);else renderEvidence(result);}
  const listHost=()=>document.querySelector('#page-ai-agent .chat-messages');
  function setBusy(value){busy=value;if(sendControl)sendControl.disabled=value;if(threadList)threadList.disabled=value;}
  async function reloadThreads(){
    const data=await window.AtomAPI.request('/api/conversations?limit=100');
    if(!threadList)return;
    const opt=el('option','New conversation');opt.value='';threadList.replaceChildren(opt);
    for(const t of data.items){const o=el('option',t.title+(t.active_turn?' · Running':''));o.value=t.id;threadList.append(o);}
    threadList.value=threadId||'';
  }
  async function restoreThread(id){
    const serial=++threadSerial;
    if(busy)return;
    if(!id){threadId=null;listHost().replaceChildren();threadLabel.textContent='New conversation';historyStatus.textContent='A private thread is saved when you send your first message.';return;}
    try{
      const data=await window.AtomAPI.request('/api/conversations/'+encodeURIComponent(id));
      if(serial!==threadSerial)return;
      threadId=id;threadLabel.textContent=data.thread.title;threadList.value=id;listHost().replaceChildren();
      for(const turn of data.turns){message('You',turn.input.prompt);if(turn.status==='succeeded'&&turn.result)renderTurn(turn.input.mode,turn.result);else message('Atom',turn.status==='running'?'Request is still recorded as running. Refresh to inspect its outcome.':turn.result?.error||human(turn.status));}
      const last=data.turns.at(-1);
      if(last?.input.dataset_id&&Array.from(selector.options).some(o=>o.value===last.input.dataset_id))selector.value=last.input.dataset_id;
      historyStatus.textContent=data.thread.active_turn?'A request is active. Refresh before attempting another message.':'Private conversation · '+data.turns.length+' saved turns.';
    }catch(err){if(serial===threadSerial)historyStatus.textContent=err.message;}
  }
  async function consumeEvents(response,onEvent){
    if(!response.body)throw Error('Streaming response unavailable');
    const reader=response.body.getReader(),decoder=new TextDecoder();let buffer='',doneResult=false;
    try{
      while(true){
        const {done,value}=await reader.read();buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});
        if(buffer.length>1200000)throw Error('Streaming frame exceeded limit');
        let end;
        while((end=buffer.indexOf('\n\n'))>=0){
          const frame=buffer.slice(0,end);buffer=buffer.slice(end+2);let type='',data='';
          for(const line of frame.split('\n')){if(line.startsWith('event:'))type=line.slice(6).trim();if(line.startsWith('data:'))data+=line.slice(5).trim();}
          if(!data)continue;
          const payload=JSON.parse(data);onEvent(type,payload);if(type==='result'||type==='error')doneResult=true;
        }
        if(done)break;
      }
      if(!doneResult)throw Error('Stream ended before a saved result was confirmed. Refresh this conversation.');
    }finally{reader.releaseLock();}
  }

  const agent = {
    async send(value) {
      const input=document.querySelector('#page-ai-agent textarea'),prompt=(value===undefined?input.value:String(value)).trim();
      if(!prompt||busy)return;
      if(!window.AtomState?.apiConnected){message('Atom','Authenticate to your workspace before requesting analysis.');return;}
      if(mode==='research'&&!caps.research_available){message('Atom','Crowther Search is unavailable for this workspace.');return;}
      if(mode==='research'&&(prompt.length<3||prompt.length>500)){message('Atom','Public research questions must contain 3–500 characters.');return;}
      const serial=++generation;controller=new AbortController();setBusy(true);
      try{
        if(!threadId){const created=await window.AtomAPI.request('/api/conversations',{method:'POST',body:JSON.stringify({title:'New conversation'})});threadId=created.id;}
        if(serial!==generation)return;
        if(value===undefined)input.value='';
        message('You',prompt);progress=message('Atom','Reading workspace evidence…');
        const args={request_key:crypto.randomUUID(),prompt,mode,dataset_id:mode==='analysis'?(selector?.value||null):null,use_model:mode!=='research'&&Boolean(modelOpt?.checked)};
        const response=await window.AtomAPI.request('/api/conversations/'+encodeURIComponent(threadId)+'/turns',{method:'POST',body:JSON.stringify(args),responseType:'stream',signal:controller.signal});
        let delta='';
        await consumeEvents(response,(type,payload)=>{
          if(serial!==generation)return;
          if(type==='progress'&&progress)progress.querySelector('.text').textContent=payload.stage==='model_analysis'?'Generating advisory analysis…':payload.tool==='research'?'Collecting public web evidence through Crowther Search…':'Reading saved workspace records…';
          if(type==='delta'&&progress){delta+=payload.text;progress.querySelector('.text').textContent=delta;}
          if(type==='result'||type==='error'){progress?.parentElement.remove();progress=null;if(type==='result')renderTurn(payload.mode,payload.result);else message('Atom',payload.message);}
        });
        if(serial===generation){await reloadThreads();threadLabel.textContent=threadList.selectedOptions[0]?.textContent||'Conversation';historyStatus.textContent='Saved to your private conversation.';}
      }catch(err){if(serial===generation){progress?.parentElement.remove();progress=null;if(err.name!=='AbortError')message('Atom',err.message+(err.requestId?' · Ref '+err.requestId:''));historyStatus.textContent='Refresh the thread to confirm the saved outcome.';}}
      finally{if(serial===generation){setBusy(false);controller=null;}}
    },
    stopTask(){
      if(!busy)return;
      ++generation;controller?.abort();controller=null;
      progress?.parentElement.remove();progress=null;setBusy(false);
      message('Atom','Stopped reading the response. The server may have completed the read; refresh the saved thread before trying again.');
      historyStatus.textContent='Refresh to inspect the recorded outcome.';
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
    const send = page.querySelector('.composer-tools .btn-primary');sendControl=send;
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
    const toolbar=document.getElementById('atom-chat-toolbar');toolbar.className='atom-chat-toolbar';const modes=el('div',undefined,'record-segments'),analysis=button('Campaign analysis',()=>setMode('analysis')),research=button('Web research',()=>setMode('research')),workspace=button('Workspace insights',()=>setMode('workspace'));
    const settings=el('div',undefined,'chat-source-settings'),evidence=el('div',undefined,'chat-evidence-selector');evidence.append(selector,button('Evidence & audit',()=>{loadDatasets();dialog.showModal();}));
    modelOpt=el('input');modelOpt.type='checkbox';modelOpt.disabled=true;const modelLabel=el('label',undefined,'chat-model-label');modelLabel.append(modelOpt,el('span','Use configured model analysis'));
    const sourceStatus=el('p','Checking available sources…','t-meta');modes.append(analysis,research,workspace);settings.append(evidence,modelLabel);
    const history=el('section',undefined,'chat-history-bar'),hrow=el('div',undefined,'record-workspace-head');
    threadLabel=el('strong','New conversation','record-section-title');historyStatus=el('p','Your conversations are private to your workspace account.','t-meta');hrow.append(threadLabel,button('New chat',()=>{if(!busy){threadList.value='';restoreThread(null);}}));threadList=el('select',undefined,'input');threadList.setAttribute('aria-label','Saved conversations');threadList.onchange=()=>restoreThread(threadList.value);
    const tools=el('div',undefined,'chat-history-tools');
    tools.append(threadList,button('Refresh',async()=>{if(!busy){try{await reloadThreads();await restoreThread(threadId);}catch(err){historyStatus.textContent=err.message;}}}),button('Rename',async()=>{if(!threadId||busy)return;const d=el('dialog',undefined,'record-dialog'),b=el('div',undefined,'record-dialog-body'),form=el('form'),n=el('input',undefined,'input'),save=el('button','Save title','btn btn-primary'),err=el('p',undefined,'field-help');d.setAttribute('aria-label','Rename conversation');n.value=threadLabel.textContent;n.maxLength=160;n.required=true;n.setAttribute('aria-label','Conversation title');save.type='submit';form.append(n,save,button('Cancel',()=>d.close()),err);b.append(el('h2','Rename conversation'),form);d.append(b);page.append(d);d.addEventListener('close',()=>d.remove());form.onsubmit=async event=>{event.preventDefault();save.disabled=true;try{await window.AtomAPI.request('/api/conversations/'+encodeURIComponent(threadId),{method:'PUT',body:JSON.stringify({title:n.value})});d.close();await reloadThreads();threadLabel.textContent=n.value;}catch(e){err.textContent=e.message;}finally{save.disabled=false;}};d.showModal();}),button('Delete',async()=>{if(!threadId||busy||!confirm('Delete this private conversation and its saved turns? Saved research reports are retained separately.'))return;try{await window.AtomAPI.request('/api/conversations/'+encodeURIComponent(threadId),{method:'DELETE',body:'{}'});threadId=null;await reloadThreads();await restoreThread(null);}catch(err){historyStatus.textContent=err.message;}}));
    history.append(hrow,tools,historyStatus);toolbar.append(history,modes,settings,sourceStatus);
    function setMode(next){mode=next;analysis.setAttribute('aria-pressed',String(next==='analysis'));research.setAttribute('aria-pressed',String(next==='research'));workspace.setAttribute('aria-pressed',String(next==='workspace'));settings.hidden=next==='research';evidence.hidden=next!=='analysis';sourceStatus.textContent=next==='research'?(caps.research_available?'Powered by Crowther Search. The public question is sent to the configured service.':'Crowther Search unavailable for this workspace.'):(caps.model_available?'Dated evidence · optional '+caps.model:'Dated evidence · no model commentary configured');input.placeholder=next==='research'?'Ask a public market or competitor question…':next==='workspace'?'Ask for a workspace overview…':'Ask about your selected marketing evidence…';if(next==='workspace')sourceStatus.textContent='Reads workspace counts only. Optional model analysis uses these counts and previous questions in this thread.';}
    async function refreshSources(){if(!window.AtomState?.apiConnected)return;try{caps=await window.AtomAPI.request('/api/agent/capabilities');modelOpt.disabled=!caps.model_available;research.disabled=!caps.research_available;setMode(mode);await loadDatasets();await reloadThreads();}catch(_){sourceStatus.textContent='Source status unavailable.';}}
    setMode('analysis');document.addEventListener('atom:session',refreshSources);document.addEventListener('atom:page',e=>{if(e.detail==='ai-agent')refreshSources();});if(window.AtomState?.apiConnected)refreshSources();
  }
  document.addEventListener('DOMContentLoaded',setup);
})();
