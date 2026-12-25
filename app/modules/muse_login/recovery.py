"""One name per kind of Muse error, and the steps that mend it (SPEC-muse-recovery.md).

To teach the module a new kind of error, add one line to RECOVERIES. A new step is a name here
plus its runner in `service.STEP_RUNNERS`. Nothing in here touches the browser.
"""

from app.modules.muse_login.errors import UnknownErrorKind

# step name -> what the person sees ("Đang <label> Muse của ...", "<label>: <reason>")
STEPS: dict[str, str] = {
    "reset_agent": "reset agent",
    "logout": "đăng xuất",
    "clear_browser_cookies": "xóa cookie trình duyệt",
    "login": "đăng nhập lại",
}

# error kind -> steps, in order, stopping at the first that fails
RECOVERIES: dict[str, tuple[str, ...]] = {
    # The Muse session is broken: logging in again does not mend it.
    "muse_session_broken": ("reset_agent", "logout", "clear_browser_cookies", "login"),
}


def steps_for(kind: str) -> tuple[str, ...]:
    try:
        return RECOVERIES[kind]
    except KeyError:
        known = ", ".join(sorted(RECOVERIES))
        raise UnknownErrorKind(f"Loại lỗi Muse không có: {kind} (có: {known})") from None
