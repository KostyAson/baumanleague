import jwt
import pytest

from app.core.security import (
    GENERATED_PASSWORD_LENGTH,
    create_token,
    decode_token,
    generate_password,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    password_hash = hash_password("s3cret-пароль")
    assert password_hash != "s3cret-пароль"
    assert verify_password("s3cret-пароль", password_hash)
    assert not verify_password("wrong", password_hash)


def test_verify_password_with_broken_hash() -> None:
    assert not verify_password("any", "not-a-bcrypt-hash")


def test_generate_password() -> None:
    passwords = {generate_password() for _ in range(50)}
    assert len(passwords) == 50
    for password in passwords:
        assert len(password) == GENERATED_PASSWORD_LENGTH
        assert any(c.isupper() for c in password)
        assert any(c.islower() for c in password)
        assert any(c.isdigit() for c in password)


def test_token_roundtrip() -> None:
    token = create_token(42, "access", token_version=3, extra={"role": "admin"})
    payload = decode_token(token, "access")
    assert payload["sub"] == "42"
    assert payload["ver"] == 3
    assert payload["role"] == "admin"


def test_token_type_mismatch() -> None:
    token = create_token(1, "refresh")
    with pytest.raises(jwt.InvalidTokenError):
        decode_token(token, "access")
