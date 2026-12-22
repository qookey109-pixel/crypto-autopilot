// Movement on the page. It runs unless the system asks for less motion or the reader turned
// it off in the bar at the bottom. This file loads before the styles, as theme.js does.
// The page is complete without it: nothing waits out of sight for a movement to show it.
(() => {
  const KEY = "qookey-motion";
  // How long a part of the page keeps the class that starts the movements in it.
  const ENTER_MS = 3_200;
  const COUNT_MS = 1_200;
  const root = document.documentElement;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const timers = new WeakMap();
  const counted = new WeakSet();
  let off = false;

  function readChoice() {
    try { off = window.localStorage.getItem(KEY) === "off"; } catch { /* private mode */ }
  }

  const moving = () => !off && !reduced.matches;

  function apply() {
    root.classList.toggle("moving", moving());
    const button = document.getElementById("motion-switch");
    if (!button) return;
    button.setAttribute("aria-pressed", String(moving()));
    button.querySelector("b").textContent = moving() ? "開" : "關";
    button.disabled = reduced.matches;
    button.title = reduced.matches ? "系統已設定減少動態" : "";
  }

  // Starts the movements in a part of the page that comes on the screen. See motion.css.
  function enter(element) {
    if (!moving()) return;
    clearTimeout(timers.get(element));
    element.classList.add("enter");
    timers.set(element, setTimeout(() => element.classList.remove("enter"), ENTER_MS));
    countIn(element);
  }

  // Each figure counts once, when the reader first sees it.
  function countIn(element) {
    for (const figure of element.querySelectorAll("[data-count]")) {
      if (counted.has(figure) || !figure.offsetParent || !/\d/.test(figure.textContent)) continue;
      counted.add(figure);
      count(figure);
    }
  }

  // Counts from zero up to the first number of the text, and ends on the same text.
  function count(element) {
    const text = element.textContent;
    const [figure, fraction = ""] = text.match(/\d[\d,]*(\.\d+)?/);
    const value = Number(figure.replaceAll(",", ""));
    const digits = Math.max(0, fraction.length - 1);
    const form = { minimumFractionDigits: digits, maximumFractionDigits: digits };
    const show = share => {
      shown = share < 1 ? text.replace(figure, (value * share).toLocaleString("en-US", form)) : text;
      element.textContent = shown;
    };
    let shown;
    show(0);
    const start = performance.now();
    requestAnimationFrame(function step(now) {
      // Newer data has replaced the text.
      if (element.textContent !== shown) return;
      const share = moving() ? Math.min(1, Math.max(0, now - start) / COUNT_MS) : 1;
      show(1 - (1 - share) ** 4);
      if (share < 1) requestAnimationFrame(step);
    });
  }

  // A thin cross follows a mouse over the coloured top of the page.
  function followMouse(area) {
    const cross = document.createElement("div");
    cross.className = "mouse-cross";
    cross.append(document.createElement("i"));
    area.append(cross);
    area.addEventListener("pointermove", event => {
      if (event.pointerType !== "mouse" || !moving()) return;
      const box = area.getBoundingClientRect();
      cross.firstChild.style.transform = `translate(${event.clientX - box.left}px, ${event.clientY - box.top}px)`;
    });
  }

  readChoice();
  apply();
  reduced.addEventListener("change", apply);
  // Other open tabs of the site change with this one.
  window.addEventListener("storage", event => { if (event.key === KEY) { readChoice(); apply(); } });
  document.addEventListener("DOMContentLoaded", () => {
    apply();
    document.getElementById("motion-switch").addEventListener("click", () => {
      off = !off;
      // Without storage the choice still holds for this visit.
      try { window.localStorage.setItem(KEY, off ? "off" : "on"); } catch { /* private mode */ }
      apply();
    });
    followMouse(document.querySelector(".masthead"));
    // The figures arrive a moment after the page.
    const hero = document.querySelector(".hero");
    new MutationObserver(() => { if (hero.classList.contains("enter")) countIn(hero); })
      .observe(hero, { childList: true, subtree: true });
    // A block moves when it first comes on the screen. A page that opens moves as a whole.
    const sight = new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (!isIntersecting) continue;
        sight.unobserve(target);
        if (!target.closest(".view.enter")) enter(target);
      }
    }, { rootMargin: "0px 0px 40px 0px" });
    for (const block of document.querySelectorAll(".view .block")) sight.observe(block);
  });
  globalThis.QookeyMotion = Object.freeze({ enter });
})();
