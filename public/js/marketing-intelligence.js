/* Real agent and review UI. No simulated actions. */
(function () {
  let generation = 0;
  let controller;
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
      try {
        const result = await window.AtomAPI.request('/api/agent/chat', {
          method:'POST', body:JSON.stringify({prompt, dataset_id: document.getElementById("atom-evidence-dataset")?.value || null}), signal:controller.signal
        });
        if (id === generation) message('Atom', '[' + result.data_source + ' / ' + result.source + ']\n' + result.reply + (result.model_commentary ? '\n\nModel commentary (review independently):\n' + result.model_commentary : ''));
      } catch (error) {
        if (id === generation && error.name !== 'AbortError') message('Atom', 'Analysis unavailable. No action was performed.');
      }
    },
    stopTask() {
      ++generation;
      if (controller) controller.abort();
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
    page.querySelectorAll('.suggestion-chip').forEach(chip => chip.onclick = () => agent.send(chip.textContent.trim()));
    window.askAtom = prompt => { window.showPage?.('ai-agent'); agent.send(prompt); };
    const panel = document.getElementById('atom-intelligence-controls');
    if (!panel) return;
    const controls = el('div',undefined,'section-card');
    controls.append(el('h2','Evidence-backed campaign audit'));
    const auditHelp=el('a','Learn more about audits and evidence','atom-doc-link');auditHelp.href='/docs/guides/assistant/#audit';auditHelp.target='_blank';auditHelp.rel='noopener noreferrer';controls.append(auditHelp);
    const selector = el('select',undefined,'field-input'); selector.id = 'atom-evidence-dataset';
    selector.setAttribute('aria-label','Dated marketing evidence dataset');
    const placeholder = el('option','Select dated dataset (or legacy workspace)'); placeholder.value = ''; selector.append(placeholder);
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
    controls.append(selector,load,importer,importButton,resultArea);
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
    controls.append(form,status,reviews); panel.append(controls);
  }
  document.addEventListener('DOMContentLoaded',setup);
})();
