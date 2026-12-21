"""Checks the Supabase login token sent by the frontend as `Authorization: Bearer <token>`."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import HTTPException, Request, status


@dataclass(frozen=True)
class User:
    id: uuid.UUID
    email: str | None = None


class TokenVerifier:
    """Verifies Supabase access tokens.

    New Supabase projects sign tokens with asymmetric keys published at
    <project>/auth/v1/.well-known/jwks.json; older ones use a shared secret.
    """

    def __init__(
        self,
        *,
        issuer: str | None,
        secret: str | None = None,
        key_for_token: Callable[[str], Any] | None = None,
    ):
        self.issuer = issuer
        self.secret = secret
        self.key_for_token = key_for_token
        if not secret and not key_for_token and issuer:
            jwks = jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", cache_keys=True)
            self.key_for_token = lambda token: jwks.get_signing_key_from_jwt(token).key

    @classmethod
    def from_settings(cls, settings: Any) -> "TokenVerifier | None":
        if not settings.supabase_url:
            return None
        issuer = settings.supabase_url.rstrip("/") + "/auth/v1"
        return cls(issuer=issuer, secret=settings.supabase_jwt_secret)

    def verify(self, token: str) -> User:
        if self.secret:
            key, algorithms = self.secret, ["HS256"]
        else:
            key, algorithms = self.key_for_token(token), ["ES256", "RS256"]
        claims = jwt.decode(
            token,
            key,
            algorithms=algorithms,
            audience="authenticated",
            issuer=self.issuer,
            options={"require": ["exp", "sub"]},
        )
        return User(id=uuid.UUID(claims["sub"]), email=claims.get("email"))


def current_user(request: Request) -> User:
    verifier: TokenVerifier | None = request.app.state.verifier
    if verifier is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Login is not configured.")
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please sign in.")
    try:
        return verifier.verify(token)
    except (jwt.PyJWTError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Your session has expired. Please sign in again."
        ) from exc
