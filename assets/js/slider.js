// Winners slider: previous/next buttons, dots and gentle autoplay.
// Without JavaScript the slides still scroll sideways and the dots link to each slide.
document.querySelectorAll("[data-slider]").forEach((slider) => {
  const track = slider.querySelector(".slides");
  const slides = [...track.children];
  const dots = [...slider.querySelectorAll(".dot")];
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let current = 0;
  let timer = null;

  const go = (i) => {
    current = (i + slides.length) % slides.length;
    track.scrollTo({ left: slides[current].offsetLeft - track.offsetLeft, behavior: reduce ? "auto" : "smooth" });
  };
  const mark = () => dots.forEach((d, i) => d.setAttribute("aria-current", i === current ? "true" : "false"));

  slider.querySelector("[data-prev]").addEventListener("click", () => { stop(); go(current - 1); });
  slider.querySelector("[data-next]").addEventListener("click", () => { stop(); go(current + 1); });
  dots.forEach((d, i) => d.addEventListener("click", (e) => { e.preventDefault(); stop(); go(i); }));
  track.addEventListener("keydown", (e) => {
    if (e.key === "ArrowRight") { e.preventDefault(); stop(); go(current + 1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); stop(); go(current - 1); }
  });

  const seen = new IntersectionObserver((entries) => {
    entries.forEach((en) => { if (en.isIntersecting) { current = slides.indexOf(en.target); mark(); } });
  }, { root: track, threshold: 0.6 });
  slides.forEach((s) => seen.observe(s));

  const start = () => { if (!reduce && !timer) timer = setInterval(() => go(current + 1), 6000); };
  const stop = () => { clearInterval(timer); timer = null; };
  slider.addEventListener("mouseenter", stop);
  slider.addEventListener("focusin", stop);
  slider.addEventListener("mouseleave", start);
  slider.addEventListener("play", stop, true);
  new IntersectionObserver(([en]) => (en.isIntersecting ? start() : stop()), { threshold: 0.3 }).observe(slider);
  mark();
});

// Home hero slideshow: the first photos come with the page; fetch the rest one at a time, in order.
(() => {
  const waiting = [...document.querySelectorAll(".hero-slide img[data-src]")];
  if (!waiting.length) return;
  const next = () => {
    const img = waiting.shift();
    if (!img) return;
    img.addEventListener("load", next, { once: true });
    img.addEventListener("error", next, { once: true });
    img.src = img.dataset.src;
    img.removeAttribute("data-src");
  };
  if (document.readyState === "complete") next();
  else window.addEventListener("load", next, { once: true });
})();
