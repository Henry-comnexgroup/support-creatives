"""Reset a user's password from the command line (e.g. when the only admin is locked out).

    docker compose exec app python -m app.tools.reset_password <email>

Prints a temporary password, forces a change at the next login and ends every session.
"""

import argparse
import sys

from sqlalchemy import select

from app.config import Env, Settings, get_settings
from app.db import make_engine, make_sessionmaker
from app.modules.identity.models import User
from app.modules.identity.passwords import Passwords
from app.modules.identity.service_users import reset_password


def main(argv: list[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("email")
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    email = args.email.strip().lower()

    engine = make_engine(settings.database_url)
    try:
        with make_sessionmaker(engine)() as db:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                print(f"Không tìm thấy tài khoản: {email}", file=sys.stderr)
                return 1
            temporary = reset_password(db, Passwords(fast=settings.env is Env.TEST), user)
    finally:
        engine.dispose()
    print(f"Mật khẩu tạm cho {email}: {temporary}")
    print("Người dùng phải đổi mật khẩu ở lần đăng nhập tới. Mọi phiên cũ đã bị thu hồi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
