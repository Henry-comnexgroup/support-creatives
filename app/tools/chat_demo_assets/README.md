# Sample files for `python -m app.tools.chat_demo`

Made on 2026-12-25 with ffmpeg's built-in sources (`gradients`, `mandelbrot`), in a throwaway
`linuxserver/ffmpeg` container (`--network none`, no published port). No third-party content.

| File | Made with |
|---|---|
| `ao-mat-truoc.jpg` | `gradients=s=1080x1350:c0=0xE9DCC9:c1=0xB89F84:x0=0:y0=0:x1=1080:y1=1350`, one frame |
| `ao-mat-sau.jpg` | `gradients=s=1080x1350:c0=0xD8C3A5:c1=0x7A6450:x0=1080:y0=0:x1=0:y1=1350:n=3:c2=0xF3EBDD`, one frame |
| `hoa-tiet.jpg` | `mandelbrot=s=600x600`, one frame |
| `video-lung.mp4` | `gradients=s=360x640:c0=0xE9DCC9:c1=0x8C735C:speed=0.03:duration=6:rate=24`, H.264 |
| `video-lung.webm` | same source, VP9 (plays in Playwright's Chromium, which has no H.264) |
