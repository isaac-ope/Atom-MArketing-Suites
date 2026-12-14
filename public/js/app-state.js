/* =========================================================================
   Atom Marketing Suites — Core Shell, State, API Client & UI Primitives
   ========================================================================= */

(function () {
  let API_BASE = window.ATOM_API_BASE || '';
  let activeHealth = null;
  const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const byId = id => document.getElementById(id);
  function signin(health, message) {
    activeHealth=health;
    byId('app').hidden=true;
    byId('atom-signin').hidden=false;
    byId('local-login-form').hidden=health?.auth_mode!=='local';
    byId('sso-login-button').hidden=!health||health.auth_mode==='local';
    byId('auth-retry').hidden=Boolean(health);
    byId('auth-status').textContent=message;
  }
  function initSignin() {
    byId('auth-retry').onclick=()=>AtomAPI.init();
    byId('sso-login-button').onclick=()=>{window.location.assign(API_BASE+'/auth/login');};
    byId('local-login-form').onsubmit=async e=>{
      e.preventDefault();
      const form=e.currentTarget, button=form.querySelector('button');
      button.disabled=true;
      byId('auth-status').textContent='Signing in…';
      try {
        await AtomAPI.request('/auth/local-login',{method:'POST',body:JSON.stringify({email:form.email.value,password:form.password.value})});
        form.reset();
        await AtomAPI.init({skipDemo:true});
      } catch(error) {
        signin(activeHealth,error.message);
        form.password.value='';
      } finally {button.disabled=false;}
    };
  }

  const DEFAULT_WORKSPACES = [
    { id: 'org_brightwave', name: 'BrightWave Marketing', plan: 'Growth Plan', domain: 'brightwave.com', initials: 'BW' },
    { id: 'org_kolaretail', name: 'Kolawole Retail', plan: 'Starter Plan', domain: 'kolawoleretail.ng', initials: 'KR' },
    { id: 'org_naijatech', name: 'NaijaTech Agency', plan: 'Agency Pro', domain: 'naijatech.io', initials: 'NT' }
  ];

  const DEFAULT_NOTIFICATIONS = [
    { id: 'n1', category: 'ads', title: 'Google Ads ROAS up 23%', detail: 'Search Brand campaign exceeded 4.2x target ROAS.', time: '12m ago', read: false, page: 'ads-google' },
    { id: 'n2', category: 'seo', title: '4 critical SEO issues found', detail: 'Missing meta descriptions & broken links on /pricing.', time: '1h ago', read: false, page: 'seo-audit' },
    { id: 'n3', category: 'social', title: 'Instagram carousel scheduled', detail: 'Product Feature Highlight queued for Wed 10:00 AM.', time: '3h ago', read: false, page: 'social-scheduled' },
    { id: 'n4', category: 'ai', title: 'Atom prepared weekly plan', detail: '2 posts ready for your review and approval.', time: '5h ago', read: true, page: 'ai-agent' }
  ];

  const SEARCH_INDEX = [
    { title: 'Overview / Dashboard', sub: 'Command centre & KPIs', page: 'dashboard', type: 'Module' },
    { title: 'AI Marketing Agent', sub: 'Ask Atom, approvals & tasks', page: 'ai-agent', type: 'Module' },
    { title: 'Growth workspace', sub: 'Brand, content, visibility and campaign tracking', page: 'growth-workspace', type: 'Module' },
    { title: 'Google Ads', sub: 'Search & Shopping campaigns', page: 'ads-google', type: 'Advertising' },
    { title: 'Meta Ads', sub: 'Facebook & Instagram paid ads', page: 'ads-meta', type: 'Advertising' },
    { title: 'TikTok Ads', sub: 'Short-form video campaigns', page: 'ads-tiktok', type: 'Advertising' },
    { title: 'LinkedIn Ads', sub: 'B2B Sponsored Content & InMail', page: 'ads-linkedin', type: 'Advertising' },
    { title: 'Content Studio', sub: 'AI social post generator & editor', page: 'social-studio', type: 'Social' },
    { title: 'Content Calendar', sub: 'Monthly & weekly schedule', page: 'social-calendar', type: 'Social' },
    { title: 'Scheduled Posts', sub: 'Upcoming social queue', page: 'social-scheduled', type: 'Social' },
    { title: 'Published Posts', sub: 'Live posts & engagement', page: 'social-published', type: 'Social' },
    { title: 'Social Analytics', sub: 'Reach, followers & engagement', page: 'social-analytics', type: 'Social' },
    { title: 'SEO Overview', sub: 'Organic traffic & site health', page: 'seo-overview', type: 'SEO' },
    { title: 'Website Audit', sub: 'Crawl issues & recommendations', page: 'seo-audit', type: 'SEO' },
    { title: 'Keyword Research', sub: 'Volume, difficulty & opportunities', page: 'seo-keywords', type: 'SEO' },
    { title: 'Rank Tracking', sub: 'SERP positions over time', page: 'seo-rankings', type: 'SEO' },
    { title: 'Competitor Analysis', sub: 'Compare organic visibility', page: 'seo-competitors', type: 'SEO' },
    { title: 'Website Overview', sub: 'Connected site status & traffic', page: 'website-overview', type: 'Website' },
    { title: 'Website Pages', sub: 'Homepage, blog, pricing pages', page: 'website-pages', type: 'Website' },
    { title: 'Content Management', sub: 'Blog articles & page copy', page: 'website-content', type: 'Website' },
    { title: 'Website Performance', sub: 'Core Web Vitals & uptime', page: 'website-performance', type: 'Website' },
    { title: 'Website Scan', sub: '5-point Ryze-style diagnostic & revenue at risk', page: 'website-scan', type: 'Growth' },
    { title: 'AI Search Monitoring', sub: 'ChatGPT, Gemini & Perplexity', page: 'ai-visibility', type: 'AI Visibility' },
    { title: 'Brand Mentions', sub: 'Web & AI brand mentions', page: 'ai-brand', type: 'AI Visibility' },
    { title: 'Competitor Visibility', sub: 'AI share-of-voice comparison', page: 'ai-competitors', type: 'AI Visibility' },
    { title: 'Citation Tracking', sub: 'Sources cited by AI engines', page: 'ai-citations', type: 'AI Visibility' },
    { title: 'Analytics & Reports', sub: 'Cross-channel reports & exports', page: 'analytics', type: 'Platform' },
    { title: 'Automations', sub: 'Workflows, triggers & schedules', page: 'automations', type: 'Platform' },
    { title: 'Integrations', sub: 'OAuth & platform connections', page: 'integrations', type: 'Platform' },
    { title: 'Billing & Subscription', sub: 'Plan, usage & invoices', page: 'billing', type: 'Platform' },
    { title: 'Settings', sub: 'Account, business & team', page: 'settings', type: 'Platform' }
  ];

  const state = {
    apiConnected: false,
    user: { name: 'Damzy', email: 'damzy@brightwave.com', initials: 'D' },
    workspaces: DEFAULT_WORKSPACES,
    activeWorkspaceId: localStorage.getItem('atom_workspace_id') || 'org_brightwave',
    notifications: [],
    currentPage: 'dashboard'
  };

  function getActiveWorkspace() {
    return state.workspaces.find(w => w.id === state.activeWorkspaceId) || state.workspaces[0];
  }

  /* ---- API Client with automatic dev-login & graceful mock fallback ---- */
  const AtomAPI = {
    async request(path, options = {}) {
      const url = `${API_BASE}${path}`;
      const {responseType, ...fetchOptions} = options;
      const resp = await fetch(url, {
        ...fetchOptions,
        credentials: 'include',
        headers: { 'Content-Type': 'application/json', ...(fetchOptions.headers || {}) }
      });
      if (!resp.ok) {
        let detail;
        try { detail = (await resp.json()).detail; } catch (_) {}
        const error = new Error(typeof detail === 'string' ? detail : 'The request could not be completed.');
        error.status = resp.status;
        error.requestId = resp.headers.get('X-Request-ID') || null;
        error.traceId = resp.headers.get('X-Trace-ID') || null;
        throw error;
      }
      return responseType === 'text' ? resp.text() : responseType === 'blob' ? resp.blob() : resp.json();
    },

    async init({skipDemo=false}={}) {
      state.apiConnected=false; state.notifications=[];
      localStorage.removeItem('atom_notifications');
      const local=['127.0.0.1','localhost'].includes(window.location.hostname);
      const candidates=API_BASE?[API_BASE]:[window.location.origin,...(local?['http://127.0.0.1:8001']:[])];
      let reachable=null;
      for(const base of candidates) {
        API_BASE=base;
        let health;
        try {health=await this.request('/health');if(health.status!=='ok')continue;}
        catch(_){continue;}
        reachable=health;
        try {
          let member;
          try {member=await this.request('/auth/me');}
          catch(error){
            if(!health.demo_login_enabled||skipDemo||error.status!==401)throw error;
            await this.request('/auth/dev-login');
            member=await this.request('/auth/me');
          }
          state.user={name:member.name||'Member',email:member.email||'',initials:(member.name||'M').slice(0,2).toUpperCase()};
          state.workspaces=[{id:member.org_id,name:member.org_name||'Organisation',plan:'',domain:'',initials:'O'}];
          state.activeWorkspaceId=member.org_id;state.roles=member.roles||[];
          state.demo=member.org_id==='org-demo-001';state.apiConnected=true;
          activeHealth=health;
          byId('atom-signin').hidden=true;byId('app').hidden=false;
          await this.syncFromBackend();
          renderWorkspaceUI();renderNotifications();
        } catch(error) {
          signin(health,error.status===401?'Sign in to continue.':error.message);
        }
        break;
      }
      if(!reachable)signin(null,'Unable to connect to the marketing server. Check your instance and retry.');
      document.dispatchEvent(new CustomEvent('atom:session',{detail:state.apiConnected}));
    },

    async syncFromBackend() {
      try {
        const [summary, notifs] = await Promise.allSettled([
          this.request('/api/dashboard/summary'),
          this.request('/api/notifications')
        ]);
        if (notifs.status === 'fulfilled' && Array.isArray(notifs.value.items)) {
          state.notifications = notifs.value.items.map((n, idx) => ({
            id: String(n.id || idx),
            category: n.category || 'system',
            title: n.title || 'Notification',
            detail: n.description || '',
            time: n.created_at ? 'Recent' : 'Just now',
            read: Boolean(n.read),
            page: 'dashboard'
          }));
        }
        if (summary.status === 'fulfilled' && summary.value && summary.value.summary) {
          updateDashboardFromBackend(summary.value);
        }
      } catch (_) {
        // Keep local state if backend endpoints return partial data
      }
    }
  };

  function updateDashboardFromBackend(data) {
    const m = data.summary || {};
    const dash = document.getElementById('page-dashboard');
    if (!dash) return;
    const cards = dash.querySelectorAll('.stats-grid .stat-card .stat-value');
    if (cards.length >= 4 && m.ad_spend !== undefined) {
      cards[0].textContent = `$${Number(m.ad_spend).toLocaleString()}`;
      if (m.impressions !== undefined) cards[1].textContent = Number(m.impressions).toLocaleString();
      if (m.clicks !== undefined) cards[2].textContent = Number(m.clicks).toLocaleString();
      if (m.conversions !== undefined) cards[3].textContent = Number(m.conversions).toLocaleString();
    }
  }

  /* ---- Toast & Modal Primitives ---- */
  const AtomUI = {
    toast(message, duration = 2800) {
      let host = document.getElementById('atom-toast-host');
      if (!host) {
        host = document.createElement('div');
        host.id = 'atom-toast-host';
        host.className = 'atom-toast-host';
        document.body.appendChild(host);
      }
      const el = document.createElement('div');
      el.className = 'atom-toast';
      el.textContent = message;
      host.appendChild(el);
      requestAnimationFrame(() => el.classList.add('open'));
      setTimeout(() => {
        el.classList.remove('open');
        setTimeout(() => el.remove(), 220);
      }, duration);
    },

    openModal({ title, bodyHtml, confirmLabel = 'Save', onConfirm }) {
      this.closeModal();
      const backdrop = document.createElement('div');
      backdrop.id = 'atom-modal-backdrop';
      backdrop.className = 'atom-modal-backdrop';
      backdrop.innerHTML = `
        <div class="atom-modal" role="dialog" aria-modal="true" aria-labelledby="atom-modal-title">
          <div class="atom-modal-head">
            <h2 id="atom-modal-title">${title}</h2>
            <button type="button" class="btn-icon" id="atom-modal-close" aria-label="Close">&times;</button>
          </div>
          <div class="atom-modal-body">${bodyHtml}</div>
          <div class="atom-modal-foot">
            <button type="button" class="btn btn-secondary btn-sm" id="atom-modal-cancel">Cancel</button>
            ${confirmLabel ? `<button type="button" class="btn btn-primary btn-sm" id="atom-modal-confirm">${confirmLabel}</button>` : ''}
          </div>
        </div>
      `;
      document.body.appendChild(backdrop);
      const close = () => this.closeModal();
      backdrop.addEventListener('click', (e) => { if (e.target === backdrop) close(); });
      document.getElementById('atom-modal-close').onclick = close;
      document.getElementById('atom-modal-cancel').onclick = close;
      const confirmBtn = document.getElementById('atom-modal-confirm');
      if (confirmBtn) {
        confirmBtn.onclick = () => {
          if (!onConfirm || onConfirm(backdrop) !== false) close();
        };
      }
    },

    closeModal() {
      const existing = document.getElementById('atom-modal-backdrop');
      if (existing) existing.remove();
    }
  };

  /* ---- Workspace Switcher ---- */
  function renderWorkspaceUI() {
    const ws = getActiveWorkspace();
    const wsNameEl = document.getElementById('activeWorkspaceName');
    const wsPlanEl = document.getElementById('activeWorkspacePlan');
    const wsAvatarEl = document.getElementById('activeWorkspaceAvatar');
    if (wsNameEl) wsNameEl.textContent = ws.name;
    if (wsPlanEl) wsPlanEl.textContent = ws.plan;
    if (wsAvatarEl) wsAvatarEl.textContent = ws.initials;

    const dashDesc = document.querySelector('#page-dashboard .page-desc');
    if (dashDesc) {
      dashDesc.textContent = `Welcome back to ${escapeHtml(ws.name)}. Review your marketing performance and connected data.`;
    }
  }

  function toggleWorkspaceMenu(e) {
    if (e) e.stopPropagation();
    closeAllPopovers('workspacePopover');
    if (state.apiConnected) {
      AtomUI.toast('Organisation is determined by your authenticated session.');
      return;
    }
    const pop = document.getElementById('workspacePopover');
    if (!pop) return;
    const isOpen = pop.classList.toggle('open');
    if (isOpen) {
      const ws = getActiveWorkspace();
      pop.innerHTML = `
        <div class="popover-head"><span>Workspaces</span></div>
        <div class="popover-list">
          ${state.workspaces.map(w => `
            <button type="button" class="popover-item ${w.id === ws.id ? 'active' : ''}" data-ws-id="${escapeHtml(w.id)}">
              <span class="ws-badge">${escapeHtml(w.initials)}</span>
              <span class="popover-item-text">
                <strong>${escapeHtml(w.name)}</strong>
                <small>${escapeHtml(w.plan)} &middot; ${escapeHtml(w.domain)}</small>
              </span>
              ${w.id === ws.id ? '<span class="popover-check">&#10003;</span>' : ''}
            </button>
          `).join('')}
        </div>
        <div class="popover-foot">
          <button type="button" class="btn btn-secondary btn-sm" style="width:100%" id="addWorkspaceBtn">+ New workspace</button>
        </div>
      `;
      pop.querySelectorAll('[data-ws-id]').forEach(btn => {
        btn.onclick = () => {
          state.activeWorkspaceId = btn.dataset.wsId;
          localStorage.setItem('atom_workspace_id', state.activeWorkspaceId);
          renderWorkspaceUI();
          pop.classList.remove('open');
          AtomUI.toast(`Switched to ${getActiveWorkspace().name}`);
        };
      });
      const addBtn = document.getElementById('addWorkspaceBtn');
      if (addBtn) {
        addBtn.onclick = () => {
          pop.classList.remove('open');
          AtomUI.openModal({
            title: 'Create workspace',
            confirmLabel: 'Create',
            bodyHtml: `
              <label class="field-label">Business name
                <input class="field-input" id="newWsName" placeholder="e.g. Acme Studio">
              </label>
              <label class="field-label">Website domain
                <input class="field-input" id="newWsDomain" placeholder="e.g. acmestudio.com">
              </label>
            `,
            onConfirm: () => {
              const name = document.getElementById('newWsName').value.trim();
              const domain = document.getElementById('newWsDomain').value.trim() || 'example.com';
              if (!name) { AtomUI.toast('Enter a business name'); return false; }
              const initials = name.split(/\s+/).map(p => p[0]).join('').slice(0, 2).toUpperCase();
              const id = 'org_' + Date.now();
              state.workspaces.push({ id, name, plan: 'Starter Plan', domain, initials });
              state.activeWorkspaceId = id;
              localStorage.setItem('atom_workspace_id', id);
              renderWorkspaceUI();
              AtomUI.toast(`Workspace "${name}" created`);
            }
          });
        };
      }
    }
  }

  /* ---- Notifications Panel ---- */
  function saveNotifications() {
    // Notification read state stays in memory; never cache tenant messages in local storage.
  }

  function renderNotifications() {
    const unread = state.notifications.filter(n => !n.read).length;
    const badge = document.getElementById('notifBadge');
    if (badge) {
      badge.textContent = unread;
      badge.style.display = unread > 0 ? 'inline-grid' : 'none';
    }
    const pop = document.getElementById('notifPopover');
    if (!pop || !pop.classList.contains('open')) return;

    pop.innerHTML = `
      <div class="popover-head">
        <span>Notifications (${unread} unread)</span>
        <button type="button" class="btn-link" id="markAllReadBtn">Mark all read</button>
      </div>
      <div class="popover-list">
        ${state.notifications.length === 0 ? '<div class="popover-empty">You are all caught up.</div>' : state.notifications.map(n => `
          <button type="button" class="popover-item ${n.read ? '' : 'unread'}" data-notif-id="${escapeHtml(n.id)}" data-notif-page="${escapeHtml(n.page)}">
            <span class="status-dot ${n.read ? '' : 'connected'}" style="background:${n.read ? 'var(--border-strong)' : 'var(--ink)'}"></span>
            <span class="popover-item-text">
              <strong>${escapeHtml(n.title)}</strong>
              <small>${escapeHtml(n.detail)} &middot; ${escapeHtml(n.time)}</small>
            </span>
          </button>
        `).join('')}
      </div>
    `;

    const markBtn = document.getElementById('markAllReadBtn');
    if (markBtn) {
      markBtn.onclick = (e) => {
        e.stopPropagation();
        state.notifications.forEach(n => { n.read = true; });
        saveNotifications();
        renderNotifications();
        AtomUI.toast('All notifications marked as read');
      };
    }

    pop.querySelectorAll('[data-notif-id]').forEach(btn => {
      btn.onclick = () => {
        const item = state.notifications.find(n => n.id === btn.dataset.notifId);
        if (item) item.read = true;
        saveNotifications();
        pop.classList.remove('open');
        renderNotifications();
        if (btn.dataset.notifPage && window.showPage) window.showPage(btn.dataset.notifPage);
      };
    });
  }

  function toggleNotifications(e) {
    if (e) e.stopPropagation();
    closeAllPopovers('notifPopover');
    const pop = document.getElementById('notifPopover');
    if (!pop) return;
    pop.classList.toggle('open');
    renderNotifications();
  }

  /* ---- Profile Menu ---- */
  function toggleProfileMenu(e) {
    if (e) e.stopPropagation();
    closeAllPopovers('profilePopover');
    const pop = document.getElementById('profilePopover');
    if (!pop) return;
    const isOpen = pop.classList.toggle('open');
    if (isOpen) {
      const ws = getActiveWorkspace();
      pop.innerHTML = `
        <div class="popover-head" style="flex-direction:column;align-items:flex-start;gap:2px">
          <strong style="font-size:var(--fs-md)">${escapeHtml(state.user.name)}</strong>
          <small style="color:var(--text-3);font-size:var(--fs-xs)">${escapeHtml(state.user.email)} &middot; ${escapeHtml(ws.name)}</small>
        </div>
        <div class="popover-list">
          <button type="button" class="popover-item" data-nav="settings"><span class="popover-item-text"><strong>Account &amp; Team Settings</strong></span></button>
          <button type="button" class="popover-item" data-nav="billing"><span class="popover-item-text"><strong>Billing &amp; Subscription</strong></span></button>
          <button type="button" class="popover-item" id="profileOnboardingBtn"><span class="popover-item-text"><strong>Run Onboarding Wizard</strong></span></button>
          <button type="button" class="popover-item" id="profileThemeBtn"><span class="popover-item-text"><strong>Toggle Dark / Light Mode</strong></span></button>
          <button type="button" class="popover-item" id="profileLogoutBtn"><span class="popover-item-text"><strong>Sign out</strong></span></button>
        </div>
      `;
      pop.querySelectorAll('[data-nav]').forEach(btn => {
        btn.onclick = () => {
          pop.classList.remove('open');
          if (window.showPage) window.showPage(btn.dataset.nav);
        };
      });
      const logout=byId('profileLogoutBtn');
      logout.onclick=async()=>{
        logout.disabled=true;
        try {
          await AtomAPI.request('/auth/logout',{method:'POST',body:'{}'});
          state.apiConnected=false;state.notifications=[];state.roles=[];
          // Reload to remove all previous tenant data and form state from the DOM.
          sessionStorage.setItem('atom_skip_demo','1');window.location.reload();
        } catch(error){AtomUI.toast(error.message);logout.disabled=false;}
      };
      const obBtn = document.getElementById('profileOnboardingBtn');
      if (obBtn) {
        obBtn.onclick = () => {
          pop.classList.remove('open');
          if (window.AtomOnboarding) window.AtomOnboarding.open();
        };
      }
      const themeBtn = document.getElementById('profileThemeBtn');
      if (themeBtn) {
        themeBtn.onclick = () => {
          if (window.toggleTheme) window.toggleTheme();
          pop.classList.remove('open');
        };
      }
    }
  }

  /* ---- Global Search ---- */
  function initSearch() {
    const input = document.getElementById('globalSearchInput');
    const results = document.getElementById('searchResults');
    if (!input || !results) return;

    function renderResults(query) {
      const q = query.trim().toLowerCase();
      if (!q) {
        results.classList.remove('open');
        results.innerHTML = '';
        return;
      }
      const matches = SEARCH_INDEX.filter(
        item => item.title.toLowerCase().includes(q) || item.sub.toLowerCase().includes(q) || item.type.toLowerCase().includes(q)
      ).slice(0, 8);

      results.innerHTML = matches.length
        ? matches.map(m => `
            <button type="button" class="popover-item" data-search-page="${m.page}">
              <span class="popover-item-text">
                <strong>${m.title}</strong>
                <small>${m.type} &middot; ${m.sub}</small>
              </span>
            </button>
          `).join('')
        : '<div class="popover-empty">No matching modules or pages.</div>';

      results.classList.add('open');
      results.querySelectorAll('[data-search-page]').forEach(btn => {
        btn.onclick = () => {
          results.classList.remove('open');
          input.value = '';
          if (window.showPage) window.showPage(btn.dataset.searchPage);
        };
      });
    }

    input.addEventListener('input', () => renderResults(input.value));
    input.addEventListener('focus', () => { if (input.value.trim()) renderResults(input.value); });
    input.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        results.classList.remove('open');
        input.blur();
      } else if (e.key === 'Enter') {
        const first = results.querySelector('[data-search-page]');
        if (first) first.click();
      }
    });

    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        input.focus();
        input.select();
      }
    });
  }

  function closeAllPopovers(exceptId) {
    ['notifPopover', 'profilePopover', 'workspacePopover', 'searchResults'].forEach(id => {
      if (id !== exceptId) {
        const el = document.getElementById(id);
        if (el) el.classList.remove('open');
      }
    });
  }

  /* ---- Theme Persistence ---- */
  function initTheme() {
    const saved = localStorage.getItem('atom_theme');
    if (saved === 'dark' || saved === 'light') {
      document.documentElement.dataset.theme = saved;
    }
  }

  window.AtomState = state;
  window.AtomAPI = AtomAPI;
  window.AtomUI = AtomUI;
  window.toggleNotifications = toggleNotifications;
  window.toggleProfileMenu = toggleProfileMenu;
  window.toggleWorkspaceMenu = toggleWorkspaceMenu;

  document.addEventListener('click', () => closeAllPopovers(null));
  document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initSearch();
    initSignin();
    const skipDemo=sessionStorage.getItem('atom_skip_demo')==='1';
    sessionStorage.removeItem('atom_skip_demo');
    AtomAPI.init({skipDemo});
  });
})();
