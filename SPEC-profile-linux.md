# Spec: Mọi profile mới dùng fingerprint Linux

Trạng thái: **đã duyệt** · Sửa đổi của `SPEC-profiles.md`, `SPEC-amend-d34.md`, `SPEC-amend-d35.md`.

## Objective

Ứng dụng chạy trên Linux (Docker, bản Camoucat/Firefox của image là Linux). Profile giả Windows hay macOS thì
user agent, GPU, font nói một đằng, máy thật nói một nẻo, dễ bị Meta/Gmail nhận ra. Vì vậy **mọi profile tạo từ
giờ đều có fingerprint Linux**, không còn cho chọn hệ điều hành.

Người dùng: người vận hành tool. Thành công: tạo profile bằng bất kỳ đường nào (tự động D34/D35, form tay,
nhân bản, tạo lại fingerprint) đều ra fingerprint Linux; giao diện không còn ô chọn hệ điều hành.

## Assumptions (đã xác nhận ở câu hỏi, trừ mục 4 và 5)

1. Đường tự động (D34 chọn Gmail nhanh, D35 nhập hàng loạt) đang cứng `AUTO_OS = "windows"` trong
   `app/modules/profiles/autosetup.py`; đổi thành Linux.
2. **Chỉ Linux ở mọi nơi**: bỏ ô "Hệ điều hành" khỏi form tạo; bỏ ô chọn trong hộp "Tạo lại fingerprint".
3. **Profile cũ giữ nguyên** (không migration). Profile Windows/macOS đã có vẫn mở bình thường; muốn đổi sang
   Linux thì bấm "Tạo lại fingerprint" (cột `os` được ghi thành `linux`).
4. *(giả định của tôi)* **Nhân bản** profile cũ kiểu Windows ra bản sao Linux, vì bản sao vốn đã có fingerprint mới
   và luật mới là "profile mới = Linux".
5. *(giả định của tôi)* Giữ nguyên cột `os`, danh sách `OSES` và bộ lọc hệ điều hành ở trang danh sách (còn
   profile cũ để lọc). Không đổi database, không có Alembic migration.
6. Code của đường tự động (D34/D35) mới nằm trên local `main` và nhánh `vu-diep/import-munty-email`, chưa lên
   `origin/main`. Nhánh làm việc phải cắt từ đó, và PR phụ thuộc D34/D35 được merge trước.

## Tech Stack

FastAPI, Jinja2/HTMX, SQLAlchemy, pytest, ruff, uv. Fingerprint sinh bằng `camoucat.fingerprints.generate_fingerprint(os=...)`.

## Commands

```
Lint:   uv run ruff check . ; uv run ruff format --check .
Test:   uv run pytest tests/unit/profiles tests/integration/profiles -q
Gate:   uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov
```

## Project Structure

```
app/modules/profiles/models.py       → OSES, OS_LABELS (thêm hằng DEFAULT_OS = "linux")
app/modules/profiles/service.py      → ProfileForm.os, create_profile, clone_profile, regenerate_fingerprint
app/modules/profiles/autosetup.py    → AUTO_OS
app/modules/profiles/routes.py       → form tạo (os), /regenerate
app/modules/profiles/templates/profiles/_panel.html, _fingerprint.html → ô chọn hệ điều hành
tests/unit/profiles, tests/integration/profiles → test cập nhật theo
```

## Hành vi

1. `create_profile`: không còn đọc `os` từ form; luôn sinh fingerprint `linux`, ghi `profile.os = "linux"`.
2. `autosetup.create_for_gmail`: dùng Linux (xóa `AUTO_OS`, dùng `DEFAULT_OS`).
3. `clone_profile`: bản sao luôn Linux, dù gốc là gì.
4. `regenerate_fingerprint`: không nhận `os`; luôn sinh Linux. Endpoint `/profiles/{id}/regenerate` bỏ trường `os`
   (nếu client cũ vẫn gửi `os=windows` thì bị bỏ qua, không lỗi).
5. Giao diện: panel thêm profile hiện dòng chỉ đọc "Hệ điều hành: Linux"; hộp xác nhận "Tạo lại fingerprint" bỏ ô
   chọn, thêm câu "Fingerprint mới sẽ là Linux".
6. Profile cũ không bị đụng tới khi khởi động hay mở trình duyệt.

## Code Style

```python
DEFAULT_OS = "linux"  # the app runs on Linux, so a fake Windows/macOS fingerprint would not match the machine


def regenerate_fingerprint(
    db: Session, profile: Profile, generator: fingerprint.Generator | None = None
) -> None:
    fp = fingerprint.generate(DEFAULT_OS, generator)
```

Comment tiếng Anh, thông báo cho người dùng tiếng Việt, đúng nếp của module.

## Testing Strategy

- Unit (`tests/unit/profiles`): `fingerprint.generate` vẫn nhận 3 hệ (không đổi), một test hàm sinh thật cho `linux`.
- Integration (`tests/integration/profiles`, bộ sinh giả ghi lại tham số `os`):
  - tạo profile (form có hoặc không gửi `os`, kể cả `os=windows`) ra `os == "linux"`;
  - D34/D35 tạo profile tự động ra Linux;
  - nhân bản gốc Windows ra bản sao Linux;
  - `/regenerate` ra Linux, bỏ qua `os` client gửi;
  - HTML không còn `name="os"` trong form tạo lẫn hộp tạo lại; profile cũ Windows vẫn hiện nhãn "Windows" trong bảng.
- Gate đầy đủ (ruff + pytest --cov, coverage không giảm). e2e trên bench theo `CLAUDE.md`.

## Boundaries

- Always: gate trước khi commit; cắt nhánh từ D35; chỉ stage file của mình (worktree `porgy` đang dùng chung với
  session `muse_login` có file chưa commit).
- Ask first: migration đổi `os` của profile cũ; bỏ cột `os`; thêm dependency.
- Never: tự đổi fingerprint của profile đang có; xóa bộ lọc hệ điều hành; push `main`.

## Success Criteria

1. Mọi đường tạo/tạo lại/nhân bản ra `profile.os == "linux"` và user agent/platform Linux trong fingerprint đã lưu.
2. Không còn ô chọn hệ điều hành ở form tạo và hộp tạo lại.
3. Profile Windows/macOS cũ mở, sửa, lọc, xóa bình thường; fingerprint không đổi.
4. Gate xanh; e2e bench xanh; trên bench, thêm Gmail nhanh ra profile hiện "Linux".

## Open Questions

Không còn câu hỏi mở nào ngoài hai giả định 4 và 5 ở trên; sửa ngay nếu sai.
