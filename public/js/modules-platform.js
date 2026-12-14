/* =========================================================================
   Atom Marketing Suites — Intelligence & Platform Modules
   ========================================================================= */

(function () {
  /* ---- AI Visibility Competitors ---- */
  function initAiCompetitors() {
    const page = document.getElementById('page-ai-competitors');
    if (!page) return;
    const btn = page.querySelector('.btn-primary');
    if (!btn) return;
    btn.onclick = () => {
      window.AtomUI.openModal({
        title: 'Add AI Visibility Competitor',
        confirmLabel: 'Add competitor',
        bodyHtml: `
          <label class="field-label">Competitor name or domain
            <input class="field-input" id="compDomainInput" placeholder="e.g. rivalagency.com">
          </label>
        `,
        onConfirm: () => {
          const dom = document.getElementById('compDomainInput').value.trim();
          if (!dom) { window.AtomUI.toast('Enter a competitor domain'); return false; }
          const card = page.querySelector('.section-card');
          if (card) {
            card.innerHTML = `
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
                <h2 style="margin:0">AI Share-of-Voice Comparison</h2>
                <button type="button" class="btn btn-secondary btn-sm" id="addMoreCompBtn">+ Add competitor</button>
              </div>
              <div class="post-row"><span>Brand</span><span>ChatGPT</span><span>Gemini</span><span>Perplexity</span></div>
              <div class="post-row"><span><strong>BrightWave (You)</strong></span><span>34%</span><span>18%</span><span>38%</span></div>
              <div class="post-row"><span><strong>${dom.replace(/</g, '&lt;')}</strong></span><span>41%</span><span>29%</span><span>22%</span></div>
            `;
            document.getElementById('addMoreCompBtn').onclick = btn.onclick;
          }
          window.AtomUI.toast(`Added ${dom} to AI comparison`);
        }
      });
    };
  }

  /* ---- Analytics & Reports ---- */
  function initAnalytics() {
    const page = document.getElementById('page-analytics');
    if (!page) return;

    function openExportModal(reportTitle) {
      window.AtomUI.openModal({
        title: reportTitle,
        confirmLabel: 'Download CSV',
        bodyHtml: `
          <p style="margin:0;font-size:var(--fs-sm);color:var(--text-2)">
            Summary for last 30 days: <strong>$12,480</strong> ad spend &middot; <strong>1,847</strong> conversions &middot; <strong>6.8x</strong> ROAS &middot; <strong>43.2K</strong> organic visits.
          </p>
          <label class="field-label">Date range
            <select class="field-input">
              <option>Last 30 days</option>
              <option>Last 7 days</option>
              <option>This quarter</option>
            </select>
          </label>
        `,
        onConfirm: () => {
          const csv = 'Channel,Spend,Conversions,ROAS\nGoogle Ads,6200,980,6.8\nMeta Ads,4100,540,4.2\nOrganic SEO,0,327,0\n';
          const blob = new Blob([csv], { type: 'text/csv' });
          const a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = reportTitle.toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.csv';
          a.click();
          URL.revokeObjectURL(a.href);
          window.AtomUI.toast(`Exported ${reportTitle} (CSV)`);
        }
      });
    }

    const newBtn = page.querySelector('.btn-primary');
    if (newBtn) newBtn.onclick = () => openExportModal('Custom Marketing Report');

    page.querySelectorAll('.platform-card').forEach(card => {
      card.style.cursor = 'pointer';
      const title = card.querySelector('h3') ? card.querySelector('h3').textContent : 'Marketing Report';
      card.onclick = () => openExportModal(title);
    });
  }

  /* ---- Automations ---- */
  function initAutomations() {
    const page = document.getElementById('page-automations');
    if (!page) return;
    const btn = page.querySelector('.btn-primary');
    if (!btn) return;

    const workflows = [];

    function renderWorkflows() {
      const card = page.querySelector('.section-card');
      if (!card) return;
      const existingEmpty = card.querySelector('.empty-state');
      if (existingEmpty) existingEmpty.remove();
      let list = document.getElementById('automationsList');
      if (!list) {
        list = document.createElement('div');
        list.id = 'automationsList';
        card.appendChild(list);
      }
      list.innerHTML = workflows.map((w, idx) => `
        <div class="insight-card">
          <div class="insight-icon">&infin;</div>
          <div class="insight-text">
            <strong>${w.name}</strong>
            <span>Trigger: ${w.trigger} &rarr; Action: ${w.action}</span>
          </div>
          <button type="button" class="btn btn-secondary btn-sm" data-wf-toggle="${idx}">${w.enabled ? 'Active' : 'Paused'}</button>
        </div>
      `).join('');
      list.querySelectorAll('[data-wf-toggle]').forEach(tBtn => {
        tBtn.onclick = () => {
          const wf = workflows[Number(tBtn.dataset.wfToggle)];
          wf.enabled = !wf.enabled;
          renderWorkflows();
          window.AtomUI.toast(`Workflow "${wf.name}" ${wf.enabled ? 'enabled' : 'paused'}`);
        };
      });
    }

    btn.onclick = () => {
      window.AtomUI.openModal({
        title: 'Create automation workflow',
        confirmLabel: 'Create workflow',
        bodyHtml: `
          <label class="field-label">Workflow name
            <input class="field-input" id="wfName" value="Weekly SEO Health Check">
          </label>
          <label class="field-label">Trigger
            <select class="field-input" id="wfTrigger">
              <option>Every Monday at 8:00 AM</option>
              <option>Daily at 9:00 AM</option>
              <option>When a social post fails</option>
              <option>First day of every month</option>
            </select>
          </label>
          <label class="field-label">Action
            <select class="field-input" id="wfAction">
              <option>Run website SEO audit &amp; notify</option>
              <option>Draft weekly social content plan</option>
              <option>Analyse ad campaigns &amp; flag high CPA</option>
              <option>Generate monthly marketing report</option>
            </select>
          </label>
        `,
        onConfirm: () => {
          const name = document.getElementById('wfName').value.trim() || 'Untitled workflow';
          const trigger = document.getElementById('wfTrigger').value;
          const action = document.getElementById('wfAction').value;
          workflows.unshift({ name, trigger, action, enabled: true });
          renderWorkflows();
          window.AtomUI.toast(`Workflow "${name}" created`);
        }
      });
    };
  }

  /* ---- Integrations ---- */
  function initIntegrations() {
    const page = document.getElementById('page-integrations');
    if (!page) return;
    page.querySelectorAll('.integration-row').forEach(row => {
      const statusEl = row.querySelector('.post-status');
      const infoSpan = row.querySelector('.int-info span');
      const nameEl = row.querySelector('.int-info strong');
      if (!statusEl) return;
      statusEl.style.cursor = 'pointer';
      statusEl.onclick = () => {
        const isConnected = statusEl.textContent.includes('Connected');
        const name = nameEl ? nameEl.textContent : 'Integration';
        if (isConnected) {
          statusEl.innerHTML = '<span class="dot" style="background:var(--error)"></span>Reconnect';
          if (infoSpan) infoSpan.textContent = 'Disconnected';
          window.AtomUI.toast(`${name} disconnected`);
        } else {
          statusEl.innerHTML = '<span class="dot" style="background:var(--success)"></span>Connected';
          if (infoSpan) infoSpan.textContent = 'Connected · Syncing now';
          window.AtomUI.toast(`${name} connected (simulated OAuth)`);
        }
      };
    });
  }

  /* ---- Billing ---- */
  function initBilling() {
    const page = document.getElementById('page-billing');
    if (!page) return;
    const btn = page.querySelector('.btn-secondary');
    if (!btn) return;
    btn.onclick = () => {
      window.AtomUI.openModal({
        title: 'Change subscription plan',
        confirmLabel: 'Update plan',
        bodyHtml: `
          <label class="field-label">Select plan
            <select class="field-input" id="planSelect">
              <option value="Starter Plan|$49 / month">Starter Plan — $49 / month</option>
              <option value="Growth Plan|$149 / month" selected>Growth Plan — $149 / month</option>
              <option value="Agency Pro|$299 / month">Agency Pro — $299 / month</option>
            </select>
          </label>
        `,
        onConfirm: () => {
          const [planName, price] = document.getElementById('planSelect').value.split('|');
          const card = page.querySelector('.section-card');
          if (card) {
            const titleEl = card.querySelector('div[style*="fs-xl"]');
            const subEl = card.querySelector('div[style*="fs-sm"]');
            if (titleEl) titleEl.textContent = planName;
            if (subEl) subEl.textContent = `${price} · Next billing: 15 Jan 2027`;
          }
          window.AtomUI.toast(`Switched to ${planName}`);
        }
      });
    };
  }

  /* ---- Settings ---- */
  function initSettings() {
    const page = document.getElementById('page-settings');
    if (!page) return;
    page.querySelectorAll('.btn-secondary').forEach(btn => {
      btn.onclick = () => {
        const row = btn.parentElement;
        const spans = row.querySelectorAll('span');
        if (spans.length < 2) return;
        const label = spans[0].textContent;
        const valueEl = spans[1];
        window.AtomUI.openModal({
          title: `Edit ${label}`,
          confirmLabel: 'Save',
          bodyHtml: `<label class="field-label">${label}<input class="field-input" id="settingValInput" value="${valueEl.textContent.replace(/"/g, '&quot;')}"></label>`,
          onConfirm: () => {
            const val = document.getElementById('settingValInput').value.trim();
            if (!val) return false;
            valueEl.textContent = val;
            window.AtomUI.toast(`${label} updated`);
          }
        });
      };
    });

    const inviteBtn = page.querySelector('.btn-primary');
    if (inviteBtn) {
      inviteBtn.onclick = () => {
        window.AtomUI.openModal({
          title: 'Invite team member',
          confirmLabel: 'Send invite',
          bodyHtml: `
            <label class="field-label">Email address
              <input class="field-input" id="inviteEmail" placeholder="colleague@company.com">
            </label>
            <label class="field-label">Role
              <select class="field-input" id="inviteRole">
                <option>Administrator</option>
                <option selected>Marketing Manager</option>
                <option>Editor</option>
                <option>Viewer</option>
              </select>
            </label>
          `,
          onConfirm: () => {
            const email = document.getElementById('inviteEmail').value.trim();
            const role = document.getElementById('inviteRole').value;
            if (!email) { window.AtomUI.toast('Enter an email address'); return false; }
            window.AtomUI.toast(`Invited ${email} as ${role}`);
          }
        });
      };
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    initAiCompetitors();
    initAnalytics();
    initAutomations();
    initIntegrations();
    initBilling();
    initSettings();
  });
})();
