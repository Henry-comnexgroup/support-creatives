import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

COMPONENTS = [
    "button",
    "icon-button",
    "pill",
    "page-header",
    "table",
    "empty",
    "search",
    "select",
    "switch",
    "field",
    "field-error",
    "textarea",
    "note",
]


def macro(app: FastAPI, call: str) -> str:
    names = re.match(r"(\w+)", call).group(1)
    source = f'{{% from "_macros.html" import {names} %}}{{{{ {call} }}}}'
    return app.state.templates.env.from_string(source).render().strip()


def test_ui_kit_shows_every_shared_component(client: TestClient) -> None:
    response = client.get("/_ui")

    assert response.status_code == 200
    for name in COMPONENTS:
        assert f'data-ui="{name}"' in response.text, name


def test_ui_kit_is_not_served_in_prod(prod_client: TestClient) -> None:
    assert prod_client.get("/_ui").status_code == 404


def test_pill_renders_its_tone(app: FastAPI) -> None:
    assert macro(app, 'pill("Hoạt động", "green")') == '<span class="pill green">Hoạt động</span>'


def test_button_escapes_its_label_and_renders_extra_attributes(app: FastAPI) -> None:
    html = macro(app, 'button("<b>Lưu</b>", "primary", attrs={"hx-post": "/x", "data-a": "1"})')

    assert html.startswith('<button class="btn primary" type="button"')
    assert 'hx-post="/x"' in html
    assert "&lt;b&gt;Lưu&lt;/b&gt;" in html


def test_icon_button_has_an_accessible_name(app: FastAPI) -> None:
    html = macro(app, 'icon_button("trash-2", "Xóa", "danger")')

    assert 'aria-label="Xóa"' in html
    assert 'title="Xóa"' in html
    assert "<svg" in html


def test_field_with_error_is_marked_invalid_and_described(app: FastAPI) -> None:
    html = macro(
        app, 'field("host", "Máy chủ", value="1.2.3.4", error="Sai định dạng", required=True)'
    )

    assert 'id="f-host"' in html
    assert 'aria-invalid="true"' in html
    assert 'aria-describedby="f-host-err"' in html
    assert '<p class="err" id="f-host-err">Sai định dạng</p>' in html
    assert "required" in html


def test_field_without_error_is_not_marked_invalid(app: FastAPI) -> None:
    html = macro(app, 'field("host", "Máy chủ")')

    assert "aria-invalid" not in html
    assert 'class="err"' not in html


@pytest.mark.parametrize(("checked", "expected"), [(True, True), (False, False)])
def test_switch_reflects_checked_state(app: FastAPI, checked: bool, expected: bool) -> None:
    html = macro(app, f'switch("active", "Đang bật", checked={checked})')

    assert 'role="switch"' in html
    assert ("checked" in html) is expected


def test_select_marks_the_current_value(app: FastAPI) -> None:
    html = macro(
        app,
        'select("type", [("http", "HTTP"), ("socks5", "SOCKS5")], value="socks5", label="Loại")',
    )

    assert '<option value="socks5" selected>SOCKS5</option>' in html
    assert '<option value="http">HTTP</option>' in html


def test_ui_kit_and_its_panel_have_no_duplicate_ids(client: TestClient) -> None:
    ids = re.findall(r'\sid="([^"]+)"', client.get("/_ui").text)
    ids += re.findall(r'\sid="([^"]+)"', client.get("/_ui/panel-demo").text)

    assert sorted(i for i in set(ids) if ids.count(i) > 1) == []
