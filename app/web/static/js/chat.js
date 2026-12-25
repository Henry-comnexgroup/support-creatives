// Support Creatives: the chat screen (SPEC-chat): rename in place, the composer, the message list.
// Uses media.js for uploads and the viewer.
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

  // ---------- messages ----------
  const csrfToken = () => {
    try {
      return JSON.parse(document.body.getAttribute("hx-headers") || "{}")["X-CSRF-Token"] || "";
    } catch {
      return "";
    }
  };

  function scrollToEnd() {
    const scroller = $("#chat-scroll");
    if (scroller) scroller.scrollTop = scroller.scrollHeight;
  }

  function appendMessages(html) {
    const list = $("#chat-messages");
    if (!list) return;
    const none = $(".chat-none", list);
    if (none) none.remove();
    list.insertAdjacentHTML("beforeend", html);
    if (window.htmx) window.htmx.process(list);
    if (window.Media) window.Media.fillMissing(list);
  }

  function refreshConversations() {
    if (window.htmx) window.htmx.trigger(document.body, "chatConversationsChanged");
  }

  // ---------- composer ----------
  const MAX_ROWS = 8;
  const composer = {
    form: null,
    field: null,
    sendButton: null,
    note: null,
    sending: false,
  };

  // Grow with the text up to MAX_ROWS lines, then scroll inside.
  function autosize() {
    const field = composer.field;
    const style = getComputedStyle(field);
    const line = parseFloat(style.lineHeight) || 22;
    const max = line * MAX_ROWS + parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
    field.style.height = "auto";
    field.style.height = `${Math.min(field.scrollHeight, max)}px`;
    field.style.overflowY = field.scrollHeight > max ? "auto" : "hidden";
  }

  function canSend() {
    return !composer.sending && composer.field.value.trim().length > 0;
  }

  function updateSendButton() {
    composer.sendButton.disabled = !canSend();
  }

  function say(text) {
    composer.note.textContent = text || "";
  }

  async function send() {
    if (!canSend()) return;
    composer.sending = true;
    updateSendButton();
    say("");
    const body = new URLSearchParams({ body: composer.field.value });
    try {
      const response = await fetch(composer.form.action, {
        method: "POST",
        headers: {
          "X-CSRF-Token": csrfToken(),
          "Content-Type": "application/x-www-form-urlencoded",
        },
        body,
        credentials: "same-origin",
      });
      if (response.ok) {
        appendMessages(await response.text());
        composer.field.value = "";
        autosize();
        scrollToEnd();
        refreshConversations();
      } else {
        let message = "Chưa gửi được tin, hãy thử lại.";
        try {
          message = (await response.json()).error || message;
        } catch {
          // not JSON: keep the generic message
        }
        say(message);
      }
    } catch {
      say("Mất kết nối, tin chưa được gửi. Nội dung vẫn còn trong ô nhập.");
    } finally {
      composer.sending = false;
      updateSendButton();
      composer.field.focus();
    }
  }

  function setUpComposer() {
    const form = $("#composer");
    if (!form) return;
    composer.form = form;
    composer.field = $("textarea[name=body]", form);
    composer.sendButton = $(".composer-send", form);
    composer.note = $(".composer-note", form);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      send();
    });
    composer.field.addEventListener("input", () => {
      autosize();
      updateSendButton();
    });
    composer.field.addEventListener("keydown", (event) => {
      // Enter sends; Shift+Enter is a new line; Enter that ends a Vietnamese IME word is not a send
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
        event.preventDefault();
        send();
      }
    });
    autosize();
    updateSendButton();
    scrollToEnd();
  }

  document.addEventListener("DOMContentLoaded", setUpComposer);
})();
