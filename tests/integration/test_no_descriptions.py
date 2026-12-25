"""D26: no fixed explanatory sentence under a title (SPEC-amend-d26-d31.md, "Bỏ").

Data shown under a name (email under a user's name, an XPath's description...) stays (K1).
"""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

GONE = (
    "Mỗi người có thể thuộc nhiều nhóm; quyền của họ là tổng quyền của các nhóm.",
    "Mỗi profile là một máy riêng: fingerprint cố định, thư mục dữ liệu riêng, tối đa một proxy.",
    "Code gọi theo mã định danh; đổi giá trị ở đây có hiệu lực ngay, không cần sửa code.",
    "Mọi thành phần dùng chung. Trang này chỉ có khi chưa chạy thật (SC_ENV khác prod).",
    "Kho dùng chung: ai có quyền xem kho đều thấy các tệp này.",
    "Thử bỏ bớt điều kiện lọc hoặc từ khóa.",
    "Thêm proxy hoặc dán danh sách của nhà cung cấp.",
    "Thêm tài khoản hoặc dán danh sách email|mật khẩu của người bán.",
    "Thêm một profile để có một máy riêng với fingerprint cố định.",
    "Thêm XPath để code gọi theo mã định danh.",
    "Bấm “Thêm mới” để tạo bản ghi đầu tiên.",
)

PAGES = ("/roles", "/profiles", "/xpaths", "/_ui", "/users", "/proxies", "/gmail", "/media")


@pytest.mark.parametrize("path", PAGES)
def test_page_headers_have_only_a_title(client: TestClient, path: str) -> None:
    html = client.get(path).text

    assert '<div class="pg-h">' in html
    assert '<p class="sub">' not in html
    for sentence in GONE:
        assert sentence not in html, sentence


@pytest.mark.parametrize(
    ("path", "line"),
    [
        ("/users?q=khong-co-ai", "Không có tài khoản nào khớp bộ lọc."),
        ("/proxies", "Chưa có proxy nào khớp bộ lọc."),
        ("/gmail", "Chưa có tài khoản nào khớp bộ lọc."),
        ("/profiles", "Chưa có profile nào khớp bộ lọc."),
        ("/xpaths", "Chưa có XPath nào khớp bộ lọc."),
    ],
)
def test_empty_tables_keep_only_their_main_line(client: TestClient, path: str, line: str) -> None:
    html = client.get(path).text

    assert f"<b>{line}</b></div>" in html


def test_the_media_store_shows_its_figures_in_the_filter_row(client: TestClient) -> None:
    html = client.get("/media").text

    start = html.index('id="media-filters"')
    assert "0 tệp · 0 B" in html[start : html.index("</form>", start)]


def test_users_still_show_their_email_under_their_name(client: TestClient) -> None:
    html = client.get("/users").text

    assert '<small class="sub">admin@example.com</small>' in html


@pytest.mark.parametrize(
    "call",
    [
        '{% from "_macros.html" import page_header %}{{ page_header("Tiêu đề", "mô tả") }}',
        '{% from "_macros.html" import empty_row %}{{ empty_row(2, "Trống", "gợi ý") }}',
    ],
)
def test_the_macros_no_longer_take_a_description(app: FastAPI, call: str) -> None:
    with pytest.raises(TypeError):
        app.state.templates.env.from_string(call).render()


def test_the_login_page_has_no_line_under_its_title(anon_client: TestClient) -> None:
    html = anon_client.get("/login").text

    assert "<h1>Đăng nhập</h1>" in html
    assert "Dùng email và mật khẩu mà quản trị viên đã cấp cho bạn." not in html


def test_the_403_page_has_no_line_under_its_title(client_with: Callable[..., TestClient]) -> None:
    response = client_with().get("/users")

    assert response.status_code == 403
    assert "Lỗi 403" in response.text
    assert "hãy nhờ quản trị viên thêm bạn vào nhóm quyền phù hợp" not in response.text


def test_the_home_page_keeps_only_its_bold_line(client_with: Callable[..., TestClient]) -> None:
    html = client_with().get("/").text

    assert "<b>Chọn một mục ở menu bên trái.</b>" in html
    assert "Những mục bạn được phép dùng hiện ở đó." not in html


def test_chat_without_conversations_has_no_line_under_its_title(
    client_with: Callable[..., TestClient],
) -> None:
    html = client_with("chat.use").get("/chat").text

    assert "<b>Chưa có hội thoại nào</b>" in html
    assert "Tạo một hội thoại để bắt đầu nhắn tin, gửi ảnh và video." not in html
