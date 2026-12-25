# Sample media for tests

Made on 2026-12-25 with ffmpeg's built-in test patterns (`testsrc2`, `smptebars`), in a throwaway
`linuxserver/ffmpeg` container (`--network none`, no published port). No third-party content.

| File | Made with |
|---|---|
| `clip.webm` | `-f lavfi -i testsrc2=size=360x640:rate=24:duration=3 -c:v libvpx-vp9 -b:v 150k -an` |
| `wide.webm` | `-f lavfi -i testsrc=size=640x360:rate=24:duration=2 -c:v libvpx-vp9 -b:v 120k -an` |
| `short.webm` | `-f lavfi -i testsrc2=size=320x240:rate=24:duration=4 -c:v libvpx-vp9 -b:v 100k -an` |
| `clip.mp4` | same input, `-c:v libx264 -pix_fmt yuv420p -b:v 150k -movflags +faststart -an` |
| `photo.jpg` | `-f lavfi -i testsrc2=size=1200x900 -frames:v 1 -q:v 4` |
| `bars.png` | `-f lavfi -i smptebars=size=480x320 -frames:v 1` |

Playwright's Chromium cannot play H.264, so browser tests use `clip.webm`; `clip.mp4` is for
server-side tests and manual checks in a real Chrome.
