// D37: "Xem và thao tác" — draws the profile's stream browser with noVNC (MPL-2.0, see LICENSES.md)
// over the app's own WebSocket, /browser/<id>/stream, which checks the login before it accepts.
import RFB from "../vendor/novnc/core/rfb.js";

const screen = document.getElementById("sv-screen");
const status = document.getElementById("sv-status");
const again = document.getElementById("sv-reconnect");
const paste = document.getElementById("sv-paste");
const text = document.getElementById("sv-text");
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

// The words are typed key by key (RFB key events): bench, 2026-12-26, the clipboard plus Ctrl+V
// pasted nothing through x11vnc, while keys went through. ASCII and Latin-1 keysyms are their code
// points; any other character goes as a Unicode keysym (0x01000000 + code point), which x11vnc may
// not map: passwords and codes are ASCII.
function keysymOf(character) {
  const code = character.codePointAt(0);
  if ((code >= 0x20 && code <= 0x7e) || (code >= 0xa0 && code <= 0xff)) return code;
  return 0x01000000 + code;
}

paste.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!rfb || !text.value) return;
  for (const character of text.value) rfb.sendKey(keysymOf(character), null);
  text.value = "";
  rfb.focus();
});

again.addEventListener("click", connect);
connect();
