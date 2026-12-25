# tool-muse

Bộ chạy TOOL-MUSE rút gọn: nhận nick (cookie, proxy) và việc tạo video từ app qua HTTP có token, chạy việc trên muse.ai bằng
Chrome, trả video hoặc lỗi đã phân loại. Chạy thành service `tool-muse` trong `compose.yaml` (Linux, Chrome + Xvfb).

Spec: `SPEC-tool-muse.md` ở gốc repo. Plan: `tasks/muse-video-plan.md`.

Nguồn: phần bộ chạy của TOOL-MUSE trong gói `MUSE-VIDEO-JELLY` (25/12/2026). Commit đầu chép nguyên văn các tệp giữ lại; mọi
phần sửa nằm ở các commit sau, để `git log -p tools/tool-muse` cho thấy đúng đã đổi gì so với bản đã chạy thật.

```
uv sync --directory tools/tool-muse
uv run --directory tools/tool-muse pytest
uv run --directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .
```
