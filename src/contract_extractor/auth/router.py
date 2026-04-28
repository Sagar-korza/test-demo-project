"""FastAPI login router."""
from fastapi import APIRouter, HTTPException, status

from contract_extractor.auth.models import LoginRequest, Token
from contract_extractor.auth.service import AuthService


def create_login_router(service: AuthService) -> APIRouter:
    """Return an APIRouter with a POST /login endpoint backed by *service*."""
    router = APIRouter()

    @router.post("/login", response_model=Token)
    def login(request: LoginRequest) -> Token:
        token = service.authenticate(request.username, request.password)
        if token is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return Token(access_token=token)

    return router
