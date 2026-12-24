"""/_ui: every shared component on one page. Not mounted when SC_ENV=prod."""

from types import SimpleNamespace

from fastapi import APIRouter, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.web.render import render
from app.web.toast import hx_toast, redirect_with_toast

router = APIRouter(prefix="/_ui", include_in_schema=False)

DEMO_USER = SimpleNamespace(initials="NV", name="Người dùng mẫu", role_label="Quản trị viên")


@router.get("", response_class=HTMLResponse)
def ui_kit(request: Request) -> HTMLResponse:
    return render(request, "ui_kit.html", current_user=DEMO_USER)


@router.get("/panel-demo", response_class=HTMLResponse)
def panel_demo(request: Request) -> HTMLResponse:
    return render(request, "ui_kit_panel.html")


@router.post("/panel-demo")
def panel_demo_save() -> Response:
    return hx_toast(Response(), "Đã lưu proxy (mẫu).", extra={"sc:panel-close": True})


@router.post("/delete-demo")
def delete_demo() -> Response:
    return hx_toast(Response(), "Đã xóa profile mẫu.", "info")


@router.post("/hx-toast-demo")
def hx_toast_demo() -> Response:
    return hx_toast(Response(), "Đã kiểm tra lại proxy (mẫu).")


@router.post("/toast-demo")
def toast_demo(request: Request) -> RedirectResponse:
    return redirect_with_toast(request, "/_ui", "Đã lưu thay đổi (mẫu).")
