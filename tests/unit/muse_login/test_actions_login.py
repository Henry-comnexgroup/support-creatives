"""muse-login T3: the login action on a scripted muse.ai (no runtime, no browser)."""

import asyncio

import pytest
from playwright.async_api import Error as PlaywrightError

from app.modules.muse_login import actions
from app.modules.muse_login.errors import CHECKPOINT_TEXT, CODE_TEXT, Checkpoint, LoginFailed
from tests.support.muse_browser import LOGIN_CODES, MuseSite, cookie, xpaths

FAST = actions.Timing(step=0.05, check=0.05, login=0.1, held=0.02, poll=0.001)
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

    assert (
        str(caught.value) == "Không thấy login.use_password sau 0.05 giây (tab ở muse.ai/ · «Muse»)"
    )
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


# ----- D37: Meta holds the account -----

CHECKPOINT_URL = "https://auth.meta.com/checkpoints/675270400317265/"


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        (CHECKPOINT_URL, "checkpoint"),
        ("https://auth.meta.com/", "code"),
        ("https://AUTH.meta.com/login/?next=x", "code"),
        ("https://muse.ai/", None),
        ("https://muse.ai/?r=auth.meta.com/checkpoints/1/", None),
        ("https://notauth.meta.com/checkpoints/1/", None),
        ("about:blank", None),
        ("", None),
    ],
)
def test_held_reason_reads_the_address_only(url: str, reason: str | None) -> None:
    assert actions.held_reason(url) == reason


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ({"status": 200, "body": "assigned"}, (200, "assigned")),
        ({"status": 200, "body": "unavailable"}, (200, "unavailable")),
        ({"status": 401, "body": None}, (401, None)),
        ({"status": 200, "body": 7}, (200, None)),
    ],
)
def test_the_session_check_reads_the_json_status(answer: dict, expected: tuple) -> None:
    class Page:
        async def evaluate(self, script: str, arg: str) -> dict:
            assert arg == actions.SESSION_PATH
            return answer

    assert asyncio.run(actions._session(Page())) == expected


def test_a_checkpoint_after_the_password_is_a_checkpoint_at_once() -> None:
    site = MuseSite(status=401).held_after_confirm(CHECKPOINT_URL)

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "checkpoint"
    assert str(caught.value) == CHECKPOINT_TEXT
    assert isinstance(caught.value, LoginFailed)  # callers that catch LoginFailed still do


def test_another_meta_page_after_the_password_is_a_checkpoint_once_it_stays() -> None:
    site = MuseSite(status=401).held_after_confirm("https://auth.meta.com/")

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "code"
    assert str(caught.value) == CODE_TEXT


def test_a_meta_page_the_login_only_passes_through_is_not_a_checkpoint() -> None:
    class BrieflyOnMeta(MuseSite):
        def __init__(self) -> None:
            self._location: str | None = None
            self.looks = 0
            super().__init__(status=401)

        @property
        def location(self) -> str | None:
            if self._location is not None:
                self.looks += 1
                if self.looks > 3:
                    self._location = None
            return self._location

        @location.setter
        def location(self, value: str | None) -> None:
            self._location = value

    site = BrieflyOnMeta()
    site.login_page(works=False)

    def confirm() -> None:
        site.status, site.location = 200, "https://auth.meta.com/login/"

    site.when_clicked("login.password_confirm", confirm)
    patient = actions.Timing(step=0.05, check=0.05, login=10, held=10, poll=0.001)  # no clock race
    login_plan = actions.LoginPlan(
        target=TARGET, password="mat-khau-1", xpaths=xpaths(LOGIN_CODES), timing=patient
    )

    result = asyncio.run(actions.login(login_plan, site.context()))

    assert [c["name"] for c in result] == ["hatch_sess", "c_user"]


def test_an_unavailable_session_after_the_password_is_held() -> None:
    """D41 (N11): "unavailable" that lasts `timing.held` is Meta holding the account, even with no
    redirect (bench, Gmail #22 and #26: the login waited 60 s on it and said only "chưa xong")."""
    site = MuseSite(status=401).login_page(works=False)

    def confirm() -> None:
        site.status, site.session_body = 200, "unavailable"

    site.when_clicked("login.password_confirm", confirm)

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "unavailable"


def test_a_browser_meta_already_holds_fills_nothing_and_is_a_checkpoint() -> None:
    site = MuseSite(status=200, session_body="unavailable").login_page()
    site.location = "https://auth.meta.com/"

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "code"
    assert site.actions == []  # filling again would only have Meta send another code


def test_an_unavailable_session_that_stays_on_muse_is_held_too() -> None:
    """D41 (N11, user's choice A): no longer a plain failure saying "thử lại sau"; the Gmail turns
    "Cần xác minh" like a D37 checkpoint. The form is not filled (that only sends another code)."""
    site = MuseSite(status=200, session_body="unavailable").login_page()

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "unavailable"
    assert "unavailable" in str(caught.value) and "thử lại sau" not in str(caught.value)
    assert site.actions == []


def test_an_assigned_session_is_logged_in_already() -> None:
    site = MuseSite(status=200, session_body="assigned").login_page()

    run(site)

    assert site.actions == []


def test_a_checkpoint_reason_must_be_known() -> None:
    with pytest.raises(ValueError, match="checkpoint reason"):
        Checkpoint("captcha")


# ----- D37 + D38 on the bench: the cookie tries go by D37's rule -----


class HeldOnCookies(MuseSite):
    """The cookie named `accepts` brings the session of an account Meta holds: 200, "unavailable",
    and the tab on auth.meta.com (or not, with `redirect=False`)."""

    def __init__(self, accepts: str, redirect: bool = True) -> None:
        super().__init__(status=401, accepts=accepts)
        self.redirect = redirect

    def __getattribute__(self, name: str):  # type: ignore[no-untyped-def]
        value = super().__getattribute__(name)
        if name == "status" and value == 200:
            self.session_body = "unavailable"
            if self.redirect:
                self.location = "https://auth.meta.com/"
        return value


def test_saved_cookies_of_a_held_account_are_a_checkpoint_not_a_login() -> None:
    site = HeldOnCookies("stored_sess").login_page()
    given = plan_with([cookie("stored_sess"), cookie("hatch_sess")])

    with pytest.raises(Checkpoint):
        asyncio.run(actions.login(given, site.context()))

    assert site.fills() == []  # not filled again


def test_a_pasted_cookie_of_a_held_account_is_a_checkpoint_and_counts_as_used() -> None:
    site = HeldOnCookies("c_user").login_page()
    given = plan_seed([fb("c_user"), fb("xs")])

    with pytest.raises(Checkpoint):
        asyncio.run(actions.login(given, site.context()))

    assert given.seed_report.outcome == "used"  # Meta took it: the account is held, not the cookie
    assert site.fills() == []


def test_saved_cookies_that_only_give_unavailable_are_held_not_a_password_try() -> None:
    """D41 (N11): before, the password steps ran next (and Meta held the account the same way)."""
    site = HeldOnCookies("stored_sess", redirect=False).login_page()
    given = plan_with([cookie("stored_sess"), cookie("hatch_sess")])

    with pytest.raises(Checkpoint) as caught:
        asyncio.run(actions.login(given, site.context()))

    assert caught.value.reason == "unavailable"
    assert site.fills() == []


def test_an_unavailable_session_waits_for_the_redirect_to_meta() -> None:
    """Bench, 2026-12-26: a held session answers "unavailable" at once, and muse.ai sends the tab to
    auth.meta.com only some seconds later; that is still a Checkpoint, not a plain failure."""

    class LateRedirect(MuseSite):
        def __init__(self) -> None:
            self.fetches_before_redirect = 3
            super().__init__(status=200, session_body="unavailable")

        def fetch(self) -> dict:
            answer = super().fetch()
            self.fetches_before_redirect -= 1
            if self.fetches_before_redirect == 0:
                self.location = "https://auth.meta.com/"
            return answer

    site = LateRedirect().login_page()
    patient = actions.Timing(step=0.001, check=0.05, login=10, held=10, poll=0.001)
    late_plan = actions.LoginPlan(
        target=TARGET, password="mat-khau-1", xpaths=xpaths(LOGIN_CODES), timing=patient
    )

    with pytest.raises(Checkpoint) as caught:
        asyncio.run(actions.login(late_plan, site.context()))

    assert caught.value.reason == "code"
    assert site.actions == []


def test_saved_cookies_of_a_held_account_that_redirects_late_are_a_checkpoint() -> None:
    """Bench, 2026-12-26 (Gmail #8): the saved cookies give "unavailable" at once and the tab goes
    to auth.meta.com seconds later; the try waits for it instead of going on to the form."""

    class LateHeld(MuseSite):
        def __init__(self) -> None:
            self.looks = 0
            super().__init__(status=401, accepts="stored_sess")

        def fetch(self) -> dict:
            if self.status == 200:
                self.session_body = "unavailable"
                self.looks += 1
                if self.looks == 3:
                    self.location = "https://auth.meta.com/"
            return super().fetch()

    site = LateHeld().login_page()
    patient = actions.Timing(step=0.001, check=0.05, login=10, held=10, poll=0.001)
    given = actions.LoginPlan(
        target=TARGET,
        password="mat-khau-1",
        xpaths=xpaths(LOGIN_CODES),
        timing=patient,
        stored_cookies=[cookie("stored_sess"), cookie("hatch_sess")],
    )

    with pytest.raises(Checkpoint):
        asyncio.run(actions.login(given, site.context()))

    assert site.fills() == []


def test_a_redirect_to_meta_during_the_session_check_is_a_checkpoint_not_a_logout() -> None:
    """Bench, Gmail #8: the tab went to auth.meta.com/checkpoints/ while /api/session was asked;
    there the fetch answers 404, which must not read as "logged out, fill the form"."""

    class RedirectDuringFetch(MuseSite):
        def fetch(self) -> dict:
            self.location = CHECKPOINT_URL
            return {"status": 404, "body": None}

    site = RedirectDuringFetch(status=401).login_page()

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "checkpoint"
    assert site.actions == []


def test_saved_cookies_that_move_the_tab_during_the_check_are_a_checkpoint() -> None:
    """Bench, Gmail #8: with the saved cookies the tab went to auth.meta.com/checkpoints/ while
    /api/session was asked, and that fetch answered 404: a Checkpoint, not "go to the form"."""

    class MovesOnFetch(MuseSite):
        def fetch(self) -> dict:
            if self.status == 200:
                self.location = "https://auth.meta.com/checkpoints/1/"
                return {"status": 404, "body": None}
            return super().fetch()

    site = MovesOnFetch(status=401, accepts="stored_sess").login_page()
    given = plan_with([cookie("stored_sess"), cookie("hatch_sess")])

    with pytest.raises(Checkpoint) as caught:
        asyncio.run(actions.login(given, site.context()))

    assert caught.value.reason == "checkpoint"
    assert site.fills() == []


class Answers(MuseSite):
    """/api/session answers in turn, then the tab goes to `then` (a held account on the bench)."""

    def __init__(self, answers: list[tuple[int, str | None]], then: str | None = None) -> None:
        super().__init__(status=answers[0][0])
        self.answers, self.then = list(answers), then

    def fetch(self) -> dict:
        self.fetches += 1
        if self.answers:
            self.status, self.session_body = self.answers.pop(0)
        elif self.then:
            self.location = self.then
        return {"status": self.status, "body": self.session_body}


def test_a_held_session_that_drops_to_401_before_the_redirect_is_a_checkpoint() -> None:
    """Bench, Gmail #8: 200 "unavailable", then 401 on muse.ai, then auth.meta.com/checkpoints/."""
    site = Answers([(200, "unavailable"), (401, None), (401, None)], then=CHECKPOINT_URL)
    site.login_page()
    patient = actions.Timing(step=0.001, check=0.05, login=10, held=10, poll=0.001)
    held_plan = actions.LoginPlan(
        target=TARGET, password="mat-khau-1", xpaths=xpaths(LOGIN_CODES), timing=patient
    )

    with pytest.raises(Checkpoint) as caught:
        asyncio.run(actions.login(held_plan, site.context()))

    assert caught.value.reason == "checkpoint"
    assert site.actions == []


def test_the_form_not_showing_while_on_meta_is_a_checkpoint_not_a_missing_element() -> None:
    class MovesWhileFilling(MuseSite):
        def __init__(self) -> None:
            self.reads = 0
            super().__init__(status=401)

        @property
        def location(self) -> str | None:
            self.reads += 1
            return CHECKPOINT_URL if self.reads > 1 else None  # after the first check

        @location.setter
        def location(self, value: str | None) -> None:
            pass

    site = MovesWhileFilling().login_page()
    site.hide("input.input")

    with pytest.raises(Checkpoint) as caught:
        run(site)

    assert caught.value.reason == "checkpoint"


def test_saved_cookies_whose_session_drops_to_401_before_the_redirect_are_a_checkpoint() -> None:
    """Bench, Gmail #8, as traced: after the saved cookies, 200 "unavailable", then 401 on
    muse.ai, then auth.meta.com/checkpoints/. Not a reason to go to the form."""

    class DropsThenMoves(MuseSite):
        def __init__(self) -> None:
            self.after = [(200, "unavailable"), (401, None), (401, None)]
            super().__init__(status=401, accepts="stored_sess")

        def fetch(self) -> dict:
            if self.status == 200 or not self.after or self.after[0][0] != 200 or self.added:
                if self.added and self.after:
                    self.status, self.session_body = self.after.pop(0)
                elif self.added:
                    self.location = "https://auth.meta.com/checkpoints/1/"
            return super().fetch()

    site = DropsThenMoves().login_page()
    patient = actions.Timing(step=0.001, check=0.05, login=10, held=10, poll=0.001)
    given = actions.LoginPlan(
        target=TARGET,
        password="mat-khau-1",
        xpaths=xpaths(LOGIN_CODES),
        timing=patient,
        stored_cookies=[cookie("stored_sess"), cookie("hatch_sess")],
    )

    with pytest.raises(Checkpoint) as caught:
        asyncio.run(actions.login(given, site.context()))

    assert caught.value.reason == "checkpoint"
    assert site.fills() == []


# ----- antidetect-audit T16: typed key by key, with a person's pauses -----


def test_the_form_is_typed_key_by_key_never_filled_at_once() -> None:
    site = MuseSite(status=401).login_page()

    run(site)

    assert site.keys == {"input.input": len("a@gmail.com"), "input.password": len("mat-khau-1")}
    assert site.emptied == ["input.input", "input.password"]  # emptied first, then typed


def test_a_person_pauses_before_typing_between_steps_and_between_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pauses: list[float] = []

    async def record(seconds: float) -> None:
        pauses.append(seconds)

    monkeypatch.setattr(actions, "PACE", actions.Pace(settle=(3, 3), step=(1, 1), key=(0.1, 0.1)))
    monkeypatch.setattr(actions, "_sleep", record)
    site = MuseSite(status=401).login_page()

    run(site)

    keys = len("a@gmail.com") + len("mat-khau-1")
    assert pauses[0] == 3  # the page has loaded: a look before the first field
    assert pauses.count(1) == 4  # between the five steps of the form
    assert pauses.count(0.1) == keys


def test_the_session_is_asked_every_2_5_seconds_while_the_login_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(actions, "PACE", actions.Pace())
    assert actions.login_poll(FAST) == 2.5
    monkeypatch.setattr(actions, "PACE", actions.NO_PACE)
    assert actions.login_poll(FAST) == FAST.poll  # tests keep their own short poll


# D40 (N6, khảo sát 2026-12-26, Gmail #22 và #26): "Đăng nhập Muse chưa xong sau 60 giây" không
# cho biết tab dừng ở đâu, nên không phân biệt được captcha, 2FA, sai mật khẩu hay proxy chậm.
FB_LOGIN = (
    "https://www.facebook.com/login/device-based/regular/login/?login_attempt=1"
    "&next=https%3A%2F%2Fmuse.ai&token=secret-123#frag"
)


def test_a_login_that_runs_out_of_time_says_where_the_tab_stood() -> None:
    site = MuseSite(status=401).login_page(works=False)
    site.location, site.title = FB_LOGIN, "Log in to Facebook"

    with pytest.raises(LoginFailed) as caught:
        run(site)

    assert str(caught.value) == (
        "Đăng nhập Muse chưa xong sau 0.1 giây "
        "(tab ở www.facebook.com/login/device-based/regular/login/ · «Log in to Facebook»)"
    )
    assert not isinstance(caught.value, Checkpoint)


def test_the_tab_note_never_shows_the_query_or_the_fragment() -> None:
    class Page:
        url = FB_LOGIN

        async def title(self) -> str:
            return "x" * 100

    note = asyncio.run(actions._tab_note(Page()))
    assert note == f" (tab ở www.facebook.com/login/device-based/regular/login/ · «{'x' * 60}»)"
    assert "token" not in note and "next=" not in note and "frag" not in note


def test_a_tab_that_cannot_be_read_adds_nothing() -> None:
    class Page:
        url = "https://muse.ai/"

        async def title(self) -> str:
            raise PlaywrightError("Target page, context or browser has been closed")

    assert asyncio.run(actions._tab_note(Page())) == ""


def test_a_pasted_cookie_that_only_gives_unavailable_is_used_and_held() -> None:
    """D41 (N11): Meta took the pasted cookie but holds the account: "used", "Cần xác minh"."""
    site = HeldOnCookies("c_user", redirect=False).login_page()
    given = plan_seed([fb("c_user"), fb("xs")])

    with pytest.raises(Checkpoint) as caught:
        asyncio.run(actions.login(given, site.context()))

    assert caught.value.reason == "unavailable"
    assert given.seed_report.outcome == "used"
    assert site.fills() == []
