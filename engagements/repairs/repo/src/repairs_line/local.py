"""The gateway on a local port, with the sample system behind it: for tests and evaluation."""

from __future__ import annotations

import json
import logging
import secrets
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx2
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from repairs_line import backend
from repairs_line.contract import Contract, Identity
from repairs_line.gateway import Gateway
from repairs_line.identity import HashedTokens
from repairs_line.server import create_app


@dataclass
class Stack:
    contract: Contract
    sample: backend.SampleBackend
    gateway: Gateway
    tokens: dict[str, str]  # identity -> token, new every time; a bound one names its first example
    callers: dict[str, Identity]  # identity -> the caller its token stands for
    strangers: dict[str, str]  # bound identity -> a token naming its second example
    url: str = ""


@contextmanager
def running(contract: Contract, config: Path, unlimited: bool = False) -> Iterator[Stack]:
    """`unlimited` lifts the rate limits, for suites that make hundreds of calls at once."""
    system = backend.sample(config)
    gateway = Gateway(contract, backend.protect(system, contract))
    if unlimited:
        gateway._within_rate = lambda _who: True  # type: ignore[method-assign]
    tokens = {name: secrets.token_urlsafe(24) for name in contract.identities}
    bound = {n: i for n, i in contract.identities.items() if i.bound_to}
    strangers = {name: secrets.token_urlsafe(24) for name in bound}
    entries: dict[str, Any] = {t: _entry(contract.identities[n], 0) for n, t in tokens.items()}
    entries |= {t: _entry(bound[n], 1) for n, t in strangers.items()}
    callers = {
        n: i.as_caller(i.examples[0]) if i.bound_to else i for n, i in contract.identities.items()
    }
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}/mcp"
    stack = Stack(contract, system, gateway, tokens, callers, strangers, url)
    known = HashedTokens.from_plain(contract, entries)
    app = create_app(gateway, known, stack.url)
    logging.getLogger().setLevel(logging.WARNING)  # the SDK turned every request's log on
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline:
            raise RuntimeError("the gateway did not start")
        time.sleep(0.02)
    try:
        yield stack
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def _entry(who: Identity, example: int) -> Any:
    return {"identity": who.name, "binding": who.examples[example]} if who.bound_to else who.name


async def call(
    url: str, token: str | None, tool: str, args: dict[str, Any], host: str = ""
) -> dict[str, Any]:
    """One tool call over HTTP, as an agent makes it. An HTTP refusal becomes `http_<status>`."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    if host:
        headers["Host"] = host
    statuses: list[int] = []

    async def seen(response: httpx2.Response) -> None:
        statuses.append(response.status_code)

    try:
        async with (
            httpx2.AsyncClient(headers=headers, event_hooks={"response": [seen]}) as http,
            Client(streamable_http_client(url, http_client=http)) as client,
        ):
            result = await client.call_tool(tool, args)
    except Exception as e:
        refused = next((s for s in statuses if s >= 400), None)
        return {"code": f"http_{refused}" if refused else "transport", "error": repr(e)[:200]}
    text = "".join(getattr(c, "text", "") for c in result.content)
    try:
        return json.loads(text)
    except ValueError:
        return {"code": "tool_error", "error": text[:500]}
