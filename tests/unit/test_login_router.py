"""Unit tests for the login FastAPI router."""
import pytest
from fastapi import status
from fastapi.testclient import TestClient

from contract_extractor.auth.router import create_login_router
from contract_extractor.auth.service import AuthService
from contract_extractor.auth.security import hash_password


@pytest.fixture
def service() -> AuthService:
    svc = AuthService()
    svc.register_user("alice", hash_password("password123"))
    return svc


@pytest.fixture
def client(service: AuthService) -> TestClient:
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(create_login_router(service))
    return TestClient(app)


class TestLoginEndpoint:
    def test_valid_credentials_returns_200(self, client):
        resp = client.post("/login", json={"username": "alice", "password": "password123"})
        assert resp.status_code == status.HTTP_200_OK

    def test_valid_credentials_returns_token(self, client):
        resp = client.post("/login", json={"username": "alice", "password": "password123"})
        body = resp.json()
        assert "access_token" in body
        assert body["token_type"] == "bearer"

    def test_wrong_password_returns_401(self, client):
        resp = client.post("/login", json={"username": "alice", "password": "wrong"})
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_unknown_user_returns_401(self, client):
        resp = client.post("/login", json={"username": "nobody", "password": "password123"})
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_missing_username_returns_422(self, client):
        resp = client.post("/login", json={"password": "password123"})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_missing_password_returns_422(self, client):
        resp = client.post("/login", json={"username": "alice"})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    def test_empty_username_returns_422(self, client):
        resp = client.post("/login", json={"username": "", "password": "password123"})
        assert resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY
