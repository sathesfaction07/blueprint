"""Who is calling, decided from the token alone.

Development uses random tokens listed, as hashes, in a file. Production uses the customer's
identity provider: `JwtTokens` checks the signature, issuer, audience and expiry of its
tokens, and one claim names the identity. Either way an identity's rights come from the
contract, never from the token or from anything the model writes.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any, Protocol

import jwt

from repairs_line.contract import Contract, Identity


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Tokens(Protocol):
    async def identify(self, token: str) -> Identity | None: ...


class HashedTokens:
    def __init__(self, contract: Contract, hashes: dict[str, str]) -> None:
        if unknown := set(hashes.values()) - set(contract.identities):
            raise ValueError(f"tokens for unknown identities: {', '.join(sorted(unknown))}")
        self._by_hash = {h: contract.identities[name] for h, name in hashes.items()}

    @classmethod
    def from_file(cls, contract: Contract, path: Path) -> HashedTokens:
        """A JSON object: {"<sha256 of the token>": "<identity name>"}."""
        return cls(contract, json.loads(path.read_text("utf-8")))

    @classmethod
    def from_plain(cls, contract: Contract, tokens: dict[str, str]) -> HashedTokens:
        return cls(contract, {token_hash(t): name for t, name in tokens.items()})

    async def identify(self, token: str) -> Identity | None:
        return self._by_hash.get(token_hash(token))


class JwtTokens:
    def __init__(
        self, contract: Contract, issuer: str, audience: str, keys: Any, claim: str = "sub"
    ) -> None:
        """`keys` is a jwt.PyJWKClient for the provider's JWKS URL."""
        self.contract, self.issuer, self.audience = contract, issuer, audience
        self.keys, self.claim = keys, claim

    async def identify(self, token: str) -> Identity | None:
        try:
            key = await asyncio.to_thread(self.keys.get_signing_key_from_jwt, token)
            claims = jwt.decode(
                token, key.key, algorithms=["RS256", "ES256"], issuer=self.issuer,
                audience=self.audience, options={"require": ["exp", "iss", "aud", self.claim]},
            )  # fmt: skip
        except jwt.PyJWTError:
            return None
        return self.contract.identities.get(str(claims[self.claim]))
