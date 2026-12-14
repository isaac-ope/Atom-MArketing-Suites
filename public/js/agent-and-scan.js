/* =========================================================================
   Atom Marketing Suites — AI Marketing Agent, Onboarding & Website Scan
   ========================================================================= */

(function () {
  let activeTaskTimer = null;

  const AGENT_RESPONSES = [
    {
      match: /perform|month|summary|roas|ad/i,
      tool: 'Querying Google Ads, Meta Ads & Google Analytics...',
      reply:
        'Here is your monthly performance snapshot:\n' +
        '• **Google Ads:** $4,250 spent, **6.8x ROAS** (+1.2x vs last month).\n' +
        '• **Meta Ads:** CPL rose 11% on Lookalike audiences — consider refreshing creatives.\n' +
        '• **Organic & SEO:** 43.2K visits (+7.9%), 18 keywords moved into positions 4–10.',
      approval: {
        title: 'Reallocate $300/mo from Meta Broad to Google Search Brand',
        detail: 'Projected +14 conversions/month based on current 6.8x ROAS.'
      }
    },
    {
      match: /social|content|post|plan|calendar/i,
      tool: 'Scanning top-performing posts & brand voice...',
      reply:
        'I drafted a 3-post weekly social plan for your workspace:\n' +
        '• **Mon (LinkedIn):** Case study — How BrightWave cut CPA by 28%\n' +
        '• **Wed (Instagram):** 4-slide product feature carousel\n' +
        '• **Fri (TikTok):** 30s behind-the-scenes workflow walkthrough',
      approval: {
        title: 'Queue 3 drafted posts in Content Calendar',
        detail: 'Posts will be added as Scheduled for Mon, Wed, and Fri at 10:00 AM.'
      }
    },
    {
      match: /seo|audit|keyword|rank|traffic/i,
      tool: 'Running SEO & AI Visibility diagnostics...',
      reply:
        'Top 3 SEO opportunities detected:\n' +
        '• **Critical:** 4 pages on `/pricing` and `/services` are missing meta descriptions.\n' +
        '• **Quick win:** 18 keywords sit at positions 4–10; adding FAQ schema can lift CTR.\n' +
        '• **AI Visibility:** Brand is cited in 38% of Perplexity answers, but 0% in Gemini for local queries.',
      approval: {
        title: 'Generate meta descriptions & FAQ schema drafts for 4 pages',
        detail: 'Drafts will be saved in Website > Content Management for your review.'
      }
    },
    {
      match: /report|export|conversion/i,
      tool: 'Compiling cross-channel attribution report...',
      reply:
        'Conversion & attribution highlights:\n' +
        '• **Top converting channel:** Organic Search (4.1% CVR) followed by Google Search Ads (3.6% CVR).\n' +
        '• **Bottleneck:** Mobile checkout/landing page LCP is 3.4s — trimming hero images can recover ~8% drop-off.',
      approval: null
    }
  ];

  function formatReplyHtml(text) {
    return text
      .split('\n')
      .map(line => {
        const html = line.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
        return `<p style="margin:0 0 6px">${html}</p>`;
      })
      .join('');
  }

  function appendMessage({ sender, isUser, html }) {
    const list = document.querySelector('#page-ai-agent .chat-messages');
    if (!list) return null;
    const msg = document.createElement('div');
    msg.className = 'chat-msg';
    msg.innerHTML = `
      <div class="chat-avatar ${isUser ? 'user' : ''}">${isUser ? 'D' : 'A'}</div>
      <div class="chat-bubble">
        <div class="name">${sender}</div>
        <div class="text">${html}</div>
      </div>
    `;
    list.appendChild(msg);
    msg.scrollIntoView({ behavior: 'smooth', block: 'end' });
    return msg;
  }

  function buildApprovalBlock(approval) {
    const id = 'appr_' + Date.now();
    return `
      <div class="insight-card" id="${id}" style="margin-top:10px;background:var(--surface-sunken)">
        <div class="insight-icon">!</div>
        <div class="insight-text">
          <strong>Approval requested: ${approval.title}</strong>
          <span>${approval.detail}</span>
          <div style="display:flex;gap:8px;margin-top:10px" class="approval-actions">
            <button type="button" class="btn btn-primary btn-sm" onclick="AtomAgent.resolveApproval('${id}', true)">Approve action</button>
            <button type="button" class="btn btn-secondary btn-sm" onclick="AtomAgent.resolveApproval('${id}', false)">Dismiss</button>
          </div>
        </div>
      </div>
    `;
  }

  const AtomAgent = {
    resolveApproval(id, approved) {
      const card = document.getElementById(id);
      if (!card) return;
      const actions = card.querySelector('.approval-actions');
      if (actions) {
        actions.innerHTML = approved
          ? '<span style="font-size:var(--fs-xs);font-weight:600;color:var(--success)">&#10003; Approved &amp; queued (simulated)</span>'
          : '<span style="font-size:var(--fs-xs);color:var(--text-3)">Dismissed</span>';
      }
      if (window.AtomUI) {
        window.AtomUI.toast(approved ? 'Action approved and queued' : 'Action dismissed');
      }
    },

    stopTask() {
      if (activeTaskTimer) {
        clearTimeout(activeTaskTimer);
        activeTaskTimer = null;
      }
      const indicator = document.getElementById('atom-agent-progress');
      if (indicator) indicator.remove();
      appendMessage({
        sender: 'Atom',
        isUser: false,
        html: '<p style="color:var(--text-3)">Task cancelled by user.</p>'
      });
    },

    send(promptText) {
      const textarea = document.querySelector('#page-ai-agent textarea');
      const text = (promptText !== undefined ? promptText : (textarea ? textarea.value : '')).trim();
      if (!text) return;
      if (textarea && promptText === undefined) textarea.value = '';

      appendMessage({ sender: 'You', isUser: true, html: `<p>${text.replace(/</g, '&lt;')}</p>` });

      if (activeTaskTimer) clearTimeout(activeTaskTimer);
      const existingProg = document.getElementById('atom-agent-progress');
      if (existingProg) existingProg.remove();

      const matched = AGENT_RESPONSES.find(r => r.match.test(text)) || {
        tool: 'Analysing your workspace context...',
        reply:
          `I reviewed **"${text.replace(/</g, '&lt;')}"** across your connected channels.\n` +
          '• **Status:** All primary campaigns and SEO monitors are active.\n' +
          '• **Next step:** I can generate a tailored action plan or run a full Website Scan.',
        approval: null
      };

      const list = document.querySelector('#page-ai-agent .chat-messages');
      if (list) {
        const prog = document.createElement('div');
        prog.id = 'atom-agent-progress';
        prog.className = 'chat-msg';
        prog.innerHTML = `
          <div class="chat-avatar">A</div>
          <div class="chat-bubble">
            <div class="name">Atom &middot; <span style="font-weight:400;color:var(--text-3)">Running</span></div>
            <div class="text" style="display:flex;align-items:center;gap:12px">
              <span>${matched.tool}</span>
              <button type="button" class="btn btn-secondary btn-sm" onclick="AtomAgent.stopTask()">Stop</button>
            </div>
          </div>
        `;
        list.appendChild(prog);
        prog.scrollIntoView({ behavior: 'smooth', block: 'end' });
      }

      activeTaskTimer = setTimeout(async () => {
        activeTaskTimer = null;
        let replyText = matched.reply;
        let approvalObj = matched.approval;

        if (window.AtomState && window.AtomState.apiConnected && window.AtomAPI) {
          try {
            const res = await window.AtomAPI.request('/api/agent/chat', {
              method: 'POST',
              body: JSON.stringify({ prompt: text })
            });
            if (res && res.reply) {
              replyText = res.reply;
              if (res.source === 'openrouter') approvalObj = null;
            }
          } catch (_) {
            // Fall back to local simulated response
          }
        }

        const prog = document.getElementById('atom-agent-progress');
        if (prog) prog.remove();
        let html = formatReplyHtml(replyText);
        if (approvalObj) html += buildApprovalBlock(approvalObj);
        appendMessage({ sender: 'Atom', isUser: false, html });
      }, 650);
    }
  };

  function initAgent() {
    const page = document.getElementById('page-ai-agent');
    if (!page) return;

    const sendBtn = page.querySelector('.composer-tools .btn-primary');
    const textarea = page.querySelector('.composer textarea');
    if (sendBtn) sendBtn.onclick = () => AtomAgent.send();
    if (textarea) {
      textarea.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          AtomAgent.send();
        }
      });
    }

    page.querySelectorAll('.suggestion-chip').forEach(chip => {
      chip.style.cursor = 'pointer';
      chip.onclick = () => AtomAgent.send(chip.textContent.trim());
    });

    // Wire the initial pre-seeded "Review & approve" button
    const initialApprove = page.querySelector('.chat-messages .btn-primary');
    if (initialApprove) {
      initialApprove.onclick = () => {
        if (!window.AtomUI) return;
        window.AtomUI.openModal({
          title: 'Review & approve content plan',
          confirmLabel: 'Approve & schedule',
          bodyHtml: `
            <p style="margin:0;font-size:var(--fs-sm);color:var(--text-2)">
              Atom will schedule the following 2 posts in your Content Calendar:
            </p>
            <div class="insight-card"><div class="insight-text"><strong>Wednesday &middot; Instagram</strong>Carousel: Product feature highlight</div></div>
            <div class="insight-card"><div class="insight-text"><strong>Friday &middot; LinkedIn</strong>Article: Industry insights + link</div></div>
          `,
          onConfirm: () => {
            initialApprove.textContent = 'Approved';
            initialApprove.disabled = true;
            window.AtomUI.toast('Content plan approved and scheduled');
          }
        });
      };
    }
  }

  /* ---- Ryze-Style Website Scan Funnel ---- */
  const SCAN_CHECKS = [
    { key: 'website', label: 'Website & UX', score: 78, issue: 'Missing meta descriptions on 4 key pages' },
    { key: 'speed', label: 'Page Speed & CWV', score: 64, issue: 'Mobile LCP is 3.4s (target < 2.5s)' },
    { key: 'spam', label: 'Trust & Spam Signals', score: 92, issue: 'Clean backlink profile, SSL valid' },
    { key: 'google', label: 'Google Search', score: 71, issue: '18 keywords stuck in positions 4–10' },
    { key: 'ai', label: 'AI Search Visibility', score: 42, issue: 'Low citation rate in Gemini & ChatGPT' }
  ];

  function runWebsiteScan() {
    const input = document.getElementById('scanUrlInput');
    const host = document.getElementById('scanResultsArea');
    if (!input || !host) return;
    const rawUrl = input.value.trim() || 'https://brightwave.com';

    let step = 0;
    host.innerHTML = `
      <div class="section-card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
          <strong>Scanning ${rawUrl.replace(/</g, '&lt;')}...</strong>
          <span id="scanPct" style="font-size:var(--fs-sm);color:var(--text-3)">0%</span>
        </div>
        <div style="height:8px;border-radius:999px;background:var(--surface-sunken);overflow:hidden">
          <div id="scanBar" style="width:0%;height:100%;background:var(--ink);transition:width 260ms ease"></div>
        </div>
        <p id="scanStepLabel" style="margin:10px 0 0;font-size:var(--fs-sm);color:var(--text-2)">Initializing crawler...</p>
      </div>
    `;

    const timer = setInterval(() => {
      step += 1;
      const pct = Math.min(100, step * 20);
      const bar = document.getElementById('scanBar');
      const pctEl = document.getElementById('scanPct');
      const lbl = document.getElementById('scanStepLabel');
      if (bar) bar.style.width = pct + '%';
      if (pctEl) pctEl.textContent = pct + '%';
      if (lbl && SCAN_CHECKS[step - 1]) {
        lbl.textContent = `Checking ${SCAN_CHECKS[step - 1].label}...`;
      }
      if (step >= 5) {
        clearInterval(timer);
        if (window.AtomState && window.AtomState.apiConnected && window.AtomAPI) {
          window.AtomAPI.request('/api/scan', {
            method: 'POST',
            body: JSON.stringify({ url: rawUrl })
          })
            .then(data => renderScanReport(data.url || rawUrl, host, data))
            .catch(() => renderScanReport(rawUrl, host, null));
        } else {
          renderScanReport(rawUrl, host, null);
        }
      }
    }, 350);
  }

  function renderScanReport(url, host, apiData) {
    const checks = (apiData && Array.isArray(apiData.checks)) ? apiData.checks : SCAN_CHECKS;
    const overall = (apiData && apiData.overall_score) ? apiData.overall_score : Math.round(checks.reduce((s, c) => s + c.score, 0) / checks.length);
    const revRisk = (apiData && apiData.revenue_at_risk_monthly) ? apiData.revenue_at_risk_monthly : 4850;
    const lostVisits = (apiData && apiData.lost_visits_monthly) ? apiData.lost_visits_monthly : 540;
    const aiCheck = checks.find(c => c.key === 'ai') || { score: 42 };
    host.innerHTML = `
      <div class="stats-grid">
        <div class="stat-card"><div class="stat-label">Overall Score</div><div class="stat-value">${overall}/100</div><div class="stat-change down">${apiData && apiData.live_fetch ? 'Live scan' : 'Simulated scan'}</div></div>
        <div class="stat-card"><div class="stat-label">Est. Revenue at Risk</div><div class="stat-value">$${Number(revRisk).toLocaleString()}/mo</div><div class="stat-change down">~${lostVisits} lost visits</div></div>
        <div class="stat-card"><div class="stat-label">Issues Found</div><div class="stat-value">12</div><div class="stat-change">4 critical &middot; 5 high</div></div>
        <div class="stat-card"><div class="stat-label">AI Visibility</div><div class="stat-value">${aiCheck.score}%</div><div class="stat-change down">Below competitors</div></div>
      </div>
      <div class="section-card">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;gap:12px;flex-wrap:wrap">
          <h2 style="margin:0">5-Point Scan Breakdown &middot; ${url.replace(/</g, '&lt;')}</h2>
          <button type="button" class="btn btn-primary btn-sm" onclick="window.askAtom('Fix the top SEO and AI visibility issues from my website scan')">Fix all with Atom</button>
        </div>
        ${checks.map(c => `
          <div class="insight-card">
            <div class="insight-icon">${c.score}</div>
            <div class="insight-text">
              <strong>${c.label}</strong>
              <span>${c.issue}</span>
            </div>
            <button type="button" class="btn btn-secondary btn-sm" onclick="window.askAtom('How do I fix: ${c.issue}')">Ask Atom</button>
          </div>
        `).join('')}
      </div>
    `;
  }

  /* ---- Onboarding Wizard ---- */
  const AtomOnboarding = {
    open() {
      if (!window.AtomUI) return;
      window.AtomUI.openModal({
        title: 'Workspace Onboarding',
        confirmLabel: 'Save & Run Scan',
        bodyHtml: `
          <label class="field-label">Business name
            <input class="field-input" id="obBizName" value="BrightWave Marketing">
          </label>
          <label class="field-label">Website URL
            <input class="field-input" id="obBizUrl" value="https://brightwave.com">
          </label>
          <label class="field-label">Primary marketing goal
            <select class="field-input" id="obGoal">
              <option>Increase organic &amp; AI search visibility</option>
              <option>Lower paid ads CPA / improve ROAS</option>
              <option>Automate social media content &amp; scheduling</option>
            </select>
          </label>
        `,
        onConfirm: () => {
          const url = document.getElementById('obBizUrl').value.trim();
          if (window.showPage) window.showPage('website-scan');
          const scanInput = document.getElementById('scanUrlInput');
          if (scanInput && url) scanInput.value = url;
          runWebsiteScan();
        }
      });
    }
  };

  window.AtomAgent = AtomAgent;
  window.AtomOnboarding = AtomOnboarding;
  window.runWebsiteScan = runWebsiteScan;
  window.askAtom = function (prompt) {
    if (window.showPage) window.showPage('ai-agent');
    AtomAgent.send(prompt);
  };

  document.addEventListener('DOMContentLoaded', initAgent);
})();
