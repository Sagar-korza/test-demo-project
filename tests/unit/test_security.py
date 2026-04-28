"""Unit tests for security utilities (password hashing + JWT)."""
import pytest
from datetime import timedelta

from contract_extractor.auth.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token,
)


class TestPasswordHashing:
    def test_hash_password_returns_string(self):
        hashed = hash_password("mysecret")
        assert isinstance(hashed, str)

    def test_hash_is_not_plaintext(self):
        hashed = hash_password("mysecret")
        assert hashed != "mysecret"

    def test_verify_correct_password(self):
        hashed = hash_password("mysecret")
        assert verify_password("mysecret", hashed) is True

    def test_verify_wrong_password(self):
        hashed = hash_password("mysecret")
        assert verify_password("wrongpass", hashed) is False

    def test_same_password_different_hashes(self):
        h1 = hash_password("mysecret")
        h2 = hash_password("mysecret")
        assert h1 != h2  # bcrypt uses random salt


class TestJWTToken:
    def test_create_access_token_returns_string(self):
        token = create_access_token(data={"sub": "alice"})
        assert isinstance(token, str)
        assert len(token) > 0

    def test_decode_access_token_returns_username(self):
        token = create_access_token(data={"sub": "alice"})
        username = decode_access_token(token)
        assert username == "alice"

    def test_decode_expired_token_returns_none(self):
        token = create_access_token(
            data={"sub": "alice"}, expires_delta=timedelta(seconds=-1)
        )
        result = decode_access_token(token)
        assert result is None

    def test_decode_invalid_token_returns_none(self):
        result = decode_access_token("not.a.valid.token")
        assert result is None

    def test_token_with_custom_expiry(self):
        token = create_access_token(
            data={"sub": "bob"}, expires_delta=timedelta(hours=1)
        )
        username = decode_access_token(token)
        assert username == "bob"
