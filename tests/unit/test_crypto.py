import pytest
from cryptography.fernet import Fernet

from app.crypto import Cipher, DecryptionError

KEY = Fernet.generate_key().decode()


def test_round_trip_keeps_vietnamese_text() -> None:
    cipher = Cipher(KEY)

    token = cipher.encrypt("Mật khẩu: Đăng nhập#2026")

    assert token != "Mật khẩu: Đăng nhập#2026"
    assert cipher.decrypt(token) == "Mật khẩu: Đăng nhập#2026"


def test_same_text_encrypts_differently_each_time() -> None:
    cipher = Cipher(KEY)

    assert cipher.encrypt("bi-mat") != cipher.encrypt("bi-mat")


def test_wrong_key_raises_without_leaking_the_token() -> None:
    token = Cipher(KEY).encrypt("bi-mat")

    with pytest.raises(DecryptionError) as error:
        Cipher(Fernet.generate_key().decode()).decrypt(token)

    assert token not in str(error.value)
    assert "bi-mat" not in str(error.value)


def test_garbage_token_raises_decryption_error() -> None:
    with pytest.raises(DecryptionError):
        Cipher(KEY).decrypt("khong-phai-token")


def test_repr_does_not_show_the_key() -> None:
    assert KEY not in repr(Cipher(KEY))
