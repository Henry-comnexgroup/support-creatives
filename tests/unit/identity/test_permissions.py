import pytest

from app.modules.identity.permissions import (
    ALL,
    ROLES_MANAGE,
    USERS_MANAGE,
    USERS_VIEW,
    Permission,
    PermissionRegistry,
    registry,
)


def test_declare_returns_the_key_for_use_in_require() -> None:
    reg = PermissionRegistry()

    key = reg.declare(Permission("proxies.view", "Xem proxy", group="Proxy"))

    assert key == "proxies.view"
    assert "proxies.view" in reg


@pytest.mark.parametrize("key", ["proxies", "Proxies.view", "proxies.view.all", "1x.view", ""])
def test_badly_formed_keys_are_rejected(key: str) -> None:
    with pytest.raises(ValueError, match="Mã quyền"):
        Permission(key, "X", group="X")


def test_duplicate_keys_are_rejected() -> None:
    reg = PermissionRegistry()
    reg.declare(Permission("proxies.view", "Xem proxy", group="Proxy"))

    with pytest.raises(ValueError, match=r"proxies\.view"):
        reg.declare(Permission("proxies.view", "Lần hai", group="Proxy"))


def test_identity_declares_its_own_permissions() -> None:
    assert {USERS_VIEW, USERS_MANAGE, ROLES_MANAGE} == {
        "users.view",
        "users.manage",
        "roles.manage",
    }
    assert all(key in registry for key in (USERS_VIEW, USERS_MANAGE, ROLES_MANAGE))


def test_all_contains_every_key_even_future_ones() -> None:
    assert "users.view" in ALL
    assert "module.that_does_not_exist_yet" in ALL
