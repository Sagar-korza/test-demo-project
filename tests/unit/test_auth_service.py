"""Unit tests for the authentication service."""
import pytest

from contract_extractor.auth.service import AuthService
from contract_extractor.auth.security import hash_password


@pytest.fixture
def service() -> AuthService:
    """Return an AuthService with one pre-registered user."""
    svc = AuthService()
    svc.register_user("alice", hash_password("password123"))
    return svc


class TestAuthServiceRegister:
    def test_register_new_user(self):
        svc = AuthService()
        svc.register_user("bob", hash_password("secret"))
        assert svc.user_exists("bob")

    def test_register_duplicate_raises(self):
        svc = AuthService()
        svc.register_user("bob", hash_password("secret"))
        with pytest.raises(ValueError, match="already exists"):
            svc.register_user("bob", hash_password("other"))

    def test_user_does_not_exist(self):
        svc = AuthService()
        assert svc.user_exists("nobody") is False


class TestAuthServiceAuthenticate:
    def test_correct_credentials_returns_token(self, service):
        token = service.authenticate("alice", "password123")
        assert token is not None
        assert isinstance(token, str)
        assert len(token) > 0

    def test_wrong_password_returns_none(self, service):
        token = service.authenticate("alice", "wrongpassword")
        assert token is None

    def test_unknown_user_returns_none(self, service):
        token = service.authenticate("unknown", "password123")
        assert token is None

    def test_token_encodes_username(self, service):
        from contract_extractor.auth.security import decode_access_token
        token = service.authenticate("alice", "password123")
        assert decode_access_token(token) == "alice"
