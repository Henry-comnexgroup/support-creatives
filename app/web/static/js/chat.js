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

  // ---------- "đang trả lời" ----------
  // C2: a message still "sending" means the other side (Muse) is working on it. One row of three
  // dots stays last in the list while any is. It is no message (no data-message-id), so polls and
  // older pages pass it by; its class is its own, so ".msg.in" still means a message received.
  function typingRow() {
    const row = document.createElement("div");
    row.className = "chat-typing";
    row.dataset.chatTyping = "";
    row.setAttribute("role", "status");
    const bubble = document.createElement("div");
    bubble.className = "bubble";
    for (let n = 0; n < 3; n += 1) {
      const dot = document.createElement("span");
      dot.className = "dot";
      bubble.append(dot);
    }
    const label = document.createElement("span");
    label.className = "sr-only";
    label.textContent = "Đang trả lời";
    bubble.append(label);
    row.append(bubble);
    return row;
  }

  function updateTyping() {
    const list = $("#chat-messages");
    if (!list) return;
    let row = $("[data-chat-typing]", list);
    if (!list.querySelector('.msg.out[data-status="sending"]')) {
      if (row) row.remove();
      return;
    }
    if (row && row === list.lastElementChild) return;
    const follow = !row && nearBottom(); // a new row at the bottom is kept in view
    if (!row) row = typingRow();
    list.append(row);
    if (follow) scrollToEnd();
  }

  // Every way the list changes (send, poll, a status that changed, "Gửi lại" swapped in by htmx,
  // older messages) is a change of its children: one observer keeps the row right for all of them.
  function watchTyping() {
    const list = $("#chat-messages");
    if (!list) return;
    updateTyping();
    new MutationObserver(updateTyping).observe(list, { childList: true });
  }

  // ---------- composer ----------
  const MAX_ROWS = 8;
  const MAX_FILES = 10;
  const composer = {
    form: null,
    field: null,
    sendButton: null,
    note: null,
    wait: null,
    filesBox: null,
    sending: false,
    files: [], // { el, state: "uploading" | "done" | "error", entry, job, objectUrl, name }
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

  const count = (state) => composer.files.filter((file) => file.state === state).length;

  function canSend() {
    if (composer.sending || count("uploading") || count("error")) return false;
    return composer.field.value.trim().length > 0 || count("done") > 0;
  }

  function updateSendButton() {
    composer.sendButton.disabled = !canSend();
    // while the server takes the message the arrow turns into a spinner
    composer.sendButton.classList.toggle("busy", composer.sending);
    if (composer.sending) composer.sendButton.setAttribute("aria-busy", "true");
    else composer.sendButton.removeAttribute("aria-busy");
    const uploading = count("uploading");
    if (composer.wait) {
      composer.wait.hidden = uploading === 0;
      composer.wait.textContent = uploading ? `Đang tải ${uploading} tệp…` : "";
    }
    composer.filesBox.hidden = composer.files.length === 0;
  }

  function say(text) {
    composer.note.textContent = text || "";
  }

  // The conversation was deleted (in another tab, D28): stop asking for news, keep what was typed.
  let gone = false;
  function conversationGone() {
    gone = true;
    if (!composer.note) return;
    const link = document.createElement("a");
    link.href = "/chat";
    link.textContent = "Về Chat";
    composer.note.replaceChildren("Hội thoại này đã bị xóa. ", link);
  }

  // ---------- attachments ----------
  function chipFor(name) {
    const template = $("template[data-composer-chip]", composer.form);
    const el = template.content.firstElementChild.cloneNode(true);
    el.title = name;
    composer.filesBox.append(el);
    return el;
  }

  function showPicture(file, src, isVideo) {
    const pic = $(".cf-pic", file.el);
    const img = document.createElement("img");
    img.alt = "";
    img.src = src;
    pic.replaceChildren(img);
    $(".cf-play", file.el).hidden = !isVideo;
  }

  function markDone(file, entry) {
    file.state = "done";
    file.entry = entry;
    file.el.dataset.state = "done";
    file.el.dataset.mediaId = entry.id;
    if (entry.thumb_status === "ready") showPicture(file, entry.thumb_url, entry.kind === "video");
    else if (entry.kind === "video") $(".cf-play", file.el).hidden = false;
    if (file.objectUrl && entry.thumb_status === "ready") {
      URL.revokeObjectURL(file.objectUrl);
      file.objectUrl = null;
    }
  }

  function markError(file, message) {
    file.state = "error";
    file.el.dataset.state = "error";
    file.el.title = `${file.name}: ${message}`;
    say(`${file.name}: ${message}`);
  }

  function removeFile(file) {
    if (file.state === "uploading" && file.job) file.job.abort();
    if (file.objectUrl) URL.revokeObjectURL(file.objectUrl);
    file.el.remove();
    composer.files = composer.files.filter((other) => other !== file);
    updateSendButton();
  }

  function addFiles(list, source) {
    const stayDown = nearBottom(); // the previews make the composer taller
    const refused = [];
    let skipped = 0;
    for (const raw of list) {
      if (!window.Media.isMediaFile(raw)) {
        refused.push(raw.name || "tệp dán");
        continue;
      }
      if (composer.files.length >= MAX_FILES) {
        skipped += 1;
        continue;
      }
      const objectUrl = raw.type.startsWith("image/") ? URL.createObjectURL(raw) : null;
      trackUpload(raw, window.Media.upload(raw, { source }), objectUrl);
    }
    const notes = [];
    if (refused.length) notes.push(`Chỉ nhận ảnh và video: ${refused.join(", ")}`);
    if (skipped) notes.push(`Mỗi tin tối đa ${MAX_FILES} tệp`);
    if (notes.length) say(notes.join(". "));
    updateSendButton();
    if (stayDown) scrollToEnd();
  }

  // A file on its way to the store: a chip that follows its upload (started here, or in the
  // add-media modal and handed over still uploading, D29).
  function trackUpload(raw, job, objectUrl) {
    const file = { state: "uploading", name: raw.name || "ảnh dán", entry: null, objectUrl, job };
    file.el = chipFor(file.name);
    if (objectUrl) {
      showPicture(file, objectUrl, false);
    } else {
      const pic = $(".cf-pic", file.el);
      pic.replaceChildren(document.createElement("span"));
      pic.firstChild.className = "cf-video";
    }
    const bar = $(".cf-bar > span", file.el);
    job.onProgress((sent, total) => {
      bar.style.width = `${Math.round((sent / total) * 100)}%`;
    });
    composer.files.push(file);
    job.done.then(
      (entry) => {
        if (composer.files.includes(file)) markDone(file, entry);
        updateSendButton();
      },
      (error) => {
        if (!error.aborted && composer.files.includes(file)) markError(file, error.message);
        updateSendButton();
      },
    );
    updateSendButton();
    return file;
  }

  // A file already in the store (from the viewer): attached at once, nothing to upload.
  function addEntry(entry) {
    if (!composer.form || !composer.form.hasAttribute("data-can-upload")) return false;
    if (composer.files.some((file) => file.entry && file.entry.id === entry.id)) return true;
    if (composer.files.length >= MAX_FILES) {
      say(`Mỗi tin tối đa ${MAX_FILES} tệp`);
      return false;
    }
    const stayDown = nearBottom();
    const file = { state: "done", name: entry.name, entry, objectUrl: null, job: null };
    file.el = chipFor(entry.name);
    composer.files.push(file);
    markDone(file, entry);
    updateSendButton();
    if (stayDown) scrollToEnd();
    composer.field.focus();
    return true;
  }

  function clearFiles() {
    for (const file of composer.files) {
      if (file.objectUrl) URL.revokeObjectURL(file.objectUrl);
      file.el.remove();
    }
    composer.files = [];
  }

  async function send() {
    if (!canSend()) return;
    composer.sending = true;
    updateSendButton();
    say("");
    const body = new URLSearchParams({ body: composer.field.value });
    for (const file of composer.files) body.append("media_ids", String(file.entry.id));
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
      if (response.status === 404) {
        conversationGone();
      } else if (response.ok) {
        appendMessages(await response.text());
        composer.field.value = "";
        clearFiles();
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

  function setUpDrop(form) {
    const area = $(".chat-main");
    if (!area || !form.hasAttribute("data-can-upload")) return;
    let depth = 0;
    const carriesFiles = (event) => [...(event.dataTransfer?.types || [])].includes("Files");
    area.addEventListener("dragenter", (event) => {
      if (!carriesFiles(event)) return;
      event.preventDefault();
      depth += 1;
      area.classList.add("dropping");
    });
    area.addEventListener("dragover", (event) => {
      if (carriesFiles(event)) event.preventDefault();
    });
    area.addEventListener("dragleave", () => {
      depth = Math.max(0, depth - 1);
      if (!depth) area.classList.remove("dropping");
    });
    area.addEventListener("drop", (event) => {
      if (!carriesFiles(event)) return;
      event.preventDefault();
      depth = 0;
      area.classList.remove("dropping");
      addFiles(event.dataTransfer.files, "upload");
    });
  }

  function setUpComposer() {
    const form = $("#composer");
    if (!form) return;
    composer.form = form;
    composer.field = $("textarea[name=body]", form);
    composer.sendButton = $(".composer-send", form);
    composer.note = $(".composer-note", form);
    composer.wait = $("[data-composer-wait]", form);
    composer.filesBox = $("[data-composer-files]", form);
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
    if (form.hasAttribute("data-can-upload")) {
      // "+" opens the add-media modal (D29): the upload area on top, the media store below
      $("[data-composer-add]", form).addEventListener("click", () => {
        window.Media.openPicker({
          max: MAX_FILES - composer.files.length,
          exclude: composer.files.filter((file) => file.entry).map((file) => file.entry.id),
          onPick: (picks) => {
            const stayDown = nearBottom();
            for (const pick of picks) {
              if (pick.entry) addEntry(pick.entry);
              else if (composer.files.length < MAX_FILES) trackUpload(pick.file, pick.job, pick.objectUrl);
              else pick.job.abort();
            }
            if (stayDown) scrollToEnd();
            composer.field.focus();
          },
        });
      });
      // a paste in the text box still attaches at once, without the modal
      composer.field.addEventListener("paste", (event) => {
        const files = event.clipboardData ? [...event.clipboardData.files] : [];
        if (!files.length) return;
        if (!event.clipboardData.types.includes("text/plain")) event.preventDefault();
        addFiles(files, "paste");
      });
    }
    form.addEventListener("click", (event) => {
      const remove = event.target.closest("[data-composer-remove]");
      if (!remove) return;
      const file = composer.files.find((other) => other.el === remove.closest(".cf"));
      if (file) removeFile(file);
    });
    setUpDrop(form);
    autosize();
    updateSendButton();
    scrollToEnd();
  }

  window.Chat = { addEntry };

  // D36: "Dùng làm ảnh tham chiếu" on an image of a message attaches that stored file to the
  // composer, as the viewer's "Đưa vào tin nhắn" does: no upload, no copy.
  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-media-reuse]");
    if (!button || !composer.form) return;
    event.preventDefault();
    let entry;
    try {
      entry = JSON.parse(button.dataset.entry || "");
    } catch {
      return;
    }
    if (addEntry(entry)) say("");
  });

  // The viewer opened from a message offers to attach the file it shows (SPEC-chat 7), to whoever
  // may attach files. Deferred scripts run once the page is parsed, so the composer is there.
  if (window.Media && document.querySelector("#composer[data-can-upload]")) {
    window.Media.listActions.chat = [
      {
        label: "Đưa vào tin nhắn",
        onClick: (entry, viewer) => {
          viewer.close({ focus: composer.field });
          addEntry(entry);
        },
      },
    ];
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

  // C3 (muse-bridge): outgoing messages still "sending" are asked for again on every poll. A status
  // change replaces the whole bubble; only the note changing updates that one line, so files do
  // not reload every few seconds.
  async function refreshSending(url) {
    const list = $("#chat-messages");
    const ids = list ? [...list.querySelectorAll('.msg.out[data-status="sending"]')].map((m) => m.dataset.messageId) : [];
    if (!ids.length) return;
    const response = await fetch(`${url}/state?ids=${ids.join(",")}`, { credentials: "same-origin" });
    if (!response.ok) return;
    const template = document.createElement("template");
    template.innerHTML = await response.text();
    template.content.querySelectorAll(".msg[data-message-id]").forEach((fresh) => {
      const current = document.getElementById(fresh.id);
      if (!current) return;
      if (current.dataset.status !== fresh.dataset.status) {
        current.replaceWith(fresh);
        settle(list);
        return;
      }
      const stack = $(".msg-stack", current);
      const before = $(".msg-note", current);
      const after = $(".msg-note", fresh);
      if (after && before) before.textContent = after.textContent;
      else if (after && stack) stack.append(after);
      else if (before) before.remove();
    });
  }

  function showNewButton(show) {
    const button = $("[data-chat-new]");
    if (button) button.hidden = !show;
  }

  async function poll() {
    const url = messagesUrl();
    if (!url || gone || polling || document.visibilityState !== "visible") return;
    polling = true;
    try {
      const response = await fetch(`${url}?after=${lastMessageId()}`, { credentials: "same-origin" });
      if (response.status === 404) {
        conversationGone();
        return;
      }
      if (!response.ok) return;
      const html = await response.text();
      const stayDown = nearBottom();
      if (appendMessages(html)) {
        if (stayDown) scrollToEnd();
        else showNewButton(true);
        refreshConversations();
      }
      await refreshSending(url);
    } catch {
      // offline for a moment: the next poll tries again
    } finally {
      polling = false;
    }
  }

  function setUpMessages() {
    const scroller = $("#chat-scroll");
    if (!scroller || !messagesUrl()) return;
    watchTyping();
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
