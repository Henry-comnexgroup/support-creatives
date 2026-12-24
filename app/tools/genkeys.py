"""Print fresh SC_SECRET_KEY and SC_ENCRYPTION_KEY lines to paste into .env."""

import secrets

from cryptography.fernet import Fernet


def main() -> None:
    print(f"SC_SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"SC_ENCRYPTION_KEY={Fernet.generate_key().decode()}")


if __name__ == "__main__":
    main()
