"""Print fresh SC_SECRET_KEY, SC_ENCRYPTION_KEY and SC_TOOL_MUSE_TOKEN lines to paste into .env."""

import secrets

from cryptography.fernet import Fernet


def main() -> None:
    print(f"SC_SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"SC_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
    print(f"SC_TOOL_MUSE_TOKEN={secrets.token_urlsafe(32)}")


if __name__ == "__main__":
    main()
