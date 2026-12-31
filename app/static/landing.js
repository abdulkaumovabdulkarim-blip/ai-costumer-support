/* Verity landing — slow fade-up reveals only. */
(function () {
  const hero = document.querySelector(".hero");
  const items = document.querySelectorAll(".reveal");
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  if (reduce || !("IntersectionObserver" in window)) {
    if (hero) hero.classList.add("in");
    items.forEach((el) => el.classList.add("in"));
    return;
  }

  requestAnimationFrame(() => hero && hero.classList.add("in"));
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((e) => {
        if (e.isIntersecting) {
          e.target.classList.add("in");
          io.unobserve(e.target);
        }
      });
    },
    { threshold: 0.2, rootMargin: "0px 0px -6% 0px" }
  );
  items.forEach((el) => io.observe(el));
})();
