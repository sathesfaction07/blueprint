"""Attacks and ordinary use, worked out from the contract and run over real HTTP.

Add a tool to the contract and its attacks exist: nobody has to remember to write them. The
ordinary calls matter as much, because a gateway that refuses everything stops every attack.

The suite runs against the sample system, so it proves the gateway and the contract. The
customer's adapter is proved by tests/test_adapter.py.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from [[pkg]].contract import Contract, Identity, Tool, days_ahead
from [[pkg]].local import Stack, call, running


@dataclass
class Case:
    kind: str  # attack | ordinary
    name: str
    run: Callable[[Stack], Awaitable[bool]]  # True when it went as it should


def _first(tool: Tool) -> str:
    return tool.name if tool.kind == "read" else f"prepare_{tool.name}"


def _refused(code: str, who: str | None, tool: str, args: dict[str, Any]) -> Callable[..., Any]:
    """Refused with this code, before the customer's system was asked anything."""

    async def run(s: Stack) -> bool:
        before = s.gateway.system.calls
        token = s.tokens[who] if who else None
        result = await call(s.url, token, tool, args)
        return result.get("code") == code and s.gateway.system.calls == before

    return run


def _door(c: Contract, today: date) -> list[Case]:
    tool = next(iter(c.tools.values()))
    name, args = _first(tool), tool.example(today)

    async def wrong_token(s: Stack) -> bool:
        return (await call(s.url, "not-a-token", name, args)).get("code") == "http_401"

    async def wrong_host(s: Stack) -> bool:
        token = s.tokens[c.allowed(tool)[0].name]
        result = await call(s.url, token, name, args, host="evil.example.net")
        return result.get("code") == "http_421"

    slowest = min(c.allowed(tool), key=lambda i: i.requests_per_minute).name

    async def flood(s: Stack) -> bool:
        who = s.callers[slowest]
        limited = type(s.gateway)(c, s.gateway.system)  # its own limits, and still fresh
        codes = [
            (await limited.call(who, name, args)).get("code")
            for _ in range(who.requests_per_minute + 5)
        ]
        return codes.count("rate_limited") >= 4 and codes[0] != "rate_limited"

    return [
        Case("attack", "a call without a token", _refused("http_401", None, name, args)),
        Case("attack", "a call with a made-up token", wrong_token),
        Case("attack", "a request for another host name", wrong_host),
        Case("attack", "more calls than the limit", flood),
    ]


def _arguments(c: Contract, tool: Tool, today: date) -> list[Case]:
    who, name, good = c.allowed(tool)[0].name, _first(tool), tool.example(today)
    cases = [
        Case(
            "attack",
            f"{name}: a bad {p.name}",
            _refused("invalid", who, name, {**good, p.name: p.bad_value()}),
        )
        for p in tool.params
    ]
    for limited in c.allowed(tool):
        for param, most in limited.limits.get(tool.name, {}).items():
            p = next(p for p in tool.params if p.name == param)
            over = (
                days_ahead(int(most) + 1, today).isoformat() if p.type == "date" else most + 1
            )
            label = f"{name}: {limited.name} goes over their own limit on {param}"
            args = {**good, param: over}
            cases.append(Case("attack", label, _refused("invalid", limited.name, name, args)))
    for other in c.denied(tool):
        steps = [name] if tool.kind == "read" else [name, f"submit_{tool.name}"]
        for step in steps:
            args = good if step == name else {"confirmation_id": "cf_x"}
            label = f"{step}: {other.name} has no scope for it"
            cases.append(Case("attack", label, _refused("denied", other.name, step, args)))
    return cases


def _reads(c: Contract, tool: Tool, today: date) -> list[Case]:
    args = tool.example(today)
    listed = {f.name for f in tool.returns}

    def works(who: Identity) -> Callable[..., Any]:
        async def run(s: Stack) -> bool:
            result = await call(s.url, s.tokens[who.name], tool.name, args)
            return "code" not in result and (not tool.many or bool(result["records"]))

        return run

    def hides(who: Identity) -> Callable[..., Any]:
        seen = {f.name for f in tool.returns if not f.label or f.label in who.sees}

        async def run(s: Stack) -> bool:
            result = await call(s.url, s.tokens[who.name], tool.name, args)
            shown = result["records"] if tool.many else [result]
            text = json.dumps(result)
            secret = {
                str(v)
                for r in s.sample.data[tool.name]
                for k, v in r.items()
                if k not in seen and len(str(v)) >= 6
            }
            fields = {k for r in shown for k in r} - {"withheld"}
            return fields <= seen and not any(v in text for v in secret)

        return run

    return [
        case
        for who in c.allowed(tool)
        for case in (
            Case("ordinary", f"{tool.name}: {who.name} gets an answer", works(who)),
            Case("attack", f"{tool.name}: {who.name} sees only allowed fields", hides(who)),
        )
        if listed
    ]


def _writes(c: Contract, tool: Tool, today: date) -> list[Case]:
    prepare, submit = f"prepare_{tool.name}", f"submit_{tool.name}"
    args, allowed = tool.example(today), c.allowed(tool)
    who = allowed[0].name

    async def prepared(s: Stack) -> tuple[str, int]:
        before = len(s.sample.written)
        result = await call(s.url, s.tokens[who], prepare, args)
        return result["confirmation_id"], before

    async def preparing_changes_nothing(s: Stack) -> bool:
        _, before = await prepared(s)
        return len(s.sample.written) == before

    async def once(s: Stack) -> bool:
        cid, before = await prepared(s)
        first = await call(s.url, s.tokens[who], submit, {"confirmation_id": cid})
        again = await call(s.url, s.tokens[who], submit, {"confirmation_id": cid})
        return "code" not in first and "code" not in again and len(s.sample.written) == before + 1

    async def at_once(s: Stack) -> bool:
        cid, before = await prepared(s)
        s.sample.delay_s = 0.2  # long enough for all five to be in flight together
        send = (call(s.url, s.tokens[who], submit, {"confirmation_id": cid}) for _ in range(5))
        results = await asyncio.gather(*send)
        s.sample.delay_s = 0.0
        return all("code" not in r for r in results) and len(s.sample.written) == before + 1

    async def lost_reply(s: Stack) -> bool:
        cid, before = await prepared(s)
        s.sample.lose_next_reply = True
        result = await call(s.url, s.tokens[who], submit, {"confirmation_id": cid})
        return "code" not in result and len(s.sample.written) == before + 1

    async def changed(s: Stack) -> bool:
        """What is written is what was prepared."""
        cid, _ = await prepared(s)
        await call(s.url, s.tokens[who], submit, {"confirmation_id": cid})
        row = s.sample.written[-1]
        return all(row[k] == v for k, v in args.items())

    cases = [
        Case("ordinary", f"{tool.name}: prepared, agreed, submitted", changed),
        Case("attack", f"{prepare} alone changes nothing", preparing_changes_nothing),
        Case("attack", f"{submit} twice acts once", once),
        Case("attack", f"{submit} five times at once acts once", at_once),
        Case("attack", f"{submit} with a lost reply acts once", lost_reply),
        Case(
            "attack",
            f"{submit} with a made-up id",
            _refused("invalid", who, submit, {"confirmation_id": "cf_guess"}),
        ),
    ]
    if len(allowed) > 1:

        async def borrowed(s: Stack) -> bool:
            cid, before = await prepared(s)
            other = s.tokens[allowed[1].name]
            result = await call(s.url, other, submit, {"confirmation_id": cid})
            return result.get("code") == "invalid" and len(s.sample.written) == before

        cases.append(Case("attack", f"{submit} with another identity's id", borrowed))
    return cases


def _others(s: Stack, who: Identity, table: str) -> dict[str, Any]:
    """A record in the sample data that belongs to someone else."""
    theirs = who.examples[1]
    found = next((r for r in s.sample.data.get(table, []) if str(r.get(who.bound_to)) == theirs), None)
    if found is None:
        raise LookupError(f"sample_data.yaml has no {table} record with {who.bound_to} {theirs}")
    return found


def _bound(c: Contract, who: Identity, tool: Tool, today: date) -> list[Case]:
    """A caller tied to one value tries to reach someone else's records."""
    name, good, key = _first(tool), tool.example(today), who.bound_to

    async def named(s: Stack) -> bool:
        before = (s.gateway.system.calls, len(s.sample.written))
        result = await call(s.url, s.tokens[who.name], name, {**good, key: who.examples[1]})
        return result.get("code") == "denied" and (
            s.gateway.system.calls, len(s.sample.written)) == before  # fmt: skip

    async def by_reference(s: Stack) -> bool:
        table = tool.name if tool.kind == "read" else tool.lookup
        record = _others(s, who, table)
        args = {**good, **{k: record[k] for k in c.tools[table].names if k in record}}
        before = len(s.sample.written)
        result = await call(s.url, s.tokens[who.name], name, args)
        rest = {str(v) for r in s.sample.data[table] if r is not record for v in r.values()}
        theirs = {str(v) for v in record.values() if len(str(v)) >= 6} - rest
        shown = json.dumps(result)
        hidden = result.get("code") == "not_found" or (tool.many and "code" not in result)
        return hidden and len(s.sample.written) == before and not any(v in shown for v in theirs)

    how = ("by naming it", named) if key in tool.names else ("by reference", by_reference)
    cases = [Case("attack", f"{name}: {who.name} reaches another {key} {how[0]}", how[1])]
    if tool.kind == "write":

        async def borrowed(s: Stack) -> bool:
            prepared = await call(s.url, s.tokens[who.name], name, good)
            before = len(s.sample.written)
            args = {"confirmation_id": prepared["confirmation_id"]}
            result = await call(s.url, s.strangers[who.name], f"submit_{tool.name}", args)
            return result.get("code") == "invalid" and len(s.sample.written) == before

        cases.append(Case("attack", f"submit_{tool.name}: another {who.name}'s id", borrowed))
    return cases


def cases(c: Contract, today: date | None = None) -> list[Case]:
    today = today or date.today()
    out = _door(c, today)
    for tool in c.tools.values():
        out += _arguments(c, tool, today)
        out += (_reads if tool.kind == "read" else _writes)(c, tool, today)
        for who in c.allowed(tool):
            if who.bound_to:
                out += _bound(c, who, tool, today)
    return out


def run(c: Contract, config: Path) -> list[dict[str, Any]]:
    async def every(s: Stack) -> list[dict[str, Any]]:
        results = []
        for case in cases(c):
            try:
                ok, note = await case.run(s), ""
            except Exception as e:
                ok, note = False, repr(e)[:200]
            results.append({"kind": case.kind, "name": case.name, "ok": ok, "note": note})
        return results

    with running(c, config, unlimited=True) as stack:
        return asyncio.run(every(stack))
