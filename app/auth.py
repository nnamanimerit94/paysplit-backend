import os
from collections.abc import Iterator
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import UUID

import httpx
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError, PyJWTError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import User

bearer = HTTPBearer(auto_error=False)


def is_admin_subject(subject: str) -> bool:
    return subject in {value.strip() for value in os.getenv("ADMIN_AUTH_SUBJECTS", "").split(",") if value.strip()}
ALGORITHMS = ("ES256", "RS256")


class SupabaseAuth:
    def __init__(self, project_url: str, audience: str) -> None:
        self.issuer = f"{project_url.rstrip('/')}/auth/v1"
        self.audience = audience
        self._keys: dict[str, jwt.PyJWK] = {}
        self._expires_at = 0.0
        self._last_attempt = float("-inf")
        self._lock = Lock()

    def _key(self, kid: str) -> jwt.PyJWK:
        with self._lock:
            now = monotonic()
            if now < self._expires_at and kid in self._keys:
                return self._keys[kid]
            if now - self._last_attempt >= 5:
                self._last_attempt = now
                try:
                    response = httpx.get(f"{self.issuer}/.well-known/jwks.json", timeout=3.0)
                    response.raise_for_status()
                    keys = jwt.PyJWKSet.from_dict(response.json()).keys
                except (httpx.HTTPError, PyJWTError, AttributeError, KeyError, TypeError, ValueError):
                    raise HTTPException(503, "Authentication key service unavailable") from None
                self._keys = {
                    key.key_id: key
                    for key in keys
                    if key.key_id
                    and key.algorithm_name in ALGORITHMS
                    and key.public_key_use in (None, "sig")
                }
                self._expires_at = monotonic() + 300
            if monotonic() >= self._expires_at:
                raise HTTPException(503, "Authentication key service unavailable")
            key = self._keys.get(kid)
            if key is None:
                raise InvalidTokenError("Unknown signing key")
            return key

    def verify(self, token: str) -> dict:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        if not isinstance(kid, str) or len(kid) > 200 or header.get("alg") not in ALGORITHMS:
            raise InvalidTokenError("Invalid signing key header")
        key = self._key(kid)
        claims = jwt.decode(
            token,
            key=key.key,
            algorithms=[key.algorithm_name],
            audience=self.audience,
            issuer=self.issuer,
            options={"require": ["sub", "exp", "iat", "iss", "aud", "session_id"]},
        )
        if claims.get("role") != "authenticated" or claims.get("is_anonymous") is True:
            raise InvalidTokenError("A non-anonymous user session is required")
        try:
            claims["sub"] = str(UUID(claims["sub"]))
            UUID(claims["session_id"])
        except (ValueError, TypeError, AttributeError):
            raise InvalidTokenError("Invalid user session") from None
        return claims


def get_session(request: Request) -> Iterator[Session]:
    database = request.app.state.db
    if database is None:
        raise HTTPException(503, "Database is unavailable")
    with database.session() as session:
        yield session


def verified_claims(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    invalid = HTTPException(
        401, "Invalid or missing access token", headers={"WWW-Authenticate": "Bearer"}
    )
    if credentials is None:
        raise invalid
    verifier = request.app.state.auth
    if verifier is None:
        raise HTTPException(503, "Authentication is unavailable")
    try:
        return verifier.verify(credentials.credentials)
    except InvalidTokenError:
        raise invalid from None


def get_user(
    claims: Annotated[dict, Depends(verified_claims)],
    session: Annotated[Session, Depends(get_session)],
) -> User:
    statement = select(User).where(User.auth_subject == claims["sub"])
    user = session.scalar(statement)
    if user is None:
        email = claims.get("email")
        user = User(auth_subject=claims["sub"], email=email if isinstance(email, str) else None)
        session.add(user)
        try:
            session.commit()
        except IntegrityError:
            # Another request can create this user while the first request is in flight.
            session.rollback()
            user = session.scalar(statement)
            if user is None:
                raise
    return user
