"""muse-login T2: which exported cookies are kept, the session check, encryption."""

import pytest
from cryptography.fernet import Fernet

from app.crypto import Cipher
from app.modules.muse_login import cookies

FIELDS = ("name", "value", "domain", "path", "expires", "httpOnly", "secure", "sameSite")


def cookie(name: str, domain: str) -> dict[str, object]:
    return {
        "name": name,
        "value": f"v-{name}",
        "domain": domain,
        "path": "/",
        "expires": 1893456000.5,
        "httpOnly": True,
        "secure": True,
        "sameSite": "Lax",
    }


def test_only_muse_meta_and_facebook_cookies_are_kept() -> None:
    exported = [
        cookie("hatch_sess", "muse.ai"),
        cookie("a", ".muse.ai"),
        cookie("b", "www.meta.com"),
        cookie("c", ".facebook.com"),
        cookie("d", "google.com"),
        cookie("e", "notmuse.ai"),
        cookie("f", "muse.ai.evil.com"),
    ]

    assert [c["name"] for c in cookies.keep(exported)] == ["hatch_sess", "a", "b", "c"]


def test_export_without_the_session_cookie_fails() -> None:
    with pytest.raises(cookies.CookieError, match="hatch_sess"):
        cookies.export([cookie("a", "muse.ai"), cookie("hatch_sess", "google.com")])


def test_export_keeps_every_field_tool_muse_reads() -> None:
    kept = cookies.export([cookie("hatch_sess", "muse.ai")])

    assert tuple(kept[0]) == FIELDS
    assert kept[0]["value"] == "v-hatch_sess"


def test_encrypt_then_decrypt_gives_the_same_list_and_hides_the_values() -> None:
    cipher = Cipher(Fernet.generate_key().decode())
    exported = [cookie("hatch_sess", "muse.ai"), cookie("b", "meta.com")]

    token = cookies.encrypt(cipher, exported)

    assert "v-hatch_sess" not in token
    assert cookies.decrypt(cipher, token) == exported


def test_no_token_decrypts_to_no_cookies() -> None:
    assert cookies.decrypt(Cipher(Fernet.generate_key().decode()), "") == []


def test_a_url_cookie_is_kept_by_its_host() -> None:
    kept = cookies.keep(
        [
            {"name": "__Host-a", "value": "1", "url": "https://muse.ai/"},
            {"name": "b", "value": "2", "url": "https://accounts.google.com/"},
        ]
    )

    assert [c["name"] for c in kept] == ["__Host-a"]


# ----- antidetect-audit T1: the marks a login leaves in the cookies -----


def test_flags_read_the_session_the_verified_mark_and_the_checkpoint_by_name() -> None:
    good = cookies.flags([cookie("hatch_sess", "muse.ai"), cookie("hatch_vml", "muse.ai")])
    held = cookies.flags(
        [cookie("hatch_sess", "muse.ai"), cookie("__Host-hatch_checkpoint_resume", "muse.ai")]
    )

    assert good == cookies.CookieFlags(session=True, vml=True, checkpoint=False)
    assert held == cookies.CookieFlags(session=True, vml=False, checkpoint=True)


def test_flags_of_no_cookies_are_all_false() -> None:
    assert cookies.flags([]) == cookies.CookieFlags(session=False, vml=False, checkpoint=False)
