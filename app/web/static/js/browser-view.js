// D37: "Xem và thao tác" — draws the profile's stream browser with noVNC (MPL-2.0, see LICENSES.md)
// over the app's own WebSocket, /browser/<id>/stream, which checks the login before it accepts.
import RFB from "../vendor/novnc/core/rfb.js";

const screen = document.getElementById("sv-screen");
const status = document.getElementById("sv-status");
const again = document.getElementById("sv-reconnect");
const paste = document.getElementById("sv-paste");
const text = document.getElementById("sv-text");
const XK_CONTROL_L = 0xffe3;
const XK_V = 0x0076;
let rfb = null;

function say(state, words) {
  status.dataset.state = state;
  status.textContent = words;
}

function connect() {
  if (screen.hasAttribute("data-off")) return;
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  say("connecting", "Đang kết nối…");
  again.hidden = true;
  rfb = new RFB(screen, `${scheme}//${location.host}${screen.dataset.streamUrl}`, {
    shared: true,
    wsProtocols: ["binary"],
  });
  rfb.scaleViewport = true;
  rfb.resizeSession = false;
  rfb.focusOnClick = true;
  rfb.addEventListener("connect", () => {
    say("connected", "Đã kết nối");
    rfb.focus();
  });
  rfb.addEventListener("disconnect", () => {
    rfb = null;
    say("disconnected", "Trình duyệt đã tắt hoặc mất kết nối");
    again.hidden = false;
  });
}

// The words go to the browser's clipboard, then Ctrl+V pastes them into the focused field: typing
// key by key would lose Vietnamese marks on the way through VNC.
paste.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!rfb || !text.value) return;
  const session = rfb;
  session.clipboardPasteFrom(text.value);
  text.value = "";
  setTimeout(() => {
    session.sendKey(XK_CONTROL_L, "ControlLeft", true);
    session.sendKey(XK_V, "KeyV");
    session.sendKey(XK_CONTROL_L, "ControlLeft", false);
    session.focus();
  }, 150);
});

again.addEventListener("click", connect);
connect();
