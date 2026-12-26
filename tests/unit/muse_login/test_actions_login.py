"""muse-login T3: the login action on a scripted muse.ai (no runtime, no browser)."""

import asyncio

import pytest
from playwright.async_api import Error as PlaywrightError

from app.modules.muse_login import actions
from app.modules.muse_login.errors import LoginFailed
from tests.support.muse_browser import LOGIN_CODES, MuseSite, cookie, xpaths

FAST = actions.Timing(step=0.05, check=0.05, login=0.1, poll=0.001)
TARGET = actions.Target(email="a@gmail.com", profile_name="P1")


def plan() -> actions.LoginPlan:
    return actions.LoginPlan(
        target=TARGET, password="mat-khau-1", xpaths=xpaths(LOGIN_CODES), timing=FAST
    )


def run(site: MuseSite) -> list[dict]:
    return asyncio.run(actions.login(plan(), site.context()))


def test_a_browser_already_logged_in_fills_nothing_and_returns_the_cookies() -> None:
    site = MuseSite(status=200, cookies=[cookie("hatch_sess"), cookie("x", "google.com")])

    result = run(site)

    assert [c["name"] for c in result] == ["hatch_sess"]
    assert site.actions == []
    assert site.contexts[0].pages[-1].visited == ["https://muse.ai"]


def test_login_follows_the_users_steps_for_the_gmail_asked_for() -> None:
    site = MuseSite(status=401).login_page()

    result = run(site)

    assert site.actions == [
        ("fill", "input.input", "a@gmail.com"),
        ("click", "login.button_continue", "first"),
        ("click", "login.use_password", "first"),
        ("fill", "input.password", "mat-khau-1"),
        ("click", "login.password_confirm", "first"),
    ]
    assert [c["name"] for c in result] == ["hatch_sess", "c_user"]


def test_the_pages_error_message_fails_the_login_with_its_text() -> None:
    site = MuseSite(status=401).login_page(error="  Mật khẩu không đúng  ")

    with pytest.raises(LoginFailed, match=r"^Mật khẩu không đúng$"):
        run(site)


def test_no_session_cookie_after_login_fails() -> None:
    site = MuseSite(status=401, cookies=[cookie("c_user")]).login_page()

    with pytest.raises(LoginFailed, match="hatch_sess"):
        run(site)


def test_a_session_that_never_turns_200_fails_after_the_wait() -> None:
    site = MuseSite(status=401).login_page(works=False)

    with pytest.raises(LoginFailed, match=r"Đăng nhập Muse chưa xong sau 0\.1 giây"):
        run(site)


def test_a_missing_element_names_its_code_and_not_its_xpath() -> None:
    site = MuseSite(status=401).login_page()
    site.hide("login.use_password")

    with pytest.raises(LoginFailed) as caught:
        run(site)

    assert str(caught.value) == "Không thấy login.use_password sau 0.05 giây"
    assert "//" not in str(caught.value)


def test_the_session_check_asks_again_while_the_tab_is_between_pages() -> None:
    site = MuseSite(status=200, broken_fetches=2)

    run(site)

    assert site.fetches == 3


def test_the_session_check_gives_up_when_the_tab_never_answers() -> None:
    site = MuseSite(status=200, broken_fetches=10_000)

    with pytest.raises(LoginFailed, match="Không hỏi được trạng thái đăng nhập Muse"):
        run(site)


def test_the_plan_never_shows_the_password() -> None:
    assert "mat-khau-1" not in repr(plan())


def test_the_error_check_ignores_a_tab_between_two_pages() -> None:
    class Navigating:
        async def is_visible(self) -> bool:
            raise PlaywrightError("Execution context was destroyed (navigation)")

    assert asyncio.run(actions._error_text(Navigating())) is None


# ----- the Gmail's saved cookies first (SPEC-amend-login-cookie-first) -----


def plan_with(stored: list[dict]) -> actions.LoginPlan:
    return actions.LoginPlan(
        target=TARGET,
        password="mat-khau-1",
        xpaths=xpaths(LOGIN_CODES),
        timing=FAST,
        stored_cookies=stored,
    )


def run_with(site: MuseSite, stored: list[dict]) -> list[dict]:
    return asyncio.run(actions.login(plan_with(stored), site.context()))


def test_saved_cookies_that_still_work_log_in_without_filling() -> None:
    site = MuseSite(status=401, accepts="stored_sess").login_page()
    stored = [cookie("stored_sess"), cookie("x", "google.com")]

    result = run_with(site, stored)

    assert site.actions == []
    assert [[c["name"] for c in call] for call in site.added] == [["stored_sess"]]  # three domains
    assert "hatch_sess" in [c["name"] for c in result]
    assert site.contexts[0].pages[-1].visited == ["https://muse.ai", "https://muse.ai"]


def test_a_browser_already_logged_in_does_not_load_the_saved_cookies() -> None:
    site = MuseSite(status=200)

    run_with(site, [cookie("stored_sess")])

    assert site.added == []
    assert site.actions == []


def test_expired_saved_cookies_fall_back_to_the_users_steps() -> None:
    site = MuseSite(status=401).login_page()  # accepts nothing: the saved cookies are dead

    run_with(site, [cookie("stored_sess")])

    assert len(site.added) == 1
    assert site.fills() == [("input.input", "a@gmail.com"), ("input.password", "mat-khau-1")]


def test_no_saved_cookies_behave_as_before() -> None:
    site = MuseSite(status=401).login_page()

    run_with(site, [])

    assert site.added == []
    assert site.fills() == [("input.input", "a@gmail.com"), ("input.password", "mat-khau-1")]


def test_saved_cookies_of_other_domains_only_are_not_loaded() -> None:
    site = MuseSite(status=401).login_page()

    run_with(site, [cookie("x", "google.com")])

    assert site.added == []
    assert len(site.fills()) == 2


def test_a_browser_that_refuses_the_saved_cookies_falls_back_to_the_users_steps() -> None:
    site = MuseSite(status=401, add_cookies_error=True).login_page()

    run_with(site, [cookie("stored_sess")])

    assert len(site.added) == 1
    assert len(site.fills()) == 2


def test_both_ways_failing_reports_the_password_failure() -> None:
    site = MuseSite(status=401).login_page(error="Mật khẩu không đúng")

    with pytest.raises(LoginFailed, match=r"^Mật khẩu không đúng$"):
        run_with(site, [cookie("stored_sess")])


def test_the_plan_never_shows_the_saved_cookies() -> None:
    assert "value-of-stored_sess" not in repr(plan_with([cookie("stored_sess")]))


# ----- D38: the cookie pasted with the Gmail, tried once after the saved ones -----


def fb(name: str) -> dict:
    return cookie(name, ".facebook.com")


HOST = {"name": "__Host-hatch_x", "value": "v", "url": "https://muse.ai/", "secure": True}


def plan_seed(seed: list[dict], stored: list[dict] | None = None) -> actions.LoginPlan:
    return actions.LoginPlan(
        target=TARGET,
        password="mat-khau-1",
        xpaths=xpaths(LOGIN_CODES),
        timing=FAST,
        stored_cookies=stored or [],
        seed=tuple(seed),
    )


def run_seed(
    site: MuseSite, seed: list[dict], stored: list[dict] | None = None
) -> tuple[actions.LoginPlan, list[dict]]:
    given = plan_seed(seed, stored)
    return given, asyncio.run(actions.login(given, site.context()))


def names(cookies: list[dict]) -> list[str]:
    return [c["name"] for c in cookies]


def test_a_working_pasted_cookie_logs_in_without_filling() -> None:
    site = MuseSite(status=401, accepts="c_user").login_page()

    given, result = run_seed(site, [fb("c_user"), fb("xs")])

    assert site.actions == [] and site.cleared == []
    assert [names(call) for call in site.added] == [["c_user", "xs"]]
    assert given.seed_report.outcome == "used"
    assert "hatch_sess" in names(result)


def test_the_saved_cookies_come_first_then_the_pasted_one() -> None:
    site = MuseSite(status=401, accepts="c_user").login_page()

    given, _ = run_seed(site, [fb("c_user")], stored=[cookie("stored_sess")])

    assert [names(call) for call in site.added] == [["stored_sess"], ["c_user"]]
    assert given.seed_report.outcome == "used" and site.actions == []


def test_working_saved_cookies_leave_the_pasted_one_untried() -> None:
    site = MuseSite(status=401, accepts="stored_sess").login_page()

    given, _ = run_seed(site, [fb("c_user")], stored=[cookie("stored_sess")])

    assert [names(call) for call in site.added] == [["stored_sess"]]
    assert given.seed_report.outcome is None


def test_a_browser_already_logged_in_leaves_the_pasted_cookie_untried() -> None:
    site = MuseSite(status=200)

    given, _ = run_seed(site, [fb("c_user")])

    assert site.added == [] and given.seed_report.outcome is None


def test_a_dead_pasted_cookie_is_taken_out_before_the_password_steps() -> None:
    site = MuseSite(status=401).login_page()  # accepts nothing

    given, result = run_seed(site, [fb("c_user"), HOST])

    assert given.seed_report.outcome == "dead"
    assert site.cleared == [("c_user", ".facebook.com", "/"), ("__Host-hatch_x", "muse.ai", "/")]
    assert ("c_user", ".facebook.com") not in [(c["name"], c["domain"]) for c in site.cookies]
    assert ("c_user", "muse.ai") in [(c["name"], c.get("domain")) for c in site.cookies]
    assert site.fills() == [("input.input", "a@gmail.com"), ("input.password", "mat-khau-1")]
    assert site.contexts[0].pages[-1].visited == ["https://muse.ai"] * 3
    assert "hatch_sess" in names(result)


def test_a_dead_pasted_cookie_and_a_wrong_password_still_say_dead() -> None:
    site = MuseSite(status=401).login_page(error="Mật khẩu không đúng")
    given = plan_seed([fb("c_user")])

    with pytest.raises(LoginFailed, match=r"^Mật khẩu không đúng$"):
        asyncio.run(actions.login(given, site.context()))

    assert given.seed_report.outcome == "dead"


def test_a_pasted_cookie_of_other_domains_only_is_dead_without_loading() -> None:
    site = MuseSite(status=401).login_page()

    given, _ = run_seed(site, [cookie("SID", ".google.com")])

    assert site.added == [] and given.seed_report.outcome == "dead"
    assert len(site.fills()) == 2


def test_a_browser_refusing_the_pasted_cookie_counts_it_dead() -> None:
    site = MuseSite(status=401, add_cookies_error=True).login_page()

    given, _ = run_seed(site, [fb("c_user")])

    assert given.seed_report.outcome == "dead" and len(site.fills()) == 2


def test_no_answer_after_loading_the_pasted_cookie_leaves_it_untried() -> None:
    site = MuseSite(status=401).login_page()
    context = site.context()
    add = context.add_cookies

    async def add_then_lose_the_tab(cookies: list[dict]) -> None:
        await add(cookies)
        site.broken_fetches = 10_000

    context.add_cookies = add_then_lose_the_tab  # type: ignore[method-assign]
    given = plan_seed([fb("c_user")])

    with pytest.raises(LoginFailed, match="Không hỏi được trạng thái"):
        asyncio.run(actions.login(given, context))

    assert given.seed_report.outcome is None


def test_the_plan_never_shows_the_pasted_cookie() -> None:
    assert "value-of-c_user" not in repr(plan_seed([fb("c_user")]))
