/* Acme Support AI — Dashboard Client */

const state = {
  view: "overview",
  convFilter: "all",
  escFilter: "all",
  selectedConvId: null,
  simConversationId: null,
  products: [],
  faqs: [],
};

const VIEW_META = {
  overview: ["Overview", "Real-time view of AI support accuracy, guardrails, and escalations."],
  inbox: ["Unified Inbox", "Inspect customer threads, grounded product cards, and reply as a manager."],
  escalations: ["Escalations Queue", "Review unmatched questions, refund requests, and human handoffs."],
  catalog: ["Product Catalog", "Manage live prices and inventory counts read directly by the AI assistant."],
  faq: ["FAQ Knowledge Base", "Maintain verified store policies used to ground AI support replies."],
};

/* ---------- Utilities ---------- */
function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatPrice(price, currency = "USD") {
  const num = Number(price || 0).toFixed(2);
  return currency.toUpperCase() === "USD" ? `$${num}` : `${num} ${currency}`;
}

function stockBadge(status, qty) {
  if (status === "out_of_stock" || qty === 0) {
    return `<span class="status-chip out_of_stock">Out of stock (0)</span>`;
  }
  if (status === "low_stock" || qty <= 5) {
    return `<span class="status-chip low_stock">Low stock (${qty})</span>`;
  }
  return `<span class="status-chip in_stock">In stock (${qty})</span>`;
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
  const saved = localStorage.getItem("support_theme") || "light";
  document.documentElement.setAttribute("data-theme", saved);
  document.getElementById("theme-toggle").addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme");
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("support_theme", next);
  });
}

/* ---------- Navigation ---------- */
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

  if (view === "overview") loadOverview();
  if (view === "inbox") loadConversations();
  if (view === "escalations") loadEscalations();
  if (view === "catalog") loadProducts();
  if (view === "faq") loadFaqs();
}

/* ---------- Health ---------- */
async function loadHealth() {
  try {
    const data = await api("/api/health");
    document.getElementById("sidebar-store-name").textContent = data.store_name || "Acme Sneakers";
    const llmText = data.demo_mode
      ? "LLM: Demo Mode (Grounded)"
      : `LLM: ${data.llm_provider.toUpperCase()} Live`;
    document.getElementById("llm-status-text").textContent = llmText;

    const tgDot = document.getElementById("tg-status-dot");
    const tgText = document.getElementById("tg-status-text");
    if (data.telegram_configured) {
      tgDot.classList.add("online");
      tgText.textContent = "Configured";
    } else {
      tgDot.classList.remove("online");
      tgText.textContent = "Demo / Unset";
    }
  } catch (err) {
    document.getElementById("llm-status-text").textContent = "API Offline";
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
    document.getElementById("kpi-total-convs").textContent = `${analytics.total_conversations} total`;
    document.getElementById("kpi-ai-rate").textContent = `${analytics.ai_resolution_rate}%`;
    document.getElementById("kpi-escalations").textContent = analytics.open_escalations;
    document.getElementById("kpi-latency").textContent = `${analytics.avg_response_ms}ms`;
    document.getElementById("kpi-catalog-summary").textContent = `${analytics.total_products} SKUs`;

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

function renderVolumeChart(series) {
  const wrap = document.getElementById("volume-chart");
  if (!series.length) {
    wrap.innerHTML = `<div class="empty-state">No conversation activity yet.</div>`;
    return;
  }
  const width = 640;
  const height = 210;
  const padL = 32;
  const padR = 16;
  const padT = 16;
  const padB = 30;
  const maxVal = Math.max(2, ...series.map((d) => Math.max(d.incoming, d.resolved)));

  const xStep = (width - padL - padR) / Math.max(1, series.length - 1);
  const toX = (i) => padL + i * xStep;
  const toY = (v) => padT + (1 - v / maxVal) * (height - padT - padB);

  const linePath = (key) =>
    series.map((d, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(d[key]).toFixed(1)}`).join(" ");

  const areaPath = (key) => {
    const base = height - padB;
    return `${linePath(key)} L${toX(series.length - 1).toFixed(1)},${base} L${toX(0).toFixed(1)},${base} Z`;
  };

  const gridLines = [0, 0.5, 1]
    .map((ratio) => {
      const y = (padT + ratio * (height - padT - padB)).toFixed(1);
      const val = Math.round(maxVal * (1 - ratio));
      return `<line x1="${padL}" y1="${y}" x2="${width - padR}" y2="${y}" stroke="var(--border)" stroke-dasharray="3 3"/>
              <text x="${padL - 8}" y="${Number(y) + 4}" text-anchor="end" font-size="11" fill="var(--text-muted)">${val}</text>`;
    })
    .join("");

  const labels = series
    .map(
      (d, i) =>
        `<text x="${toX(i).toFixed(1)}" y="${height - 8}" text-anchor="middle" font-size="11" fill="var(--text-muted)">${esc(d.label)}</text>`
    )
    .join("");

  const dots = (key, color) =>
    series
      .map(
        (d, i) =>
          `<circle cx="${toX(i).toFixed(1)}" cy="${toY(d[key]).toFixed(1)}" r="4" fill="${color}" stroke="var(--surface)" stroke-width="2"><title>${esc(d.date)}: ${d[key]}</title></circle>`
      )
      .join("");

  wrap.innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" class="chart-svg" role="img" aria-label="7-day conversation volume chart">
      <defs>
        <linearGradient id="incomingGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--primary)" stop-opacity="0.24"/>
          <stop offset="100%" stop-color="var(--primary)" stop-opacity="0.01"/>
        </linearGradient>
      </defs>
      ${gridLines}
      <path d="${areaPath("incoming")}" fill="url(#incomingGrad)"/>
      <path d="${linePath("incoming")}" fill="none" stroke="var(--primary)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="${linePath("resolved")}" fill="none" stroke="var(--emerald)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
      ${dots("incoming", "var(--primary)")}
      ${dots("resolved", "var(--emerald)")}
      ${labels}
    </svg>
  `;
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
        showToast(`Guardrail updated: ${cb.checked ? "Enabled" : "Disabled"}`);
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
    body.innerHTML = `<tr><td colspan="5" class="empty-state">No conversations recorded yet.</td></tr>`;
    return;
  }
  body.innerHTML = items
    .map(
      (c) => `
      <tr class="clickable" data-open-conv="${c.id}">
        <td><strong>${esc(c.customer_name)}</strong></td>
        <td>${esc(c.subject)}</td>
        <td><span class="status-chip channel">${esc(c.channel === "telegram" ? "Telegram" : "Web Sim")}</span></td>
        <td><span class="status-chip ${esc(c.handler_type)}">${esc(c.handler_type === "ai" ? "AI Agent" : "Manager")}</span></td>
        <td><span class="status-chip ${esc(c.status)}">${esc(c.status)}</span></td>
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
    container.innerHTML = `<div class="empty-state">No intent data yet.</div>`;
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
            <strong>${item.count}</strong>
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
            <span class="status-chip ${esc(c.status)}">${esc(c.status)}</span>
          </div>
          <div class="conv-item-preview">${esc(c.last_message_preview || c.subject)}</div>
          <div class="conv-item-meta">
            <span class="status-chip channel">${esc(c.customer.channel === "telegram" ? "Telegram" : "Web")}</span>
            <span class="status-chip ${esc(c.handler_type)}">${esc(c.handler_type === "ai" ? "AI" : "Human")}</span>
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
              <span class="sku">${esc(p.sku)}${p.sizes ? ` · ${esc(p.sizes)}` : ""}</span>
            </div>
            <div>
              <div class="price">${formatPrice(p.price, p.currency)}</div>
              ${stockBadge(p.stock_status, p.stock_quantity)}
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
      `Channel: ${conv.customer.channel} • Handler: ${conv.handler_type.toUpperCase()} • Subject: ${conv.subject}`;

    const actions = document.getElementById("thread-actions");
    const nextStatus = conv.status === "resolved" ? "open" : "resolved";
    actions.innerHTML = `
      <span class="status-chip ${esc(conv.status)}">${esc(conv.status)}</span>
      <button class="btn-ghost small" id="toggle-conv-status">${nextStatus === "resolved" ? "Mark Resolved" : "Reopen"}</button>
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
        const roleLabel = m.sender_role === "assistant" ? "AI Agent" : m.sender_role === "manager" ? "Manager" : conv.customer.full_name;
        const intentBadge = m.detected_intent ? `<span class="status-chip normal">${esc(m.detected_intent)}</span>` : "";
        const fbBadge = m.was_fallback ? `<span class="status-chip low_stock">Fallback</span>` : "";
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
      container.innerHTML = `<div class="card empty-state">No escalations in this queue.</div>`;
      return;
    }

    container.innerHTML = items
      .map(
        (e) => `
        <div class="card esc-card" data-esc-id="${e.id}">
          <div class="esc-top">
            <div>
              <div class="esc-reason">#${e.id} · ${esc(e.reason)}</div>
              <small style="color:var(--text-muted)">${esc(e.customer.full_name)} (${esc(e.customer.channel)})</small>
            </div>
            <span class="status-chip ${esc(e.priority)}">${esc(e.priority)}</span>
          </div>
          <div class="esc-quote">"${esc(e.trigger_message)}"</div>
          <input type="text" class="input esc-notes" value="${esc(e.manager_notes || "")}" placeholder="Add manager notes..." />
          <div class="esc-controls">
            <select class="input esc-status">
              <option value="open" ${e.status === "open" ? "selected" : ""}>Open</option>
              <option value="in_progress" ${e.status === "in_progress" ? "selected" : ""}>In Progress</option>
              <option value="resolved" ${e.status === "resolved" ? "selected" : ""}>Resolved</option>
            </select>
            <button class="btn-primary esc-save-btn">Update</button>
            <button class="btn-ghost esc-jump-btn">Open Inbox</button>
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

/* ---------- Product Catalog ---------- */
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
          <td><code>${esc(p.sku)}</code></td>
          <td><strong>${esc(p.name)}</strong></td>
          <td>${esc(p.category)}</td>
          <td><strong>${formatPrice(p.price, p.currency)}</strong></td>
          <td>${stockBadge(p.stock_status, p.stock_quantity)}</td>
          <td>${esc(p.sizes || "—")}</td>
          <td>
            <button class="btn-ghost small" data-edit-prod="${p.id}">Edit</button>
            <button class="btn-ghost small danger" data-del-prod="${p.id}">Delete</button>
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
      container.innerHTML = `<div class="card empty-state">No FAQ items found.</div>`;
      return;
    }
    container.innerHTML = state.faqs
      .map(
        (f) => `
        <div class="card faq-card">
          <div><span class="status-chip channel">${esc(f.category)}</span></div>
          <h4>${esc(f.question)}</h4>
          <p>${esc(f.answer)}</p>
          <div class="faq-actions">
            <button class="btn-ghost small" data-edit-faq="${f.id}">Edit</button>
            <button class="btn-ghost small danger" data-del-faq="${f.id}">Delete</button>
          </div>
        </div>`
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
        if (!confirm("Delete this FAQ entry?")) return;
        try {
          await api(`/api/faq/${id}`, { method: "DELETE" });
          showToast("FAQ entry deleted");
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
  document.getElementById("faq-modal-title").textContent = faq ? "Edit FAQ Entry" : "Add FAQ Entry";
  document.getElementById("faq-id").value = faq?.id || "";
  document.getElementById("faq-category").value = faq?.category || "";
  document.getElementById("faq-question").value = faq?.question || "";
  document.getElementById("faq-answer").value = faq?.answer || "";
  document.getElementById("faq-keywords").value = faq?.keywords || "";
  document.getElementById("faq-modal-backdrop").classList.add("open");
}

/* ---------- AI Chat Simulator Drawer ---------- */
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
      ? `<span class="status-chip escalated">Escalated #${res.escalation_id}</span>`
      : res.was_fallback
        ? `<span class="status-chip low_stock">Guardrail Fallback</span>`
        : `<span class="status-chip in_stock">Grounded OK</span>`;

    const citedCount = (res.grounded_products?.length || 0) + (res.grounded_faqs?.length || 0);
    const notesHtml = (res.guardrail_notes || []).map((n) => `<div>• ${esc(n)}</div>`).join("");

    botBubble.innerHTML = `
      <div class="sim-text">${renderBoldMarkdown(res.reply)}</div>
      ${renderInlineProductCards(res.grounded_products)}
      <details class="inspector-box">
        <summary>
          <span>AI Inspector</span>
          <span class="status-chip normal">${esc(res.intent)}</span>
          ${guardStatus}
        </summary>
        <div class="inspector-grid">
          <div>Confidence: <strong>${Math.round((res.confidence || 0) * 100)}%</strong> · Latency: <strong>${res.latency_ms}ms</strong></div>
          <div>Provider: <strong>${esc(res.llm_provider)}</strong> · DB Records Cited: <strong>${citedCount}</strong></div>
          ${notesHtml}
        </div>
      </details>
    `;
    container.appendChild(botBubble);
    container.scrollTop = container.scrollHeight;
    loadOverview();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    sendBtn.disabled = false;
  }
}

/* ---------- Wiring ---------- */
function bindEvents() {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });
  document.querySelectorAll("[data-jump]").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.jump));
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
  document.getElementById("inbox-search").addEventListener("input", () => loadConversations());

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

  // Catalog & FAQ search/modals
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
      currency: "USD",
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
        showToast("FAQ updated");
      } else {
        await api("/api/faq", { method: "POST", body: JSON.stringify(payload) });
        showToast("FAQ added");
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
  document.getElementById("sim-reset-btn").addEventListener("click", () => {
    state.simConversationId = null;
    document.getElementById("sim-messages").innerHTML = `
      <div class="sim-bubble bot">
        <div class="sim-text">Started a fresh conversation. Ask me about any product, stock level, or store policy!</div>
      </div>`;
  });
  document.querySelectorAll(".prompt-chip").forEach((chip) => {
    chip.addEventListener("click", () => sendSimMessage(chip.dataset.prompt));
  });
  document.getElementById("sim-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = document.getElementById("sim-input");
    const msg = input.value.trim();
    if (!msg) return;
    input.value = "";
    sendSimMessage(msg);
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  bindEvents();
  loadHealth();
  loadOverview();
});
