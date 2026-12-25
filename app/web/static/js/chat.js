// Support Creatives: the chat screen. Rename in place; more parts come with the composer and the
// message list (SPEC-chat). Uses media.js for uploads and the viewer.
(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);

  // ---------- rename in place ----------
  function startRename() {
    const head = $("#chat-head");
    if (!head) return;
    const form = $(".chat-rename", head);
    const input = $("input[name=title]", form);
    $(".chat-title", head).hidden = true;
    form.hidden = false;
    input.focus();
    input.select();
  }

  function cancelRename() {
    const head = $("#chat-head");
    if (!head) return;
    const form = $(".chat-rename", head);
    const input = $("input[name=title]", form);
    input.value = input.dataset.original;
    input.removeAttribute("aria-invalid");
    const error = $(".err", form);
    if (error) error.remove();
    form.hidden = true;
    $(".chat-title", head).hidden = false;
  }

  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-chat-rename]")) startRename();
    if (event.target.closest("[data-chat-toggle]")) $("#chat").classList.toggle("side-open");
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && event.target.matches(".chat-rename input")) {
      event.preventDefault();
      cancelRename();
    }
  });

  // A refused title comes back as the form with its message: keep typing where it was.
  document.addEventListener("htmx:afterSettle", (event) => {
    if (event.detail.target && event.detail.target.id === "chat-head") {
      const input = $(".chat-rename:not([hidden]) input", event.detail.target);
      if (input) input.focus();
      const title = $(".chat-title h1", event.detail.target);
      if (title && !input) document.title = `${title.textContent} · Support Creatives`;
    }
  });
})();
