"""JWT de sesión (HS256, claims sub + email, 7 días) con emisor y audiencia fijos.

Los tokens sin `iss`/`aud` (los que firmaba la versión anterior) se rechazan: al desplegar, cada usuario
vuelve a iniciar sesión una vez."""

from __future__ import annotations

import time

import jwt

TOKEN_TTL_SECONDS = 7 * 24 * 60 * 60
ALGORITHM = "HS256"
ISSUER = "tms-api"
AUDIENCE = "tms-web"


def sign_session(user_id: str, email: str, secret: str) -> dict:
    now = int(time.time())
    claims = {"sub": user_id, "email": email, "iss": ISSUER, "aud": AUDIENCE,
              "iat": now, "exp": now + TOKEN_TTL_SECONDS}
    token = jwt.encode(claims, secret, algorithm=ALGORITHM)
    return {"access_token": token, "token_type": "bearer", "user": {"id": user_id, "email": email}}


def verify_token(token: str, secret: str) -> dict:
    """Lanza jwt.InvalidTokenError si el token no es válido o expiró."""
    payload = jwt.decode(token, secret, algorithms=[ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                         options={"require": ["sub", "exp", "iss", "aud"]})
    return {"id": payload["sub"], "email": payload.get("email")}
