"""SPEC-core success criteria that need a real browser and the running bench."""

from urllib.parse import urlsplit

from playwright.sync_api import Page, expect

LOADED_FONT_FACES = """
() => [...document.fonts]
  .filter((face) => face.family.includes("Be Vietnam Pro") && face.status === "loaded")
  .length
"""


def test_healthz_reports_ok(page: Page, base_url: str) -> None:
    response = page.request.get(f"{base_url}/healthz")

    assert response.status == 200
    assert response.json()["status"] == "ok"


def test_home_shell_uses_the_demo_tokens_and_bundled_font(page: Page, base_url: str) -> None:
    hosts: set[str] = set()
    page.on("request", lambda request: hosts.add(urlsplit(request.url).netloc))

    page.goto(f"{base_url}/")
    page.wait_for_function("document.fonts.status === 'loaded'")

    expect(page.locator(".sb-logo")).to_have_text("SC")
    expect(page.get_by_text("Chưa có module nào")).to_be_visible()
    assert page.locator(".side").bounding_box()["width"] == 220
    assert page.evaluate(LOADED_FONT_FACES) >= 2  # latin + vietnamese subsets
    assert "Be Vietnam Pro" in page.evaluate("getComputedStyle(document.body).fontFamily")
    assert hosts == {urlsplit(base_url).netloc}, hosts


def test_ui_kit_shows_every_component_with_the_accent_colour(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")

    for name in ("button", "pill", "table", "empty", "search", "select", "switch", "field-error"):
        expect(page.locator(f'[data-ui="{name}"]').first).to_be_visible()
    primary = page.locator('[data-ui="button"] .btn.primary').first
    assert primary.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(37, 99, 235)"


def test_panel_opens_focuses_the_form_and_closes_with_escape(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")

    page.click("#open-panel-demo")
    expect(page.locator("#panel")).to_be_visible()
    expect(page.locator("#panel-title")).to_have_text("Thêm proxy (mẫu)")
    expect(page.locator("#panel #f-host")).to_be_focused()

    page.keyboard.press("Escape")
    expect(page.locator("#panel")).to_be_hidden()
    expect(page.locator("#open-panel-demo")).to_be_focused()


def test_focus_stays_inside_the_open_panel(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")
    page.click("#open-panel-demo")
    expect(page.locator("#panel #f-host")).to_be_focused()

    for _ in range(10):
        page.keyboard.press("Tab")
        assert page.evaluate("document.getElementById('panel').contains(document.activeElement)")


def test_saving_the_panel_closes_it_and_shows_a_toast(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")
    page.click("#open-panel-demo")

    page.fill("#panel #f-host", "103.21.40.12")
    page.fill("#panel #f-port", "8080")
    page.locator("#panel").get_by_role("button", name="Lưu").click()

    expect(page.locator("#toasts .toast")).to_contain_text("Đã lưu proxy (mẫu).")
    expect(page.locator("#panel")).to_be_hidden()


def test_confirm_dialog_guards_the_delete(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")

    page.click("#confirm-hx-demo")
    dialog = page.locator("#confirm-dialog")
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("Xóa profile mẫu này?")
    dialog.get_by_role("button", name="Hủy").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#toasts .toast")).to_have_count(0)

    page.click("#confirm-hx-demo")
    dialog.get_by_role("button", name="Xóa").click()
    expect(page.locator("#toasts .toast")).to_contain_text("Đã xóa profile mẫu.")


def test_toast_after_redirect_shows_once(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")

    page.click("#toast-redirect-demo")
    expect(page.locator("#toasts .toast")).to_contain_text("Đã lưu thay đổi (mẫu).")

    page.reload()
    expect(page.locator("#toasts .toast")).to_have_count(0)


def test_user_menu_opens_and_closes_with_escape(page: Page, base_url: str) -> None:
    page.goto(f"{base_url}/_ui")

    page.click(".sb-user")
    expect(page.locator("#user-menu")).to_be_visible()
    expect(page.locator(".sb-user")).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(page.locator("#user-menu")).to_be_hidden()


def test_unknown_page_shows_the_404_page(page: Page, base_url: str) -> None:
    response = page.goto(f"{base_url}/khong-co-trang-nay")

    assert response is not None and response.status == 404
    expect(page.get_by_role("heading", name="Không tìm thấy trang")).to_be_visible()
