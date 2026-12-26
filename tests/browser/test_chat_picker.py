"""D29: the "+" of the composer opens one modal: the upload area on top, the media store below."""

import base64
import io
import os
import re
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from playwright.sync_api import Locator, Page, Request, expect
from sqlalchemy import func, select

from app.modules.chat.service import create_conversation
from app.modules.identity.models import Permission, Role
from app.modules.media import service
from app.modules.media.models import MediaItem
from tests.browser.conftest import PASSWORD
from tests.browser.test_chat_attach import last_message_files
from tests.browser.test_viewer import FIXTURES, bmp
from tests.conftest import create_user

pytestmark = pytest.mark.browser


def store_images(app: FastAPI, tag: str, count: int, type_name: str | None = None) -> list[int]:
    """`count` images named <tag>-<n>.bmp, oldest first; typed if asked."""
    ids = []
    with app.state.sessionmaker() as db:
        type_id = service.create_type(db, type_name, None).id if type_name else None
        for n in range(count):
            item = service.store_file(
                db, app.state.settings, io.BytesIO(bmp(20, 20)), f"{tag}-{n}.bmp", "demo"
            ).item
            if type_id is not None:
                service.set_item_type(db, item, type_id)
            ids.append(item.id)
    return ids


def chat_page(page_as: Callable[..., Page], live_app: FastAPI) -> Page:
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        conversation_id = create_conversation(db, user.id).id
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    return page


def open_modal(page: Page, search: str = "") -> None:
    page.get_by_role("button", name="Thêm ảnh, video").click()
    modal = page.locator("dialog.mp")
    expect(modal).to_be_visible()
    if search:
        modal.get_by_role("searchbox").fill(search)
        expect(modal.locator("[data-mp-grid]")).to_have_attribute("data-q", search)


def tile(page: Page, media_id: int) -> Locator:
    return page.locator(f'dialog.mp .mt[data-media-id="{media_id}"] .mt-pick')


def test_the_plus_opens_the_modal_not_the_file_chooser(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    page = chat_page(page_as, live_app)
    choosers: list[object] = []
    page.on("filechooser", lambda chooser: choosers.append(chooser))

    open_modal(page)

    modal = page.locator("dialog.mp")
    expect(modal.get_by_role("heading", name="Thêm ảnh, video")).to_be_visible()
    expect(modal.get_by_text("Kéo thả ảnh, video vào đây hoặc dán (Ctrl+V)")).to_be_visible()
    expect(modal.get_by_role("button", name="Chọn từ máy")).to_be_visible()
    expect(modal.locator(".mp-store")).to_be_visible()
    expect(modal.get_by_role("button", name="Đưa vào tin nhắn")).to_be_disabled()
    assert choosers == []


def test_pick_two_from_the_store_without_uploading_again_then_send(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    first, second, third = store_images(live_app, tag, 3)
    page = chat_page(page_as, live_app)
    uploads: list[Request] = []
    page.on("request", lambda r: uploads.append(r) if r.url.endswith("/media/uploads") else None)

    open_modal(page, tag)
    tile(page, third).click()
    tile(page, first).click()
    expect(page.locator("dialog.mp [data-mp-count]")).to_have_text("Đã chọn 2")
    expect(page.locator(f'dialog.mp .mt[data-media-id="{third}"]')).to_have_attribute(
        "data-order", "1"
    )
    page.get_by_role("button", name="Đưa vào tin nhắn").click()

    expect(page.locator("dialog.mp")).to_be_hidden()
    chips = page.locator('.composer-files .cf[data-state="done"]')
    expect(chips).to_have_count(2)
    expect(chips.nth(0)).to_have_attribute("data-media-id", str(third))
    expect(chips.nth(1)).to_have_attribute("data-media-id", str(first))
    page.get_by_role("button", name="Gửi").click()
    expect(page.locator("#chat-messages .msg")).to_have_count(1)
    assert last_message_files(live_app) == [third, first]
    assert uploads == []
    assert second not in last_message_files(live_app)


def test_filters_by_kind_type_and_name_and_loads_more_on_scroll(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    ids = store_images(live_app, tag, 61)
    typed = store_images(live_app, f"{tag}x", 1, type_name=f"Loại {tag}")
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page, f"{tag}-")
    tiles = modal.locator(".mp-grid .mt")
    expect(tiles).to_have_count(60)
    tiles.last.scroll_into_view_if_needed()
    expect(tiles).to_have_count(61)
    expect(modal.locator(f'.mt[data-media-id="{ids[0]}"] .mt-cap')).to_have_text(f"{tag}-0.bmp")

    modal.get_by_role("searchbox").fill(tag)
    modal.get_by_label("Loại", exact=True).select_option(label=f"Loại {tag}")
    expect(tiles).to_have_count(1)
    expect(modal.locator(f'.mt[data-media-id="{typed[0]}"] .mt-type')).to_have_text(f"Loại {tag}")

    modal.get_by_text("Video", exact=True).click()
    expect(modal.locator(".mp-empty")).to_have_text("Không có tệp nào khớp.")


def test_ten_files_at_most_and_files_already_in_the_message_are_marked(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    ids = store_images(live_app, tag, 11)
    page = chat_page(page_as, live_app)

    open_modal(page, tag)
    for media_id in ids[:9]:
        tile(page, media_id).click()
    page.get_by_role("button", name="Đưa vào tin nhắn").click()
    expect(page.locator(".composer-files .cf")).to_have_count(9)

    open_modal(page, tag)
    modal = page.locator("dialog.mp")
    expect(modal.locator(f'.mt[data-media-id="{ids[0]}"] .mt-inmsg')).to_have_text(
        "Đã có trong tin"
    )
    expect(tile(page, ids[0])).to_be_disabled()
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 0")
    tile(page, ids[9]).click()
    tile(page, ids[10]).click()
    expect(modal.locator(".mp-note")).to_have_text("Mỗi tin tối đa 10 tệp")
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 1")
    page.get_by_role("button", name="Đưa vào tin nhắn").click()

    expect(page.locator(".composer-files .cf")).to_have_count(10)


def test_cancel_and_escape_leave_the_message_alone_and_the_filters_stay(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    (only,) = store_images(live_app, tag, 1)
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page, tag)
    tile(page, only).click()
    modal.get_by_role("button", name="Hủy").click()
    expect(modal).to_be_hidden()
    expect(page.locator(".composer-files .cf")).to_have_count(0)

    open_modal(page)
    expect(modal.get_by_role("searchbox")).to_have_value(tag)
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 0")
    tile(page, only).click()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    expect(page.locator(".composer-files .cf")).to_have_count(0)
    assert re.search(r"/chat/\d+$", page.url)


# ---------- the upload area (Task 13) ----------


def send_in(page: Page, event: str, name: str, mime: str, content: bytes) -> None:
    """A paste or a drop of one file on the modal, as the browser would send it."""
    page.evaluate(
        """([event, name, mime, b64]) => {
          const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
          const data = new DataTransfer();
          data.items.add(new File([bytes], name, { type: mime }));
          const dialog = document.querySelector("dialog.mp");
          const options = { bubbles: true, cancelable: true };
          const sent = event === "paste"
            ? new ClipboardEvent("paste", { ...options, clipboardData: data })
            : new DragEvent("drop", { ...options, dataTransfer: data });
          dialog.dispatchEvent(sent);
        }""",
        [event, name, mime, base64.b64encode(content).decode()],
    )


def stored_names(app: FastAPI, name: str) -> int:
    with app.state.sessionmaker() as db:
        return (
            db.scalar(
                select(func.count()).select_from(MediaItem).where(MediaItem.original_name == name)
            )
            or 0
        )


def throttle(page: Page) -> None:
    slow = page.context.new_cdp_session(page)
    slow.send("Network.enable")
    slow.send(
        "Network.emulateNetworkConditions",
        {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": 64 * 1024},
    )


def big_video(tmp_path: Path, name: str) -> Path:
    path = tmp_path / name
    path.write_bytes((FIXTURES / "clip.webm").read_bytes() + bytes(3 * 1024 * 1024))
    return path


def test_choose_paste_and_drop_land_on_top_chosen_and_a_pdf_is_refused(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    photo = tmp_path / f"chon-{tag}.bmp"
    photo.write_bytes(bmp(30, 20))
    clip = (FIXTURES / "clip.webm").read_bytes() + os.urandom(16)
    pdf = tmp_path / "bang-gia.pdf"
    pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 300)
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")
    pinned = modal.locator("[data-mp-pinned] .mt")

    open_modal(page)
    modal.locator("[data-mp-input]").set_input_files([str(photo), str(pdf)])
    send_in(page, "paste", "", "image/bmp", bmp(31, 20))
    send_in(page, "drop", f"keo-{tag}.webm", "video/webm", clip)

    expect(modal.locator(".mp-drop-note")).to_have_text("")  # the last batch had no PDF
    expect(pinned).to_have_count(3)
    expect(modal.locator("[data-mp-pinned] .mt.mt-picked")).to_have_count(3)
    expect(modal.locator("[data-mp-pinned] .mt.uploading")).to_have_count(0, timeout=15_000)
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 3")
    assert stored_names(live_app, "bang-gia.pdf") == 0
    modal.locator("[data-mp-input]").set_input_files(str(pdf))
    expect(modal.locator(".mp-drop-note")).to_have_text("Chỉ nhận ảnh và video: bang-gia.pdf")

    page.get_by_role("button", name="Đưa vào tin nhắn").click()
    expect(page.locator('.composer-files .cf[data-state="done"]')).to_have_count(3)


def test_a_file_already_in_the_store_is_chosen_on_its_own_tile(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    content = bmp(26, 26)
    with live_app.state.sessionmaker() as db:
        known = service.store_file(
            db, live_app.state.settings, io.BytesIO(content), f"co-san-{tag}.bmp", "demo"
        ).item.id
    again = tmp_path / f"lai-{tag}.bmp"
    again.write_bytes(content)
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page, tag)
    modal.locator("[data-mp-input]").set_input_files(str(again))

    expect(modal.locator(f'[data-mp-grid] .mt[data-media-id="{known}"]')).to_have_class(
        re.compile(r"\bmt-picked\b")
    )
    expect(modal.locator("[data-mp-pinned] .mt")).to_have_count(0)
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 1")


def test_uploads_get_the_type_chosen_for_them(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    with live_app.state.sessionmaker() as db:
        service.create_type(db, f"Áo {tag}", None)
    photo = tmp_path / f"typed-{tag}.bmp"
    photo.write_bytes(bmp(33, 21))
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page)
    modal.get_by_label("Gắn loại cho tệp tải lên", exact=True).select_option(label=f"Áo {tag}")
    modal.locator("[data-mp-input]").set_input_files(str(photo))

    tile = modal.locator("[data-mp-pinned] .mt")
    expect(tile.locator(".mt-type")).to_have_text(f"Áo {tag}", timeout=15_000)
    with live_app.state.sessionmaker() as db:
        item = db.scalars(select(MediaItem).where(MediaItem.original_name == photo.name)).one()
        assert item.type is not None and item.type.name == f"Áo {tag}"

    modal.get_by_label("Gắn loại cho tệp tải lên", exact=True).select_option(label="+ Loại mới…")
    fresh = modal.get_by_label("Tên loại mới")
    fresh.fill(f"Mới {tag}")
    fresh.press("Enter")
    expect(modal.get_by_label("Gắn loại cho tệp tải lên", exact=True)).to_have_value(
        re.compile(r"^\d+$")
    )
    type_filter = modal.get_by_label("Loại", exact=True)
    expect(type_filter.locator("option", has_text=f"Mới {tag}")).to_have_count(1)


def test_a_file_still_uploading_carries_on_in_the_message(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    (known,) = store_images(live_app, tag, 1)
    page = chat_page(page_as, live_app)
    throttle(page)
    modal = page.locator("dialog.mp")
    send = page.get_by_role("button", name="Gửi")

    open_modal(page, tag)
    tile(page, known).click()
    modal.locator("[data-mp-input]").set_input_files(str(big_video(tmp_path, f"to-{tag}.webm")))
    expect(modal.locator("[data-mp-pinned] .mt.uploading")).to_have_count(1)
    page.get_by_role("button", name="Đưa vào tin nhắn").click()

    chips = page.locator(".composer-files .cf")
    expect(chips).to_have_count(2)
    expect(chips.nth(0)).to_have_attribute("data-state", "done")
    expect(chips.nth(1)).to_have_attribute("data-state", "uploading")
    expect(page.locator("[data-composer-wait]")).to_have_text("Đang tải 1 tệp…")
    expect(send).to_be_disabled()
    expect(chips.nth(1)).to_have_attribute("data-state", "done", timeout=90_000)
    send.click()
    expect(page.locator("#chat-messages .msg")).to_have_count(1)
    files = last_message_files(live_app)
    assert files[0] == known and len(files) == 2


def test_unchoosing_or_cancelling_an_upload_stops_it(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    page = chat_page(page_as, live_app)
    throttle(page)
    modal = page.locator("dialog.mp")

    open_modal(page)
    modal.locator("[data-mp-input]").set_input_files(str(big_video(tmp_path, f"bo-{tag}.webm")))
    expect(modal.locator("[data-mp-pinned] .mt.uploading")).to_have_count(1)
    modal.locator("[data-mp-pinned] .mt-pick").click()
    expect(modal.locator("[data-mp-pinned] .mt")).to_have_count(0)

    modal.locator("[data-mp-input]").set_input_files(str(big_video(tmp_path, f"huy-{tag}.webm")))
    expect(modal.locator("[data-mp-pinned] .mt.uploading")).to_have_count(1)
    modal.get_by_role("button", name="Hủy").click()

    expect(modal).to_be_hidden()
    expect(page.locator(".composer-files .cf")).to_have_count(0)
    page.wait_for_timeout(500)
    assert stored_names(live_app, f"bo-{tag}.webm") == 0
    assert stored_names(live_app, f"huy-{tag}.webm") == 0


def test_without_media_view_the_modal_only_uploads(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    with live_app.state.sessionmaker() as db:
        grants = [db.get(Permission, key) for key in ("chat.use", "media.upload")]
        db.add(Role(key=f"up_{tag}", name=f"Chỉ tải {tag}", permissions=grants))
        db.commit()
    user = create_user(live_app, roles=(f"up_{tag}",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        conversation_id = create_conversation(db, user.id).id
    page = page_as(user=user)
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url) if "/media/picker" in r.url else None)
    page.goto(f"/chat/{conversation_id}")

    open_modal(page)

    modal = page.locator("dialog.mp")
    expect(modal.get_by_role("button", name="Chọn từ máy")).to_be_visible()
    expect(modal.locator(".mp-store")).to_have_count(0)
    page.wait_for_timeout(300)
    assert asked == []


# ----- how a tile looks: SPEC-chat-typing-picker B1-B3 -----

AC = "rgb(37, 99, 235)"  # --ac
RD = "rgb(220, 38, 38)"  # --rd

LAYOUT_JS = """(tiles) => tiles.map((tile) => {
  const box = (el) => {
    const r = el.getBoundingClientRect();
    return { x: r.x, y: r.y, w: r.width, h: r.height };
  };
  return { id: tile.dataset.mediaId, tile: box(tile), picture: box(tile.querySelector('.mt-open')),
           name: box(tile.querySelector('.mt-cap')) };
})"""


def tile_layout(tiles: Locator) -> list[dict]:
    """The boxes of each tile, its picture and its name, read in one go."""
    return tiles.evaluate_all(LAYOUT_JS)


def assert_square_with_the_name_below(layout: list[dict]) -> None:
    """D31: a square picture, the name under it inside the tile, clear of the next row."""
    assert layout
    for one in layout:
        frame, picture, name = one["tile"], one["picture"], one["name"]
        assert abs(picture["w"] - picture["h"]) <= 1, one
        assert abs(picture["w"] - frame["w"]) <= 1, one
        assert name["h"] > 0 and name["y"] >= picture["y"] + picture["h"] - 1, one
        assert name["y"] + name["h"] <= frame["y"] + frame["h"] + 1, one
        below = [other["tile"]["y"] for other in layout if other["tile"]["y"] > frame["y"] + 1]
        if below:
            assert name["y"] + name["h"] <= min(below) + 1, one


def assert_same_box(before: dict, after: dict) -> None:
    for part in ("tile", "picture", "name"):
        for key in ("x", "y", "w", "h"):
            assert abs(before[part][key] - after[part][key]) <= 1, (part, key, before, after)


def ring(locator: Locator) -> dict[str, str]:
    """The ring over the picture (::after of the tile's button) and the button's own shadow."""
    return locator.evaluate(
        """(button) => { const over = getComputedStyle(button, '::after');
          const own = getComputedStyle(button).boxShadow;
          return { over: over.boxShadow, position: over.position, own }; }"""
    )


def make_thumbs(page: Page, tag: str, count: int) -> None:
    """Make the thumbnails of the files named <tag>… on the store page, then come back.

    Waiting for them in the modal is flaky: typing the search reloads its grid, and a tile of the
    new grid gets a 409 (and keeps its placeholder) for a thumbnail an old tile made meanwhile."""
    back = page.url
    page.goto(f"/media?q={tag}")
    expect(page.locator('.media-grid .mt[data-thumb-status="ready"]')).to_have_count(
        count, timeout=20_000
    )
    page.goto(back)


def test_choosing_a_tile_keeps_its_size(page_as: Callable[..., Page], live_app: FastAPI) -> None:
    tag = uuid.uuid4().hex[:8]
    (media_id,) = store_images(live_app, tag, 1)
    page = chat_page(page_as, live_app)
    make_thumbs(page, tag, 1)
    figure = page.locator(f'dialog.mp [data-mp-grid] .mt[data-media-id="{media_id}"]')

    open_modal(page, tag)
    expect(figure).to_have_attribute("data-thumb-status", "ready")
    (before,) = tile_layout(figure)
    tile(page, media_id).click()
    expect(figure).to_have_class(re.compile(r"\bmt-picked\b"))
    (after,) = tile_layout(figure)

    assert_same_box(before, after)
    assert figure.evaluate("(el) => getComputedStyle(el).display") == "block"


def test_a_new_upload_tile_has_the_store_tile_size(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    store_images(live_app, tag, 1)
    photo = tmp_path / f"moi-{tag}.bmp"
    photo.write_bytes(bmp(30, 20))
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page, tag)
    modal.locator("[data-mp-input]").set_input_files(str(photo))
    pinned = modal.locator("[data-mp-pinned] .mt")
    expect(pinned).to_have_class(re.compile(r"\bmt-picked\b"))
    expect(modal.locator("[data-mp-pinned] .mt.uploading")).to_have_count(0, timeout=15_000)
    (stored_tile,) = tile_layout(modal.locator("[data-mp-grid] .mt"))
    (new_tile,) = tile_layout(pinned)

    for part in ("tile", "picture", "name"):
        for key in ("w", "h"):
            assert abs(stored_tile[part][key] - new_tile[part][key]) <= 1, (part, key)


@pytest.mark.parametrize("thumbs", ["made", "missing"])
def test_tiles_are_square_with_the_name_below(
    page_as: Callable[..., Page], live_app: FastAPI, thumbs: str
) -> None:
    tag = uuid.uuid4().hex[:8]
    sizes = [(40, 20), (20, 40), (20, 20)] + [(24, 24)] * 6  # wide, tall, square: two rows of six
    with live_app.state.sessionmaker() as db:
        for n, (width, height) in enumerate(sizes):
            service.store_file(
                db,
                live_app.state.settings,
                io.BytesIO(bmp(width, height)),
                f"{tag}-{n}.bmp",
                "demo",
            )
    page = chat_page(page_as, live_app)
    if thumbs == "made":
        make_thumbs(page, tag, len(sizes))
    else:  # thumbnails cannot be made: the tiles keep their placeholder
        page.route("**/media/*/thumb", lambda route: route.abort())
    modal = page.locator("dialog.mp")
    tiles = modal.locator("[data-mp-grid] .mt")

    open_modal(page, tag)
    expect(tiles).to_have_count(len(sizes))
    if thumbs == "made":
        expect(modal.locator('[data-mp-grid] .mt[data-thumb-status="ready"]')).to_have_count(
            len(sizes)
        )
    else:
        page.wait_for_timeout(500)
        expect(modal.locator("[data-mp-grid] .mt .mt-ph")).to_have_count(len(sizes))
    tiles.first.locator(".mt-pick").click()

    assert_square_with_the_name_below(tile_layout(tiles))


def test_the_chosen_ring_is_drawn_over_the_picture(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    store_images(live_app, tag, 2)
    page = chat_page(page_as, live_app)
    make_thumbs(page, tag, 2)
    modal = page.locator("dialog.mp")
    buttons = modal.locator("[data-mp-grid] .mt-pick")

    open_modal(page, tag)
    expect(modal.locator('[data-mp-grid] .mt[data-thumb-status="ready"]')).to_have_count(2)
    buttons.first.click()
    chosen = ring(buttons.first)
    assert AC in chosen["over"] and "inset" in chosen["over"] and "3px" in chosen["over"], chosen
    assert chosen["position"] == "absolute" and chosen["own"] == "none", chosen

    # the keyboard ring of the next tile is drawn the same way
    page.keyboard.press("Tab")
    expect(buttons.nth(1)).to_be_focused()
    focused = ring(buttons.nth(1))
    assert AC in focused["over"] and "inset" in focused["over"], focused
    assert focused["own"] == "none", focused


def test_a_failed_upload_is_ringed_red_over_the_picture(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    photo = tmp_path / f"loi-{tag}.bmp"
    photo.write_bytes(bmp(22, 22))
    page = chat_page(page_as, live_app)
    page.route(
        "**/media/uploads",
        lambda route: route.fulfill(
            status=500, content_type="application/json", body='{"error": "Hỏng"}'
        ),
    )
    modal = page.locator("dialog.mp")

    open_modal(page)
    modal.locator("[data-mp-input]").set_input_files(str(photo))
    failed = modal.locator("[data-mp-pinned] .mt.upload-error")
    expect(failed).to_have_count(1)

    red = ring(failed.locator(".mt-open"))
    assert RD in red["over"] and "inset" in red["over"], red
    assert red["own"] == "none", red
