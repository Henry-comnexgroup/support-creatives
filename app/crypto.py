"""Encrypt secrets at rest (Gmail passwords, 2FA secrets, proxy passwords) with Fernet."""

from cryptography.fernet import Fernet, InvalidToken


class DecryptionError(Exception):
    """The value cannot be decrypted with the current SC_ENCRYPTION_KEY."""


class Cipher:
    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def __repr__(self) -> str:
        return "Cipher(key=***)"

    def encrypt(self, plain: str) -> str:
        return self._fernet.encrypt(plain.encode("utf-8")).decode("ascii")

    def decrypt(self, token: str) -> str:
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeEncodeError):
            raise DecryptionError(
                "Không giải mã được dữ liệu: sai SC_ENCRYPTION_KEY hoặc dữ liệu đã hỏng"
            ) from None
