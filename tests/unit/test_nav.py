import pytest

from app.nav import NavItem, NavRegistry


def labels(registry: NavRegistry, path: str = "/") -> list[list[str]]:
    return [[link.item.label for link in s.links] for s in registry.sections(path)]


def test_items_are_grouped_by_section_then_sorted_by_order() -> None:
    nav = NavRegistry()
    nav.register(NavItem("Tài khoản", "/users", "users", section="admin", order=10))
    nav.register(NavItem("Proxy", "/proxies", "globe", order=20))
    nav.register(NavItem("Profile", "/profiles", "app-window", order=10))

    sections = nav.sections("/")

    assert [s.title for s in sections] == [None, "Quản trị"]
    assert labels(nav) == [["Profile", "Proxy"], ["Tài khoản"]]


def test_empty_sections_are_left_out() -> None:
    nav = NavRegistry()
    nav.register(NavItem("Proxy", "/proxies", "globe"))

    assert [s.key for s in nav.sections("/")] == ["main"]


@pytest.mark.parametrize(
    ("path", "active"),
    [("/proxies", True), ("/proxies/12/edit", True), ("/proxies-old", False), ("/", False)],
)
def test_active_link_matches_the_path_or_its_children(path: str, active: bool) -> None:
    nav = NavRegistry()
    nav.register(NavItem("Proxy", "/proxies", "globe"))

    assert nav.sections(path)[0].links[0].active is active


def test_duplicate_href_is_rejected() -> None:
    nav = NavRegistry()
    nav.register(NavItem("Proxy", "/proxies", "globe"))

    with pytest.raises(ValueError, match="/proxies"):
        nav.register(NavItem("Proxy 2", "/proxies", "globe"))


def test_unknown_section_is_rejected() -> None:
    with pytest.raises(ValueError, match="khac"):
        NavRegistry().register(NavItem("X", "/x", "x", section="khac"))


def test_can_see_filters_items() -> None:
    nav = NavRegistry()
    nav.register(NavItem("Proxy", "/proxies", "globe", permission="proxies.view"))
    nav.register(NavItem("Gmail", "/gmail", "mail", permission="gmail.view"))

    sections = nav.sections("/", can_see=lambda item: item.permission == "gmail.view")

    assert [link.item.label for link in sections[0].links] == ["Gmail"]
