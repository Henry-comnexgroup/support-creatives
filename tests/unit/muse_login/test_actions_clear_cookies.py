"""muse-recovery T2: clearing the browser's cookies."""

import asyncio

from app.modules.muse_login import actions
from tests.support.muse_browser import MuseSite, cookie


def test_clear_browser_cookies_empties_the_context_and_leaves_the_tabs() -> None:
    site = MuseSite(status=200, cookies=[cookie("hatch_sess"), cookie("SID", ".google.com")])
    context = site.context()

    asyncio.run(actions.clear_browser_cookies(context))

    assert asyncio.run(context.cookies()) == []
    assert len(context.pages) == 1
