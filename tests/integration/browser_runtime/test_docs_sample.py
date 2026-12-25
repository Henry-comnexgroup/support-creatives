"""D20: the sample module in docs/browser-modules.md runs as written, with the fake launcher."""

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from app.modules.browser_runtime import service
from app.modules.xpaths.service import XPathNotFound
from tests.conftest import MakeUser
from tests.integration.profiles.conftest import add_profile
from tests.integration.xpaths.conftest import add_xpath
from tests.support.browser import FakeLauncher

DOC = Path(__file__).resolve().parents[3] / "docs" / "browser-modules.md"
URL = "http://site.test/start"


def sample_namespace() -> dict[str, Any]:
    blocks = re.findall(r"```python\n(.*?)```", DOC.read_text(encoding="utf-8"), re.S)
    samples = [block for block in blocks if block.startswith("# sample-module")]
    assert len(samples) == 1, "docs/browser-modules.md needs exactly one `# sample-module` block"
    namespace: dict[str, Any] = {}
    exec(compile(samples[0], str(DOC), "exec"), namespace)  # noqa: S102 - our own documentation
    return namespace


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app


@pytest.fixture
def launcher() -> FakeLauncher:  # replaces the conftest one: pages have titles
    return FakeLauncher(titles={URL: "Trang mẫu"})


def make_profile(app: FastAPI) -> int:
    with app.state.sessionmaker() as db:
        return add_profile(db).id


def test_the_sample_opens_the_profile_goes_to_the_page_clicks_and_reads_the_title(
    ready: FastAPI, launcher: FakeLauncher, make_user: MakeUser
) -> None:
    read_title = sample_namespace()["read_title"]
    add_xpath(ready, make_user(roles=("admin",)), "sample.start_button", '//button[@id="start"]')
    pid = make_profile(ready)

    assert read_title(ready, pid, URL, click_code="sample.start_button", actor="an") == "Trang mẫu"

    page = launcher.handles[0].context.pages[-1]
    assert page.visited == [URL]
    assert page.actions == [("click", 'xpath=//button[@id="start"]', None)]
    assert service.runtime_of(ready).status(pid).state == "running"

    assert read_title(ready, pid, URL) == "Trang mẫu"  # already running: no second browser
    assert launcher.calls_count == 1


def test_the_sample_reports_a_missing_xpath_before_opening(
    ready: FastAPI, launcher: FakeLauncher
) -> None:
    read_title = sample_namespace()["read_title"]
    pid = make_profile(ready)

    with pytest.raises(XPathNotFound):
        read_title(ready, pid, URL, click_code="sample.missing")
    assert launcher.calls_count == 0
