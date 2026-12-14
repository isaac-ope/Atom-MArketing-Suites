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
          method:'POST', body:JSON.stringify({prompt}), signal:controller.signal
        });
        if (id === generation) message('Atom', '[' + result.data_source + ' / ' + result.source + ']\n' + result.reply);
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
