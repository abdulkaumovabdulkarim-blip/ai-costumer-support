/* Verity Workspace (/demo) Client */

const state = {
  view: "overview",
  convFilter: "all",
  escFilter: "all",
  selectedConvId: null,
  simConversationId: null,
  storeName: "Acme Sneakers",
  storeCurrency: "USD",
  products: [],
  faqs: [],
};

const VIEW_META = {
  overview: ["Overview", "Verified AI resolution rate, guardrail rules, and active conversations."],
  inbox: ["Unified Inbox", "Inspect customer threads, grounded SKUs, and send manager replies."],
  escalations: ["Escalations Queue", "Review unmatched questions, refunds, and human handoffs."],
  catalog: ["Catalog", "Manage live prices and stock counts read directly by the AI engine."],
  faq: ["FAQ Policies", "Maintain verified store policies used to ground AI answers."],
};

/* ---------- Helpers ---------- */
function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatPrice(price, currency = state.storeCurrency || "USD") {
  const num = Number(price || 0).toFixed(2);
  const symbols = { USD: "$", EUR: "€", GBP: "£", RUB: "₽" };
  return symbols[currency.toUpperCase()] ? `${symbols[currency.toUpperCase()]}${num}` : `${num} ${currency}`;
}

function stockIndicator(status, qty) {
  if (status === "out_of_stock" || qty === 0) {
    return `<span class="tag-signal err">Out of stock</span>`;
  }
  if (status === "low_stock" || qty <= 5) {
    return `<span class="status-inline"><span class="status-dot low_stock"></span>Low · <span class="mono">${qty}</span></span>`;
  }
  return `<span class="status-inline"><span class="status-dot in_stock"></span>In stock · <span class="mono">${qty}</span></span>`;
}

function renderBoldMarkdown(text) {
  return esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

async function api(path, options = {}) {
  const resp = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (resp.status === 204) return null;
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const msg = data?.error?.message || data?.detail || `Request failed (${resp.status})`;
    throw new Error(msg);
  }
  return data;
}

/* ---------- Theme ---------- */
function initTheme() {
  const saved = localStorage.getItem("verity_theme_v3") || "light";
  document.documentElement.setAttribute("data-theme", saved);
  document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("verity_theme_v3", next);
  });
}

/* ---------- Navigation ---------- */
function closeMobileSidebar() {
  document.getElementById("sidebar").classList.remove("open");
  document.getElementById("sidebar-backdrop").classList.remove("open");
}

function switchView(view) {
  state.view = view;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${view}`);
  });
  const [title, subtitle] = VIEW_META[view] || VIEW_META.overview;
  document.getElementById("page-title").textContent = title;
  document.getElementById("page-subtitle").textContent = subtitle;
  closeMobileSidebar();

  if (view === "overview") loadOverview();
  if (view === "inbox") loadConversations();
  if (view === "escalations") loadEscalations();
  if (view === "catalog") loadProducts();
  if (view === "faq") loadFaqs();
}

/* ---------- Store & Health ---------- */
async function loadStoreAndHealth() {
  try {
    const [health, store] = await Promise.all([api("/api/health"), api("/api/store")]);
    state.storeName = store.name || health.store_name || "Acme Sneakers";
    state.storeCurrency = store.currency || "USD";

    document.getElementById("sidebar-store-name").textContent = state.storeName;
    document.getElementById("sidebar-store-industry").textContent = store.industry || "E-Commerce";
    document.getElementById("drawer-store-name").textContent = state.storeName;

    const llmText = health.demo_mode
      ? "MOCK · GROUNDED"
      : `${health.llm_provider.toUpperCase()} · LIVE`;
    document.getElementById("llm-status-text").textContent = llmText;

    const tgDot = document.getElementById("tg-status-dot");
    const tgText = document.getElementById("tg-status-text");
    if (health.telegram_configured) {
      tgDot.className = "status-dot online";
      tgText.textContent = "Live";
    } else {
      tgDot.className = "status-dot warn";
      tgText.textContent = "Unset";
    }

    resetSimulatorChat();
  } catch (err) {
    document.getElementById("llm-status-text").textContent = "OFFLINE";
    document.getElementById("llm-dot").className = "status-dot err";
  }
}

async function populateQuickPrompts() {
  const container = document.getElementById("quick-prompts");
  try {
    const products = await api("/api/products");
    const first = products[0];
    const oos = products.find((p) => p.stock_quantity === 0) || products[1];
    const chips = [];
    if (first) {
      const shortName = first.name.split(" ")[0];
      chips.push({ label: `${shortName} price?`, prompt: `How much is ${first.name}?` });
    }
    if (oos) {
      const shortOos = oos.name.split(" ")[0];
      chips.push({ label: `${shortOos} stock?`, prompt: `Is ${oos.name} in stock?` });
    }
    chips.push({ label: "Return policy?", prompt: "What is your return policy?" });
    chips.push({
      label: "Refund escalation",
      prompt: "I need a refund on my order, connect me to a manager",
    });

    container.innerHTML = chips
      .map(
        (item) =>
          `<button class="prompt-btn" data-prompt="${esc(item.prompt)}">${esc(item.label)}</button>`
      )
      .join("");
    container.querySelectorAll(".prompt-btn").forEach((chip) => {
      chip.addEventListener("click", () => sendSimMessage(chip.dataset.prompt));
    });
  } catch {
    // keep default buttons
  }
}

/* ---------- Overview ---------- */
async function loadOverview() {
  try {
    const [analytics, guardrails] = await Promise.all([
      api("/api/analytics/overview"),
      api("/api/guardrails"),
    ]);

    document.getElementById("kpi-open-convs").textContent = analytics.open_conversations;
    document.getElementById("kpi-total-convs").textContent = `${analytics.total_conversations} total threads`;
    document.getElementById("kpi-ai-rate").textContent = `${analytics.ai_resolution_rate}%`;
    document.getElementById("kpi-escalations").textContent = analytics.open_escalations;
    document.getElementById("kpi-latency").textContent = `${analytics.avg_response_ms}ms`;
    document.getElementById("kpi-catalog-summary").textContent = `${analytics.total_products} SKUs · ${analytics.total_faqs} FAQs`;

    document.getElementById("badge-open-convs").textContent = analytics.open_conversations;
    document.getElementById("badge-open-escalations").textContent = analytics.open_escalations;

    renderVolumeChart(analytics.volume_series || []);
    renderGuardrails(guardrails || []);
    renderRecentConversations(analytics.recent_conversations || []);
    renderIntentBars(analytics.intent_distribution || []);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function buildMonotonePath(pts) {
  if (!pts.length) return "";
  if (pts.length === 1) return `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;

  const n = pts.length;
  const dx = [];
  const dy = [];
  const m = [];
  for (let i = 0; i < n - 1; i++) {
    dx.push(pts[i + 1].x - pts[i].x);
    dy.push(pts[i + 1].y - pts[i].y);
    m.push(dy[i] / (dx[i] || 1));
  }

  const c1 = new Array(n).fill(0);
  c1[0] = m[0];
  c1[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) {
    if (m[i - 1] * m[i] <= 0) {
      c1[i] = 0;
    } else {
      c1[i] = (3 * (dx[i - 1] + dx[i])) / ((2 * dx[i] + dx[i - 1]) / m[i - 1] + (dx[i] + 2 * dx[i - 1]) / m[i]);
    }
  }

  let d = `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;
  for (let i = 0; i < n - 1; i++) {
    const p0 = pts[i];
    const p1 = pts[i + 1];
    const step = dx[i] / 3;
    const cp1x = p0.x + step;
    const cp1y = p0.y + c1[i] * step;
    const cp2x = p1.x - step;
    const cp2y = p1.y - c1[i + 1] * step;
    d += ` C${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${p1.x.toFixed(1)},${p1.y.toFixed(1)}`;
  }
  return d;
}

function renderVolumeChart(series) {
  const wrap = document.getElementById("volume-chart");
  if (!series.length) {
    wrap.innerHTML = `<div class="empty-state">No conversation activity recorded yet.</div>`;
    return;
  }
  const width = 640;
  const height = 224;
  const padL = 34;
  const padR = 18;
  const padT = 18;
  const padB = 32;
  const baseY = height - padB;
  const rawMax = Math.max(2, ...series.map((d) => Math.max(d.incoming, d.resolved)));
  const maxVal = Math.ceil(rawMax);

  const xStep = (width - padL - padR) / Math.max(1, series.length - 1);
  const toX = (i) => padL + i * xStep;
  const toY = (v) => padT + (1 - v / maxVal) * (baseY - padT);

  const incomingPts = series.map((d, i) => ({ x: toX(i), y: toY(d.incoming) }));
  const resolvedPts = series.map((d, i) => ({ x: toX(i), y: toY(d.resolved) }));

  const incomingPath = buildMonotonePath(incomingPts);
  const resolvedPath = buildMonotonePath(resolvedPts);
  const resolvedArea = `${resolvedPath} L${resolvedPts[resolvedPts.length - 1].x.toFixed(1)},${baseY.toFixed(1)} L${resolvedPts[0].x.toFixed(1)},${baseY.toFixed(1)} Z`;

  // Integer-only Y-axis ticks (unique, clean)
  const tickCount = Math.min(4, maxVal);
  const tickVals = Array.from(
    new Set(Array.from({ length: tickCount + 1 }, (_, idx) => Math.round((maxVal * idx) / tickCount)))
  );
  const gridLines = tickVals
    .map((val) => {
      const y = toY(val).toFixed(1);
      return `<line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" class="chart-grid-line" />
              <text x="${padL - 10}" y="${Number(y) + 4}" text-anchor="end" font-size="11" font-family="Plus Jakarta Sans, sans-serif" fill="#64748b">${val}</text>`;
    })
    .join("");

  const labels = series
    .map(
      (d, i) =>
        `<text x="${toX(i).toFixed(1)}" y="${height - 8}" text-anchor="middle" font-size="11.5" font-family="Plus Jakarta Sans, sans-serif" fill="#64748b">${esc(d.label)}</text>`
    )
    .join("");

  const hitZones = series
    .map((d, i) => {
      const cx = toX(i);
      const half = xStep / 2;
      const x = Math.max(padL, cx - half);
      const w = Math.min(width - padR, cx + half) - x;
      return `<rect class="chart-hit" data-idx="${i}" x="${x.toFixed(1)}" y="${padT}" width="${Math.max(12, w).toFixed(1)}" height="${(baseY - padT).toFixed(1)}" fill="transparent" />`;
    })
    .join("");

  wrap.innerHTML = `
    <div class="chart-stage">
      <svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img" aria-label="7-day conversation volume chart">
        <defs>
          <linearGradient id="resolvedAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#0284c7" stop-opacity="0.16" />
            <stop offset="100%" stop-color="#0284c7" stop-opacity="0" />
          </linearGradient>
        </defs>
        ${gridLines}
        <path d="${resolvedArea}" fill="url(#resolvedAreaGrad)" />
        <path d="${incomingPath}" fill="none" stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="4 4" stroke-linecap="round" stroke-linejoin="round" />
        <path d="${resolvedPath}" fill="none" stroke="#0284c7" stroke-width="2.25" stroke-linecap="round" stroke-linejoin="round" />
        <g class="chart-hover-group" style="display:none">
          <line class="chart-hover-guide" x1="0" y1="${padT}" x2="0" y2="${baseY}" stroke="#cbd5e1" stroke-width="1" stroke-dasharray="3 3" />
          <circle class="chart-dot-incoming" cx="0" cy="0" r="4.5" fill="#94a3b8" stroke="#ffffff" stroke-width="2" />
          <circle class="chart-dot-resolved" cx="0" cy="0" r="5" fill="#0284c7" stroke="#ffffff" stroke-width="2.2" />
        </g>
        ${labels}
        ${hitZones}
      </svg>
      <div class="chart-tooltip" hidden></div>
    </div>`;

  const stage = wrap.querySelector(".chart-stage");
  const hoverGroup = wrap.querySelector(".chart-hover-group");
  const guide = wrap.querySelector(".chart-hover-guide");
  const dotIn = wrap.querySelector(".chart-dot-incoming");
  const dotRes = wrap.querySelector(".chart-dot-resolved");
  const tooltip = wrap.querySelector(".chart-tooltip");

  wrap.querySelectorAll(".chart-hit").forEach((rect) => {
    rect.addEventListener("pointerenter", () => {
      const i = Number(rect.dataset.idx);
      const d = series[i];
      const ip = incomingPts[i];
      const rp = resolvedPts[i];

      hoverGroup.style.display = "";
      guide.setAttribute("x1", rp.x.toFixed(1));
      guide.setAttribute("x2", rp.x.toFixed(1));
      dotIn.setAttribute("cx", ip.x.toFixed(1));
      dotIn.setAttribute("cy", ip.y.toFixed(1));
      dotRes.setAttribute("cx", rp.x.toFixed(1));
      dotRes.setAttribute("cy", rp.y.toFixed(1));

      tooltip.innerHTML = `
        <div class="chart-tt-date">${esc(d.date || d.label)}</div>
        <div class="chart-tt-row">
          <span class="chart-tt-dot" style="background:#0284c7"></span>
          <span>AI / Resolved</span>
          <strong>${d.resolved}</strong>
        </div>
        <div class="chart-tt-row">
          <span class="chart-tt-dot" style="background:#94a3b8"></span>
          <span>Incoming</span>
          <strong>${d.incoming}</strong>
        </div>`;
      tooltip.hidden = false;

      const pctX = (rp.x / width) * 100;
      tooltip.style.left = `${Math.min(78, Math.max(18, pctX))}%`;
    });
  });

  stage.addEventListener("pointerleave", () => {
    hoverGroup.style.display = "none";
    tooltip.hidden = true;
  });
}

function renderGuardrails(items) {
  const list = document.getElementById("guardrail-list");
  list.innerHTML = items
    .map(
      (g) => `
      <div class="guardrail-item">
        <div class="guardrail-info">
          <strong>${esc(g.label)}</strong>
          <span>${esc(g.description)}</span>
        </div>
        <label class="switch" title="Toggle ${esc(g.label)}">
          <input type="checkbox" data-guardrail-key="${esc(g.key)}" ${g.enabled ? "checked" : ""} />
          <span class="slider"></span>
        </label>
      </div>`
    )
    .join("");

  list.querySelectorAll("input[data-guardrail-key]").forEach((cb) => {
    cb.addEventListener("change", async () => {
      const key = cb.dataset.guardrailKey;
      try {
        await api(`/api/guardrails/${encodeURIComponent(key)}`, {
          method: "PATCH",
          body: JSON.stringify({ enabled: cb.checked }),
        });
        showToast(`${cb.checked ? "Enabled" : "Disabled"} guardrail policy`);
      } catch (err) {
        cb.checked = !cb.checked;
        showToast(err.message, "error");
      }
    });
  });
}

function renderRecentConversations(items) {
  const body = document.getElementById("recent-conversations-body");
  if (!items.length) {
    body.innerHTML = `<tr><td colspan="5" class="empty-state">No conversations yet. Open "Test AI Chat" to start one.</td></tr>`;
    return;
  }
  body.innerHTML = items
    .map(
      (c) => `
      <tr class="clickable" data-open-conv="${c.id}">
        <td><strong>${esc(c.customer_name)}</strong></td>
        <td>${esc(c.subject)}</td>
        <td class="mono">${esc(c.channel === "telegram" ? "telegram" : "web_sim")}</td>
        <td><span class="status-inline"><span class="status-dot ${esc(c.handler_type)}"></span>${esc(c.handler_type === "ai" ? "AI" : "Human")}</span></td>
        <td><span class="status-inline"><span class="status-dot ${esc(c.status)}"></span>${esc(c.status)}</span></td>
      </tr>`
    )
    .join("");

  body.querySelectorAll("tr[data-open-conv]").forEach((row) => {
    row.addEventListener("click", () => {
      state.selectedConvId = Number(row.dataset.openConv);
      switchView("inbox");
    });
  });
}

function renderIntentBars(items) {
  const container = document.getElementById("intent-distribution");
  if (!items.length) {
    container.innerHTML = `<div class="empty-state">No classified intents yet.</div>`;
    return;
  }
  const max = Math.max(1, ...items.map((x) => x.count));
  container.innerHTML = items
    .map((item) => {
      const pct = Math.round((item.count / max) * 100);
      return `
        <div class="intent-row">
          <div class="intent-row-top">
            <span>${esc(item.label)}</span>
            <strong class="mono">${item.count}</strong>
          </div>
          <div class="intent-bar-bg">
            <div class="intent-bar-fill" style="width:${pct}%"></div>
          </div>
        </div>`;
    })
    .join("");
}

/* ---------- Unified Inbox ---------- */
async function loadConversations() {
  const search = document.getElementById("inbox-search").value.trim();
  const params = new URLSearchParams();
  if (state.convFilter !== "all") params.set("status", state.convFilter);
  if (search) params.set("search", search);

  try {
    const items = await api(`/api/conversations?${params.toString()}`);
    const list = document.getElementById("conv-list");
    if (!items.length) {
      list.innerHTML = `<div class="empty-state">No conversations match this filter.</div>`;
      document.getElementById("thread-messages").innerHTML = `<div class="empty-state">Send a test message in "Test AI Chat" to create a thread.</div>`;
      document.getElementById("manager-reply-input").disabled = true;
      document.getElementById("manager-reply-btn").disabled = true;
      return;
    }

    if (!state.selectedConvId || !items.some((c) => c.id === state.selectedConvId)) {
      state.selectedConvId = items[0].id;
    }

    list.innerHTML = items
      .map(
        (c) => `
        <div class="conv-item ${c.id === state.selectedConvId ? "active" : ""}" data-conv-id="${c.id}">
          <div class="conv-item-top">
            <strong>${esc(c.customer.full_name)}</strong>
            <span class="status-inline"><span class="status-dot ${esc(c.status)}"></span>${esc(c.status)}</span>
          </div>
          <div class="conv-item-preview">${esc(c.last_message_preview || c.subject)}</div>
          <div class="conv-item-meta mono">
            <span>${esc(c.customer.channel === "telegram" ? "telegram" : "web_sim")}</span>
            <span>·</span>
            <span>${esc(c.handler_type === "ai" ? "AI" : "HUMAN")}</span>
          </div>
        </div>`
      )
      .join("");

    list.querySelectorAll(".conv-item").forEach((el) => {
      el.addEventListener("click", () => {
        state.selectedConvId = Number(el.dataset.convId);
        list.querySelectorAll(".conv-item").forEach((x) => x.classList.remove("active"));
        el.classList.add("active");
        loadConversationDetail(state.selectedConvId);
      });
    });

    await loadConversationDetail(state.selectedConvId);
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderInlineProductCards(products) {
  if (!products || !products.length) return "";
  return `
    <div class="product-cards-inline">
      ${products
        .map(
          (p) => `
          <div class="mini-product-card">
            <div>
              <strong>${esc(p.name)}</strong>
              <span class="sku mono">${esc(p.sku)}${p.sizes ? ` · ${esc(p.sizes)}` : ""}</span>
            </div>
            <div>
              <div class="price mono">${formatPrice(p.price, p.currency)}</div>
              ${stockIndicator(p.stock_status, p.stock_quantity)}
            </div>
          </div>`
        )
        .join("")}
    </div>`;
}

async function loadConversationDetail(convId) {
  try {
    const conv = await api(`/api/conversations/${convId}`);
    document.getElementById("thread-customer-name").textContent = conv.customer.full_name;
    document.getElementById("thread-meta").textContent =
      `${conv.customer.channel} · handler: ${conv.handler_type} · ${conv.subject}`;

    const actions = document.getElementById("thread-actions");
    const nextStatus = conv.status === "resolved" ? "open" : "resolved";
    actions.innerHTML = `
      <span class="status-inline"><span class="status-dot ${esc(conv.status)}"></span>${esc(conv.status)}</span>
      <button class="btn-outline btn-sm" id="toggle-conv-status">${nextStatus === "resolved" ? "Mark Resolved" : "Reopen"}</button>
    `;
    document.getElementById("toggle-conv-status").addEventListener("click", async () => {
      try {
        await api(`/api/conversations/${conv.id}/status`, {
          method: "PATCH",
          body: JSON.stringify({ status: nextStatus }),
        });
        showToast(`Conversation marked ${nextStatus}`);
        loadConversations();
        loadOverview();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    const messagesEl = document.getElementById("thread-messages");
    messagesEl.innerHTML = conv.messages
      .map((m) => {
        const roleLabel =
          m.sender_role === "assistant"
            ? "Verity AI"
            : m.sender_role === "manager"
              ? "Manager"
              : conv.customer.full_name;
        const intentBadge = m.detected_intent ? `<span class="mono">${esc(m.detected_intent)}</span>` : "";
        const fbBadge = m.was_fallback ? `<span class="tag-signal warn">Fallback</span>` : "";
        return `
          <div class="msg-row ${esc(m.sender_role)}">
            <div class="msg-meta">${esc(roleLabel)} ${intentBadge} ${fbBadge}</div>
            <div class="msg-bubble">${renderBoldMarkdown(m.content)}</div>
            ${renderInlineProductCards(m.grounded_products)}
          </div>`;
      })
      .join("");
    messagesEl.scrollTop = messagesEl.scrollHeight;

    document.getElementById("manager-reply-input").disabled = false;
    document.getElementById("manager-reply-btn").disabled = false;
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* ---------- Escalations ---------- */
async function loadEscalations() {
  const params = state.escFilter !== "all" ? `?status=${state.escFilter}` : "";
  try {
    const items = await api(`/api/escalations${params}`);
    const container = document.getElementById("escalation-list");
    if (!items.length) {
      container.innerHTML = `<div class="panel empty-state">No escalations in this queue.</div>`;
      return;
    }

    container.innerHTML = items
      .map(
        (e) => `
        <div class="esc-card" data-esc-id="${e.id}">
          <div class="esc-top">
            <div>
              <div class="esc-reason"><span class="mono">#${e.id}</span> · ${esc(e.reason)}</div>
              <div class="esc-customer">${esc(e.customer.full_name)} · ${esc(e.customer.channel)}</div>
            </div>
            <span class="tag-signal ${e.priority === "high" ? "err" : "neutral"}">${esc(e.priority)}</span>
          </div>
          <div class="esc-quote">"${esc(e.trigger_message)}"</div>
          <input type="text" class="field-input esc-notes" value="${esc(e.manager_notes || "")}" placeholder="Add manager notes…" />
          <div class="esc-controls">
            <select class="field-input esc-status">
              <option value="open" ${e.status === "open" ? "selected" : ""}>Open</option>
              <option value="in_progress" ${e.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="resolved" ${e.status === "resolved" ? "selected" : ""}>Resolved</option>
            </select>
            <button class="btn-solid btn-sm esc-save-btn">Update</button>
            <button class="btn-outline btn-sm esc-jump-btn">Open Inbox</button>
          </div>
        </div>`
      )
      .join("");

    container.querySelectorAll(".esc-card").forEach((card) => {
      const id = Number(card.dataset.escId);
      const item = items.find((x) => x.id === id);
      card.querySelector(".esc-save-btn").addEventListener("click", async () => {
        const status = card.querySelector(".esc-status").value;
        const manager_notes = card.querySelector(".esc-notes").value;
        try {
          await api(`/api/escalations/${id}`, {
            method: "PATCH",
            body: JSON.stringify({
              status,
              manager_notes,
              resolve_conversation: status === "resolved",
            }),
          });
          showToast(`Escalation #${id} updated`);
          loadEscalations();
          loadOverview();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
      card.querySelector(".esc-jump-btn").addEventListener("click", () => {
        state.selectedConvId = item.conversation_id;
        switchView("inbox");
      });
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

/* ---------- Catalog ---------- */
async function loadProducts() {
  const search = document.getElementById("product-search").value.trim();
  const stock = document.getElementById("product-stock-filter").value;
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (stock) params.set("stock_status", stock);

  try {
    state.products = await api(`/api/products?${params.toString()}`);
    const body = document.getElementById("catalog-table-body");
    if (!state.products.length) {
      body.innerHTML = `<tr><td colspan="7" class="empty-state">No products found.</td></tr>`;
      return;
    }

    body.innerHTML = state.products
      .map(
        (p) => `
        <tr>
          <td class="mono">${esc(p.sku)}</td>
          <td><strong>${esc(p.name)}</strong></td>
          <td>${esc(p.category)}</td>
          <td class="mono"><strong>${formatPrice(p.price, p.currency)}</strong></td>
          <td>${stockIndicator(p.stock_status, p.stock_quantity)}</td>
          <td>${esc(p.sizes || "—")}</td>
          <td>
            <div class="table-actions">
              <button class="btn-quiet btn-sm" data-edit-prod="${p.id}">Edit</button>
              <button class="btn-quiet btn-sm danger" data-del-prod="${p.id}">Delete</button>
            </div>
          </td>
        </tr>`
      )
      .join("");

    body.querySelectorAll("[data-edit-prod]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const prod = state.products.find((x) => x.id === Number(btn.dataset.editProd));
        if (prod) openProductModal(prod);
      });
    });
    body.querySelectorAll("[data-del-prod]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.dataset.delProd);
        if (!confirm("Delete this product from the catalog?")) return;
        try {
          await api(`/api/products/${id}`, { method: "DELETE" });
          showToast("Product deleted");
          loadProducts();
          populateQuickPrompts();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openProductModal(product = null) {
  document.getElementById("product-modal-title").textContent = product ? "Edit Product" : "Add Product";
  document.getElementById("prod-id").value = product?.id || "";
  document.getElementById("prod-sku").value = product?.sku || "";
  document.getElementById("prod-name").value = product?.name || "";
  document.getElementById("prod-category").value = product?.category || "";
  document.getElementById("prod-price").value = product?.price ?? "";
  document.getElementById("prod-stock").value = product?.stock_quantity ?? "";
  document.getElementById("prod-sizes").value = product?.sizes || "";
  document.getElementById("prod-description").value = product?.description || "";
  document.getElementById("product-modal-backdrop").classList.add("open");
}

/* ---------- FAQ ---------- */
async function loadFaqs() {
  const search = document.getElementById("faq-search").value.trim();
  const params = search ? `?search=${encodeURIComponent(search)}` : "";
  try {
    state.faqs = await api(`/api/faq${params}`);
    const container = document.getElementById("faq-list");
    if (!state.faqs.length) {
      container.innerHTML = `<div class="panel empty-state">No FAQ policies found.</div>`;
      return;
    }
    container.innerHTML = state.faqs
      .map(
        (f) => `
        <article class="faq-card">
          <span class="faq-cat mono">${esc(f.category)}</span>
          <h3>${esc(f.question)}</h3>
          <p>${esc(f.answer)}</p>
          <div class="faq-actions">
            <button class="btn-quiet btn-sm" data-edit-faq="${f.id}">Edit</button>
            <button class="btn-quiet btn-sm danger" data-del-faq="${f.id}">Delete</button>
          </div>
        </article>`
      )
      .join("");

    container.querySelectorAll("[data-edit-faq]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const faq = state.faqs.find((x) => x.id === Number(btn.dataset.editFaq));
        if (faq) openFaqModal(faq);
      });
    });
    container.querySelectorAll("[data-del-faq]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = Number(btn.dataset.delFaq);
        if (!confirm("Delete this FAQ policy?")) return;
        try {
          await api(`/api/faq/${id}`, { method: "DELETE" });
          showToast("FAQ policy deleted");
          loadFaqs();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

function openFaqModal(faq = null) {
  document.getElementById("faq-modal-title").textContent = faq ? "Edit FAQ Policy" : "Add FAQ Policy";
  document.getElementById("faq-id").value = faq?.id || "";
  document.getElementById("faq-category").value = faq?.category || "";
  document.getElementById("faq-question").value = faq?.question || "";
  document.getElementById("faq-answer").value = faq?.answer || "";
  document.getElementById("faq-keywords").value = faq?.keywords || "";
  document.getElementById("faq-modal-backdrop").classList.add("open");
}

/* ---------- AI Chat Drawer ---------- */
function resetSimulatorChat() {
  state.simConversationId = null;
  document.getElementById("sim-messages").innerHTML = `
    <div class="sim-bubble bot">
      <div class="sim-text">Connected to <strong>${esc(state.storeName)}</strong>. Ask about live prices, stock availability, store policies, or request a refund to test escalation.</div>
    </div>`;
}

function openChatDrawer() {
  document.getElementById("chat-drawer").classList.add("open");
  document.getElementById("chat-drawer-backdrop").classList.add("open");
  document.getElementById("sim-input").focus();
}

function closeChatDrawer() {
  document.getElementById("chat-drawer").classList.remove("open");
  document.getElementById("chat-drawer-backdrop").classList.remove("open");
}

async function sendSimMessage(message) {
  const container = document.getElementById("sim-messages");
  const sendBtn = document.getElementById("sim-send-btn");

  const userBubble = document.createElement("div");
  userBubble.className = "sim-bubble user";
  userBubble.innerHTML = `<div class="sim-text">${esc(message)}</div>`;
  container.appendChild(userBubble);
  container.scrollTop = container.scrollHeight;

  sendBtn.disabled = true;
  try {
    const res = await api("/api/chat/simulate", {
      method: "POST",
      body: JSON.stringify({
        message,
        conversation_id: state.simConversationId,
      }),
    });
    state.simConversationId = res.conversation_id;

    const botBubble = document.createElement("div");
    botBubble.className = "sim-bubble bot";

    const guardStatus = res.escalated
      ? `<span class="tag-signal err">Escalated #${res.escalation_id}</span>`
      : res.was_fallback
        ? `<span class="tag-signal warn">Fallback</span>`
        : `<span class="tag-signal ok">Verified OK</span>`;

    const citedCount = (res.grounded_products?.length || 0) + (res.grounded_faqs?.length || 0);
    const notesHtml = (res.guardrail_notes || []).map((n) => `<div>• ${esc(n)}</div>`).join("");

    botBubble.innerHTML = `
      <div class="sim-text">${renderBoldMarkdown(res.reply)}</div>
      ${renderInlineProductCards(res.grounded_products)}
      <details class="inspector-box">
        <summary>
          <span class="mono">INSPECTOR</span>
          <span class="mono" style="color:var(--ink-muted)">${esc(res.intent)}</span>
          ${guardStatus}
        </summary>
        <div class="inspector-grid mono">
          <div>confidence=${Math.round((res.confidence || 0) * 100)}% · latency=${res.latency_ms}ms</div>
          <div>provider=${esc(res.llm_provider)} · db_records_cited=${citedCount}</div>
          ${notesHtml}
        </div>
      </details>`;
    container.appendChild(botBubble);
    container.scrollTop = container.scrollHeight;
    loadOverview();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    sendBtn.disabled = false;
  }
}

/* ---------- Events ---------- */
function bindEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.jump));
  });

  // Mobile sidebar
  document.getElementById("mobile-menu-btn").addEventListener("click", () => {
    document.getElementById("sidebar").classList.add("open");
    document.getElementById("sidebar-backdrop").classList.add("open");
  });
  document.getElementById("sidebar-close").addEventListener("click", closeMobileSidebar);
  document.getElementById("sidebar-backdrop").addEventListener("click", closeMobileSidebar);

  // Reset demo
  document.getElementById("btn-reset-demo").addEventListener("click", async () => {
    if (!confirm("Reset workspace back to the default Acme Sneakers demo data?")) return;
    try {
      await api("/api/store/reset-demo", { method: "POST" });
      showToast("Restored Acme Sneakers demo store");
      state.selectedConvId = null;
      await loadStoreAndHealth();
      await populateQuickPrompts();
      switchView(state.view);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Inbox filters
  document.querySelectorAll("[data-conv-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-conv-filter]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.convFilter = btn.dataset.convFilter;
      loadConversations();
    });
  });
  document.getElementById("inbox-search").addEventListener("input", loadConversations);

  // Manager reply
  document.getElementById("manager-reply-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("manager-reply-input");
    const content = input.value.trim();
    if (!content || !state.selectedConvId) return;
    try {
      await api(`/api/conversations/${state.selectedConvId}/reply`, {
        method: "POST",
        body: JSON.stringify({ content }),
      });
      input.value = "";
      showToast("Manager reply sent");
      loadConversationDetail(state.selectedConvId);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Escalation filters
  document.querySelectorAll("[data-esc-filter]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-esc-filter]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.escFilter = btn.dataset.escFilter;
      loadEscalations();
    });
  });

  // Catalog & FAQ
  document.getElementById("product-search").addEventListener("input", loadProducts);
  document.getElementById("product-stock-filter").addEventListener("change", loadProducts);
  document.getElementById("btn-add-product").addEventListener("click", () => openProductModal());
  document.getElementById("faq-search").addEventListener("input", loadFaqs);
  document.getElementById("btn-add-faq").addEventListener("click", () => openFaqModal());

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.closeModal).classList.remove("open");
    });
  });

  document.getElementById("product-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("prod-id").value;
    const payload = {
      sku: document.getElementById("prod-sku").value.trim(),
      name: document.getElementById("prod-name").value.trim(),
      category: document.getElementById("prod-category").value.trim(),
      price: Number(document.getElementById("prod-price").value),
      stock_quantity: Number(document.getElementById("prod-stock").value),
      sizes: document.getElementById("prod-sizes").value.trim() || null,
      description: document.getElementById("prod-description").value.trim(),
      currency: state.storeCurrency || "USD",
      is_active: true,
    };
    try {
      if (id) {
        await api(`/api/products/${id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("Product updated");
      } else {
        await api("/api/products", { method: "POST", body: JSON.stringify(payload) });
        showToast("Product added");
      }
      document.getElementById("product-modal-backdrop").classList.remove("open");
      loadProducts();
      loadOverview();
      populateQuickPrompts();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("faq-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("faq-id").value;
    const payload = {
      category: document.getElementById("faq-category").value.trim(),
      question: document.getElementById("faq-question").value.trim(),
      answer: document.getElementById("faq-answer").value.trim(),
      keywords: document.getElementById("faq-keywords").value.trim(),
      is_active: true,
    };
    try {
      if (id) {
        await api(`/api/faq/${id}`, { method: "PUT", body: JSON.stringify(payload) });
        showToast("FAQ policy updated");
      } else {
        await api("/api/faq", { method: "POST", body: JSON.stringify(payload) });
        showToast("FAQ policy added");
      }
      document.getElementById("faq-modal-backdrop").classList.remove("open");
      loadFaqs();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Chat simulator drawer
  document.getElementById("open-chat-drawer").addEventListener("click", openChatDrawer);
  document.getElementById("close-chat-drawer").addEventListener("click", closeChatDrawer);
  document.getElementById("chat-drawer-backdrop").addEventListener("click", closeChatDrawer);
  document.getElementById("sim-reset-btn").addEventListener("click", resetSimulatorChat);
  document.getElementById("sim-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("sim-input");
    const msg = input.value.trim();
    if (!msg) return;
    input.value = "";
    sendSimMessage(msg);
  });
}

document.addEventListener("DOMContentLoaded", async () => {
  initTheme();
  bindEvents();
  await loadStoreAndHealth();
  await populateQuickPrompts();
  loadOverview();

  if (window.location.hash === "#chat") {
    openChatDrawer();
  }
});
