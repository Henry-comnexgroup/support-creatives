"""Log a Gmail in to Muse, log it out, or reset its Muse agent (for checks on the bench).

    docker compose exec app python -m app.tools.muse login  --email a@gmail.com
    docker compose exec app python -m app.tools.muse logout --email a@gmail.com
    docker compose exec app python -m app.tools.muse reset  --email a@gmail.com
    docker compose exec app python -m app.tools.muse recover --kind muse_session_broken \
        --email a@gmail.com
    docker compose exec app python -m app.tools.muse audit
    docker compose exec app python -m app.tools.muse recover-video --job 48,50

`recover-video` (D41) fetches the video Muse made in the thread of failed video jobs: tool-muse
only looks at the thread (sends nothing, spends no quota); the running app delivers the video.

`audit` (antidetect-audit F0) lists every Gmail with a Muse row and the marks its stored cookies
carry: the session, `hatch_vml`, Meta's checkpoint. It reads cookie names only, opens no browser.

Runs in its own process with its own browser runtime, so the Gmail's profile must be closed on the
profile page (Camoucat cannot open a data folder another browser is using; the open then fails with
that reason). Prints each step and the outcome; never prints cookies or passwords.
"""

import argparse
import sys

from fastapi import FastAPI
from sqlalchemy import func, select

from app.modules.browser_runtime.launcher import LaunchError
from app.modules.browser_runtime.runtime import ProfileClosed, ProfileNotRunning
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.muse_login import service
from app.modules.muse_login.errors import MuseError
from app.modules.xpaths.service import XPathNotFound

ACTIONS = ("login", "logout", "reset", "recover", "audit", "recover-video")
EXPECTED = (MuseError, XPathNotFound, LaunchError, ProfileClosed, ProfileNotRunning, TimeoutError)


def _gmail_id(app: FastAPI, email: str) -> int | None:
    with app.state.sessionmaker() as db:
        stmt = select(GmailAccount.id).where(func.lower(GmailAccount.email) == email.lower())
        return db.scalar(stmt)


def run(app: FastAPI, action: str, gmail_id: int, email: str, kind: str = "") -> str:
    """Do `action` and say how it ended."""
    if action == "login":
        cookies = service.ensure_cookies(app, gmail_id, on_stage=print)
        with app.state.sessionmaker() as db:
            label = service.muse_account(db, app.state.cipher, gmail_id).state_label
        return f"{email}: {label}, {len(cookies)} cookie đã lưu"
    if action == "logout":
        service.logout(app, gmail_id, on_stage=print)
        return f"Đã đăng xuất Muse của {email}"
    if action == "recover":
        service.recover(app, gmail_id, kind, on_stage=print)
        return f"Đã chữa lỗi {kind} của {email}"
    name = service.reset_agent(app, gmail_id, on_stage=print)
    return f'Đã reset agent "{name}" của {email}'


def _yes(value: bool, yes: str = "có") -> str:
    return yes if value else "không"


def audit(app: FastAPI) -> list[str]:
    """One line per Gmail with a Muse row, then the count of held ones."""
    with app.state.sessionmaker() as db:
        rows = service.cookie_audit(db, app.state.cipher)
    lines = [
        f"#{row.gmail_id} {row.email} · {row.state_label} · hatch_sess: {_yes(row.flags.session)}"
        f" · hatch_vml: {_yes(row.flags.vml)} · checkpoint: {_yes(row.flags.checkpoint, 'CÓ')}"
        for row in rows
    ]
    held = sum(row.flags.checkpoint for row in rows)
    return [*lines, f"Có dấu checkpoint: {held}/{len(rows)}"]


def main(argv: list[str] | None = None, *, app: FastAPI | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--email", help="the Gmail, as stored on the Gmail page (not for audit)")
    parser.add_argument(
        "--kind", default="", help="recover: the error kind, e.g. muse_session_broken"
    )
    parser.add_argument("--job", default="", help="recover-video: muse job ids, comma separated")
    args = parser.parse_args(argv)
    if args.action == "recover-video":
        return _recover_videos(args.job, app)
    if args.action != "audit" and not (args.email or "").strip():
        parser.error(f"--email là bắt buộc với {args.action}")
    email = (args.email or "").strip()
    if args.action == "recover" and not args.kind:
        parser.error("recover needs --kind")

    own_app = app is None
    if app is None:
        from app.main import create_app  # here: building the app loads every module

        app = create_app()
    try:
        if args.action == "audit":
            print("\n".join(audit(app)))
            return 0
        gmail_id = _gmail_id(app, email)
        if gmail_id is None:
            print(f"Không tìm thấy Gmail: {email}", file=sys.stderr)
            return 1
        try:
            print(run(app, args.action, gmail_id, email, args.kind))
        except EXPECTED as error:
            print(f"Lỗi: {error}", file=sys.stderr)
            return 1
        return 0
    finally:
        if own_app:  # what the app's lifespan does at shutdown: stops the browser runtime
            for hook in list(app.state.shutdown_hooks):
                hook()
            app.state.engine.dispose()


def _recover_videos(jobs: str, app: FastAPI | None) -> int:
    """D41 T5: one line per job; 1 when any job could not be sent to tool-muse."""
    from app.modules.muse_bridge import service as bridge
    from app.modules.muse_bridge.worker import worker_of

    ids = [int(part) for part in jobs.replace(" ", "").split(",") if part.isdigit()]
    if not ids:
        print("recover-video cần --job <id>[,<id>…]", file=sys.stderr)
        return 2
    own_app = app is None
    if app is None:
        from app.main import create_app

        app = create_app()
    client = worker_of(app).client()
    failed = 0
    try:
        for job_id in ids:
            try:
                print(bridge.recover_video(app, job_id, client))
            except bridge.RecoverError as error:
                failed += 1
                print(f"Lỗi: {error}", file=sys.stderr)
    finally:
        client.close()
        if own_app:
            for hook in list(app.state.shutdown_hooks):
                hook()
            app.state.engine.dispose()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
