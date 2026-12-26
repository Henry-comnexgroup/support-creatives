// Support Creatives: the media store in the browser. Upload with progress, make thumbnails, fill in
// missing ones, show files in the viewer. The server never decodes images or videos: the browser draws a frame on a canvas
// and sends it as WebP (JPEG where WebP cannot be encoded), with the sizes it read (SPEC-media).
(() => {
  "use strict";

  const THUMB_SIDE = 640;
  const THUMB_TIMEOUT_MS = 15000;

  const csrfToken = () => {
    try {
      return JSON.parse(document.body.getAttribute("hx-headers") || "{}")["X-CSRF-Token"] || "";
    } catch {
      return "";
    }
  };

  class UploadError extends Error {
    constructor(message, status, aborted = false) {
      super(message);
      this.status = status;
      this.aborted = aborted;
    }
  }

  class DecodeError extends Error {} // the browser cannot show this format: no thumbnail, ever

  const STATUS_MESSAGES = {
    403: "Bạn không có quyền tải tệp lên.",
    413: "Tệp quá lớn để máy chủ nhận.",
    415: "Chỉ nhận ảnh và video",
    507: "Ổ đĩa đầy, không lưu được tệp.",
  };

  function isMediaFile(file) {
    const type = (file.type || "").toLowerCase();
    return (type.startsWith("image/") || type.startsWith("video/")) && type !== "image/svg+xml";
  }

  // ---------- upload ----------
  // Returns { done, abort, progress, onProgress(fn) }. `done` resolves with the file's viewer
  // entry once the file is stored and its thumbnail made (or found impossible), so whatever shows
  // it next has the thumbnail. More listeners can follow the progress later (the add-media modal
  // hands an upload still on its way to the composer, D29). `typeId` gives a new file a type (D30).
  function upload(file, { source = "upload", typeId = null, onProgress } = {}) {
    const xhr = new XMLHttpRequest();
    const listeners = onProgress ? [onProgress] : [];
    const job = {
      progress: null,
      abort: () => xhr.abort(),
      onProgress(listener) {
        listeners.push(listener);
        if (job.progress) listener(job.progress.sent, job.progress.total);
      },
    };
    const sent = new Promise((resolve, reject) => {
      xhr.open("POST", "/media/uploads");
      xhr.setRequestHeader("X-CSRF-Token", csrfToken());
      xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name || ""));
      xhr.setRequestHeader("X-Media-Source", source);
      if (typeId) xhr.setRequestHeader("X-Media-Type", String(typeId));
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.upload.onprogress = (event) => {
        if (!event.lengthComputable) return;
        job.progress = { sent: event.loaded, total: event.total };
        for (const listener of listeners) listener(event.loaded, event.total);
      };
      xhr.onload = () => {
        let body = {};
        try {
          body = JSON.parse(xhr.responseText);
        } catch {
          body = {};
        }
        if (xhr.status === 200 || xhr.status === 201) resolve(body);
        else reject(new UploadError(body.error || STATUS_MESSAGES[xhr.status] || "Không tải lên được.", xhr.status));
      };
      xhr.onerror = () => reject(new UploadError("Mất kết nối, chưa tải lên được.", 0));
      xhr.onabort = () => reject(new UploadError("Đã hủy", 0, true));
      xhr.send(file);
    });
    job.done = sent.then((entry) => (entry.thumb_status === "pending" ? makeThumb(entry, file) : entry));
    return job;
  }

  // ---------- thumbnails ----------
  function withTimeout(promise, ms) {
    let timer;
    const timeout = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("timeout")), ms);
    });
    return Promise.race([promise, timeout]).finally(() => clearTimeout(timer));
  }

  function drawScaled(source, width, height) {
    const scale = Math.min(1, THUMB_SIDE / Math.max(width, height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
    return canvas;
  }

  function imageFrame(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.decoding = "async";
      img.onload = () => {
        if (!img.naturalWidth || !img.naturalHeight) return reject(new DecodeError("empty image"));
        resolve({
          canvas: drawScaled(img, img.naturalWidth, img.naturalHeight),
          width: img.naturalWidth,
          height: img.naturalHeight,
          durationMs: null,
        });
      };
      img.onerror = () => reject(new DecodeError("image"));
      img.src = src;
    });
  }

  // Chrome's MediaRecorder writes WebM without a duration (it reads as Infinity until the end has
  // been seen), so such a video is first sought far past its end to learn how long it is.
  function videoFrame(src) {
    return new Promise((resolve, reject) => {
      const video = document.createElement("video");
      video.muted = true;
      video.playsInline = true;
      video.preload = "auto";
      let phase = "metadata";
      const fail = () => {
        const code = video.error ? video.error.code : 0;
        // 3 = decode error, 4 = format not supported; anything else may work next time
        reject(code === 3 || code === 4 ? new DecodeError("video") : new Error("video load"));
      };
      const seekTo = () => {
        phase = "frame";
        const duration = video.duration;
        video.currentTime = duration >= 2 ? 1 : duration / 2;
      };
      video.onerror = fail;
      video.onloadedmetadata = () => {
        if (!video.videoWidth || !video.videoHeight) return reject(new DecodeError("no picture"));
        if (Number.isFinite(video.duration)) return seekTo();
        phase = "duration";
        video.currentTime = 1e101;
      };
      video.onseeked = () => {
        if (phase === "duration") return seekTo();
        if (phase !== "frame") return;
        phase = "done";
        resolve({
          canvas: drawScaled(video, video.videoWidth, video.videoHeight),
          width: video.videoWidth,
          height: video.videoHeight,
          durationMs: Number.isFinite(video.duration) ? Math.round(video.duration * 1000) : null,
        });
        video.removeAttribute("src");
        video.load();
      };
      video.src = src;
    });
  }

  function canvasBlob(canvas, type, quality) {
    return new Promise((resolve) => canvas.toBlob(resolve, type, quality));
  }

  async function encode(canvas) {
    const webp = await canvasBlob(canvas, "image/webp", 0.82);
    if (webp && webp.type === "image/webp") return webp;
    return canvasBlob(canvas, "image/jpeg", 0.85);
  }

  async function send(url, options) {
    const headers = { "X-CSRF-Token": csrfToken(), ...(options.headers || {}) };
    const response = await fetch(url, { ...options, headers, credentials: "same-origin" });
    return response.ok ? response.json() : null;
  }

  // Make, send and return the thumbnail's entry. `file` is the local copy right after an upload;
  // without it the original is read back from the server (files that arrived another way).
  async function makeThumb(entry, file) {
    const src = file ? URL.createObjectURL(file) : entry.file_url;
    try {
      const frame = await withTimeout(entry.kind === "video" ? videoFrame(src) : imageFrame(src), THUMB_TIMEOUT_MS);
      const blob = await encode(frame.canvas);
      const headers = { "X-Width": String(frame.width), "X-Height": String(frame.height) };
      if (frame.durationMs !== null) headers["X-Duration-Ms"] = String(frame.durationMs);
      return (await send(`/media/${entry.id}/thumb`, { method: "PUT", headers, body: blob })) || entry;
    } catch (error) {
      if (error instanceof DecodeError) {
        return (await send(`/media/${entry.id}/thumb-unsupported`, { method: "POST" })) || entry;
      }
      return entry; // a timeout or a network error: the next page that shows it tries again
    } finally {
      if (file) URL.revokeObjectURL(src);
    }
  }

  // ---------- tiles ----------
  // Bring a tile up to date with an entry (after its thumbnail was made here).
  function refreshTile(tile, entry) {
    tile.dataset.thumbStatus = entry.thumb_status;
    tile.classList.remove("pending", "ready", "unsupported");
    tile.classList.add(entry.thumb_status);
    delete tile.dataset.fill;
    const button = tile.querySelector(".mt-open");
    const placeholder = tile.querySelector(".mt-ph");
    if (entry.thumb_status === "ready" && placeholder) {
      const img = document.createElement("img");
      img.src = entry.thumb_url;
      img.alt = "";
      img.decoding = "async";
      if (entry.width && entry.height) {
        img.width = entry.width;
        img.height = entry.height;
      }
      placeholder.replaceWith(img);
    } else if (entry.thumb_status === "unsupported" && placeholder && !placeholder.querySelector(".mt-fmt")) {
      const label = document.createElement("span");
      label.className = "mt-fmt";
      label.textContent = (entry.format || "").toUpperCase();
      placeholder.append(label);
    }
    if (entry.kind === "video" && entry.duration_label && button && !button.querySelector(".mt-dur")) {
      const duration = document.createElement("span");
      duration.className = "mt-dur";
      duration.textContent = entry.duration_label;
      button.append(duration);
    }
  }

  // Thumbnails missing on this page are made one at a time, oldest request first.
  const queue = [];
  let busy = false;

  async function drain() {
    if (busy) return;
    busy = true;
    while (queue.length) {
      const tile = queue.shift();
      if (!document.contains(tile) || tile.dataset.thumbStatus !== "pending") continue;
      const entry = {
        id: Number(tile.dataset.mediaId),
        kind: tile.dataset.kind,
        file_url: tile.dataset.fileUrl,
        thumb_status: "pending",
      };
      const updated = await makeThumb(entry);
      if (updated.thumb_status !== "pending") refreshTile(tile, updated);
    }
    busy = false;
  }

  function fillMissing(root = document) {
    root.querySelectorAll(".mt[data-fill]").forEach((tile) => {
      if (tile.dataset.queued) return;
      tile.dataset.queued = "1";
      queue.push(tile);
    });
    drain();
  }

  // ---------- viewer ----------
  // One dialog for the page. Entries come as an array or a URL answering one (SPEC-media).
  // Actions are extra buttons next to "Tải về": [{ label, onClick(entry, viewer) }].
  const viewer = {
    dialog: null,
    entries: [],
    index: 0,
    actions: [],
    returnFocus: null,
  };

  function viewerDialog() {
    if (viewer.dialog) return viewer.dialog;
    const template = document.getElementById("media-viewer-template");
    if (!template) return null;
    const dialog = template.content.firstElementChild.cloneNode(true);
    document.body.append(dialog);
    dialog.querySelector("[data-mv-close]").addEventListener("click", () => dialog.close());
    dialog.querySelector(".mv-prev").addEventListener("click", () => show(viewer.index - 1));
    dialog.querySelector(".mv-next").addEventListener("click", () => show(viewer.index + 1));
    dialog.addEventListener("keydown", (event) => {
      if (event.target.closest("input, textarea, select")) return;
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        show(viewer.index - 1);
      } else if (event.key === "ArrowRight") {
        event.preventDefault();
        show(viewer.index + 1);
      }
    });
    dialog.addEventListener("click", (event) => {
      if (event.target === dialog || event.target.classList.contains("mv-stage")) dialog.close();
    });
    setUpManage(dialog);
    dialog.addEventListener("close", () => {
      stopMedia();
      document.body.classList.remove("mv-open");
      const back = viewer.returnFocus;
      viewer.returnFocus = null;
      if (back && document.contains(back)) back.focus();
    });
    viewer.dialog = dialog;
    return dialog;
  }

  function stopMedia() {
    const view = viewer.dialog && viewer.dialog.querySelector(".mv-view");
    if (!view) return;
    view.querySelectorAll("video").forEach((video) => {
      video.pause();
      video.removeAttribute("src");
      video.load();
    });
    view.replaceChildren();
  }

  function cloneIcon(kind) {
    const template = viewer.dialog.querySelector(kind === "video" ? ".mv-icon-film" : ".mv-icon-image");
    return template.content.cloneNode(true);
  }

  function notice(entry) {
    const box = document.createElement("div");
    box.className = "mv-notice";
    box.append(cloneIcon(entry.kind));
    const text = document.createElement("p");
    text.textContent = `Trình duyệt không xem trước được định dạng ${(entry.format || "").toUpperCase()}`;
    const link = document.createElement("a");
    link.className = "btn primary";
    link.href = entry.download_url;
    link.setAttribute("download", "");
    link.textContent = "Tải về";
    box.append(text, link);
    return box;
  }

  function metaLine(entry) {
    const parts = [entry.size_label];
    if (entry.kind === "video" && entry.duration_label) parts.push(entry.duration_label);
    if (entry.width && entry.height) parts.push(`${entry.width}×${entry.height}`);
    if (entry.created_label) parts.push(entry.created_label);
    if (entry.original_name && entry.original_name !== entry.name) {
      parts.push(`Tên lúc tải lên: ${entry.original_name}`);
    }
    return parts.filter(Boolean).join(" · ");
  }

  function renderStage(entry) {
    const view = viewer.dialog.querySelector(".mv-view");
    stopMedia();
    if (!entry.previewable) {
      view.append(notice(entry));
      return;
    }
    if (entry.kind === "video") {
      const video = document.createElement("video");
      video.controls = true;
      video.autoplay = true;
      video.playsInline = true;
      video.preload = "auto";
      if (entry.thumb_status === "ready") video.poster = entry.thumb_url;
      video.addEventListener("error", () => view.replaceChildren(notice(entry)), { once: true });
      video.src = entry.file_url;
      view.append(video);
      video.play().catch(() => {}); // a browser may refuse sound without a gesture; controls stay
      return;
    }
    const img = document.createElement("img");
    img.alt = entry.name;
    img.decoding = "async";
    img.addEventListener("error", () => view.replaceChildren(notice(entry)), { once: true });
    img.src = entry.file_url;
    view.append(img);
  }

  function preloadAround(index) {
    for (const near of [index - 1, index + 1]) {
      const entry = viewer.entries[near];
      if (entry && entry.kind === "image" && entry.previewable) new Image().src = entry.file_url;
    }
  }

  function renderStrip() {
    const strip = viewer.dialog.querySelector(".mv-strip");
    strip.replaceChildren(
      ...viewer.entries.map((entry, index) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = `mv-thumb ${entry.kind}`;
        button.setAttribute("aria-label", `${index + 1}. ${entry.name}`);
        if (entry.thumb_status === "ready") {
          const img = document.createElement("img");
          img.src = entry.thumb_url;
          img.alt = "";
          img.loading = "lazy";
          button.append(img);
        } else {
          button.append(cloneIcon(entry.kind));
        }
        button.addEventListener("click", () => show(index));
        return button;
      }),
    );
  }

  function renderActions() {
    const box = viewer.dialog.querySelector(".mv-actions");
    box.querySelectorAll(".mv-action").forEach((button) => button.remove());
    const download = box.querySelector(".mv-dl");
    for (const action of viewer.actions) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn mv-action";
      button.textContent = action.label;
      button.addEventListener("click", () => action.onClick(viewer.entries[viewer.index], api));
      box.insertBefore(button, download);
    }
  }

  function show(index) {
    if (index < 0 || index >= viewer.entries.length) return;
    viewer.index = index;
    const entry = viewer.entries[index];
    const dialog = viewer.dialog;
    dialog.querySelector(".mv-name").textContent = entry.name;
    dialog.querySelector(".mv-meta").textContent = metaLine(entry);
    dialog.querySelector(".mv-count").textContent = `${index + 1} / ${viewer.entries.length}`;
    const download = dialog.querySelector(".mv-dl");
    download.href = entry.download_url;
    download.setAttribute("aria-label", `Tải về ${entry.name}`);
    renderManage(entry);
    dialog.querySelector(".mv-prev").disabled = index === 0;
    dialog.querySelector(".mv-next").disabled = index === viewer.entries.length - 1;
    dialog.querySelectorAll(".mv-thumb").forEach((thumb, n) => {
      if (n === index) {
        thumb.setAttribute("aria-current", "true");
        thumb.scrollIntoView({ block: "nearest", inline: "center" });
      } else {
        thumb.removeAttribute("aria-current");
      }
    });
    renderStage(entry);
    preloadAround(index);
  }

  // ---------- the file's name and type in the viewer (D30, D31; media.manage) ----------
  const NEW_TYPE = "__new__";
  const manage = { types: null, noteTimer: null, justCancelled: false };

  async function postForm(url, data) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "X-CSRF-Token": csrfToken(), "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data),
      credentials: "same-origin",
    });
    let body = {};
    try {
      body = await response.json();
    } catch {
      body = {};
    }
    return { ok: response.ok, body };
  }

  async function loadTypes(force = false) {
    if (manage.types && !force) return manage.types;
    const response = await fetch("/media/types", { credentials: "same-origin" });
    manage.types = response.ok ? await response.json() : [];
    return manage.types;
  }

  function viewerNote(text) {
    const note = viewer.dialog.querySelector(".mv-note");
    note.textContent = text;
    clearTimeout(manage.noteTimer);
    manage.noteTimer = setTimeout(() => {
      note.textContent = "";
    }, 4000);
  }

  function fillTypes(select, entry) {
    const options = [["", "Chưa phân loại"], ...manage.types.map((t) => [String(t.id), t.name])];
    options.push([NEW_TYPE, "+ Loại mới…"]);
    select.replaceChildren(
      ...options.map(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      }),
    );
    select.value = entry.type_id ? String(entry.type_id) : "";
  }

  // Bring every tile of this file on the page up to date: name under it, chip, labels.
  function refreshNamed(entry) {
    document.querySelectorAll(`.mt[data-media-id="${entry.id}"]`).forEach((tile) => {
      const caption = tile.querySelector(".mt-cap");
      if (caption) {
        caption.title = `${entry.name} · ${entry.size_label || ""}`;
        caption.firstElementChild.textContent = entry.name;
        let chip = tile.querySelector(".mt-type");
        if (entry.type_name) {
          if (!chip) {
            chip = document.createElement("span");
            chip.className = "mt-type";
            tile.querySelector(".mt-open").after(chip);
          }
          chip.textContent = entry.type_name;
        } else if (chip) {
          chip.remove();
        }
      }
      const open = tile.querySelector(".mt-open");
      if (open) open.setAttribute("aria-label", `Xem ${entry.name}`);
      const download = tile.querySelector(".mt-dl");
      if (download) download.setAttribute("aria-label", `Tải về ${entry.name}`);
    });
  }

  function editing() {
    const dialog = viewer.dialog;
    const rename = dialog && dialog.querySelector(".mv-rename");
    const fresh = dialog && dialog.querySelector(".mv-newtype");
    return Boolean((rename && !rename.hidden) || (fresh && !fresh.hidden));
  }

  function closeEditors() {
    const dialog = viewer.dialog;
    const rename = dialog.querySelector(".mv-rename");
    if (rename) {
      rename.hidden = true;
      dialog.querySelector(".mv-title").hidden = false;
    }
    const fresh = dialog.querySelector(".mv-newtype");
    if (fresh) {
      fresh.hidden = true;
      dialog.querySelector("[data-mv-type]").hidden = false;
    }
  }

  function renderManage(entry) {
    const dialog = viewer.dialog;
    closeEditors();
    const text = dialog.querySelector(".mv-type-text");
    if (text) text.textContent = entry.type_name || "Chưa phân loại";
    const select = dialog.querySelector("[data-mv-type]");
    if (select) loadTypes().then(() => fillTypes(select, viewer.entries[viewer.index]));
  }

  function replaceEntry(updated) {
    const entry = { ...viewer.entries[viewer.index], ...updated };
    viewer.entries[viewer.index] = entry;
    viewer.dialog.querySelector(".mv-name").textContent = entry.name;
    viewer.dialog.querySelector(".mv-meta").textContent = metaLine(entry);
    viewer.dialog.querySelector(".mv-dl").setAttribute("aria-label", `Tải về ${entry.name}`);
    refreshNamed(entry);
    renderManage(entry);
    return entry;
  }

  function startRename() {
    const dialog = viewer.dialog;
    const entry = viewer.entries[viewer.index];
    const form = dialog.querySelector(".mv-rename");
    const field = form.querySelector("input");
    dialog.querySelector(".mv-title").hidden = true;
    form.hidden = false;
    form.querySelector(".mv-ext").textContent = entry.extension || "";
    form.querySelector(".mv-rename-err").hidden = true;
    field.removeAttribute("aria-invalid");
    field.value = entry.base_name || entry.name;
    field.focus();
    field.select();
  }

  async function submitRename() {
    const form = viewer.dialog.querySelector(".mv-rename");
    const field = form.querySelector("input");
    const error = form.querySelector(".mv-rename-err");
    const entry = viewer.entries[viewer.index];
    const { ok, body } = await postForm(`/media/${entry.id}/name`, { name: field.value });
    if (!ok) {
      error.textContent = body.error || "Chưa đổi được tên, hãy thử lại.";
      error.hidden = false;
      field.setAttribute("aria-invalid", "true");
      field.focus();
      return;
    }
    replaceEntry(body);
    viewerNote("Đã đổi tên tệp");
    viewer.dialog.querySelector(".mv-edit").focus();
  }

  async function giveType(typeId) {
    const entry = viewer.entries[viewer.index];
    const { ok, body } = await postForm(`/media/${entry.id}/type`, { type_id: typeId });
    if (!ok) {
      viewerNote(body.error || "Chưa gắn được loại, hãy thử lại.");
      renderManage(entry);
      return;
    }
    const updated = replaceEntry(body);
    viewerNote(updated.type_name ? `Đã gắn loại “${updated.type_name}”` : "Đã bỏ loại");
  }

  function startNewType() {
    const dialog = viewer.dialog;
    const fresh = dialog.querySelector(".mv-newtype");
    dialog.querySelector("[data-mv-type]").hidden = true;
    fresh.hidden = false;
    const field = fresh.querySelector("input");
    field.value = "";
    field.focus();
  }

  async function submitNewType() {
    const field = viewer.dialog.querySelector(".mv-newtype input");
    const { ok, body } = await postForm("/media/types", { name: field.value });
    if (!ok) {
      viewerNote(body.error || "Chưa thêm được loại, hãy thử lại.");
      field.focus();
      return;
    }
    await loadTypes(true);
    await giveType(String(body.id));
  }

  function setUpManage(dialog) {
    const select = dialog.querySelector("[data-mv-type]");
    if (!select) return; // no media.manage: name and type are shown as text
    dialog.addEventListener("click", (event) => {
      if (event.target.closest("[data-mv-rename]")) startRename();
    });
    const form = dialog.querySelector(".mv-rename");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      submitRename();
    });
    select.addEventListener("change", () => {
      if (select.value === NEW_TYPE) startNewType();
      else giveType(select.value);
    });
    const fresh = dialog.querySelector(".mv-newtype input");
    fresh.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        submitNewType();
      }
    });
    // Esc in a field cancels the edit; the viewer stays open
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && editing()) {
        event.preventDefault();
        event.stopPropagation();
        manage.justCancelled = true; // the dialog's own cancel comes right after this key
        setTimeout(() => {
          manage.justCancelled = false;
        }, 0);
        renderManage(viewer.entries[viewer.index]);
      }
    });
    dialog.addEventListener("cancel", (event) => {
      if (editing() || manage.justCancelled) event.preventDefault();
    });
  }

  async function openViewer({ entries, startId, startKey, actions = [] }) {
    const dialog = viewerDialog();
    if (!dialog) return;
    const list = typeof entries === "string" ? await (await fetch(entries, { credentials: "same-origin" })).json() : entries;
    if (!Array.isArray(list) || list.length === 0) return;
    viewer.entries = list;
    viewer.actions = actions;
    viewer.returnFocus = document.activeElement;
    const start = list.findIndex((entry) =>
      startKey ? entry.key === startKey : entry.id === Number(startId),
    );
    renderStrip();
    renderActions();
    if (!dialog.open) dialog.showModal();
    document.body.classList.add("mv-open");
    show(start < 0 ? 0 : start);
    (dialog.querySelector(".mv-next:not(:disabled)") || dialog.querySelector("[data-mv-close]")).focus();
  }

  // `focus`: where focus goes once closed (the opening tile by default).
  function closeViewer({ focus } = {}) {
    if (focus) viewer.returnFocus = focus;
    if (viewer.dialog && viewer.dialog.open) viewer.dialog.close();
  }

  // ---------- the add-media modal (D29): upload area on top, the store below ----------
  // Media.openPicker({ max, exclude, onPick }). Picks keep the order they were chosen in; each is
  // { entry } (a file in the store) or { file, job, objectUrl } (still uploading: the page keeps
  // following `job`). Files from the computer upload at once and sit, chosen, on top of the store.
  // The filters stay between openings of the same page.
  const picker = {
    dialog: null,
    options: null,
    picks: [],
    filters: { kind: "", type: "", source: "", q: "" },
    page: 0,
    more: false,
    loading: false,
    generation: 0,
    returnFocus: null,
    noteTimer: null,
    handedOver: false,
    justCancelled: false,
  };
  const SEARCH_DELAY_MS = 300;

  function pickerNote(text) {
    const note = picker.dialog.querySelector(".mp-note");
    note.textContent = text;
    clearTimeout(picker.noteTimer);
    picker.noteTimer = setTimeout(() => {
      note.textContent = "";
    }, 4000);
  }

  function dropNote(text) {
    picker.dialog.querySelector(".mp-drop-note").textContent = text;
  }

  function updatePickerFoot() {
    const dialog = picker.dialog;
    dialog.querySelector("[data-mp-count]").textContent = `Đã chọn ${picker.picks.length}`;
    dialog.querySelector("[data-mp-done]").disabled = picker.picks.length === 0;
  }

  function pickIndex(id, tile = null) {
    return picker.picks.findIndex(
      (pick) => (pick.entry && pick.entry.id === id) || (tile !== null && pick.tile === tile),
    );
  }

  // Mark a tile: chosen (with its order), or already in the message.
  function markTile(tile) {
    const id = Number(tile.dataset.mediaId) || -1;
    const button = tile.querySelector(".mt-pick");
    const inMessage = picker.options.exclude.has(id);
    tile.classList.toggle("in-message", inMessage);
    if (inMessage && !tile.querySelector(".mt-inmsg")) {
      const label = document.createElement("span");
      label.className = "mt-inmsg";
      label.textContent = "Đã có trong tin";
      tile.append(label);
    }
    if (button) button.disabled = inMessage || tile.classList.contains("upload-error");
    const index = pickIndex(id, tile);
    tile.classList.toggle("mt-picked", index >= 0); // not "picked": the profile panels own that class
    if (index >= 0) tile.dataset.order = String(index + 1);
    else delete tile.dataset.order;
    if (button) button.setAttribute("aria-pressed", index >= 0 ? "true" : "false");
  }

  function markTiles() {
    picker.dialog.querySelectorAll("[data-mp-grid] .mt, [data-mp-pinned] .mt").forEach(markTile);
    updatePickerFoot();
  }

  function dropPick(pick) {
    picker.picks = picker.picks.filter((other) => other !== pick);
  }

  function togglePick(button) {
    const tile = button.closest(".mt");
    const uploading = picker.picks.find((pick) => pick.tile === tile && pick.job);
    if (uploading) {
      // un-choosing a file on its way up cancels it
      uploading.job.abort();
      if (uploading.objectUrl) URL.revokeObjectURL(uploading.objectUrl);
      dropPick(uploading);
      tile.remove();
      markTiles();
      return;
    }
    if (!button.dataset.entry) return;
    const entry = JSON.parse(button.dataset.entry);
    if (picker.options.exclude.has(entry.id)) return;
    const index = pickIndex(entry.id);
    if (index >= 0) {
      picker.picks.splice(index, 1);
    } else if (picker.picks.length >= picker.options.max) {
      pickerNote("Mỗi tin tối đa 10 tệp");
      return;
    } else {
      picker.picks.push({ entry });
    }
    markTiles();
  }

  // ----- the upload area -----
  function uploadTile(raw, objectUrl) {
    const kind = (raw.type || "").startsWith("video/") ? "video" : "image";
    const name = raw.name || "tệp dán";
    const tile = document.createElement("figure");
    tile.className = `mt ${kind} uploading`;
    tile.dataset.kind = kind;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "mt-open mt-pick";
    button.dataset.mediaPick = "";
    button.setAttribute("aria-label", `Chọn ${name}`);
    if (objectUrl) {
      const img = document.createElement("img");
      img.src = objectUrl;
      img.alt = "";
      button.append(img);
    } else {
      const placeholder = document.createElement("span");
      placeholder.className = "mt-ph";
      placeholder.append(picker.dialog.querySelector(".mp-icon-film").content.cloneNode(true));
      button.append(placeholder);
    }
    const bar = document.createElement("span");
    bar.className = "mt-bar";
    bar.append(document.createElement("span"));
    button.append(bar);
    const caption = document.createElement("figcaption");
    caption.className = "mt-cap";
    caption.title = name;
    caption.append(document.createElement("span"));
    caption.firstElementChild.textContent = name;
    tile.append(button, caption);
    return tile;
  }

  // An upload finished: the tile becomes a tile of the store, still chosen.
  function settleTile(pick, entry) {
    const { tile } = pick;
    tile.classList.remove("uploading");
    tile.querySelector(".mt-bar")?.remove();
    tile.dataset.mediaId = String(entry.id);
    tile.dataset.thumbStatus = entry.thumb_status;
    tile.dataset.fileUrl = entry.file_url;
    const button = tile.querySelector(".mt-pick");
    button.dataset.entry = JSON.stringify(entry);
    button.setAttribute("aria-label", `Chọn ${entry.name}`);
    refreshNamed(entry);
    if (entry.thumb_status === "ready" && pick.objectUrl) {
      tile.querySelector("img").src = entry.thumb_url;
    }
    refreshTile(tile, entry);
  }

  function uploadFinished(pick, entry) {
    if (!picker.picks.includes(pick)) return; // un-chosen meanwhile
    if (pick.objectUrl) URL.revokeObjectURL(pick.objectUrl);
    const already = picker.picks.find((other) => other !== pick && other.entry && other.entry.id === entry.id);
    const inGrid = picker.dialog.querySelector(`[data-mp-grid] .mt[data-media-id="${entry.id}"]`);
    const inMessage = picker.options.exclude.has(entry.id);
    Object.assign(pick, { entry, file: null, job: null, objectUrl: null });
    if (already || inMessage) {
      // the same content is chosen already, or is in the message: one copy is enough
      dropPick(pick);
      pick.tile.remove();
      if (inMessage) pickerNote(`${entry.name} đã có trong tin`);
    } else if (inGrid) {
      pick.tile.remove(); // the store shows this file already: choose its own tile
      pick.tile = null;
    } else {
      settleTile(pick, entry);
    }
    markTiles();
  }

  function uploadFailed(pick, error) {
    if (error.aborted || !picker.picks.includes(pick)) return;
    if (pick.objectUrl) URL.revokeObjectURL(pick.objectUrl);
    dropPick(pick);
    pick.tile.classList.remove("uploading");
    pick.tile.classList.add("upload-error");
    const name = pick.file.name || "tệp dán";
    pick.tile.title = `${name}: ${error.message}`;
    dropNote(`${name}: ${error.message}`);
    markTiles();
  }

  function uploadTypeId() {
    const select = picker.dialog.querySelector("[data-mp-uptype]");
    return select && select.value && select.value !== NEW_TYPE ? select.value : null;
  }

  function receiveFiles(list, source) {
    const pinned = picker.dialog.querySelector("[data-mp-pinned]");
    const refused = [];
    let skipped = 0;
    for (const raw of list) {
      if (!isMediaFile(raw)) {
        refused.push(raw.name || "tệp dán");
        continue;
      }
      if (picker.picks.length >= picker.options.max) {
        skipped += 1;
        continue;
      }
      const objectUrl = (raw.type || "").startsWith("image/") ? URL.createObjectURL(raw) : null;
      const pick = { file: raw, job: null, objectUrl, entry: null };
      pick.tile = uploadTile(raw, objectUrl);
      pinned.prepend(pick.tile);
      picker.picks.push(pick);
      const fill = pick.tile.querySelector(".mt-bar > span");
      pick.job = upload(raw, {
        source,
        typeId: uploadTypeId(),
        onProgress: (sent, total) => {
          fill.style.width = `${Math.round((sent / total) * 100)}%`;
        },
      });
      pick.job.done.then(
        (entry) => uploadFinished(pick, entry),
        (error) => uploadFailed(pick, error),
      );
    }
    dropNote(refused.length ? `Chỉ nhận ảnh và video: ${refused.join(", ")}` : "");
    if (skipped) pickerNote("Mỗi tin tối đa 10 tệp");
    markTiles();
  }

  function setUpDropArea(dialog) {
    const area = dialog.querySelector("[data-mp-drop]");
    const carriesFiles = (event) => [...(event.dataTransfer?.types || [])].includes("Files");
    let depth = 0;
    dialog.addEventListener("dragenter", (event) => {
      if (!carriesFiles(event)) return;
      event.preventDefault();
      depth += 1;
      area.classList.add("dropping");
    });
    dialog.addEventListener("dragover", (event) => {
      if (carriesFiles(event)) event.preventDefault();
    });
    dialog.addEventListener("dragleave", () => {
      depth = Math.max(0, depth - 1);
      if (!depth) area.classList.remove("dropping");
    });
    dialog.addEventListener("drop", (event) => {
      if (!carriesFiles(event)) return;
      event.preventDefault();
      depth = 0;
      area.classList.remove("dropping");
      receiveFiles(event.dataTransfer.files, "upload");
    });
    dialog.addEventListener("paste", (event) => {
      const files = event.clipboardData ? [...event.clipboardData.files] : [];
      if (!files.length) return;
      event.preventDefault();
      receiveFiles(files, "paste");
    });
    const input = dialog.querySelector("[data-mp-input]");
    dialog.querySelector("[data-mp-choose]").addEventListener("click", () => input.click());
    input.addEventListener("change", () => {
      receiveFiles([...input.files], "upload");
      input.value = "";
    });
  }

  // ----- the type given to uploads (D30, media.manage) -----
  async function fillUploadType() {
    const select = picker.dialog.querySelector("[data-mp-uptype]");
    if (!select) return;
    const keep = select.value;
    const types = await loadTypes(true);
    const options = [["", "Chưa phân loại"], ...types.map((t) => [String(t.id), t.name])];
    options.push([NEW_TYPE, "+ Loại mới…"]);
    select.replaceChildren(
      ...options.map(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      }),
    );
    select.value = options.some(([value]) => value === keep) && keep !== NEW_TYPE ? keep : "";
  }

  function newTypeOpen() {
    const fresh = picker.dialog.querySelector(".mp-newtype");
    return Boolean(fresh && !fresh.hidden);
  }

  function closeNewType() {
    const fresh = picker.dialog.querySelector(".mp-newtype");
    if (!fresh) return;
    fresh.hidden = true;
    picker.dialog.querySelector(".mp-uptype .sel").hidden = false;
  }

  function setUpUploadType(dialog) {
    const select = dialog.querySelector("[data-mp-uptype]");
    if (!select) return;
    const fresh = dialog.querySelector(".mp-newtype");
    const field = fresh.querySelector("input");
    select.addEventListener("change", () => {
      if (select.value !== NEW_TYPE) return;
      dialog.querySelector(".mp-uptype .sel").hidden = true;
      fresh.hidden = false;
      field.value = "";
      field.focus();
    });
    field.addEventListener("keydown", async (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        picker.justCancelled = true; // the dialog's own cancel follows this key
        setTimeout(() => {
          picker.justCancelled = false;
        }, 0);
        select.value = "";
        closeNewType();
        select.focus();
      } else if (event.key === "Enter") {
        event.preventDefault();
        const { ok, body } = await postForm("/media/types", { name: field.value });
        if (!ok) {
          dropNote(body.error || "Chưa thêm được loại, hãy thử lại.");
          field.focus();
          return;
        }
        dropNote("");
        closeNewType();
        await fillUploadType();
        select.value = String(body.id);
        fillTypeFilter();
      }
    });
  }

  // ----- the store -----
  function pickerQuery(page) {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(picker.filters)) if (value) params.set(key, value);
    params.set("page", String(page));
    return `/media/picker?${params}`;
  }

  function sentinelInView() {
    const sentinel = picker.dialog.querySelector("[data-mp-more]");
    const body = picker.dialog.querySelector(".mp-body");
    if (!sentinel || !body) return false;
    return sentinel.getBoundingClientRect().top <= body.getBoundingClientRect().bottom + 200;
  }

  async function loadMore() {
    const grid = picker.dialog.querySelector("[data-mp-grid]");
    if (!grid || picker.loading || !picker.more) return;
    picker.loading = true;
    const generation = picker.generation;
    const page = picker.page + 1;
    try {
      const response = await fetch(pickerQuery(page), { credentials: "same-origin" });
      if (generation !== picker.generation) return; // the filters changed meanwhile
      if (!response.ok) {
        picker.more = false;
        return;
      }
      const template = document.createElement("template");
      template.innerHTML = await response.text();
      const pinned = picker.dialog.querySelector("[data-mp-pinned]");
      const tiles = [...template.content.querySelectorAll(".mt")].filter(
        (tile) => !pinned.querySelector(`.mt[data-media-id="${tile.dataset.mediaId}"]`),
      );
      grid.append(...tiles);
      grid.dataset.q = picker.filters.q; // what the grid now shows (tests wait on it)
      picker.page = page;
      picker.more = response.headers.get("X-Has-More") === "1";
      const empty = picker.dialog.querySelector("[data-mp-empty]");
      const active = Object.values(picker.filters).some(Boolean);
      empty.hidden = grid.childElementCount > 0;
      empty.textContent = active ? "Không có tệp nào khớp." : "Kho chưa có tệp nào.";
      markTiles();
      fillMissing(grid);
    } finally {
      if (generation === picker.generation) picker.loading = false;
    }
    if (picker.more && sentinelInView()) loadMore();
  }

  function reloadStore() {
    const grid = picker.dialog.querySelector("[data-mp-grid]");
    if (!grid) return;
    picker.generation += 1;
    picker.loading = false;
    picker.page = 0;
    picker.more = true;
    grid.replaceChildren();
    loadMore();
  }

  async function fillTypeFilter() {
    const select = picker.dialog.querySelector('[data-mp-filter="type"]');
    if (!select) return;
    const types = await loadTypes(true);
    const options = [["", "Tất cả loại"], ["none", "Chưa phân loại"]];
    options.push(...types.map((t) => [String(t.id), t.name]));
    select.replaceChildren(
      ...options.map(([value, label]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = label;
        return option;
      }),
    );
    if (!options.some(([value]) => value === picker.filters.type)) picker.filters.type = "";
    select.value = picker.filters.type;
  }

  function showFilters() {
    const dialog = picker.dialog;
    dialog.querySelectorAll('input[name="mp-kind"]').forEach((radio) => {
      radio.checked = radio.value === picker.filters.kind;
    });
    const source = dialog.querySelector('[data-mp-filter="source"]');
    if (source) source.value = picker.filters.source;
    const search = dialog.querySelector('[data-mp-filter="q"]');
    if (search) search.value = picker.filters.q;
  }

  function closePicker() {
    if (picker.dialog && picker.dialog.open) picker.dialog.close();
  }

  // Closing without handing the picks over cancels whatever is still uploading.
  function forgetPicks() {
    for (const pick of picker.picks) {
      if (picker.handedOver) continue;
      if (pick.job) pick.job.abort();
      if (pick.objectUrl) URL.revokeObjectURL(pick.objectUrl);
    }
    picker.picks = [];
    picker.dialog.querySelector("[data-mp-pinned]").replaceChildren();
    dropNote("");
  }

  function pickerDialog() {
    if (picker.dialog) return picker.dialog;
    const template = document.getElementById("media-picker-template");
    if (!template) return null;
    const dialog = template.content.firstElementChild.cloneNode(true);
    document.body.append(dialog);
    picker.dialog = dialog;
    dialog.querySelector("[data-mp-close]").addEventListener("click", closePicker);
    dialog.querySelector("[data-mp-cancel]").addEventListener("click", closePicker);
    dialog.querySelector("[data-mp-done]").addEventListener("click", () => {
      const picks = picker.picks.map(({ entry, file, job, objectUrl }) =>
        job ? { file, job, objectUrl } : { entry },
      );
      const onPick = picker.options.onPick;
      picker.handedOver = true;
      picker.returnFocus = null; // whoever takes the picks decides where focus goes
      closePicker();
      if (onPick) onPick(picks);
    });
    dialog.addEventListener("cancel", (event) => {
      if (newTypeOpen() || picker.justCancelled) event.preventDefault();
    });
    dialog.addEventListener("close", () => {
      picker.generation += 1; // drop answers still on their way
      forgetPicks();
      closeNewType();
      const back = picker.returnFocus;
      picker.returnFocus = null;
      if (back && document.contains(back)) back.focus();
    });
    dialog.addEventListener("click", (event) => {
      const pick = event.target.closest("[data-media-pick]");
      if (pick) togglePick(pick);
    });
    dialog.querySelectorAll('input[name="mp-kind"]').forEach((radio) => {
      radio.addEventListener("change", () => {
        picker.filters.kind = radio.value;
        reloadStore();
      });
    });
    dialog.querySelectorAll("select[data-mp-filter]").forEach((select) => {
      select.addEventListener("change", () => {
        picker.filters[select.dataset.mpFilter] = select.value;
        reloadStore();
      });
    });
    const search = dialog.querySelector('[data-mp-filter="q"]');
    if (search) {
      let timer = null;
      search.addEventListener("input", () => {
        clearTimeout(timer);
        timer = setTimeout(() => {
          picker.filters.q = search.value.trim();
          reloadStore();
        }, SEARCH_DELAY_MS);
      });
      search.addEventListener("keydown", (event) => {
        if (event.key === "Enter") event.preventDefault();
      });
    }
    dialog.querySelector(".mp-body").addEventListener("scroll", () => {
      if (picker.more && !picker.loading && sentinelInView()) loadMore();
    });
    setUpDropArea(dialog);
    setUpUploadType(dialog);
    return dialog;
  }

  function openPicker({ max = 10, exclude = [], onPick } = {}) {
    const dialog = pickerDialog();
    if (!dialog) return;
    picker.options = { max, exclude: new Set(exclude.map(Number)), onPick };
    picker.picks = [];
    picker.handedOver = false;
    picker.returnFocus = document.activeElement;
    dialog.querySelector(".mp-note").textContent = "";
    showFilters();
    updatePickerFoot();
    if (!dialog.open) dialog.showModal();
    dialog.querySelector("[data-mp-choose]").focus();
    fillUploadType();
    if (dialog.querySelector("[data-mp-grid]")) fillTypeFilter().then(reloadStore);
  }

  const listActions = {}; // name → actions, for lists marked data-viewer-actions="name"

  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-media-open]");
    if (!opener) return;
    const list = opener.closest("[data-entries-url]");
    const tile = opener.closest("[data-media-id]");
    if (!list || !tile) return;
    event.preventDefault();
    openViewer({
      entries: list.dataset.entriesUrl,
      startId: tile.dataset.mediaId,
      startKey: tile.dataset.entryKey,
      actions: listActions[list.dataset.viewerActions] || [],
    });
  });

  const api = { close: closeViewer, current: () => viewer.entries[viewer.index] };

  document.addEventListener("DOMContentLoaded", () => fillMissing());
  document.addEventListener("htmx:afterSettle", (event) => fillMissing(event.detail.target || document));

  window.Media = {
    upload,
    makeThumb,
    isMediaFile,
    refreshTile,
    fillMissing,
    openViewer,
    closeViewer,
    openPicker,
    closePicker,
    listActions,
    UploadError,
  };
})();
