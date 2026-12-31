/* Verity Landing Page — Telemetry Stage & GSAP Choreography */

const SCENARIOS = {
  oos: {
    customer: '"Is TrailBlazer GTX in stock right now, and how much?"',
    query: "Is TrailBlazer GTX in stock?",
    sku: "ACME-TRL-003",
    price: "$169.50",
    stock: "0 units",
    stockClass: "db-stock-err",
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
    stockClass: "db-stock-ok",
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
    stockClass: "db-stock-err",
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

function positionTabIndicator(activeTab) {
  const indicator = document.querySelector(".proof-tabs-indicator");
  const container = document.querySelector(".proof-tabs");
  if (!indicator || !container || !activeTab) return;
  const cRect = container.getBoundingClientRect();
  const tRect = activeTab.getBoundingClientRect();
  indicator.style.width = `${tRect.width}px`;
  indicator.style.transform = `translateX(${tRect.left - cRect.left - 3}px)`;
}

function replayTelemetryEffects(showBlocked) {
  const beam = document.getElementById("trace-beam");
  const glitchWrap = document.getElementById("glitch-wrap");

  if (beam) {
    beam.classList.remove("is-active");
    void beam.offsetWidth;
    beam.classList.add("is-active");
  }

  if (glitchWrap && showBlocked) {
    glitchWrap.classList.remove("is-glitching");
    void glitchWrap.offsetWidth;
    glitchWrap.classList.add("is-glitching");
  }
}

function updateScenarioDOM(key) {
  activeScenario = key;
  const data = SCENARIOS[key];
  document.getElementById("proof-customer").textContent = data.customer;
  document.getElementById("proof-sku").textContent = data.sku;
  document.getElementById("proof-price").textContent = data.price;

  const stockEl = document.getElementById("proof-stock");
  stockEl.textContent = data.stock;
  stockEl.className = data.stockClass;

  const blockedSection = document.getElementById("proof-blocked-section");
  blockedSection.hidden = !data.showBlocked;
  if (data.showBlocked) {
    const hEl = document.getElementById("proof-hallucination");
    hEl.textContent = data.hallucination;
    hEl.setAttribute("data-text", data.hallucination);
    document.getElementById("proof-reason").textContent = data.reason;
  }

  document.getElementById("proof-final-num").textContent = data.finalNum;
  document.getElementById("proof-reply").textContent = data.reply;
  document.getElementById("proof-foot-note").textContent = data.foot;

  const liveResult = document.getElementById("proof-live-result");
  liveResult.hidden = true;
  liveResult.textContent = "";

  replayTelemetryEffects(data.showBlocked);
}

function renderScenario(key, animate = true) {
  const tabs = document.querySelectorAll(".proof-tab");
  let activeTab = null;
  tabs.forEach((tab) => {
    const isActive = tab.dataset.scenario === key;
    tab.classList.toggle("active", isActive);
    tab.setAttribute("aria-selected", String(isActive));
    if (isActive) activeTab = tab;
  });
  positionTabIndicator(activeTab);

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
  }, 150);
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
    replayTelemetryEffects(scenario.showBlocked);
  } catch (err) {
    out.textContent = `Live check failed: ${err.message}`;
  } finally {
    btn.disabled = false;
    btn.textContent = "Test live API →";
  }
}

/* Smooth 60fps 3D parallax tilt + specular sheen (desktop fine pointers only) */
function initTelemetryTilt() {
  if (prefersReducedMotion()) return;
  if (!window.matchMedia("(pointer: fine)").matches) return;

  const stage = document.querySelector(".proof-stage");
  const panel = document.getElementById("proof-panel");
  if (!stage || !panel) return;

  let targetRX = 0;
  let targetRY = 0;
  let currRX = 0;
  let currRY = 0;
  let rafId = null;
  const MAX_TILT = 5;

  const tick = () => {
    currRX += (targetRX - currRX) * 0.09;
    currRY += (targetRY - currRY) * 0.09;
    panel.style.transform = `rotateX(${currRX.toFixed(3)}deg) rotateY(${currRY.toFixed(3)}deg)`;

    if (
      Math.abs(targetRX - currRX) > 0.01 ||
      Math.abs(targetRY - currRY) > 0.01
    ) {
      rafId = requestAnimationFrame(tick);
    } else {
      rafId = null;
    }
  };

  stage.addEventListener("mousemove", (e) => {
    const rect = stage.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    targetRY = (px - 0.5) * (MAX_TILT * 2);
    targetRX = (0.5 - py) * (MAX_TILT * 2);
    panel.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
    panel.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
    if (!rafId) rafId = requestAnimationFrame(tick);
  });

  stage.addEventListener("mouseleave", () => {
    targetRX = 0;
    targetRY = 0;
    if (!rafId) rafId = requestAnimationFrame(tick);
  });
}

/* GSAP + ScrollTrigger Choreography */
function initMotionChoreography() {
  if (typeof window.gsap === "undefined" || typeof window.ScrollTrigger === "undefined") {
    return;
  }
  const gsap = window.gsap;
  gsap.registerPlugin(window.ScrollTrigger);

  const mm = gsap.matchMedia();
  mm.add("(prefers-reduced-motion: no-preference)", () => {
    // Hero masked headline reveal + staggered copy/stage entrance
    const heroTl = gsap.timeline({ defaults: { ease: "power3.out" } });
    heroTl
      .from(".hero-title .reveal-line", {
        yPercent: 112,
        opacity: 0,
        duration: 0.78,
        stagger: 0.08,
        clearProps: "transform,opacity",
      })
      .from(
        ".hero-stagger",
        {
          y: 18,
          opacity: 0,
          duration: 0.65,
          stagger: 0.075,
          clearProps: "transform,opacity",
        },
        "-=0.48"
      );

    // Subtle emerald spotlight drift
    gsap.to(".hero-spotlight", {
      y: 26,
      scale: 1.04,
      duration: 6,
      ease: "sine.inOut",
      yoyo: true,
      repeat: -1,
    });

    // Masked section headings on scroll
    gsap.utils.toArray(".section-head h2").forEach((heading) => {
      const lines = heading.querySelectorAll(".reveal-line");
      if (!lines.length) return;
      gsap.from(lines, {
        yPercent: 108,
        opacity: 0,
        duration: 0.7,
        stagger: 0.08,
        ease: "power3.out",
        clearProps: "transform,opacity",
        scrollTrigger: {
          trigger: heading,
          start: "top 86%",
          once: true,
        },
      });
    });

    // Stat counters count-up animation (0, 7, 3, 26)
    gsap.utils.toArray(".strip-val[data-target]").forEach((el) => {
      const target = Number(el.dataset.target || 0);
      if (target === 0) {
        gsap.from(el, {
          opacity: 0.25,
          y: 8,
          duration: 0.7,
          ease: "power2.out",
          clearProps: "transform,opacity",
          scrollTrigger: {
            trigger: ".rule-strip",
            start: "top 88%",
            once: true,
          },
        });
        return;
      }
      const counter = { val: 0 };
      gsap.to(counter, {
        val: target,
        duration: 1.15,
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

    // 3-step pipeline stagger
    gsap.from(".step-col", {
      y: 24,
      opacity: 0,
      duration: 0.65,
      stagger: 0.1,
      ease: "power3.out",
      clearProps: "transform,opacity",
      scrollTrigger: {
        trigger: ".steps-grid",
        start: "top 84%",
        once: true,
      },
    });

    // Comparison table rows reveal
    gsap.from(".compare-table tbody tr", {
      x: -14,
      opacity: 0,
      duration: 0.5,
      stagger: 0.06,
      ease: "power2.out",
      clearProps: "transform,opacity",
      scrollTrigger: {
        trigger: ".compare-table",
        start: "top 85%",
        once: true,
      },
    });

    // Bottom path panels reveal
    gsap.from(".path-panel", {
      y: 24,
      opacity: 0,
      duration: 0.65,
      stagger: 0.12,
      ease: "power3.out",
      clearProps: "transform,opacity",
      scrollTrigger: {
        trigger: ".paths-grid",
        start: "top 85%",
        once: true,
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

  window.addEventListener("resize", () => {
    const active = document.querySelector(".proof-tab.active");
    positionTabIndicator(active);
  });

  renderScenario("oos", false);
  // Ensure indicator aligns accurately after web fonts settle
  requestAnimationFrame(() => positionTabIndicator(document.querySelector(".proof-tab.active")));
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() =>
      positionTabIndicator(document.querySelector(".proof-tab.active"))
    );
  }

  initTelemetryTilt();
  initMotionChoreography();
});
