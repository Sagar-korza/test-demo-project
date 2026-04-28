"""Authentication service — user registry and token issuance."""
from typing import Optional

from contract_extractor.auth.security import create_access_token, verify_password


class AuthService:
    """In-memory user store for demonstration purposes.

    In production this would back onto a database; the interface stays the same.
    """

    def __init__(self) -> None:
        # Maps username → hashed_password
        self._users: dict[str, str] = {}

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register_user(self, username: str, hashed_password: str) -> None:
        """Store a new user.  Raises ValueError if *username* already exists."""
        if username in self._users:
            raise ValueError(f"User '{username}' already exists")
        self._users[username] = hashed_password

    def user_exists(self, username: str) -> bool:
        return username in self._users

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------

    def authenticate(self, username: str, password: str) -> Optional[str]:
        """Return a JWT access token if credentials are valid, else None."""
        stored_hash = self._users.get(username)
        if stored_hash is None:
            return None
        if not verify_password(password, stored_hash):
            return None
        return create_access_token(data={"sub": username})
