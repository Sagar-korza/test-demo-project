"""Unit tests for auth Pydantic models."""
import pytest
from pydantic import ValidationError

from contract_extractor.auth.models import LoginRequest, Token, TokenData


class TestLoginRequest:
    def test_valid_login_request(self):
        req = LoginRequest(username="alice", password="secret123")
        assert req.username == "alice"
        assert req.password == "secret123"

    def test_missing_username_raises(self):
        with pytest.raises(ValidationError):
            LoginRequest(password="secret123")

    def test_missing_password_raises(self):
        with pytest.raises(ValidationError):
            LoginRequest(username="alice")

    def test_empty_username_raises(self):
        with pytest.raises(ValidationError):
            LoginRequest(username="", password="secret123")

    def test_empty_password_raises(self):
        with pytest.raises(ValidationError):
            LoginRequest(username="alice", password="")


class TestToken:
    def test_valid_token(self):
        token = Token(access_token="abc.def.ghi", token_type="bearer")
        assert token.access_token == "abc.def.ghi"
        assert token.token_type == "bearer"

    def test_default_token_type_is_bearer(self):
        token = Token(access_token="abc.def.ghi")
        assert token.token_type == "bearer"

    def test_missing_access_token_raises(self):
        with pytest.raises(ValidationError):
            Token()


class TestTokenData:
    def test_valid_token_data(self):
        td = TokenData(username="alice")
        assert td.username == "alice"

    def test_username_can_be_none(self):
        td = TokenData()
        assert td.username is None
