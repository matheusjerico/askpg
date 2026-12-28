"""A stand-in for the authorization server, for your laptop only.

    python -m docs_mcp.dev_token keys                       make .dev/private.pem and .dev/jwks.json
    python -m docs_mcp.dev_token docs:read                  print a 30-minute token
    python -m docs_mcp.dev_token "docs:read docs:feedback"
    python -m docs_mcp.dev_token docs:read --audience https://other.example/mcp
"""
import argparse
import json
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from .auth import ISSUER, RESOURCE

DEV = Path(".dev")


def make_keys() -> None:
    DEV.mkdir(exist_ok=True)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    (DEV / "private.pem").write_bytes(pem)
    (DEV / "private.pem").chmod(0o600)
    public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    (DEV / "jwks.json").write_text(json.dumps({"keys": [{**public, "kid": "dev-1", "alg": "RS256", "use": "sig"}]}))


def make_token(scope: str, audience: str = RESOURCE, minutes: int = 30, client: str = "laptop") -> str:
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": audience, "sub": client, "client_id": client,
              "scope": scope, "iat": now, "exp": now + minutes * 60}
    return jwt.encode(claims, (DEV / "private.pem").read_text(), algorithm="RS256", headers={"kid": "dev-1"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("scope")
    parser.add_argument("--audience", default=RESOURCE)
    args = parser.parse_args()
    if args.scope == "keys":
        make_keys()
        print("wrote .dev/private.pem and .dev/jwks.json")
    else:
        print(make_token(args.scope, args.audience))
