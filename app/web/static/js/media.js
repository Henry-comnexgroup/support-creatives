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
  // Returns { done, abort }. `done` resolves with the file's viewer entry once the file is stored
  // and its thumbnail made (or found impossible), so whatever shows it next has the thumbnail.
  function upload(file, { source = "upload", onProgress } = {}) {
    const xhr = new XMLHttpRequest();
    const sent = new Promise((resolve, reject) => {
      xhr.open("POST", "/media/uploads");
      xhr.setRequestHeader("X-CSRF-Token", csrfToken());
      xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name || ""));
      xhr.setRequestHeader("X-Media-Source", source);
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.upload.onprogress = (event) => {
        if (onProgress && event.lengthComputable) onProgress(event.loaded, event.total);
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
    const done = sent.then((entry) => (entry.thumb_status === "pending" ? makeThumb(entry, file) : entry));
    return { done, abort: () => xhr.abort() };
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
    listActions,
    UploadError,
  };
})();
