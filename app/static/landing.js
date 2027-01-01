/* Verity landing — Lenis smooth scroll + staggered IntersectionObserver reveals. */
(function () {
  const header = document.querySelector(".site-header");
  const hero = document.querySelector(".hero");
  const reveals = document.querySelectorAll(".reveal");
  const table = document.querySelector(".compare-table");
  const rows = table ? Array.from(table.querySelectorAll("tbody tr")) : [];
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* Adaptive glassmorphism header on scroll */
  if (header) {
    const syncHeader = () => header.classList.toggle("scrolled", window.scrollY >= 20);
    syncHeader();
    window.addEventListener("scroll", syncHeader, { passive: true });
  }

  if (reduce) {
    if (hero) hero.classList.add("in");
    reveals.forEach((el) => el.classList.add("in"));
    rows.forEach((r) => r.classList.add("row-in"));
    return;
  }

  /* 1. Lenis inertial smooth scrolling */
  let lenis = null;
  if (typeof window.Lenis === "function") {
    lenis = new window.Lenis({
      duration: 1.15,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
      touchMultiplier: 1.2,
    });

    function raf(time) {
      lenis.raf(time);
      requestAnimationFrame(raf);
    }
    requestAnimationFrame(raf);

    /* Smooth anchor links in header */
    document.querySelectorAll('a[href^="#"]').forEach((link) => {
      link.addEventListener("click", (e) => {
        const href = link.getAttribute("href");
        if (!href) return;
        e.preventDefault();
        if (href === "#") {
          lenis.scrollTo(0);
          return;
        }
        const target = document.querySelector(href);
        if (target) lenis.scrollTo(target, { offset: -72 });
      });
    });
  }

  /* 2. Hero entrance */
  requestAnimationFrame(() => hero && hero.classList.add("in"));

  if (!("IntersectionObserver" in window)) {
    reveals.forEach((el) => el.classList.add("in"));
    rows.forEach((r) => r.classList.add("row-in"));
    return;
  }

  /* 3. Section & 4-step cascade reveals */
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.16, rootMargin: "0px 0px -6% 0px" }
  );
  reveals.forEach((el) => io.observe(el));

  /* 4. Sequential row highlight for Why Verity table */
  if (table && rows.length) {
    const tableIO = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          rows.forEach((row, i) => {
            setTimeout(() => {
              row.classList.add("row-in", "row-pulse");
              setTimeout(() => row.classList.remove("row-pulse"), 520);
            }, i * 110);
          });
          tableIO.unobserve(table);
        });
      },
      { threshold: 0.22 }
    );
    tableIO.observe(table);
  }
})();
