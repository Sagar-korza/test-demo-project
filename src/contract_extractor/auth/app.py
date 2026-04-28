"""FastAPI application entry point for the auth service."""
from fastapi import FastAPI

from contract_extractor.auth.router import create_login_router
from contract_extractor.auth.security import hash_password
from contract_extractor.auth.service import AuthService

app = FastAPI(title="Login Service")

# Seed a demo user so the service is usable out of the box in local dev.
_service = AuthService()
_service.register_user("admin", hash_password("admin123"))

app.include_router(create_login_router(_service))
