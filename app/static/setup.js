/* Verity Store Setup Studio Client */

let presets = [];
let selectedPreset = "electronics";

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

function initTheme() {
  const saved = localStorage.getItem("verity_theme_v3") || "light";
  document.documentElement.setAttribute("data-theme", saved);
  document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("verity_theme_v3", next);
  });
}

function createProductRow(data = {}) {
  const row = document.createElement("div");
  row.className = "item-row product-row";
  row.innerHTML = `
    <div class="item-row-grid">
      <input type="text" class="field-input mono p-sku" placeholder="SKU-001" value="${esc(data.sku || "")}" required />
      <input type="text" class="field-input p-name" placeholder="Product name" value="${esc(data.name || "")}" required />
      <input type="text" class="field-input p-cat" placeholder="Category" value="${esc(data.category || "General")}" required />
      <input type="number" class="field-input mono p-price" placeholder="Price" step="0.01" min="0" value="${esc(data.price ?? "")}" required />
      <input type="number" class="field-input mono p-stock" placeholder="Qty" step="1" min="0" value="${esc(data.stock_quantity ?? 10)}" required />
      <button type="button" class="row-remove-btn" title="Remove row" aria-label="Remove product row">✕</button>
    </div>
    <input type="text" class="field-input p-desc" placeholder="Short description (optional)" value="${esc(data.description || "")}" />
  `;
  row.querySelector(".row-remove-btn").addEventListener("click", () => row.remove());
  return row;
}

function createFaqRow(data = {}) {
  const row = document.createElement("div");
  row.className = "item-row faq-row";
  row.innerHTML = `
    <div class="faq-row-grid">
      <input type="text" class="field-input f-cat" placeholder="Category" value="${esc(data.category || "Shipping")}" required />
      <input type="text" class="field-input f-q" placeholder="Customer question" value="${esc(data.question || "")}" required />
      <button type="button" class="row-remove-btn" title="Remove row" aria-label="Remove FAQ row">✕</button>
    </div>
    <textarea class="field-input f-a" rows="2" placeholder="Verified store policy answer…" required>${esc(data.answer || "")}</textarea>
    <input type="text" class="field-input f-kw" placeholder="Keywords (space-separated, optional)" value="${esc(data.keywords || "")}" />
  `;
  row.querySelector(".row-remove-btn").addEventListener("click", () => row.remove());
  return row;
}

function applyPreset(key) {
  selectedPreset = key;
  document.querySelectorAll(".preset-tile").forEach((tile) => {
    tile.classList.toggle("active", tile.dataset.preset === key);
  });

  const prodContainer = document.getElementById("product-rows");
  const faqContainer = document.getElementById("faq-rows");
  prodContainer.innerHTML = "";
  faqContainer.innerHTML = "";

  if (key === "custom") {
    document.getElementById("store-name").value = "";
    document.getElementById("store-industry").value = "";
    document.getElementById("store-currency").value = "USD";
    document.getElementById("store-welcome").value = "Ask about live prices, stock availability, shipping, or returns.";
    prodContainer.appendChild(createProductRow({ sku: "ITEM-001", category: "General", stock_quantity: 10 }));
    faqContainer.appendChild(createFaqRow({ category: "Shipping" }));
    return;
  }

  const preset = presets.find((p) => p.key === key);
  if (!preset) return;

  document.getElementById("store-name").value = preset.name;
  document.getElementById("store-industry").value = preset.industry;
  document.getElementById("store-currency").value = preset.currency;
  document.getElementById("store-welcome").value = preset.welcome_message;

  preset.products.forEach((p) => prodContainer.appendChild(createProductRow(p)));
  preset.faqs.forEach((f) => faqContainer.appendChild(createFaqRow(f)));
}

async function loadPresets() {
  try {
    const res = await fetch("/api/store/presets");
    if (!res.ok) throw new Error("Failed to load presets");
    presets = await res.json();
    applyPreset("electronics");
  } catch (err) {
    showToast(err.message, "error");
    applyPreset("custom");
  }
}

async function submitStore(e) {
  e.preventDefault();
  const btn = document.getElementById("launch-btn");

  const products = Array.from(document.querySelectorAll(".product-row")).map((row) => ({
    sku: row.querySelector(".p-sku").value.trim(),
    name: row.querySelector(".p-name").value.trim(),
    category: row.querySelector(".p-cat").value.trim() || "General",
    price: Number(row.querySelector(".p-price").value),
    stock_quantity: Number(row.querySelector(".p-stock").value),
    description: row.querySelector(".p-desc").value.trim(),
  }));

  const faqs = Array.from(document.querySelectorAll(".faq-row")).map((row) => ({
    category: row.querySelector(".f-cat").value.trim() || "General",
    question: row.querySelector(".f-q").value.trim(),
    answer: row.querySelector(".f-a").value.trim(),
    keywords: row.querySelector(".f-kw").value.trim(),
  }));

  if (!products.length) {
    showToast("Add at least one product to ground the AI.", "error");
    return;
  }

  const payload = {
    name: document.getElementById("store-name").value.trim(),
    industry: document.getElementById("store-industry").value.trim() || "E-Commerce",
    currency: document.getElementById("store-currency").value,
    welcome_message: document.getElementById("store-welcome").value.trim(),
    preset: selectedPreset,
    products,
    faqs,
  };

  btn.disabled = true;
  btn.textContent = "Launching workspace…";
  try {
    const res = await fetch("/api/store/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data?.error?.message || `HTTP ${res.status}`);

    document.getElementById("success-title").textContent = `${data.store.name} workspace is live`;
    document.getElementById("success-summary").textContent =
      `Loaded ${data.products_count} product${data.products_count === 1 ? "" : "s"} and ${data.faqs_count} FAQ polic${data.faqs_count === 1 ? "y" : "ies"}. Open your workspace to test grounded answers immediately.`;
    document.getElementById("env-snippet").textContent = data.env_snippet;

    const banner = document.getElementById("success-banner");
    banner.hidden = false;
    banner.scrollIntoView({ behavior: "smooth", block: "start" });
    showToast(`${data.store.name} is ready!`);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Create Store & Open Workspace →";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  loadPresets();

  document.querySelectorAll(".preset-tile").forEach((tile) => {
    tile.addEventListener("click", () => applyPreset(tile.dataset.preset));
  });
  document.getElementById("add-product-row").addEventListener("click", () => {
    document.getElementById("product-rows").appendChild(createProductRow());
  });
  document.getElementById("add-faq-row").addEventListener("click", () => {
    document.getElementById("faq-rows").appendChild(createFaqRow());
  });
  document.getElementById("setup-form").addEventListener("submit", submitStore);
  document.getElementById("copy-env-btn").addEventListener("click", async () => {
    const text = document.getElementById("env-snippet").textContent;
    await navigator.clipboard.writeText(text);
    showToast("Copied .env config snippet");
  });
});
