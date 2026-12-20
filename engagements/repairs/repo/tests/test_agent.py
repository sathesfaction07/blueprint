"""What the agent is told about the person it works for. The gateway enforces all of it anyway;
the agent is told so that it does not guess, ask again, or offer what will be refused."""

import asyncio
from dataclasses import replace
from datetime import date

from repairs_line import backend
from repairs_line.agent import instruction
from repairs_line.gateway import REMINDER, Gateway
from repairs_line.identity import HashedTokens
from repairs_line.server import build_server


def test_the_agent_knows_who_it_works_for_and_their_limits(agreed):
    for who in agreed.identities.values():
        caller = who.as_caller(who.examples[0]) if who.bound_to else who
        text = instruction(agreed, caller, date(2030, 1, 7))
        assert f"working for: {who.name}" in text
        if who.bound_to:
            assert f"Their {who.bound_to} is {who.examples[0]}" in text
        for tool, caps in who.limits.items():
            for param, most in caps.items():
                assert f"{tool} allows {param} up to {most:g}" in text
        for t in agreed.tools.values():
            if t.scope not in who.scopes:
                assert "may not use" in text and t.name in text.split("may not use")[1]


def test_the_agent_is_told_what_the_fields_mean(agreed, root):
    gateway = Gateway(agreed, backend.protect(backend.sample(root / "config"), agreed))
    known = HashedTokens.from_plain(agreed, {})
    server = build_server(gateway, known, "http://localhost/mcp", "https://auth.example.com")
    told = {t.name: t.description for t in asyncio.run(server.list_tools())}
    for t in agreed.tools.values():
        description = told[t.name if t.kind == "read" else f"submit_{t.name}"]
        for f in t.returns:
            assert f.means.rstrip(".") in description


def test_every_text_that_people_typed_comes_with_the_reminder(agreed):
    everything = frozenset(f.label for t in agreed.tools.values() for f in t.returns if f.label)
    for t in agreed.tools.values():
        who = replace(next(iter(agreed.identities.values())), sees=everything)
        shown = Gateway._shape(who, t, {f.name: "x" for f in t.returns})
        for f in t.returns:
            typed = {"untrusted_text": "x", "reminder": REMINDER}
            assert shown[f.name] == (typed if f.untrusted else "x")
