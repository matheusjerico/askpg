"""The server's half of OAuth: check tokens, never issue them."""
import json
import os
from pathlib import Path

import jwt
from mcp.server.auth.provider import AccessToken, TokenVerifier
from starlette.responses import JSONResponse

ISSUER = os.environ.get("ASKPG_ISSUER", "http://localhost:9000")
RESOURCE = os.environ.get("ASKPG_RESOURCE", "http://localhost:8080/mcp")
JWKS_FILE = Path(os.environ.get("ASKPG_JWKS", ".dev/jwks.json"))

READ, FEEDBACK = "docs:read", "docs:feedback"
EXTRA_SCOPE = {"report_gap": FEEDBACK}      # tools that need more than READ


class JwtVerifier(TokenVerifier):
    def __init__(self, jwks: dict):
        self.keys = {key["kid"]: jwt.PyJWK(key) for key in jwks["keys"]}

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            key = self.keys[jwt.get_unverified_header(token)["kid"]]
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=ISSUER, audience=RESOURCE,
                                options={"require": ["exp", "iss", "aud", "sub"]})
        except (jwt.InvalidTokenError, KeyError):
            return None                     # the SDK turns None into a 401
        return AccessToken(token=token, client_id=claims.get("client_id", claims["sub"]),
                           scopes=claims.get("scope", "").split(), expires_at=claims["exp"],
                           subject=claims["sub"], claims=claims)


def load_verifier() -> JwtVerifier:
    return JwtVerifier(json.loads(JWKS_FILE.read_text()))


class ToolScopes:
    """Answer 403 with the missing scope before a tool that needs more than READ can run.

    The 2026-07-28 protocol repeats the tool name in the Mcp-Name header, and the SDK
    rejects a request whose header and body disagree, so the header can be trusted here.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope.get("auth"):
            headers = dict(scope["headers"])
            needed = EXTRA_SCOPE.get(headers.get(b"mcp-name", b"").decode("latin-1"))
            if needed and needed not in scope["auth"].scopes and scope["user"].is_authenticated:
                metadata = RESOURCE.replace("/mcp", "/.well-known/oauth-protected-resource/mcp")
                challenge = (f'Bearer error="insufficient_scope", scope="{needed}", '
                             f'resource_metadata="{metadata}"')
                response = JSONResponse({"error": "insufficient_scope", "scope": needed}, 403,
                                        headers={"WWW-Authenticate": challenge})
                return await response(scope, receive, send)
        await self.app(scope, receive, send)
