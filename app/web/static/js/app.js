// Support Creatives: small vanilla helpers for the side panel, confirm dialog, toasts and popovers.
(() => {
  "use strict";

  const $ = (selector) => document.querySelector(selector);
  const FOCUSABLE =
    'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), ' +
    'select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

  // ---------- side panel ----------
  let returnFocusTo = null;

  function openPanel() {
    const panel = $("#panel");
    if (!panel) return;
    if (panel.hidden) returnFocusTo = document.activeElement;
    panel.hidden = false;
    $("#panel-backdrop").hidden = false;
    document.body.classList.add("panel-open");
    const first = panel.querySelector("[autofocus]") || panel.querySelector("input, select, textarea");
    (first || panel).focus();
  }

  function closePanel() {
    const panel = $("#panel");
    if (!panel || panel.hidden) return;
    panel.hidden = true;
    $("#panel-backdrop").hidden = true;
    document.body.classList.remove("panel-open");
    $("#panel-body").replaceChildren();
    if (returnFocusTo && document.contains(returnFocusTo)) returnFocusTo.focus();
    returnFocusTo = null;
  }

  function keepFocusInside(event, root) {
    const items = [...root.querySelectorAll(FOCUSABLE)].filter((el) => el.offsetParent !== null);
    if (items.length === 0) {
      event.preventDefault();
      root.focus();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === root)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  // afterSettle, not afterSwap: htmx focuses [autofocus] while settling, so opening (and focusing)
  // only after that leaves a single focus move and keystrokes never jump to another field.
  // Only when the panel received content: a save answered with HX-Reswap: none still settles
  // #panel-body, and must not reopen the panel that sc:panel-close just closed.
  document.addEventListener("htmx:afterSettle", (event) => {
    const target = event.detail.target;
    if (target && target.id === "panel-body" && target.childElementCount > 0) openPanel();
  });
  // Close on the next tick: htmx fires the HX-Trigger events one after another on the element
  // inside the panel; emptying the panel now would detach it before the later events
  // (usersChanged, rolesChanged) bubble up to <body>.
  document.addEventListener("sc:panel-close", () => setTimeout(closePanel, 0));

  // ---------- confirm dialog ----------
  // tone "primary" is for confirmations that destroy nothing (clone); the default is red.
  function askConfirm(message, okLabel, tone) {
    const dialog = $("#confirm-dialog");
    if (!dialog || typeof dialog.showModal !== "function") {
      return Promise.resolve(window.confirm(message));
    }
    $("#confirm-message").textContent = message;
    const ok = $("#confirm-ok");
    ok.textContent = okLabel || "Xóa";
    ok.classList.toggle("primary", tone === "primary");
    ok.classList.toggle("danger", tone !== "primary");
    ok.classList.toggle("solid", tone !== "primary");
    dialog.returnValue = "";
    dialog.showModal();
    $("#confirm-ok").focus();
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => resolve(dialog.returnValue === "ok"), { once: true });
    });
  }

  // Elements with hx-confirm get our dialog instead of window.confirm.
  document.addEventListener("htmx:confirm", (event) => {
    if (!event.detail.question) return;
    event.preventDefault();
    const okLabel = event.detail.elt.getAttribute("data-confirm-ok");
    const tone = event.detail.elt.getAttribute("data-confirm-tone");
    askConfirm(event.detail.question, okLabel, tone).then((ok) => {
      if (ok) event.detail.issueRequest(true);
    });
  });

  // Plain forms: <form data-confirm="..." data-confirm-ok="...">.
  document.addEventListener("submit", (event) => {
    const form = event.target.closest("form[data-confirm]");
    if (!form || form.dataset.confirmed === "1") return;
    event.preventDefault();
    askConfirm(form.dataset.confirm, form.dataset.confirmOk, form.dataset.confirmTone).then((ok) => {
      if (!ok) return;
      form.dataset.confirmed = "1";
      form.requestSubmit(event.submitter || undefined);
    });
  });

  // ---------- toasts ----------
  const TOAST_MS = 4000;

  function dismissToast(toast) {
    toast.classList.add("leaving");
    setTimeout(() => toast.remove(), 160);
  }

  function armToast(toast) {
    setTimeout(() => dismissToast(toast), TOAST_MS);
  }

  function showToast(message, tone) {
    const region = $("#toasts");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = `toast ${tone || "success"}`;
    const text = document.createElement("span");
    text.textContent = message;
    const close = document.createElement("button");
    close.type = "button";
    close.className = "toast-x";
    close.setAttribute("aria-label", "Đóng thông báo");
    close.setAttribute("data-toast-close", "");
    close.textContent = "×";
    toast.append(text, close);
    region.append(toast);
    armToast(toast);
  }

  document.addEventListener("sc:toast", (event) => showToast(event.detail.message, event.detail.tone));
  document.querySelectorAll("#toasts .toast").forEach(armToast);

  // ---------- copy ----------
  // The Clipboard API only exists on HTTPS pages and on localhost; the app is often opened over
  // plain http by IP inside a network, so fall back to a hidden textarea and execCommand.
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise((resolve, reject) => {
      const previous = document.activeElement;
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.cssText = "position:fixed;top:0;left:0;opacity:0;";
      ($("#panel") || document.body).appendChild(area);
      area.select();
      let copied = false;
      try {
        copied = document.execCommand("copy");
      } catch (error) {
        copied = false;
      }
      area.remove();
      if (previous && previous.focus) previous.focus();
      if (copied) resolve();
      else reject(new Error("copy failed"));
    });
  }

  // ---------- countdowns ----------
  // <b data-countdown="N">: counts down from N seconds in the browser (the server sent N when it
  // rendered), and marks its .totp-left parent "low" for the last five seconds.
  function tickCountdowns() {
    const now = Date.now();
    document.querySelectorAll("[data-countdown]").forEach((el) => {
      if (!el.dataset.countdownEnd) {
        el.dataset.countdownEnd = String(now + Number(el.dataset.countdown) * 1000);
      }
      const left = Math.max(0, Math.ceil((Number(el.dataset.countdownEnd) - now) / 1000));
      if (el.textContent !== String(left)) el.textContent = String(left);
      const holder = el.closest(".totp-left");
      if (holder) holder.classList.toggle("low", left <= 5);
    });
  }
  setInterval(tickCountdowns, 500);

  // ---------- popovers (user menu) ----------
  function closePopovers(except) {
    document.querySelectorAll('[data-popover][aria-expanded="true"]').forEach((button) => {
      if (button === except) return;
      button.setAttribute("aria-expanded", "false");
      const popover = document.getElementById(button.dataset.popover);
      if (popover) popover.hidden = true;
    });
  }

  // ---------- select many rows ----------
  // A checkbox with data-select-all="<form id>" ticks every checkbox bound to that form
  // (form="<form id>"); [data-selected-count="<form id>"] shows how many are ticked.
  function rowBoxes(formId) {
    return [...document.querySelectorAll(`input[type="checkbox"][form="${formId}"]`)];
  }

  function refreshSelection(formId) {
    const boxes = rowBoxes(formId);
    const ticked = boxes.filter((box) => box.checked).length;
    document.querySelectorAll(`[data-selected-count="${formId}"]`).forEach((el) => {
      el.textContent = `${ticked} đã chọn`;
    });
    document.querySelectorAll(`[data-select-all="${formId}"]`).forEach((all) => {
      all.checked = boxes.length > 0 && ticked === boxes.length;
      all.indeterminate = ticked > 0 && ticked < boxes.length;
    });
  }

  document.addEventListener("change", (event) => {
    const target = event.target;
    if (target.matches("[data-select-all]")) {
      rowBoxes(target.dataset.selectAll).forEach((box) => {
        box.checked = target.checked;
      });
      refreshSelection(target.dataset.selectAll);
    } else if (target.matches('input[type="checkbox"][form]')) {
      refreshSelection(target.getAttribute("form"));
    } else if (target.matches("[data-setup-toggle]")) {
      // D34: "Tạo profile riêng" off: its fields are disabled, so the form does not send them
      const root = target.closest("[data-gmail-setup]");
      root.querySelectorAll("[data-setup-body] input").forEach((input) => {
        input.disabled = !target.checked;
      });
    } else if (target.matches("[data-setup-mode]")) {
      const root = target.closest("[data-gmail-setup]");
      root.querySelectorAll("[data-setup-panel]").forEach((panel) => {
        panel.hidden = panel.dataset.setupPanel !== target.value;
      });
    }
  });

  // The table was replaced: the new rows start unticked.
  document.addEventListener("htmx:afterSettle", () => {
    document.querySelectorAll("[data-select-all]").forEach((all) => refreshSelection(all.dataset.selectAll));
  });

  // ---------- pickers (the profile panel: one proxy, many Gmail accounts) ----------
  // The server lists options as <button data-pick="proxy|gmail" data-id data-label>; these two
  // functions turn a click on one into the form's value.
  function pickProxy(option) {
    const root = option.closest('[data-picker="proxy"]');
    root.querySelector('input[name="proxy_id"]').value = option.dataset.id;
    root.querySelector("[data-picked]").textContent = option.dataset.label;
    const label = root.querySelector('input[name="proxy_label"]'); // the Gmail form shows it again after an error
    if (label) label.value = option.dataset.label;
    root.querySelector("[data-picker-warn]").hidden = !option.dataset.warn;
    root.querySelector("[data-picker-search]").value = "";
    root.querySelector("[data-picker-results]").replaceChildren();
  }

  function pickGmail(option) {
    const root = option.closest('[data-picker="gmail"]');
    const chip = document.createElement("span");
    chip.className = "pick-chip";
    chip.dataset.gmailChip = option.dataset.id;
    const id = document.createElement("input");
    id.type = "hidden";
    id.name = "gmail_ids";
    id.value = option.dataset.id;
    const label = document.createElement("span");
    label.textContent = option.dataset.label;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.dataset.pickRemove = "";
    remove.setAttribute("aria-label", "Bỏ " + option.dataset.label);
    remove.textContent = "×";
    chip.append(id, label, remove);
    root.querySelector("[data-chosen]").append(chip);
    option.closest("li").remove(); // chosen: not on offer again in this list
    root.querySelector("[data-picker-search]").focus();
  }

  // ---------- shared listeners ----------
  document.addEventListener("click", (event) => {
    const target = event.target;
    if (target.closest("[data-panel-close]")) {
      closePanel();
      return;
    }
    const option = target.closest("[data-pick]");
    if (option) {
      if (option.dataset.pick === "proxy") pickProxy(option);
      else if (option.dataset.pick === "gmail") pickGmail(option);
      return;
    }
    const removeChip = target.closest("[data-pick-remove]");
    if (removeChip) {
      removeChip.closest(".pick-chip").remove();
      return;
    }
    const toastClose = target.closest("[data-toast-close]");
    if (toastClose) {
      dismissToast(toastClose.closest(".toast"));
      return;
    }
    const copy = target.closest("[data-copy]");
    if (copy) {
      const source = document.querySelector(copy.dataset.copy);
      if (source) {
        copyText(source.textContent.trim()).then(
          () => showToast("Đã sao chép.", "success"),
          () => showToast("Không sao chép được, hãy chọn và sao chép thủ công.", "error"),
        );
      }
      return;
    }
    const trigger = target.closest("[data-popover]");
    if (trigger) {
      const popover = document.getElementById(trigger.dataset.popover);
      const open = trigger.getAttribute("aria-expanded") === "true";
      closePopovers(trigger);
      trigger.setAttribute("aria-expanded", String(!open));
      if (popover) popover.hidden = open;
      return;
    }
    if (!target.closest(".pop")) closePopovers();
  });

  document.addEventListener("keydown", (event) => {
    const dialog = $("#confirm-dialog");
    if (dialog && dialog.open) return; // the native dialog handles its own keys
    if (event.key === "Enter" && event.target.matches && event.target.matches("[data-picker-search]")) {
      event.preventDefault(); // Enter in a picker's search box must not save the whole form
      return;
    }
    const panel = $("#panel");
    const panelOpen = panel && !panel.hidden;
    if (event.key === "Escape") {
      if (panelOpen) {
        event.preventDefault();
        closePanel();
      } else {
        closePopovers();
      }
    } else if (event.key === "Tab" && panelOpen) {
      keepFocusInside(event, panel);
    }
  });
})();
