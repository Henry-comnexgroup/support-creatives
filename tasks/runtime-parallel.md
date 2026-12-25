# Chia việc cho nhiều agent: browser-runtime (support-creatives)

Trạng thái: **chờ duyệt**, cùng với `SPEC-browser-runtime.md`. Viết 2026-12-25.

File này quy định bốn việc: ai làm task nào, ở worktree nào, khi nào, và ghép nhánh thế nào. Nội dung từng task nằm ở
`tasks/runtime-todo.md`. Ký hiệu: `R1`…`R9` là Task 1–9 của runtime; `P1`…`P8` là Task 1–8 của profiles (`tasks/plan.md`).

## Bối cảnh

- `profiles` (SPEC đã duyệt 2026-12-25, D18) do **session "start project"** làm trên `feat/profiles`, worktree
  `D:\support-creatives-profiles`. File này không giao việc profiles và không sửa nhánh đó.
- Runtime xếp chồng lên `feat/profiles`:
  - R1–R3, R5, R7 không cần code profiles, nên làm ngay;
  - R4, R6, R9 phải chờ các mốc của profiles (bảng "Chờ profiles" bên dưới).

## Vai trò

- **Điều phối** (session đã viết spec runtime):
  - tạo worktree, giao task cho worker Orca;
  - ghép nhánh, rebase runtime lên `feat/profiles`, và chạy gate sau mỗi lần ghép;
  - tick các task làm ở nhánh con;
  - theo dõi các mốc của profiles, trả lời câu hỏi của worker, báo cáo cho bạn.

  Điều phối không tự viết code task.
- **Worker** (Orca, agent `claude`):
  - mỗi worker làm **một task** trong **một worktree**, xong thì báo `worker_done` và tự đóng;
  - task sau giao cho worker mới, để task nào cũng bắt đầu với ngữ cảnh sạch.
- Mỗi worktree chỉ có **một** worker chạy cùng lúc. Runtime có tối đa **3** worker cùng lúc. Cộng session profiles là 4
  agent.

## Worktree

| Worktree | Nhánh | Dùng cho |
|---|---|---|
| `D:\support-creatives-runtime` | `feat/browser-runtime`, xếp chồng lên `feat/profiles` | R1–R4, R6, R8, R9 |
| `D:\support-creatives-runtime-launcher` (mới) | `feat/browser-runtime-launcher`, cắt sau R2 | R5 |
| `D:\support-creatives-runtime-headed` (mới) | `feat/browser-runtime-headed`, cắt sau R2 | R7 |
| `D:\support-creatives` (bench) | `main` (local, không bao giờ push) | chỉ bước bench của R9 |

Ghép nhánh con: rebase lên `feat/browser-runtime` rồi fast-forward, để lịch sử thẳng. Ghép xong thì xóa worktree và nhánh
con. Nhánh con chưa push nên xóa không mất gì.

## Bước 0 (điều phối, trước khi giao việc)

1. Kiểm tra không session nào khác nhận runtime (`ListAgents`, `git status` sạch ở `D:\support-creatives-runtime`).
2. Đăng ký `D:\support-creatives` vào Orca (câu hỏi O1).
3. Rebase `feat/browser-runtime` lên `feat/profiles` mới nhất.

## Thứ tự

| Đợt | Worker chạy | Điều phối làm trước hoặc sau đợt |
|---|---|---|
| 1 | R1 | — |
| 2 | R2 | Sau R2: tạo worktree launcher và headed từ `feat/browser-runtime` |
| 3 | R3 ‖ R5 ‖ R7 | Ghép R5 và R7 vào `feat/browser-runtime`, tick Task 5 và 7, gate; Checkpoint 2 (test Linux) |
| 4 | R4 | Trước: chờ P4, rebase runtime lên `feat/profiles`. Sau: Checkpoint 1 |
| 5 | R6 | Trước: chờ P5, rebase |
| 6 | R8 | Sau: Checkpoint 3 (coverage ≥ 80%, test Linux) |
| 7 | R9 (e2e + bench) | Trước: chờ profiles lên bench (P8) và khóa bench trống, rebase lên `feat/profiles` bản cuối |

Đường găng của runtime: R1 → R2 → R3 → R4 → R6 → R8 → R9, cộng thời gian chờ profiles. R5 và R7 chạy song song với R3.
R1 và R2 không chia: R2 nhỏ, và cần các biến `SC_BROWSER_*` mà R1 thêm vào `Settings`.

### Chờ profiles

| Runtime cần | Mốc trên `feat/profiles` | Cách điều phối kiểm tra |
|---|---|---|
| R4 | P4 xong: có `get_profile`, `launch_spec`, `mark_opened`, `register_delete_guard` | `tasks/plan.md` của nhánh đó có `- [x] Task 4:`, và `git grep "def launch_spec" feat/profiles` có kết quả |
| R6 | P5 xong: bảng `/profiles` `include` phần gắn thêm | `- [x] Task 5:` |
| R9 | P8 xong: profiles đã merge vào `main` của bench | `- [x] Task 8:`, `main` có merge `feat/profiles`, không có khóa bench |

Theo dõi bằng Monitor, kiểm tra khoảng 5 phút một lần, chỉ trong lúc lane runtime đang chờ. Chỉ đọc nhánh profiles, không
bao giờ commit vào đó.

## Chỗ dễ đụng nhau và cách xử lý

| File | Ai sửa | Xử lý |
|---|---|---|
| `app/modules/__init__.py` | P1 thêm `profiles`, R1 thêm `browser_runtime` | Rebase thì giữ cả hai, `profiles` đứng trước |
| `app/modules/browser_runtime/launcher.py` | R2 tạo, R5 thêm `CamoucatLauncher` | R3 không sửa file này |
| `app/modules/browser_runtime/routes.py`, `_actions.html` | R6, R8 | Làm lần lượt trong cùng worktree |
| `compose.yaml`, `.env.example` | Chỉ R7 | — |
| `README.md` | Chỉ R9 (profiles P8 cũng sửa) | R9 viết mục "Trình duyệt" riêng, sau khi rebase lên profiles bản cuối |
| `tasks/runtime-*.md` | Worker ở worktree chính tick qua `commit.sh <n>` | Worker ở nhánh con commit với `-`; điều phối tick sau khi ghép |
| `tasks/plan.md`, `tasks/todo.md`, `CAPABILITY-MAP.md` | Của profiles | Runtime không sửa. Riêng dòng runtime trong "Tài liệu" của `CAPABILITY-MAP.md` thì R9 cập nhật, sau khi rebase |
| Image test Linux | R5, R7, các checkpoint | Mỗi worktree một tag riêng: `support-creatives:test-<tên worktree>` |

## Luật chung cho mọi worker

Phần này được chép vào đầu mỗi spec giao việc.

- **Phạm vi:** chỉ làm task được giao, trong worktree được giao. Cần sửa file ngoài danh sách "Files" của task thì `ask`
  điều phối trước. Không bao giờ sửa `feat/profiles` hay worktree `D:\support-creatives-profiles`.
- **Đọc trước khi viết code:** `SPEC-browser-runtime.md`, `tasks/runtime-plan.md`, và đúng phần task đó trong
  `tasks/runtime-todo.md`. Làm theo "Acceptance criteria" và "Verification" của task. Viết test hỏng trước, rồi làm cho xanh.
- **Commit:**
  - chỉ qua `bash var/commit.sh <n|-> "<subject>"`, script chạy gate trước;
  - script dùng `git add -A`, nên không để file rác trong worktree;
  - dòng `Co-Authored-By` trong `var/commit.sh` của worktree mình phải đúng model mình đang chạy. Sai thì sửa file đó, không
    đụng file của worktree khác.
- **Không bao giờ:**
  - push, mở PR, sửa `main`;
  - chạy `docker compose up`, `docker run -p`, hay đụng `D:\support-creatives` (trừ worker R9). Hook chặn mọi token `-p`
    sau `docker run`, kể cả `pytest -p`;
  - log hay in mật khẩu, mã 2FA, thông tin đăng nhập proxy, cookie;
  - bật telemetry của Camoucat;
  - commit `.env`, khóa, hay dữ liệu thật.
- **Test Linux:** `docker build --target test -t support-creatives:test-<tên worktree> .`, rồi
  `docker run --rm --shm-size=1g --network none support-creatives:test-<tên worktree>`.
- **Khi kẹt:** gặp chỗ mâu thuẫn với spec, hay cần quyết định ngoài spec, thì `ask` điều phối rồi dừng lượt. Không tự đoán.
- **Báo `worker_done`** gồm:
  - các commit;
  - kết quả gate (số test, coverage);
  - test Linux, nếu có;
  - số đo (R5: RAM);
  - chỗ làm khác plan;
  - việc còn dở.

## Worker bench (R9)

Viết e2e trong `D:\support-creatives-runtime`. Bước bench làm theo luật một bench:

1. Lấy khóa: `mkdir ~/.claude/bench-locks/support-creatives`, ghi `owner` vào trong. Khóa đang có thì báo điều phối và dừng
   lượt, không ngồi chờ.
2. Ở `D:\support-creatives`: `git switch main`, rồi `git merge --no-ff feat/browser-runtime`. Có xung đột thì dừng và báo.
3. `docker compose up -d --build` tại `D:\support-creatives`. Chờ healthy, rồi chạy toàn bộ e2e hai lần vào
   http://localhost:8000.
4. Có lỗi thì sửa trên `feat/browser-runtime` trong worktree, chạy gate, rồi merge lại vào `main`.
5. Thử tay chế độ có cửa sổ trên bench, xong đặt lại chạy ngầm.
6. Xóa khóa. Báo những gì bạn cần xem trên bench.

## Khi có sự cố

- **Gate đỏ, worker không commit được:** worker báo lại. Điều phối gửi hướng sửa cho đúng worker đó, hoặc giao lại task.
- **Worker hỏi điều spec không trả lời:** điều phối chỉ trả lời khi suy ra được từ spec hay từ các phương án đề xuất bạn đã
  duyệt. Còn lại thì tạm dừng lane đó, lane khác chạy tiếp, rồi hỏi bạn.
- **Profiles đổi hợp đồng** (tên hàm, kiểu `LaunchSpec`, `RowExtension`) khác `SPEC-profiles.md`: điều phối dừng R4/R6 và
  hỏi bạn. Không tự sửa profiles cho khớp.
- **Rebase xung đột ngoài các chỗ trong bảng trên:** điều phối dừng lane, ghi lại, và hỏi bạn.
- **Docker treo:** khởi động lại Docker Desktop, đưa bench lên lại, rồi báo bạn.
- **Điều phối không bao giờ:** push, sửa lịch sử `main`, xóa volume `sc-data`.

## Chi phí

Mỗi worker đọc lại spec và code từ đầu, nên tổng token cao hơn một session làm tuần tự. Ước chừng gấp rưỡi tới gấp đôi; con
số này là ước đoán, chưa đo. Đổi lại, R5 và R7 chạy song song với R3, và cả runtime chạy song song với profiles.

## Open Questions

- **O1.** Có đăng ký `D:\support-creatives` vào Orca không?
  - Đăng ký: mỗi worker hiện thành một workspace riêng (theo đường dẫn worktree), bạn xem từng lane dễ hơn.
  - Không đăng ký: mọi worker chạy chung workspace `~` và tự `cd` vào worktree của mình.

  Đề xuất: đăng ký. Đăng ký lỗi thì quay về cách thứ hai.
- **O2.** Worker dùng model mặc định của agent `claude` trong Orca, vì bạn chưa chỉ định model. Đề xuất: đồng ý. Muốn ép
  một model riêng thì ghi tên model.
- **O3.** Profiles giao cho ai?
  - Session "start project" làm tiếp: nó đã giữ `feat/profiles`, và bạn đã duyệt spec ở đó.
  - Chuyển sang điều phối này: chia cho worker theo bản nháp `C:\Users\ADMIN\sc-spike\plan-drafts\parallel.md` (P2 song
    song với P1). Khi đó bạn phải bảo session kia dừng trước.

  Đề xuất: session "start project" làm tiếp. Hai bên cùng điều phối một nhánh thì dễ giẫm lên nhau.
