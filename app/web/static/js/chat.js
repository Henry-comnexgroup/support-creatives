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

  // Parse server HTML, leaving out messages already on screen (a poll may cross a send).
  function fragment(html) {
    const template = document.createElement("template");
    template.innerHTML = html;
    template.content.querySelectorAll(".msg[data-message-id]").forEach((message) => {
      if (!document.getElementById(message.id)) return;
      const mark = message.previousElementSibling;
      if (mark && mark.classList.contains("chat-sep")) mark.remove();
      message.remove();
    });
    return template.content;
  }

  function settle(list) {
    if (window.htmx) window.htmx.process(list);
    if (window.Media) window.Media.fillMissing(list);
  }

  function appendMessages(html) {
    const list = $("#chat-messages");
    if (!list) return 0;
    const content = fragment(html);
    const added = content.querySelectorAll(".msg").length;
    if (!added) return 0;
    const none = $(".chat-none", list);
    if (none) none.remove();
    list.append(content);
    settle(list);
    return added;
  }

  function lastMessageId() {
    const ids = [...document.querySelectorAll("#chat-messages .msg[data-message-id]")].map((m) =>
      Number(m.dataset.messageId),
    );
    return ids.length ? Math.max(...ids) : 0;
  }

  function nearBottom() {
    const scroller = $("#chat-scroll");
    return !scroller || scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 80;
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

  // ---------- older messages, newer messages ----------
  const POLL_MS = 5000;
  let loadingOlder = false;
  let polling = false;

  function messagesUrl() {
    const chat = $("#chat");
    return chat && chat.dataset.conversationId ? `/chat/${chat.dataset.conversationId}/messages` : null;
  }

  async function loadOlder() {
    const list = $("#chat-messages");
    const scroller = $("#chat-scroll");
    const first = list && $(".msg[data-message-id]", list);
    if (loadingOlder || !first || list.dataset.hasOlder !== "true") return;
    loadingOlder = true;
    list.classList.add("loading-older");
    try {
      const response = await fetch(`${messagesUrl()}?before=${first.dataset.messageId}`, {
        credentials: "same-origin",
      });
      if (!response.ok) return;
      list.dataset.hasOlder = response.headers.get("X-Has-More") === "1" ? "true" : "false";
      const content = fragment(await response.text());
      const height = scroller.scrollHeight;
      list.prepend(content);
      scroller.scrollTop += scroller.scrollHeight - height; // keep the message being read in place
      settle(list);
    } finally {
      loadingOlder = false;
      list.classList.remove("loading-older");
    }
  }

  function showNewButton(show) {
    const button = $("[data-chat-new]");
    if (button) button.hidden = !show;
  }

  async function poll() {
    const url = messagesUrl();
    if (!url || polling || document.visibilityState !== "visible") return;
    polling = true;
    try {
      const response = await fetch(`${url}?after=${lastMessageId()}`, { credentials: "same-origin" });
      if (!response.ok) return;
      const html = await response.text();
      const stayDown = nearBottom();
      if (appendMessages(html)) {
        if (stayDown) scrollToEnd();
        else showNewButton(true);
        refreshConversations();
      }
    } catch {
      // offline for a moment: the next poll tries again
    } finally {
      polling = false;
    }
  }

  function setUpMessages() {
    const scroller = $("#chat-scroll");
    if (!scroller || !messagesUrl()) return;
    scroller.addEventListener("scroll", () => {
      if (scroller.scrollTop < 120) loadOlder();
      if (nearBottom()) showNewButton(false);
    });
    document.addEventListener("click", (event) => {
      if (event.target.closest("[data-chat-new]")) {
        scrollToEnd();
        showNewButton(false);
      }
    });
    setInterval(poll, POLL_MS);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") poll();
    });
  }

  document.addEventListener("DOMContentLoaded", setUpMessages);
})();
