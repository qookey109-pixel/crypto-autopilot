// The chosen theme. This file loads before the styles, so the page never flashes in another
// theme. A first visit follows the system: 暗色 in dark mode, otherwise 晴黃.
(() => {
  const KEY = "qookey-theme";
  // Each theme's class and the colour of the browser's own bar.
  const THEMES = { sun: ["", "#ffe27a"], lime: ["th-lime", "#b2efd6"], dark: ["th-dark", "#15171c"] };
  const root = document.documentElement;

  function saved() {
    try {
      const theme = window.localStorage.getItem(KEY);
      return Object.hasOwn(THEMES, theme) ? theme : null;
    } catch {
      return null;
    }
  }

  function apply(theme) {
    for (const [name] of Object.values(THEMES)) if (name) root.classList.remove(name);
    const [name, colour] = THEMES[theme];
    if (name) root.classList.add(name);
    document.querySelector('meta[name="theme-color"]').content = colour;
    for (const button of document.querySelectorAll("button[data-theme]")) {
      button.setAttribute("aria-pressed", String(button.dataset.theme === theme));
    }
  }

  const current = () => saved() ?? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "sun");
  apply(current());
  // An address such as #chart would show the overview until app.js opens the right page. The
  // page stays empty for that moment. It shows in any case once everything is loaded.
  if (window.location.hash.length > 1) {
    root.classList.add("opening-page");
    window.addEventListener("load", () => root.classList.remove("opening-page"));
  }
  document.addEventListener("DOMContentLoaded", () => {
    apply(current());
    for (const button of document.querySelectorAll("button[data-theme]")) {
      button.addEventListener("click", () => {
        // Without storage the theme still changes for this visit.
        try { window.localStorage.setItem(KEY, button.dataset.theme); } catch { /* private mode */ }
        apply(button.dataset.theme);
      });
    }
  });
  // Other open tabs of the site change with this one.
  window.addEventListener("storage", event => { if (event.key === KEY) apply(current()); });
})();
