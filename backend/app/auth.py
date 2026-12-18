import asyncio
from functools import lru_cache

import jwt

from app.config import Principal
from app.domain import Rejected


@lru_cache
def keys(url):
    return jwt.PyJWKClient(url, timeout=4)


async def oidc(cfg, token):
    try:
        if not cfg.oidc_jwks.startswith("https://") or not cfg.oidc_issuer or not cfg.oidc_audience:
            raise Rejected("unauthorized")
        key = await asyncio.to_thread(keys(cfg.oidc_jwks).get_signing_key_from_jwt, token)
        claims = jwt.decode(
            token,
            key.key,
            algorithms=["RS256"],
            issuer=cfg.oidc_issuer,
            audience=cfg.oidc_audience,
            options={"require": ["exp", "iat", "sub", "org", "role"]},
        )
        return Principal(actor=claims["sub"], org=claims["org"], role=claims["role"])
    except Exception as e:
        raise Rejected("unauthorized") from e
