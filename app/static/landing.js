/* Verity Landing Page — Minimalist Interactions & Calm Scroll Reveals */

const SCENARIOS = {
  oos: {
    customer: '"Is TrailBlazer GTX in stock right now, and how much?"',
    query: "Is TrailBlazer GTX in stock?",
    sku: "ACME-TRL-003",
    price: "$169.50",
    stock: "0 units",
    showBlocked: true,
    hallucination: '"Yes, TrailBlazer GTX is in stock for $129.00!"',
    reason: "BLOCKED · PRICE & STOCK MISMATCH",
    finalNum: "04",
    reply:
      "TrailBlazer GTX (SKU: ACME-TRL-003) is priced at $169.50, but it is currently out of stock (0 units available). Would you like me to notify a manager?",
    foot: "100% deterministic fallback enabled",
  },
  price: {
    customer: '"How much is the CloudRunner Pro and what sizes?"',
    query: "How much is the CloudRunner Pro?",
    sku: "ACME-RUN-001",
    price: "$149.00",
    stock: "18 units",
    showBlocked: true,
    hallucination: '"CloudRunner Pro is on flash sale for $99.00 today."',
    reason: "BLOCKED · UNVERIFIED $99.00 PRICE",
    finalNum: "04",
    reply:
      "CloudRunner Pro (SKU: ACME-RUN-001) is $149.00 and in stock (18 units available) in sizes US 7, 8, 9, 10, 11, 12.",
    foot: "Verified Decimal equality against DB row",
  },
  refund: {
    customer: '"I need a refund on my order, connect me to a manager."',
    query: "I need a refund on my order, connect me to a manager",
    sku: "FAQ-RETURNS",
    price: "30-day window",
    stock: "HIGH PRIORITY",
    showBlocked: false,
    hallucination: "",
    reason: "",
    finalNum: "03",
    reply:
      "I've escalated your refund request to our support manager as high priority. For reference: unworn sneakers can be returned within 30 days for a full refund.",
    foot: "Escalation ticket created + manager notified",
  },
};

const prefersReducedMotion = () =>
  window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function initTheme() {
  const saved = localStorage.getItem("verity_theme_v2") || "dark";
  document.documentElement.setAttribute("data-theme", saved);
  document.getElementById("theme-toggle").addEventListener("click", () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("verity_theme_v2", next);
  });
}

let activeScenario = "oos";
let switchTimer = null;

function animateTraceLine() {
  const beam = document.getElementById("trace-beam");
  if (!beam) return;
  if (prefersReducedMotion()) {
    beam.classList.add("is-active");
    return;
  }
  beam.classList.remove("is-active");
  requestAnimationFrame(() => {
    requestAnimationFrame(() => beam.classList.add("is-active"));
  });
}

function updateScenarioDOM(key) {
  activeScenario = key;
  const data = SCENARIOS[key];
  document.getElementById("proof-customer").textContent = data.customer;
  document.getElementById("proof-sku").textContent = data.sku;
  document.getElementById("proof-price").textContent = data.price;
  document.getElementById("proof-stock").textContent = data.stock;

  const blockedSection = document.getElementById("proof-blocked-section");
  blockedSection.hidden = !data.showBlocked;
  if (data.showBlocked) {
    document.getElementById("proof-hallucination").textContent = data.hallucination;
    document.getElementById("proof-reason").textContent = data.reason;
  }

  document.getElementById("proof-final-num").textContent = data.finalNum;
  document.getElementById("proof-reply").textContent = data.reply;
  document.getElementById("proof-foot-note").textContent = data.foot;

  const liveResult = document.getElementById("proof-live-result");
  liveResult.hidden = true;
  liveResult.textContent = "";

  animateTraceLine();
}

function renderScenario(key, animate = true) {
  document.querySelectorAll(".proof-tab").forEach((tab) => {
    const isActive = tab.dataset.scenario === key;
    tab.classList.toggle("active", isActive);
    tab.setAttribute("aria-selected", String(isActive));
  });

  const body = document.getElementById("proof-body");
  if (!animate || prefersReducedMotion() || !body) {
    updateScenarioDOM(key);
    return;
  }

  if (switchTimer) clearTimeout(switchTimer);
  body.classList.add("is-switching");
  switchTimer = setTimeout(() => {
    updateScenarioDOM(key);
    requestAnimationFrame(() => body.classList.remove("is-switching"));
  }, 160);
}

async function runLiveProof() {
  const btn = document.getElementById("run-live-proof");
  const out = document.getElementById("proof-live-result");
  const scenario = SCENARIOS[activeScenario];

  btn.disabled = true;
  btn.textContent = "Querying API…";
  out.hidden = false;
  out.textContent = "Sending request to POST /api/chat/simulate…";

  try {
    const res = await fetch("/api/chat/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: scenario.query,
        customer_name: "Landing Visitor",
        external_user_id: "web_landing_preview",
      }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    const cited = (data.grounded_products?.length || 0) + (data.grounded_faqs?.length || 0);
    const statusLabel = data.escalated
      ? `ESCALATED #${data.escalation_id}`
      : `GROUNDED OK (${cited} DB record${cited === 1 ? "" : "s"})`;
    out.textContent = `LIVE RESPONSE · ${data.latency_ms}ms · intent=${data.intent} · ${statusLabel}`;
    document.getElementById("proof-reply").textContent = data.reply.replace(/\*\*/g, "");
    animateTraceLine();
  } catch (err) {
    out.textContent = `Live check failed: ${err.message}`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Test live API →";
  }
}

function initScrollMotion() {
  if (prefersReducedMotion()) return;
  if (typeof window.gsap === "undefined" || typeof window.ScrollTrigger === "undefined") {
    return;
  }
  const gsap = window.gsap;
  gsap.registerPlugin(window.ScrollTrigger);

  // Calm 0.9s fade-up reveals (16px translateY)
  gsap.utils.toArray(".reveal").forEach((el) => {
    const isHero = Boolean(el.closest(".hero"));
    gsap.from(el, {
      y: 16,
      opacity: 0,
      duration: 0.9,
      ease: "power2.out",
      clearProps: "transform,opacity",
      ...(isHero
        ? { delay: 0.06 }
        : {
            scrollTrigger: {
              trigger: el,
              start: "top 88%",
              once: true,
            },
          }),
    });
  });

  // Animate vertical trace line when scrolling into view
  window.ScrollTrigger.create({
    trigger: "#proof-panel",
    start: "top 85%",
    once: true,
    onEnter: animateTraceLine,
  });

  // Subtle count-up on the 4 stat counters (0, 7, 3, 26)
  gsap.utils.toArray(".strip-val[data-target]").forEach((el) => {
    const target = Number(el.dataset.target || 0);
    if (target === 0) return;
    const counter = { val: 0 };
    gsap.to(counter, {
      val: target,
      duration: 1.0,
      ease: "power2.out",
      scrollTrigger: {
        trigger: ".rule-strip",
        start: "top 88%",
        once: true,
      },
      onUpdate: () => {
        el.textContent = String(Math.round(counter.val));
      },
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  document.querySelectorAll(".proof-tab").forEach((tab) => {
    tab.addEventListener("click", () => renderScenario(tab.dataset.scenario, true));
  });
  document.getElementById("run-live-proof").addEventListener("click", runLiveProof);

  renderScenario("oos", false);
  initScrollMotion();
});
