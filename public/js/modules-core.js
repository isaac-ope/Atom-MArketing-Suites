/* =========================================================================
   Atom Marketing Suites — Core Marketing Modules (Ads, Social, SEO, Dashboard)
   ========================================================================= */

(function () {
  const socialState = {
    drafts: [
      { id: 'd1', platform: 'Instagram', text: '3 ways AI automation cuts your weekly ad waste by 28%.', updated: '2h ago' },
      { id: 'd2', platform: 'LinkedIn', text: 'Why unified attribution matters more than ever in 2026.', updated: 'Yesterday' },
      { id: 'd3', platform: 'Facebook', text: 'Weekend flash offer: book a free marketing audit with BrightWave.', updated: '2d ago' },
      { id: 'd4', platform: 'TikTok', text: 'Behind the scenes: building a 5-channel campaign in 10 minutes.', updated: '3d ago' }
    ],
    templates: [
      { title: 'Product Feature Highlight', platform: 'Instagram', text: 'Meet our newest workflow upgrade — built to save your team 5+ hours every week. #MarketingAutomation #Growth' },
      { title: 'Case Study Breakdown', platform: 'LinkedIn', text: 'How we helped a retail client scale from 3.1x to 6.8x ROAS in 60 days without increasing ad spend.' },
      { title: 'Quick Tip Carousel', platform: 'Facebook', text: 'Stop guessing which keywords convert. Here are 3 quick SEO checks you can run today.' }
    ]
  };

  /* ---- Dashboard Quick Actions ---- */
  function initDashboardQuickActions() {
    const dash = document.getElementById('page-dashboard');
    if (!dash) return;
    dash.querySelectorAll('.quick-action').forEach(btn => {
      if (btn.getAttribute('onclick')) return;
      const label = btn.textContent.toLowerCase();
      btn.onclick = () => {
        if (label.includes('social') || label.includes('content')) window.showPage('social-studio');
        else if (label.includes('campaign') || label.includes('ad')) window.showPage('ads-google');
        else if (label.includes('seo') || label.includes('audit')) window.showPage('seo-audit');
        else if (label.includes('agent') || label.includes('atom')) window.showPage('ai-agent');
        else if (label.includes('schedule')) window.showPage('social-calendar');
        else if (label.includes('report')) window.showPage('analytics');
      };
    });
  }

  /* ---- Advertising Modules ---- */
  function initAdsModules() {
    ['ads-google', 'ads-meta', 'ads-tiktok', 'ads-linkedin'].forEach(pageId => {
      const page = document.getElementById('page-' + pageId);
      if (!page) return;

      // Toggle Active/Paused on existing campaign rows
      page.querySelectorAll('.post-row').forEach((row, idx) => {
        if (idx === 0) return;
        const statusEl = row.querySelector('.post-status');
        if (statusEl) {
          statusEl.style.cursor = 'pointer';
          statusEl.title = 'Click to pause or resume';
          statusEl.onclick = () => {
            const isPaused = statusEl.textContent.includes('Paused');
            statusEl.innerHTML = isPaused
              ? '<span class="dot" style="background:var(--success)"></span>Active'
              : '<span class="dot" style="background:var(--warning)"></span>Paused';
            if (window.AtomUI) window.AtomUI.toast(isPaused ? 'Campaign resumed' : 'Campaign paused');
          };
        }
      });

      // Wire "+ New campaign" buttons
      page.querySelectorAll('button').forEach(btn => {
        if (btn.textContent.includes('New campaign')) {
          btn.onclick = () => openNewCampaignModal(page, pageId);
        }
        if (btn.textContent.includes('Connect account')) {
          btn.onclick = () => {
            const card = btn.closest('.section-card');
            if (card) {
              card.innerHTML = `
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px">
                  <h2 style="margin:0">Active Campaigns</h2>
                  <button type="button" class="btn btn-primary btn-sm" id="tiktokNewCampBtn">+ New campaign</button>
                </div>
                <div class="post-row"><span>Campaign</span><span>Budget</span><span>Views</span><span>Status</span></div>
                <div class="post-row"><span><strong>Spark Ads Launch</strong></span><span>$1,200/mo</span><span>48.2K</span><span class="post-status"><span class="dot" style="background:var(--success)"></span>Active</span></div>
              `;
              document.getElementById('tiktokNewCampBtn').onclick = () => openNewCampaignModal(page, pageId);
            }
            if (window.AtomUI) window.AtomUI.toast('TikTok Ads connected (simulated)');
          };
        }
      });
    });
  }

  function openNewCampaignModal(page, pageId) {
    if (!window.AtomUI) return;
    window.AtomUI.openModal({
      title: 'Create campaign',
      confirmLabel: 'Launch campaign',
      bodyHtml: `
        <label class="field-label">Campaign name
          <input class="field-input" id="newCampName" placeholder="e.g. Q1 Lead Generation">
        </label>
        <label class="field-label">Monthly budget
          <input class="field-input" id="newCampBudget" value="$1,500/mo">
        </label>
        <label class="field-label">Objective
          <select class="field-input" id="newCampObj">
            <option>Conversions</option>
            <option>Website Traffic</option>
            <option>Brand Awareness</option>
          </select>
        </label>
      `,
      onConfirm: () => {
        const name = document.getElementById('newCampName').value.trim();
        const budget = document.getElementById('newCampBudget').value.trim() || '$1,000/mo';
        if (!name) { window.AtomUI.toast('Enter a campaign name'); return false; }
        const card = page.querySelector('.section-card');
        if (card) {
          const row = document.createElement('div');
          row.className = 'post-row';
          row.innerHTML = `<span><strong>${name.replace(/</g, '&lt;')}</strong></span><span>${budget.replace(/</g, '&lt;')}</span><span>0</span><span class="post-status" style="cursor:pointer"><span class="dot" style="background:var(--success)"></span>Active</span>`;
          card.appendChild(row);
        }
        window.AtomUI.toast(`Campaign "${name}" created`);
      }
    });
  }

  /* ---- Social Media Content Studio ---- */
  function initSocialStudio() {
    const page = document.getElementById('page-social-studio');
    if (!page) return;
    const card = page.querySelector('.section-card');
    if (!card) return;

    const container = document.createElement('div');
    container.id = 'studioDynamicPanel';
    container.style.marginTop = '16px';
    card.appendChild(container);

    const tabs = page.querySelectorAll('.tabs .tab');
    function setTab(index) {
      tabs.forEach((t, i) => t.classList.toggle('active', i === index));
      if (index === 0) renderStudioComposer('Instagram');
      else if (index === 1) renderStudioDrafts();
      else renderStudioTemplates();
    }

    tabs.forEach((tab, idx) => {
      tab.onclick = () => setTab(idx);
    });

    page.querySelectorAll('.platform-card').forEach(pc => {
      pc.style.cursor = 'pointer';
      pc.onclick = () => {
        const title = pc.querySelector('h3') ? pc.querySelector('h3').textContent : 'Instagram';
        const platform = title.split(' ')[0];
        setTab(0);
        renderStudioComposer(platform);
      };
    });

    renderStudioComposer('Instagram');
  }

  function renderStudioComposer(defaultPlatform) {
    const host = document.getElementById('studioDynamicPanel');
    if (!host) return;
    host.innerHTML = `
      <div style="border-top:1px solid var(--border);padding-top:16px;display:grid;gap:12px">
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
          <select class="field-input" id="studioPlatform" style="width:160px">
            <option ${defaultPlatform === 'Instagram' ? 'selected' : ''}>Instagram</option>
            <option ${defaultPlatform === 'LinkedIn' ? 'selected' : ''}>LinkedIn</option>
            <option ${defaultPlatform === 'Facebook' ? 'selected' : ''}>Facebook</option>
            <option ${defaultPlatform === 'TikTok' ? 'selected' : ''}>TikTok</option>
          </select>
          <input class="field-input" id="studioTopic" placeholder="Topic or keyword (e.g. Q1 product launch)" style="flex:1;min-width:200px">
          <button type="button" class="btn btn-secondary btn-sm" id="studioAiGenBtn">Generate with AI</button>
        </div>
        <textarea class="field-input" id="studioCaption" rows="4" placeholder="Write or generate your post caption and hashtags..."></textarea>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-secondary btn-sm" id="studioSaveDraftBtn">Save as draft</button>
          <button type="button" class="btn btn-primary btn-sm" id="studioScheduleBtn">Schedule post</button>
        </div>
      </div>
    `;

    document.getElementById('studioAiGenBtn').onclick = () => {
      const plat = document.getElementById('studioPlatform').value;
      const topic = document.getElementById('studioTopic').value.trim() || 'our latest marketing automation update';
      document.getElementById('studioCaption').value =
        `[${plat}] Ready to scale ${topic}? Here is how BrightWave helps teams save 6+ hours a week with autonomous workflows. #MarketingAI #Growth`;
      if (window.AtomUI) window.AtomUI.toast(`Generated ${plat} draft`);
    };

    document.getElementById('studioSaveDraftBtn').onclick = () => {
      const plat = document.getElementById('studioPlatform').value;
      const text = document.getElementById('studioCaption').value.trim();
      if (!text) { window.AtomUI.toast('Write or generate content first'); return; }
      socialState.drafts.unshift({ id: 'd_' + Date.now(), platform: plat, text, updated: 'Just now' });
      const draftTab = document.querySelectorAll('#page-social-studio .tabs .tab')[1];
      if (draftTab) draftTab.textContent = `Drafts (${socialState.drafts.length})`;
      document.getElementById('studioCaption').value = '';
      window.AtomUI.toast('Saved to drafts');
    };

    document.getElementById('studioScheduleBtn').onclick = () => {
      const plat = document.getElementById('studioPlatform').value;
      const text = document.getElementById('studioCaption').value.trim();
      if (!text) { window.AtomUI.toast('Write or generate content first'); return; }
      document.getElementById('studioCaption').value = '';
      window.AtomUI.toast(`Scheduled ${plat} post (simulated)`);
    };
  }

  function renderStudioDrafts() {
    const host = document.getElementById('studioDynamicPanel');
    if (!host) return;
    host.innerHTML = socialState.drafts.map(d => `
      <div class="insight-card" style="margin-top:8px">
        <div class="insight-icon">${d.platform.slice(0, 2).toUpperCase()}</div>
        <div class="insight-text">
          <strong>${d.platform} &middot; ${d.updated}</strong>
          <span>${d.text.replace(/</g, '&lt;')}</span>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" data-load-draft="${d.id}">Edit</button>
      </div>
    `).join('');
    host.querySelectorAll('[data-load-draft]').forEach(btn => {
      btn.onclick = () => {
        const d = socialState.drafts.find(x => x.id === btn.dataset.loadDraft);
        if (!d) return;
        document.querySelectorAll('#page-social-studio .tabs .tab').forEach((t, i) => t.classList.toggle('active', i === 0));
        renderStudioComposer(d.platform);
        document.getElementById('studioCaption').value = d.text;
      };
    });
  }

  function renderStudioTemplates() {
    const host = document.getElementById('studioDynamicPanel');
    if (!host) return;
    host.innerHTML = socialState.templates.map((t, i) => `
      <div class="insight-card" style="margin-top:8px">
        <div class="insight-icon">T</div>
        <div class="insight-text">
          <strong>${t.title} (${t.platform})</strong>
          <span>${t.text}</span>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" data-use-tpl="${i}">Use template</button>
      </div>
    `).join('');
    host.querySelectorAll('[data-use-tpl]').forEach(btn => {
      btn.onclick = () => {
        const t = socialState.templates[Number(btn.dataset.useTpl)];
        document.querySelectorAll('#page-social-studio .tabs .tab').forEach((tb, i) => tb.classList.toggle('active', i === 0));
        renderStudioComposer(t.platform);
        document.getElementById('studioCaption').value = t.text;
      };
    });
  }

  /* ---- SEO Audit & Keywords ---- */
  function initSeoModules() {
    const auditPage = document.getElementById('page-seo-audit');
    if (auditPage) {
      const runBtn = auditPage.querySelector('.btn-primary');
      if (runBtn) {
        runBtn.onclick = () => {
          const card = auditPage.querySelector('.section-card');
          if (!card) return;
          let list = document.getElementById('seoAuditFindings');
          if (!list) {
            list = document.createElement('div');
            list.id = 'seoAuditFindings';
            list.style.marginTop = '16px';
            card.appendChild(list);
          }
          list.innerHTML = `
            <div class="insight-card"><div class="insight-icon">!</div><div class="insight-text"><strong>Critical &middot; Missing meta descriptions (4 pages)</strong>/pricing, /services, /about, and /contact have empty meta descriptions.</div><button type="button" class="btn btn-secondary btn-sm" onclick="window.askAtom('Write meta descriptions for /pricing and /services')">Ask Atom</button></div>
            <div class="insight-card"><div class="insight-icon">!</div><div class="insight-text"><strong>Warning &middot; Missing image alt text (5 images)</strong>Product screenshots on homepage lack descriptive alt attributes.</div><button type="button" class="btn btn-secondary btn-sm" onclick="window.askAtom('Generate alt text suggestions for our homepage images')">Ask Atom</button></div>
            <div class="insight-card"><div class="insight-icon">+</div><div class="insight-text"><strong>Opportunity &middot; Add FAQ Schema</strong>Adding JSON-LD FAQ schema on /pricing can improve rich snippet CTR.</div><button type="button" class="btn btn-secondary btn-sm" onclick="window.askAtom('Generate FAQ JSON-LD schema for /pricing')">Ask Atom</button></div>
          `;
          if (window.AtomUI) window.AtomUI.toast('Website audit completed');
        };
      }
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    initDashboardQuickActions();
    initAdsModules();
    initSocialStudio();
    initSeoModules();
  });
})();
