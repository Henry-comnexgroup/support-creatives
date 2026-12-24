"""Sidebar menu registry. Each feature module registers its own entries on app.state.nav."""

from collections.abc import Callable
from dataclasses import dataclass

SECTION_TITLES: dict[str, str | None] = {"main": None, "admin": "Quản trị"}


@dataclass(frozen=True, slots=True)
class NavItem:
    label: str
    href: str
    icon: str
    section: str = "main"
    order: int = 100
    permission: str | None = None


@dataclass(frozen=True, slots=True)
class NavLink:
    item: NavItem
    active: bool


@dataclass(frozen=True, slots=True)
class NavSection:
    key: str
    title: str | None
    links: list[NavLink]


class NavRegistry:
    def __init__(self) -> None:
        self._items: list[NavItem] = []

    def register(self, item: NavItem) -> None:
        if item.section not in SECTION_TITLES:
            raise ValueError(f"Nhóm menu không tồn tại: {item.section}")
        if any(existing.href == item.href for existing in self._items):
            raise ValueError(f"Mục menu đã có đường dẫn {item.href}")
        self._items.append(item)

    def sections(
        self, current_path: str, can_see: Callable[[NavItem], bool] | None = None
    ) -> list[NavSection]:
        visible = [item for item in self._items if can_see is None or can_see(item)]
        result = []
        for key, title in SECTION_TITLES.items():
            items = sorted(
                (item for item in visible if item.section == key),
                key=lambda item: (item.order, item.label),
            )
            if items:
                links = [NavLink(item, _is_active(item.href, current_path)) for item in items]
                result.append(NavSection(key, title, links))
        return result


def _is_active(href: str, path: str) -> bool:
    return path == href or path.startswith(href.rstrip("/") + "/")
