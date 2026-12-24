"""Password hashing (Argon2id), the password policy and temporary passwords."""

import secrets
import string
from functools import cached_property

from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError
from pwdlib.hashers.argon2 import Argon2Hasher

MIN_LENGTH = 10
MAX_LENGTH = 128
TEMPORARY_LENGTH = 16
TEMPORARY_ALPHABET = "".join(c for c in string.ascii_letters + string.digits if c not in "0O1lI")
# Cheap parameters for the test suite only (SC_ENV=test); production keeps pwdlib's defaults.
_FAST_PARAMS = {"time_cost": 1, "memory_cost": 1024, "parallelism": 1}


class PasswordPolicyError(ValueError):
    """The new password breaks the policy; the message is shown to the user."""


class Passwords:
    def __init__(self, *, fast: bool = False) -> None:
        hasher = Argon2Hasher(**_FAST_PARAMS) if fast else Argon2Hasher()
        self._hash = PasswordHash((hasher,))

    def hash(self, plain: str) -> str:
        return self._hash.hash(plain)

    def verify(self, plain: str, hashed: str) -> bool:
        try:
            return self._hash.verify(plain, hashed)
        except (PwdlibError, ValueError):
            return False

    @cached_property
    def _dummy_hash(self) -> str:
        return self.hash(secrets.token_urlsafe(16))

    def dummy_verify(self, plain: str) -> bool:
        """Spend the same time as a real check when the email does not exist."""
        self.verify(plain, self._dummy_hash)
        return False


def check_policy(new: str, *, email: str, current: str | None = None) -> None:
    if len(new) < MIN_LENGTH:
        raise PasswordPolicyError(f"Mật khẩu phải có ít nhất {MIN_LENGTH} ký tự.")
    if len(new) > MAX_LENGTH:
        raise PasswordPolicyError(f"Mật khẩu tối đa {MAX_LENGTH} ký tự.")
    if new.strip().lower() == email.strip().lower():
        raise PasswordPolicyError("Mật khẩu không được trùng email.")
    if current is not None and new == current:
        raise PasswordPolicyError("Mật khẩu mới phải khác mật khẩu hiện tại.")


def generate_temporary() -> str:
    return "".join(secrets.choice(TEMPORARY_ALPHABET) for _ in range(TEMPORARY_LENGTH))
