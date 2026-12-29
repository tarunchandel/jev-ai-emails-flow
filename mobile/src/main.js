import dataset from './dataset.json';

/* =========================================================================
   MINIMAL MONOCHROME SVG ICONS (Lucide style)
   ========================================================================= */
const ICONS = {
  bolt: '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z"/>',
  inbox: '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  fileText: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/>',
  layers: '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/>',
  barChart: '<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>',
  search: '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
  back: '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
  sun: '<circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/>',
  moon: '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
  refresh: '<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>',
  lock: '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  unlock: '<rect x="3" y="11" width="18" height="11" rx="2" ry="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>',
  chevronRight: '<polyline points="9 18 15 12 9 6"/>',
  arrowDown: '<line x1="12" y1="5" x2="12" y2="19"/><polyline points="19 12 12 19 5 12"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
};

function icon(name, cls = 'icon') {
  return `<svg class="${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ''}</svg>`;
}

/* =========================================================================
   THEME (DEFAULT: LIGHT)
   ========================================================================= */
const THEME_KEY = 'jev-ai-theme-v2';

function getStoredTheme() {
  try {
    return localStorage.getItem(THEME_KEY) || 'light';
  } catch {
    return 'light';
  }
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', theme === 'dark' ? '#0E0E10' : '#F8F9FA');
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // ignore storage errors
  }
  state.theme = theme;
}

const DEMO_REF_DATE = new Date('2027-01-15T12:00:00Z');

const CONFIGURED_VAULTS = [
  { key: 'vault:bny-mellon-master', provider: 'Azure Key Vault', rotated: '2027-01-02' },
  { key: 'vault:euroclear-master', provider: 'Azure Key Vault', rotated: '2027-01-05' },
  { key: 'vault:jpmorgan-master', provider: 'HashiCorp Vault', rotated: '2027-01-04' },
  { key: 'vault:dtcc-master', provider: 'HashiCorp Vault', rotated: '2027-01-03' },
];

/* =========================================================================
   STATE
   ========================================================================= */
let state = {
  items: dataset,
  selectedId: dataset[0]?.id || null,
  selectedEventIdx: 0,
  activeTab: 'queue', // 'queue' | 'detail' | 'pipeline' | 'reports'
  detailSubTab: 'draft', // 'draft' | 'decisions' | 'audit'
  filter: 'ALL', // 'ALL' | 'HIGH_URGENCY' | 'ENCRYPTED' | 'MULTI_EVENT' | 'HITL' | 'CREDENTIALS'
  searchQuery: '',
  selectedElectionOption: 0,
  theme: getStoredTheme(),
};

document.documentElement.setAttribute('data-theme', state.theme);

/* =========================================================================
   HELPERS
   ========================================================================= */
function showToast(msg) {
  let container = document.querySelector('.toast-container');
  if (!container) {
    container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
  const el = document.createElement('div');
  el.className = 'toast';
  el.innerHTML = `${icon('check', 'icon icon-sm')}<span>${msg}</span>`;
  container.appendChild(el);
  setTimeout(() => el.remove(), 2600);
}

function escapeHtml(str) {
  return String(str || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function getSelectedItem() {
  return state.items.find((i) => i.id === state.selectedId) || state.items[0];
}

function getActiveEvent(item) {
  if (!item?.events || item.events.length === 0) return null;
  const idx = Math.min(state.selectedEventIdx, item.events.length - 1);
  return item.events[idx];
}

function formatDateLabel(dateStr) {
  if (!dateStr) return '15 Jan';
  const d = new Date(dateStr);
  if (Number.isNaN(d.getTime())) return '15 Jan';
  const diffDays = Math.round((DEMO_REF_DATE - d) / (1000 * 60 * 60 * 24));
  if (diffDays === 0) return 'Jan 15';
  if (diffDays > 0 && diffDays <= 7) return `Jan ${15 - diffDays}`;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function getSenderDomain(sender) {
  if (!sender) return 'unknown';
  return sender.includes('@') ? sender.split('@')[1].replace(/[>\s]/g, '') : sender;
}

function formatEventLabel(evType) {
  const map = {
    Cash_Dividend: 'Cash Dividend',
    Stock_Dividend: 'Stock / Scrip',
    Merger_Acquisition: 'M&A / Tender',
    Ticker_Change: 'Split / Change',
    Spam_Or_Irrelevant: 'Non-CA',
  };
  return map[evType] || evType;
}

function urgencyChip(score) {
  const tone = score >= 8 ? 'danger' : score >= 5 ? 'warn' : '';
  return `<span class="chip ${tone}"><span class="dot"></span>U${score}/10</span>`;
}

function pwdChip(item) {
  const res = item.password_resolutions && item.password_resolutions[0];
  if (item.is_credential_only) {
    return `<span class="chip accent">${icon('shield', 'icon icon-sm')}Credential · Redacted</span>`;
  }
  if (!res) return '';
  if (res.status === 'UNLOCKED') {
    const src = res.source === 'VAULT' ? 'Vault' : 'Email';
    return `<span class="chip ok">${icon('unlock', 'icon icon-sm')}Unlocked · ${src}</span>`;
  }
  return `<span class="chip warn">${icon('lock', 'icon icon-sm')}Pending Password</span>`;
}

function countByFilter(key) {
  if (key === 'ALL') return state.items.filter((i) => !i.is_credential_only).length;
  if (key === 'HIGH_URGENCY') return state.items.filter((i) => !i.is_credential_only && i.decision.urgency_score >= 8).length;
  if (key === 'ENCRYPTED') return state.items.filter((i) => i.has_encrypted_attachment).length;
  if (key === 'MULTI_EVENT') return state.items.filter((i) => i.is_multi_event).length;
  if (key === 'HITL') return state.items.filter((i) => ['HUMAN_IN_THE_LOOP', 'PENDING_PASSWORD'].includes(i.routing.route)).length;
  if (key === 'CREDENTIALS') return state.items.filter((i) => i.is_credential_only).length;
  return 0;
}

/* =========================================================================
   RENDER SHELL
   ========================================================================= */
function render() {
  const app = document.getElementById('app');
  if (!app) return;
  const current = getSelectedItem();

  let list = [...state.items].sort((a, b) => {
    if (a.is_credential_only !== b.is_credential_only) return a.is_credential_only ? 1 : -1;
    return b.decision.urgency_score - a.decision.urgency_score;
  });

  if (state.searchQuery.trim()) {
    const q = state.searchQuery.toLowerCase();
    list = list.filter((i) => i.subject.toLowerCase().includes(q) || i.sender.toLowerCase().includes(q) || i.body.toLowerCase().includes(q));
  }

  const filtered = list.filter((i) => {
    if (state.filter === 'ALL') return !i.is_credential_only;
    if (state.filter === 'HIGH_URGENCY') return !i.is_credential_only && i.decision.urgency_score >= 8;
    if (state.filter === 'ENCRYPTED') return i.has_encrypted_attachment;
    if (state.filter === 'MULTI_EVENT') return i.is_multi_event;
    if (state.filter === 'HITL') return ['HUMAN_IN_THE_LOOP', 'PENDING_PASSWORD'].includes(i.routing.route);
    if (state.filter === 'CREDENTIALS') return i.is_credential_only;
    return true;
  });

  const headerTitle =
    state.activeTab === 'detail'
      ? 'Inspection'
      : state.activeTab === 'pipeline'
      ? 'Architecture Flow'
      : state.activeTab === 'reports'
      ? 'Analytics'
      : 'Corporate Actions <span>/ Jev AI</span>';

  app.innerHTML = `
    <header class="app-header">
      <div class="brand-row">
        ${
          state.activeTab === 'detail'
            ? `<button id="back-btn" class="icon-btn" aria-label="Back">${icon('back')}</button>`
            : `<span class="brand-mark">${icon('bolt', 'icon icon-sm')}</span>`
        }
        <h1 class="brand-title">${headerTitle}</h1>
      </div>
      <div class="header-actions">
        <button id="theme-btn" class="icon-btn" aria-label="Toggle theme">
          ${icon(state.theme === 'dark' ? 'sun' : 'moon')}
        </button>
        <button id="refresh-btn" class="icon-btn" aria-label="Refresh">
          ${icon('refresh')}
        </button>
      </div>
    </header>

    <main>
      ${
        state.activeTab === 'queue'
          ? renderQueueTab(filtered)
          : state.activeTab === 'detail'
          ? renderDetailTab(current)
          : state.activeTab === 'pipeline'
          ? renderPipelineTab(current)
          : renderReportsTab()
      }
    </main>

    <nav class="bottom-nav" role="tablist">
      <button class="nav-btn ${state.activeTab === 'queue' ? 'active' : ''}" data-tab="queue">
        ${icon('inbox')}<span>Queue</span>
      </button>
      <button class="nav-btn ${state.activeTab === 'detail' ? 'active' : ''}" data-tab="detail">
        ${icon('fileText')}<span>Inspect</span>
      </button>
      <button class="nav-btn ${state.activeTab === 'pipeline' ? 'active' : ''}" data-tab="pipeline">
        ${icon('layers')}<span>Pipeline</span>
      </button>
      <button class="nav-btn ${state.activeTab === 'reports' ? 'active' : ''}" data-tab="reports">
        ${icon('barChart')}<span>Reports</span>
      </button>
    </nav>
  `;

  bindEvents();
}

/* =========================================================================
   TAB 1: QUEUE
   ========================================================================= */
function renderQueueTab(items) {
  return `
    <div class="status-strip">
      <span class="chip ok"><span class="dot"></span>Vault · 4 keys</span>
      <span class="chip"><span class="dot"></span>Ref · 15 Jan 2027</span>
      <span class="chip"><span class="dot"></span>Jev · System One</span>
    </div>

    <div class="search-row">
      <div class="search-wrap">
        ${icon('search', 'icon icon-sm')}
        <input id="queue-search" class="search-input" type="text" placeholder="Search notices, issuers, ISIN..." value="${escapeHtml(state.searchQuery)}" />
      </div>
    </div>

    <div class="filter-bar">
      ${[
        ['ALL', 'All'],
        ['HIGH_URGENCY', 'Urgent'],
        ['ENCRYPTED', 'Encrypted'],
        ['MULTI_EVENT', 'Multi-Event'],
        ['HITL', 'HITL / Hold'],
        ['CREDENTIALS', 'Credentials'],
      ]
        .map(
          ([k, label]) =>
            `<button class="filter-pill ${state.filter === k ? 'active' : ''}" data-filter="${k}">${label} (${countByFilter(k)})</button>`
        )
        .join('')}
    </div>

    <div class="card-list">
      ${
        items.length === 0
          ? `<div class="empty-state">No notices match this filter.</div>`
          : items
              .map((item, idx) => {
                const selected = item.id === state.selectedId;
                const routeLabel =
                  item.routing.route === 'GEMINI_CLIENT_NOTICE'
                    ? 'Client Notice'
                    : item.routing.route === 'PENDING_PASSWORD'
                    ? 'Pending Password'
                    : item.routing.route === 'CREDENTIAL_ONLY'
                    ? 'Indexed Secret'
                    : 'HITL Review';
                return `
                  <div class="card ${selected ? 'selected' : ''}" data-id="${escapeHtml(item.id)}">
                    <div class="card-header">
                      <div class="card-title-wrap">
                        <div class="card-title">
                          <span class="card-rank">${String(idx + 1).padStart(2, '0')}</span>${escapeHtml(item.subject)}
                        </div>
                        <div class="card-meta">${formatDateLabel(item.date)} · ${escapeHtml(getSenderDomain(item.sender))}</div>
                      </div>
                      ${item.is_credential_only ? '' : urgencyChip(item.decision.urgency_score)}
                    </div>
                    <div class="card-tags">
                      ${pwdChip(item)}
                      ${item.is_multi_event ? `<span class="chip accent">${icon('layers', 'icon icon-sm')}${item.event_count} Events</span>` : ''}
                      ${item.ocr_applied ? `<span class="chip">OCR</span>` : ''}
                      ${!item.is_credential_only ? `<span class="chip">${escapeHtml(formatEventLabel(item.decision.event_type))}</span>` : ''}
                    </div>
                    <div class="card-footer">
                      <span class="mono">${escapeHtml(routeLabel)}</span>
                      <span class="card-action">Inspect ${icon('chevronRight', 'icon icon-sm')}</span>
                    </div>
                  </div>
                `;
              })
              .join('')
      }
    </div>
  `;
}

/* =========================================================================
   TAB 2: INSPECTION DETAIL
   ========================================================================= */
function renderDetailTab(item) {
  if (!item) return `<div class="empty-state">Select a message from the Queue tab.</div>`;
  const activeEv = getActiveEvent(item);
  const decision = activeEv ? activeEv.core_decision : item.decision;
  const route = activeEv ? activeEv.route : item.routing.route;
  const clientNotice = activeEv ? activeEv.client_notice : item.routing.client_notice;
  const hitlItem = activeEv ? activeEv.hitl_item : item.routing.hitl_item;
  const pwdRes = item.password_resolutions || [];

  return `
    <div class="section-card">
      <div class="eyebrow">${escapeHtml(item.id)}</div>
      <h2 class="detail-heading">${escapeHtml(item.subject)}</h2>
      <div class="detail-sub">${escapeHtml(item.sender)} · ${formatDateLabel(item.date)}</div>

      <div class="kv-grid">
        <div>
          <div class="kv-label">Route</div>
          <div class="kv-val">${route === 'GEMINI_CLIENT_NOTICE' ? 'Client Notice' : route === 'PENDING_PASSWORD' ? 'Pending Pwd' : route === 'CREDENTIAL_ONLY' ? 'Indexed' : 'HITL'}</div>
        </div>
        <div>
          <div class="kv-label">Urgency</div>
          <div class="kv-val mono">${decision.urgency_score} / 10</div>
        </div>
        <div>
          <div class="kv-label">Events</div>
          <div class="kv-val mono">${item.is_credential_only ? '0' : item.event_count}</div>
        </div>
      </div>
    </div>

    ${
      pwdRes.length > 0
        ? `
      <div class="section-card">
        <div class="eyebrow">Stage 2 · Security &amp; Password Resolution</div>
        ${pwdRes
          .map(
            (pr) => `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;">
            <span class="mono" style="font-size:12px;font-weight:500;">${escapeHtml(pr.attachment_filename)}</span>
            <span class="chip ${pr.status === 'UNLOCKED' ? 'ok' : 'warn'}">${escapeHtml(pr.status)} · ${escapeHtml(pr.source)}</span>
          </div>
          <div class="detail-sub mono">Ref: ${escapeHtml(pr.source_ref || 'none')} · Secret: ${escapeHtml(pr.masked_secret_preview || 'missing')}</div>
          <div class="detail-sub" style="margin-top:4px;">${escapeHtml(pr.reasoning)}</div>
        `
          )
          .join('')}
      </div>`
        : ''
    }

    ${
      item.is_multi_event && item.events
        ? `
      <div class="eyebrow" style="margin: 4px 0 6px 2px;">Isolated Events (${item.event_count})</div>
      <div class="event-switcher">
        ${item.events
          .map((ev, idx) => {
            const shortEv =
              ev.core_decision.event_type === 'Merger_Acquisition'
                ? 'Tender'
                : ev.core_decision.event_type === 'Cash_Dividend'
                ? 'Cash Div'
                : ev.core_decision.event_type === 'Stock_Dividend'
                ? 'Scrip'
                : 'Event';
            return `<button class="filter-pill ${state.selectedEventIdx === idx ? 'active' : ''}" data-evidx="${idx}">
                ${ev.segment.event_index}/${ev.segment.total_events} · ${shortEv} (U${ev.core_decision.urgency_score})
              </button>`;
          })
          .join('')}
      </div>`
        : ''
    }

    <div class="seg-tabs">
      <button class="seg-btn ${state.detailSubTab === 'draft' ? 'active' : ''}" data-subtab="draft">Action</button>
      <button class="seg-btn ${state.detailSubTab === 'decisions' ? 'active' : ''}" data-subtab="decisions">Jev Decisions</button>
      <button class="seg-btn ${state.detailSubTab === 'audit' ? 'active' : ''}" data-subtab="audit">Audit Trail</button>
    </div>

    ${
      state.detailSubTab === 'draft'
        ? renderActionPanel(item, clientNotice, hitlItem, route)
        : state.detailSubTab === 'decisions'
        ? renderDecisionsPanel(decision, item.gate)
        : renderAuditPanel(item)
    }
  `;
}

function renderActionPanel(item, notice, hitl, route) {
  if (route === 'CREDENTIAL_ONLY') {
    return `
      <div class="section-card">
        <div class="eyebrow">Credential Index</div>
        <div class="detail-heading">Companion Password Stored (Redacted)</div>
        <p class="detail-sub" style="line-height:1.5;margin-top:4px;">
          This email carries a passcode for a separately transmitted encrypted document.
          Its secret value is redacted from Jev AI prompts, Gemini OCR, logs, and this UI.
        </p>
        <div class="pre-box" style="margin-top:10px;">${escapeHtml(item.body)}</div>
      </div>
    `;
  }
  if (notice) {
    return `
      <div class="section-card">
        <div class="eyebrow">Stage 6 · Draft Client Notice</div>
        <div class="detail-heading" style="font-size:14px;">${escapeHtml(notice.subject)}</div>
        <div class="detail-sub mono" style="margin-bottom:10px;">Cutoff: ${escapeHtml(notice.deadline)}</div>
        ${(notice.election_options || [])
          .map(
            (opt, i) => `
          <label class="radio-item">
            <input type="radio" name="election-choice" value="${i}" ${state.selectedElectionOption === i ? 'checked' : ''} />
            <span>${escapeHtml(opt)}</span>
          </label>`
          )
          .join('')}
        <button class="btn-primary" id="submit-election-btn">Record Election Instruction</button>
      </div>
    `;
  }
  if (hitl) {
    const tone = hitl.risk_level === 'CRITICAL' ? 'danger' : 'warn';
    return `
      <div class="section-card">
        <div class="eyebrow">Stage 6 · Exception / Review</div>
        <span class="chip ${tone}" style="margin-bottom:8px;"><span class="dot"></span>${escapeHtml(hitl.risk_level)} · ${escapeHtml(hitl.queue_id)}</span>
        <div class="detail-heading" style="font-size:14px;">${escapeHtml(hitl.reason)}</div>
        <p class="detail-sub" style="margin-top:6px;line-height:1.5;">${escapeHtml(hitl.clarification_needed)}</p>
        <p class="detail-sub" style="margin-top:6px;color:var(--text);"><strong>Next:</strong> ${escapeHtml(hitl.suggested_action)}</p>
        <button class="btn-primary" id="submit-election-btn">Acknowledge &amp; Assign</button>
      </div>
    `;
  }
  return `<div class="section-card"><div class="detail-sub">No election action required.</div></div>`;
}

function renderDecisionsPanel(dec, gate) {
  const evProbs = dec.event_type_probabilities || {};
  const labels = [
    ['Merger_Acquisition', 'M&A / Tender Offer'],
    ['Cash_Dividend', 'Cash Dividend'],
    ['Stock_Dividend', 'Stock / Scrip Dividend'],
    ['Ticker_Change', 'Split / Ticker Change'],
    ['Spam_Or_Irrelevant', 'Spam / Irrelevant'],
  ];
  return `
    <div class="section-card">
      <div class="eyebrow">Choice · event_type</div>
      <div class="detail-heading" style="font-size:14px;margin-bottom:8px;">${escapeHtml(dec.event_type)} <span class="mono" style="font-weight:400;color:var(--text-muted);">(${(dec.event_type_confidence * 100).toFixed(1)}%)</span></div>
      ${labels
        .map(([k, lbl]) => {
          const pct = ((evProbs[k] ?? 0) * 100).toFixed(1);
          const sel = k === dec.event_type;
          return `<div class="option-row ${sel ? 'selected' : ''}"><span class="option-name">${lbl}</span><span class="option-val">${pct}%</span></div>`;
        })
        .join('')}
    </div>

    <div class="section-card">
      <div class="eyebrow">Noul · is_actionable</div>
      <div class="metric-row">
        <span class="metric-big">${Math.round(dec.is_actionable_probability * 100)}%</span>
        <span class="chip ${dec.is_actionable ? 'ok' : ''}"><span class="dot"></span>${dec.is_actionable ? 'Actionable' : 'Informational'}</span>
      </div>
      <div class="progress-track"><div class="progress-fill ${dec.is_actionable ? 'ok' : ''}" style="width:${Math.round(dec.is_actionable_probability * 100)}%"></div></div>
      <div class="detail-sub mono" style="margin-top:8px;">Stage 1 OCR prob: ${(gate.ocr_probability * 100).toFixed(0)}% · Multi-event prob: ${((gate.multiple_events_probability || 0) * 100).toFixed(0)}%</div>
    </div>

    <div class="section-card">
      <div class="eyebrow">Score · urgency (1–10)</div>
      <div class="rubric-row">
        ${[1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
          .map((n) => `<div class="rubric-cell ${n === dec.urgency_score ? 'active ' + (n >= 8 ? 'high' : '') : ''}">${n}</div>`)
          .join('')}
      </div>
      <div class="detail-sub">Level ${dec.urgency_score}/10 — ${dec.urgency_score >= 8 ? 'Critical cutoff within 48h' : dec.urgency_score >= 5 ? 'Standard action window (5–10 days)' : 'Routine processing (>10 days)'}</div>
    </div>
  `;
}

function renderAuditPanel(item) {
  const steps = item.audit_trail || [];
  return `
    <div class="section-card">
      <div class="eyebrow">6-Stage Execution Log</div>
      ${steps
        .map(
          (s) => `
        <div class="table-row" style="flex-direction:column;align-items:flex-start;gap:3px;">
          <div style="display:flex;width:100%;justify-content:space-between;gap:8px;">
            <strong style="color:var(--text);font-size:12px;">${escapeHtml(s.stage)}</strong>
            <span class="mono" style="font-size:11px;color:var(--text-muted);">${s.latency_ms} ms</span>
          </div>
          <div style="font-size:11px;color:var(--text-secondary);">${escapeHtml(s.selected_option)} — ${escapeHtml(s.action_taken)}</div>
        </div>`
        )
        .join('')}
      <div class="detail-sub mono" style="margin-top:8px;">End-to-end: ${item.total_latency_ms} ms</div>
    </div>
    <div class="section-card">
      <div class="eyebrow">Normalized Envelope (Redacted)</div>
      <div class="pre-box">${escapeHtml(item.normalized_preview || item.body)}</div>
    </div>
  `;
}

/* =========================================================================
   TAB 3: 6-STAGE ARCHITECTURE FLOW
   ========================================================================= */
function renderPipelineTab(item) {
  const pwd = item?.password_resolutions?.[0];
  return `
    <div class="section-card" style="margin-bottom:12px;">
      <div class="eyebrow">Architecture Overview</div>
      <div class="detail-heading">6-Stage Corporate Actions Pipeline</div>
      <div class="detail-sub" style="word-break:break-word;">Trace for: <strong>${escapeHtml(item?.subject || '—')}</strong></div>
    </div>

    <div class="stage-card active">
      <div class="stage-head">
        <span class="stage-title">1. Ingestion &amp; Triage Gate</span>
        <span class="chip">Jev Fan-Out</span>
      </div>
      <p class="stage-desc">Single parallel call evaluates OCR need, multi-event digest flag, password delivery email, and external password cues.</p>
      <div class="stage-meta">OCR ${(item.gate.ocr_probability * 100).toFixed(0)}% · Multi ${((item.gate.multiple_events_probability || 0) * 100).toFixed(0)}% · PwdEmail ${item.gate.is_password_delivery_email ? 'Yes' : 'No'}</div>
    </div>

    <div class="stage-connector">${icon('arrowDown', 'icon icon-sm')}</div>

    <div class="stage-card ${item.has_encrypted_attachment ? 'active' : ''}">
      <div class="stage-head">
        <span class="stage-title">2. Password Resolution &amp; Decrypt</span>
        <span class="chip ${pwd ? (pwd.status === 'UNLOCKED' ? 'ok' : 'warn') : ''}">${pwd ? pwd.status : 'Plain'}</span>
      </div>
      <p class="stage-desc">Detects encrypted PDF/ZIP files before OCR. Secrets are redacted from AI prompts, logs, and UI previews.</p>
      <div class="branch-row">
        <div class="branch-box"><strong>2a. Companion Email</strong>Code filter + Jev Choice matcher over redacted candidates</div>
        <div class="branch-box"><strong>2b. Secret Vault</strong>Pre-configured custodian master keys (Azure / HashiCorp)</div>
      </div>
      <div class="stage-meta" style="margin-top:8px;">${pwd ? `${pwd.source} · ${pwd.source_ref || 'none'} · ••••••••` : item.is_credential_only ? 'Indexed companion credential (redacted)' : 'No encrypted attachment detected'}</div>
    </div>

    <div class="stage-connector">${icon('arrowDown', 'icon icon-sm')}</div>

    <div class="stage-card">
      <div class="stage-head">
        <span class="stage-title">3. Conditional Gemini OCR</span>
        <span class="chip">${item.ocr_applied ? 'OCR Applied' : 'Raw Envelope'}</span>
      </div>
      <p class="stage-desc">Flattens unlocked PDFs/images into normalized text only when Stage 1 signals missing inline terms.</p>
      <div class="stage-meta">${item.ocr_applied ? 'Gemini Vision OCR flattened unlocked document' : 'Bypassed OCR; used redacted body text'}</div>
    </div>

    <div class="stage-connector">${icon('arrowDown', 'icon icon-sm')}</div>

    <div class="stage-card ${item.is_multi_event ? 'active' : ''}">
      <div class="stage-head">
        <span class="stage-title">4. Multi-Event Segmentation</span>
        <span class="chip ${item.is_multi_event ? 'accent' : ''}">${item.is_credential_only ? '0' : item.event_count} Event(s)</span>
      </div>
      <p class="stage-desc">Splits consolidated digests into isolated event segments so each corporate action gets its own decision and priority.</p>
      <div class="stage-meta">${item.is_multi_event ? `Isolated ${item.event_count} events from single bulletin` : 'Single event passed directly'}</div>
    </div>

    <div class="stage-connector">${icon('arrowDown', 'icon icon-sm')}</div>

    <div class="stage-card">
      <div class="stage-head">
        <span class="stage-title">5. Per-Event Jev Core Decision</span>
        <span class="chip">Choice / Noul / Score</span>
      </div>
      <p class="stage-desc">Evaluates event type, actionability probability, and 1–10 urgency score independently per segment.</p>
      <div class="stage-meta">${escapeHtml(item.decision.event_type)} · Actionable ${item.decision.is_actionable ? 'Yes' : 'No'} · Urgency ${item.decision.urgency_score}/10</div>
    </div>

    <div class="stage-connector">${icon('arrowDown', 'icon icon-sm')}</div>

    <div class="stage-card">
      <div class="stage-head">
        <span class="stage-title">6. Router &amp; Urgency Queue</span>
        <span class="chip ${item.routing.route === 'GEMINI_CLIENT_NOTICE' ? 'ok' : 'warn'}">${item.routing.route}</span>
      </div>
      <p class="stage-desc">Ranks each event 10 → 1. Drafts client notices automatically or routes exceptions/missing passwords to HITL.</p>
      <div class="stage-meta">Destination: ${escapeHtml(item.routing.route)}</div>
    </div>

    <div class="section-card" style="margin-top:12px;">
      <div class="eyebrow">Configured Secret Vaults (Metadata Only)</div>
      ${CONFIGURED_VAULTS.map(
        (v) => `
        <div class="vault-item">
          <div>
            <div class="vault-key">${v.key}</div>
            <div class="vault-sub">${v.provider} · Rotated ${v.rotated}</div>
          </div>
          <span class="chip ok">Configured</span>
        </div>`
      ).join('')}
    </div>
  `;
}

/* =========================================================================
   TAB 4: REPORTS
   ========================================================================= */
function renderReportsTab() {
  const nonCred = state.items.filter((i) => !i.is_credential_only);
  const totalEvents = nonCred.reduce((s, i) => s + (i.event_count || 1), 0);
  const encrypted = state.items.filter((i) => i.has_encrypted_attachment).length;
  const unlocked = state.items.filter((i) => i.password_resolutions?.some((p) => p.status === 'UNLOCKED')).length;
  const pendingPwd = state.items.filter((i) => i.routing.route === 'PENDING_PASSWORD').length;
  const multi = state.items.filter((i) => i.is_multi_event).length;
  const actionable = nonCred.filter((i) => i.decision.is_actionable).length;
  const avgMs = (state.items.reduce((s, i) => s + (i.total_latency_ms || 0), 0) / state.items.length).toFixed(1);

  return `
    <div class="section-card">
      <div class="eyebrow">Batch Summary · Ref 15 Jan 2027</div>
      <div class="stat-grid">
        <div class="stat-tile"><div class="stat-num">${nonCred.length}</div><div class="stat-lbl">Actionable / Info Emails</div></div>
        <div class="stat-tile"><div class="stat-num">${totalEvents}</div><div class="stat-lbl">Isolated Events Ranked</div></div>
        <div class="stat-tile"><div class="stat-num">${unlocked}/${encrypted}</div><div class="stat-lbl">Encrypted Unlocked</div></div>
        <div class="stat-tile"><div class="stat-num">${multi}</div><div class="stat-lbl">Multi-Event Digests</div></div>
      </div>
    </div>

    <div class="section-card">
      <div class="eyebrow">Security &amp; SLA Metrics</div>
      <div class="table-row"><span>Actionable emails</span><strong class="mono">${actionable}</strong></div>
      <div class="table-row"><span>Pending password HITL holds</span><strong class="mono">${pendingPwd}</strong></div>
      <div class="table-row"><span>Redacted credential emails</span><strong class="mono">${state.items.length - nonCred.length}</strong></div>
      <div class="table-row"><span>Plaintext secrets exposed</span><strong class="mono" style="color:var(--ok);">0</strong></div>
      <div class="table-row"><span>Average end-to-end latency</span><strong class="mono">${avgMs} ms</strong></div>
    </div>
  `;
}

/* =========================================================================
   EVENT BINDINGS
   ========================================================================= */
function bindEvents() {
  document.getElementById('theme-btn')?.addEventListener('click', () => {
    applyTheme(state.theme === 'dark' ? 'light' : 'dark');
    render();
  });

  document.getElementById('refresh-btn')?.addEventListener('click', () => {
    showToast('Queue synced (15 Jan 2027)');
    render();
  });

  document.getElementById('back-btn')?.addEventListener('click', () => {
    state.activeTab = 'queue';
    render();
  });

  document.querySelectorAll('.nav-btn').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      state.activeTab = e.currentTarget.getAttribute('data-tab');
      render();
      document.querySelector('main')?.scrollTo(0, 0);
    });
  });

  document.querySelectorAll('.filter-pill[data-filter]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      state.filter = e.currentTarget.getAttribute('data-filter');
      render();
    });
  });

  document.querySelectorAll('.card[data-id]').forEach((card) => {
    card.addEventListener('click', (e) => {
      state.selectedId = e.currentTarget.getAttribute('data-id');
      state.selectedEventIdx = 0;
      state.detailSubTab = 'draft';
      state.activeTab = 'detail';
      render();
      document.querySelector('main')?.scrollTo(0, 0);
    });
  });

  document.querySelectorAll('[data-evidx]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      state.selectedEventIdx = parseInt(e.currentTarget.getAttribute('data-evidx'), 10);
      render();
    });
  });

  document.querySelectorAll('.seg-btn[data-subtab]').forEach((btn) => {
    btn.addEventListener('click', (e) => {
      state.detailSubTab = e.currentTarget.getAttribute('data-subtab');
      render();
    });
  });

  document.querySelectorAll('input[name="election-choice"]').forEach((r) => {
    r.addEventListener('change', (e) => {
      state.selectedElectionOption = parseInt(e.target.value, 10);
    });
  });

  document.getElementById('submit-election-btn')?.addEventListener('click', (e) => {
    const btn = e.currentTarget;
    btn.textContent = 'Recorded';
    btn.classList.add('success');
    btn.disabled = true;
    showToast('Action recorded for operations desk');
  });

  const searchInput = document.getElementById('queue-search');
  if (searchInput) {
    let t = null;
    searchInput.addEventListener('input', (e) => {
      const val = e.target.value;
      const pos = e.target.selectionStart;
      if (t) clearTimeout(t);
      t = setTimeout(() => {
        state.searchQuery = val;
        render();
        const updated = document.getElementById('queue-search');
        if (updated) {
          updated.focus();
          updated.setSelectionRange(pos, pos);
        }
      }, 140);
    });
  }
}

render();
