"""D30-D31 on the bench: a type made, given and filtered on, a file renamed, then all put back.

Runs as the bench admin. The store is shared, so the test makes its own file and its own type
(both named e2e-<tag>), gives the file its name back and deletes the type at the end.
"""

import base64
import os
import uuid
from pathlib import Path

from playwright.sync_api import Page, expect

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "media"


def upload(page: Page, name: str) -> int:
    """Put a JPEG of its own in the store the way the browser does (one request, raw body)."""
    content = (FIXTURES / "photo.jpg").read_bytes() + os.urandom(16)
    return page.evaluate(
        """async ([name, b64]) => {
          const token = JSON.parse(document.body.getAttribute("hx-headers"))["X-CSRF-Token"];
          const body = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
          const response = await fetch("/media/uploads", {
            method: "POST",
            headers: {"X-CSRF-Token": token, "X-Filename": encodeURIComponent(name),
                      "X-Media-Source": "upload", "Content-Type": "application/octet-stream"},
            body,
          });
          return (await response.json()).id;
        }""",
        [name, base64.b64encode(content).decode()],
    )


def test_a_type_is_given_filtered_on_and_a_file_renamed_then_all_put_back(
    page: Page, base_url: str
) -> None:
    t = uuid.uuid4().hex[:8]
    page.goto(f"{base_url}/media")
    media_id = upload(page, f"e2e-{t}-goc.jpg")
    page.goto(f"{base_url}/media?q=e2e-{t}")
    tile = page.locator(f'.mt[data-media-id="{media_id}"]')
    expect(tile.locator(".mt-cap")).to_have_text(f"e2e-{t}-goc.jpg")

    page.locator("#media-types").click()
    panel = page.locator("#panel")
    panel.get_by_label("Thêm loại").fill(f"e2e-{t}")
    panel.get_by_label("Thêm loại").press("Enter")
    expect(panel.get_by_label(f"Tên loại e2e-{t}")).to_be_visible()
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()

    tile.locator(".mt-open").click()
    viewer = page.locator("dialog.mv")
    viewer.get_by_label("Loại", exact=True).select_option(label=f"e2e-{t}")
    expect(viewer.locator(".mv-note")).to_have_text(f"Đã gắn loại “e2e-{t}”")
    viewer.get_by_role("button", name="Đổi tên tệp").click()
    viewer.get_by_label("Tên tệp", exact=True).fill(f"e2e-{t}-doi-ten")
    viewer.get_by_label("Tên tệp", exact=True).press("Enter")
    expect(viewer.locator(".mv-name")).to_have_text(f"e2e-{t}-doi-ten.jpg")
    expect(viewer.locator(".mv-meta")).to_contain_text(f"Tên lúc tải lên: e2e-{t}-goc.jpg")
    page.keyboard.press("Escape")

    page.locator('select[name="type"]').select_option(label=f"e2e-{t}")
    expect(page.locator(".media-grid .mt")).to_have_count(1)
    expect(tile.locator(".mt-type")).to_have_text(f"e2e-{t}")
    expect(tile.locator(".mt-cap")).to_have_text(f"e2e-{t}-doi-ten.jpg")

    # put the store back as it was: the name, then the type
    tile.locator(".mt-open").click()
    viewer.get_by_role("button", name="Đổi tên tệp").click()
    viewer.get_by_label("Tên tệp", exact=True).fill(f"e2e-{t}-goc")
    viewer.get_by_label("Tên tệp", exact=True).press("Enter")
    expect(viewer.locator(".mv-name")).to_have_text(f"e2e-{t}-goc.jpg")
    page.keyboard.press("Escape")
    page.locator("#media-types").click()
    panel.get_by_role("button", name=f"Xóa loại e2e-{t}").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(panel.get_by_label(f"Tên loại e2e-{t}")).to_have_count(0)
