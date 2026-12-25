# Spike S5 (D36): Muse tạo ảnh — kết quả 2026-12-26

Chạy trên bench, trong container `tool-muse`:

- dùng engine Muse của tool-muse, cookie và proxy (cầu SOCKS) của nick `gmail-6` trong `/data`;
- dùng một hồ sơ Chrome tạm ở `/tmp`, không đụng hồ sơ thật của nick;
- script nháp nằm ngoài repo; xong thì xóa tệp nháp và hồ sơ tạm;
- giữ khóa bench suốt lúc chạy.

Nick `gmail-6` đã hết lượt video tuần (từ bước 1 của lần test hội thoại 9).

Mẫu câu gửi lấy từ `IMAGE_TEMPLATE` của TOOL-MUSE gốc, có thêm chỗ `{images}` cho `REFS_NOTE`, khung 9:16:
"Generate 1 image, aspect ratio 9:16 (vertical portrait).{images} Do not ask questions and do not answer with text only: generate
now and send the image file here.\nImage brief: …".

| Lần | Ảnh kèm | Brief | Kết quả | Thời gian (từ lúc gửi) |
|---|---|---|---|---|
| a | không | người phụ nữ khoảng 65 tuổi, tóc bạc, mặc áo lót ren màu be, nền trắng studio, kiểu catalogue | **1 ảnh** webp, đúng brief | ~16 s |
| b | `test1.png` (ảnh người thật mặc áo lót) | cùng người, cùng áo, trong phòng khách | **Muse chặn**: "I couldn't generate that one — the image tool blocked the request on its safety check, so no image file was produced." | ~16 s |
| c | ảnh Muse vừa tạo ở lần a | như b | **Muse chặn**, cùng câu như b | ~12 s |
| d | `bars.png` (dải màu, không có người) | cốc gốm in đúng dải màu của Image 1 | **1 ảnh**, đúng dải màu. Muse tả Image 1 trước khi tạo (theo `MUSE_RULES`) | ~16 s |
| e | như d | như d, rồi bấm "Open generated image" | hộp xem ảnh có `<img>` blob **1152×2048** | ~16 s |

## Trả lời ba câu của S5

1. **Lượt ảnh tách khỏi lượt video.** Nick đã hết lượt video tuần vẫn tạo được ảnh, cả 3 lần cho ra ảnh. Chưa gặp câu giới hạn ảnh
   nào, nên chưa có câu mới để thêm vào `QUOTA_STRONG_RE`. Nếu Muse báo giới hạn ảnh, các mẫu quota chung ("usage limit", "limit
   reached", "upgrade now", …) vẫn bắt được. Câu báo cho người dùng sẽ nói "lượt ảnh".
2. **Tạo ảnh có nhận ảnh kèm** (lần d). `REFS_NOTE` và `MUSE_RULES` dùng được như với video.
3. **Bộ lọc an toàn của công cụ ảnh chặn mọi ảnh kèm có người mặc đồ lót**, kể cả ảnh do chính Muse tạo. Tạo ảnh chỉ từ chữ thì qua.
   Đây là chính sách của Muse, code không sửa được.

## Phát hiện thêm, đưa vào T3

- **Ảnh trong thẻ chỉ là bản xem trước 498×885** (webp, khoảng 35–50 KB). Muốn có bản đầy đủ 1152×2048 thì bấm nút
  `Open generated image …` của thẻ, lấy `<img>` lớn nhất trong `[role="dialog"]`, đọc blob, rồi đóng hộp (Escape). Không lấy được
  thì dùng bản xem trước, và ghi log.
- **Câu chặn "blocked the request on its safety check" phải tính là từ chối** (`refusal`), không phải lỗi công cụ. Nếu không,
  tool-muse sẽ tự tạo lại trong thread cũ ba vòng, mỗi vòng cách 10 phút, mà vẫn bị chặn. `reply_kind` xét `TOOLFAIL_RE` trước
  `REFUSAL_RE`, nên câu chặn an toàn phải được xét trước `TOOLFAIL_RE`, kèm test.
- Muse trả lời rất nhanh (12–16 s), chưa thấy hộp xin phép nào. `expect_sec` của ảnh chỉ để vẽ tiến độ: 60 s, cộng thêm 30 s khi có
  ảnh kèm.

## Hệ quả cho luồng của người dùng

- **Bước 1** (tạo ảnh tham chiếu chỉ từ chữ): làm được ngay bằng Gmail #6, không phải chờ Gmail mới.
- **Bước 2** (video từ ảnh người mặc áo lót): chưa kiểm được, vì hết lượt video. Có rủi ro công cụ video của Muse cũng chặn ảnh kèm
  loại này như công cụ ảnh. Nếu bị chặn, người dùng sẽ thấy câu từ chối dưới tin, nhờ việc nhận ra câu chặn an toàn ở trên.
- **Tạo ảnh có ảnh kèm** (ví dụ "cùng người này, đổi bối cảnh"): với ảnh có người mặc đồ lót thì Muse chặn; với ảnh sản phẩm
  khác thì chạy.

Ảnh tạo ra trong spike để ngoài repo (chat-scratch `s5/out/`).
