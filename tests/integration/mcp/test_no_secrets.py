"""No tool hands a secret to Claude, even to an admin (SPEC-mcp.md, assumption 5).

Every read-only tool the registry knows is called, so a tool added later is checked too; a tool
with a required argument this file does not know fails the test until it is added to SAMPLES.
"""

import inspect
import json
import logging
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.modules.chat import service as chat_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.mcp.registry import TOOLS
from app.modules.proxies.models import Proxy
from tests.integration.gmail_accounts.conftest import add_account
from tests.integration.mcp.conftest import TokenFor
from tests.integration.media.conftest import add_item
from tests.integration.profiles.conftest import add_profile, link
from tests.integration.proxies.conftest import add_proxy
from tests.integration.xpaths.conftest import add_xpath
from tests.support.mcp_client import McpTestClient

PASSWORD = "MatKhau-Gmail-9f1c"
TOTP = "JBSWY3DPEHPK3PXP"
BACKUP = "8837-1122-9900"
RECOVERY_EMAIL = "khoi-phuc-77@example.com"
RECOVERY_PHONE = "+84 912 000 777"
PROXY_USER = "proxy-login-55a"
PROXY_PASSWORD = "proxy-secret-31b"


def _seed(app: FastAPI, admin_id: int) -> dict[str, Any]:
    gmail_id = add_account(
        app,
        "giu@gmail.com",
        password=PASSWORD,
        totp_secret=TOTP,
        backup_codes=BACKUP,
        recovery_email=RECOVERY_EMAIL,
        recovery_phone=RECOVERY_PHONE,
    )
    proxy_id = add_proxy(app, "10.0.0.1", 8080, username=PROXY_USER, password=PROXY_PASSWORD)
    with app.state.sessionmaker() as db:
        profile = add_profile(db, "Máy A", proxy_id=proxy_id)
        account = db.get(GmailAccount, gmail_id)
        assert account is not None
        link(db, profile, account)
        conversation = chat_service.create_conversation(db, admin_id)
        item = add_item(db, "a.jpg")
        encrypted = [
            account.password_encrypted,
            account.totp_secret_encrypted,
            account.backup_codes_encrypted,
            db.scalar(select(Proxy.password_encrypted).where(Proxy.id == proxy_id)),
        ]
        fingerprint_key = profile.data_key
    return {
        "samples": {
            "media_id": item.id,
            "conversation_id": conversation.id,
            "after_id": 0,
            "timeout_sec": 0,
            "code": "gmail.o_email",
            "profile_ids": [profile.id],
        },
        "markers": [
            PASSWORD,
            TOTP,
            BACKUP,
            RECOVERY_EMAIL,
            RECOVERY_PHONE,
            PROXY_USER,
            PROXY_PASSWORD,
            fingerprint_key,
            *encrypted,
        ],
    }


def _arguments(fn: Any, samples: dict[str, Any]) -> dict[str, Any]:
    arguments = {}
    for name, param in inspect.signature(fn).parameters.items():
        if name == "env":
            continue
        if name in samples:
            arguments[name] = samples[name]
        elif param.default is inspect.Parameter.empty:
            pytest.fail(f"add a sample for argument {name!r} of {fn.__name__}")
    return arguments


def test_no_read_tool_returns_a_secret(
    app: FastAPI, token_for: TokenFor, caplog: pytest.LogCaptureFixture
) -> None:
    admin, token = token_for(admin=True)
    add_xpath(app, admin, "gmail.o_email", "//input", "Ô email")
    seeded = _seed(app, admin.id)
    readers = [spec for spec in TOOLS if spec.read_only]
    assert {"list_gmail_accounts", "list_proxies", "list_profiles"} <= {
        spec.tool_name for spec in readers
    }
    with caplog.at_level(logging.DEBUG), McpTestClient(app, token) as mcp:
        for spec in readers:
            result = mcp.call(spec.tool_name, _arguments(spec.fn, seeded["samples"]))
            assert not result.is_error, spec.tool_name
            dumped = json.dumps(
                [result.structured_content, [b.model_dump() for b in result.content]],
                ensure_ascii=False,
            )
            for marker in seeded["markers"]:
                assert marker not in dumped, (spec.tool_name, marker)
    for marker in seeded["markers"]:
        assert marker not in caplog.text
    assert token not in caplog.text
