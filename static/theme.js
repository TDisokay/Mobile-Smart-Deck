"use strict";
(() => {
  const names = {
    "tokyo-night": "Tokyo Night",
    dracula: "Dracula",
    nord: "Nord",
    catppuccin: "Catppuccin",
    daylight: "Daylight",
  };
  function applyTheme(theme) {
    if (!Object.hasOwnProperty.call(names, theme)) theme = "tokyo-night";
    document.documentElement.dataset.theme = theme;
    const name = document.getElementById("theme-name");
    if (name) name.textContent = names[theme].toUpperCase();
    document.querySelectorAll('input[name="deck-theme"]').forEach((input) => {
      input.checked = input.value === theme;
      input.closest("label").classList.toggle("selected", input.checked);
    });
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta)
      meta.content =
        theme === "daylight"
          ? "#f2f5fa"
          : {
              "tokyo-night": "#1a1b26",
              dracula: "#282a36",
              nord: "#2e3440",
              catppuccin: "#1e1e2e",
            }[theme];
  }
  let initial = "tokyo-night";
  try {
    initial = localStorage.getItem("smart-deck-theme") || initial;
  } catch (_) {}
  applyTheme(initial);
  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(document.documentElement.dataset.theme);
    const button = document.getElementById("options-button");
    const panel = document.getElementById("options-panel");
    if (!button || !panel) return;
    function close(focus = false) {
      panel.hidden = true;
      button.setAttribute("aria-expanded", "false");
      if (focus) button.focus();
    }
    button.addEventListener("click", () => {
      panel.hidden = !panel.hidden;
      button.setAttribute("aria-expanded", String(!panel.hidden));
      if (!panel.hidden) panel.querySelector("input:checked").focus();
    });
    panel.addEventListener("change", (event) => {
      if (event.target.name !== "deck-theme") return;
      applyTheme(event.target.value);
      try {
        localStorage.setItem("smart-deck-theme", event.target.value);
      } catch (_) {}
    });
    document.addEventListener("pointerdown", (event) => {
      if (!event.target.closest(".toolbar-options")) close();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !panel.hidden) {
        event.preventDefault();
        close(true);
      }
    });
    document
      .querySelector(".toolbar-options")
      .addEventListener("focusout", (event) => {
        if (
          event.relatedTarget &&
          !event.currentTarget.contains(event.relatedTarget)
        )
          close();
      });
  });
})();
