"""Integration tests for the login endpoint via the real FastAPI app.

These tests exercise the full stack — FastAPI routing, LoginRequest validation,
AuthService, password hashing, and JWT creation — wiring everything together
through the public HTTP entry point.  No internal helpers are called directly
and no dependencies are mocked.
"""
import pytest
from fastapi.testclient import TestClient

from contract_extractor.auth.app import app, _service
from contract_extractor.auth.security import hash_password, decode_access_token


@pytest.fixture(autouse=True)
def _seed_user():
    """Ensure a known test user exists for the duration of each test."""
    username = "integration_user"
    password = "int_password_99"
    if not _service.user_exists(username):
        _service.register_user(username, hash_password(password))
    yield
    # clean up: remove user from in-memory store after the test
    _service._users.pop(username, None)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestLoginIntegration:
    def test_successful_login_full_flow(self, client):
        """POST /login with valid creds returns 200 + a decodable JWT."""
        resp = client.post(
            "/login",
            json={"username": "integration_user", "password": "int_password_99"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["token_type"] == "bearer"
        token = body["access_token"]
        # The JWT must decode back to the correct username
        assert decode_access_token(token) == "integration_user"

    def test_invalid_credentials_returns_401(self, client):
        resp = client.post(
            "/login",
            json={"username": "integration_user", "password": "wrong_password"},
        )
        assert resp.status_code == 401
        assert "detail" in resp.json()

    def test_nonexistent_user_returns_401(self, client):
        resp = client.post(
            "/login",
            json={"username": "ghost_user", "password": "doesnt_matter"},
        )
        assert resp.status_code == 401

    def test_malformed_request_returns_422(self, client):
        """Sending a completely empty body exercises FastAPI validation wiring."""
        resp = client.post("/login", json={})
        assert resp.status_code == 422

    def test_seeded_admin_user_can_login(self, client):
        """The admin user pre-seeded in app.py can log in without test setup."""
        resp = client.post(
            "/login",
            json={"username": "admin", "password": "admin123"},
        )
        assert resp.status_code == 200
        assert decode_access_token(resp.json()["access_token"]) == "admin"
