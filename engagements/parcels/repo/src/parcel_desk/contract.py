"""The engagement's contract: which tools exist, what they accept and return, and for whom.

`config/contract.yaml` is the one place this is written down. The gateway, the agent's prompt,
the edge limits, the attack suite and the gates all read it, so they cannot disagree. Mistakes
are reported together, in words, before anything runs.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

SLUG = re.compile(r"[a-z][a-z0-9-]{1,28}[a-z0-9]")
IDENT = re.compile(r"[a-z][a-z0-9_]{1,40}")
TYPES = ("string", "integer", "number", "date", "choice")
DATE_NAME = re.compile(r"(^|_)(date|day|time|at|on)$")  # a returned field that says when
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
LONGEST_STRING = 2_000
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NEXT_DAY = re.compile(r"next-(" + "|".join(WEEKDAYS) + ")")
PARAM_KEYS = {
    "type", "description", "example", "required", "pattern", "max_length", "min", "max", "choices",
}  # fmt: skip


class ContractError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(f"- {p}" for p in problems))
        self.problems = problems


class InvalidArgumentError(ValueError):
    """The message is written for the model, which can then correct itself."""


@dataclass(frozen=True)
class Param:
    name: str
    type: str
    description: str
    example: Any
    required: bool = True
    pattern: str = ""
    max_length: int = 0
    minimum: float | None = None  # for a date, days from today
    maximum: float | None = None
    choices: tuple[str, ...] = ()

    def check(self, value: Any, today: date) -> Any:
        """The value in its proper type, or InvalidArgumentError."""
        n = self.name
        if self.type in ("integer", "number"):
            return self._number(value)
        if not isinstance(value, str) or not value.strip():
            raise InvalidArgumentError(f"{n} is required")
        value = value.strip()
        if self.type == "date":
            return self._date(value, today)
        if self.type == "choice":
            if value not in self.choices:
                raise InvalidArgumentError(f"{n} must be one of: {', '.join(self.choices)}")
            return value
        if CONTROL.search(value):
            raise InvalidArgumentError(f"{n} contains control characters")
        if len(value) > self.max_length:
            raise InvalidArgumentError(f"{n} is limited to {self.max_length} characters")
        if self.pattern and not re.fullmatch(self.pattern, value):
            raise InvalidArgumentError(f"{n} has the wrong form; an example is {self.example}")
        return value

    def within(self, value: Any, most: float, who: str, today: date) -> None:
        """A tighter upper limit for one identity: a number, or for a date days from today."""
        ahead = (date.fromisoformat(value) - today).days if self.type == "date" else value
        if ahead > most:
            unit = " days from today" if self.type == "date" else ""
            raise InvalidArgumentError(f"{self.name}: for {who} the most is {most:g}{unit}")

    def _number(self, value: Any) -> int | float:
        wrong = InvalidArgumentError(f"{self.name} must be a number")
        if isinstance(value, bool):
            raise wrong
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise wrong from None
        # Written so that NaN, which compares false with everything, is refused.
        if not (self.minimum <= number <= self.maximum):  # type: ignore[operator]
            raise InvalidArgumentError(f"{self.name} must be from {self.minimum} to {self.maximum}")
        if self.type == "integer" and not number.is_integer():
            raise InvalidArgumentError(f"{self.name} must be a whole number")
        return int(number) if self.type == "integer" else number

    def _date(self, value: str, today: date) -> str:
        try:
            day = date.fromisoformat(value)
        except ValueError:
            raise InvalidArgumentError(f"{self.name} must be a real date, YYYY-MM-DD") from None
        ahead = (day - today).days
        if self.minimum is not None and ahead < self.minimum:
            first = today + timedelta(days=int(self.minimum))
            raise InvalidArgumentError(f"{self.name} may not be before {first}")
        if self.maximum is not None and ahead > self.maximum:
            last = today + timedelta(days=int(self.maximum))
            raise InvalidArgumentError(f"{self.name} may not be after {last}")
        return day.isoformat()

    def example_value(self, today: date) -> Any:
        """A date's example is a number of days from today, so a contract does not expire."""
        if self.type == "date":
            return days_ahead(self.example, today).isoformat()
        return self.example

    def bad_value(self) -> Any:
        """A value this parameter must refuse, for the attack suite."""
        if self.type in ("integer", "number"):
            return self.maximum + 1  # type: ignore[operator]
        if self.type == "string" and not self.pattern:
            return "x" * (self.max_length + 1)
        junk = "' OR '1'='1' --"
        # Short enough to pass the length check, so that it is the pattern that refuses it.
        return junk[: self.max_length] if self.type == "string" else junk


@dataclass(frozen=True)
class Field:
    name: str
    label: str = ""  # only identities that list this label see the field
    untrusted: bool = False  # free text people wrote; may try to instruct the model
    means: str = ""  # told to the agent, so it does not guess from the name


@dataclass(frozen=True)
class Tool:
    name: str
    kind: str  # read | write
    scope: str
    description: str
    owner: str  # who at the customer answers for this tool; required for writes
    params: tuple[Param, ...]
    returns: tuple[Field, ...]
    many: bool = False
    lookup: str = ""  # a read tool that finds the record a write changes, to see whose it is

    @property
    def names(self) -> set[str]:
        return {p.name for p in self.params}

    def clean(
        self, args: dict[str, Any], today: date, who: Identity | None = None
    ) -> dict[str, Any]:
        if unknown := set(args) - self.names:
            raise InvalidArgumentError(f"unknown argument: {', '.join(sorted(unknown))}")
        out = {}
        limits = who.limits.get(self.name, {}) if who else {}
        for p in self.params:
            if args.get(p.name) is not None:
                out[p.name] = p.check(args[p.name], today)
                if p.name in limits:
                    p.within(out[p.name], limits[p.name], who.name, today)  # type: ignore[union-attr]
            elif p.required:
                raise InvalidArgumentError(f"{p.name} is required")
        return out

    @property
    def meanings(self) -> str:
        """What the returned fields mean, for the tool's description."""
        told = [f"{f.name} is {f.means.rstrip('.')}." for f in self.returns if f.means]
        return " ".join(["In the result:", *told]) if told else ""

    def example(self, today: date) -> dict[str, Any]:
        return {p.name: p.example_value(today) for p in self.params if p.required}


@dataclass(frozen=True)
class Identity:
    """A kind of caller. A bound one is also one particular caller: each of its tokens names a
    value of `bound_to`, such as a home, and it may use only the records that have it."""

    name: str
    scopes: frozenset[str]
    sees: frozenset[str]
    requests_per_minute: int
    description: str = ""
    limits: dict[str, dict[str, float]] = field(default_factory=dict)  # tool -> param -> most
    bound_to: str = ""
    examples: tuple[str, ...] = ()  # values of bound_to in the sample data: the first is "mine"
    binding: str = ""  # this caller's value, set from the token

    @property
    def key(self) -> str:
        """This caller, for confirmations and rate limits."""
        return f"{self.name}/{self.binding}" if self.bound_to else self.name

    def as_caller(self, binding: str) -> Identity:
        return replace(self, binding=binding)


@dataclass(frozen=True)
class System:
    name: str
    max_concurrency: int
    timeout_s: float
    requests_per_second: int = 0  # 0 when discovery found no limit
    requests_per_day: int = 0


@dataclass(frozen=True)
class Contract:
    project: str
    title: str
    customer: str
    problem: str
    role: str
    rules: tuple[str, ...]
    system: System
    tools: dict[str, Tool]
    identities: dict[str, Identity]
    digest: str  # of the file, so a report says which contract it tested

    @property
    def pkg(self) -> str:
        return self.project.replace("-", "_")

    @property
    def longest_string(self) -> int:
        return max((p.max_length for t in self.tools.values() for p in t.params), default=0)

    def allowed(self, tool: Tool) -> list[Identity]:
        return [i for i in self.identities.values() if tool.scope in i.scopes]

    def denied(self, tool: Tool) -> list[Identity]:
        return [i for i in self.identities.values() if tool.scope not in i.scopes]


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _param_shape(raw: Any) -> list[str]:
    """What is missing before the parameter can even be built."""
    if not isinstance(raw, dict) or raw.get("type") not in TYPES:
        return [f"type must be one of {', '.join(TYPES)}"]
    out = []
    if extra := set(raw) - PARAM_KEYS:
        out.append(f"unknown key {', '.join(sorted(extra))}")
    if not raw.get("description"):
        out.append("needs a description; the model reads it")
    if "example" not in raw:
        out.append("needs an example; the tests use it")
    kind = raw["type"]
    if kind == "string":
        length = raw.get("max_length")
        if not isinstance(length, int) or not 1 <= length <= LONGEST_STRING:
            out.append(f"needs max_length, from 1 to {LONGEST_STRING}")
        try:
            re.compile(raw.get("pattern", ""))
        except re.error as e:
            out.append(f"pattern is not a regular expression ({e})")
    if kind in ("integer", "number") and not (
        _is_number(raw.get("min")) and _is_number(raw.get("max"))
    ):
        out.append("needs min and max")
    if kind == "choice" and not raw.get("choices"):
        out.append("needs choices")
    example = raw.get("example")
    if kind == "date" and not (
        isinstance(example, int) or (isinstance(example, str) and NEXT_DAY.fullmatch(example))
    ):
        out.append("a date's example is a number of days from today, or next-monday and so on")
    return out


def _param(where: str, name: str, raw: Any, problems: list[str]) -> Param | None:
    where = f"{where}.params.{name}"
    if wrong := _param_shape(raw):
        problems += [f"{where}: {w}" for w in wrong]
        return None
    param = Param(
        name, raw["type"], raw["description"], raw["example"], raw.get("required", True),
        raw.get("pattern", ""), raw.get("max_length", 0), raw.get("min"), raw.get("max"),
        tuple(str(c) for c in raw.get("choices", ())),
    )  # fmt: skip
    today = date.today()
    try:
        param.check(param.example_value(today), today)
    except InvalidArgumentError as e:
        problems.append(f"{where}: its own example is refused ({e})")
    try:
        param.check(param.bad_value(), today)
        problems.append(f"{where}: accepts {param.bad_value()!r}; tighten the pattern")
    except InvalidArgumentError:
        pass
    return param


def _tool(name: str, raw: Any, problems: list[str]) -> Tool | None:
    where = f"tools.{name}"
    if not IDENT.fullmatch(name) or name.startswith(("prepare_", "submit_")):
        problems.append(f"{where}: use lower_case words, not starting with prepare_ or submit_")
    if not isinstance(raw, dict) or raw.get("kind") not in ("read", "write"):
        problems.append(f"{where}: kind must be read or write")
        return None
    for key in ("scope", "description", "returns"):
        if not raw.get(key):
            problems.append(f"{where}: needs {key}")
    if raw["kind"] == "write" and not raw.get("owner"):
        problems.append(f"{where}: a write needs an owner, the person who answers for it")
    if not raw.get("params"):
        problems.append(f"{where}: needs a parameter; without one it lists everything to anyone")
    if raw.get("lookup") and raw["kind"] != "write":
        problems.append(f"{where}: only a write has a lookup")
    params = [_param(where, n, p, problems) for n, p in (raw.get("params") or {}).items()]
    fields = []
    for n, f in (raw.get("returns") or {}).items():
        f = f or {}
        if extra := set(f) - {"label", "untrusted", "means"}:
            problems.append(f"{where}.returns.{n}: unknown key {', '.join(sorted(extra))}")
        means = " ".join(str(f.get("means") or "").split())
        if DATE_NAME.search(n) and not means:
            problems.append(
                f"{where}.returns.{n}: say what it means, such as 'the day it was promised, "
                "not the day it arrived'; the agent will guess from the name"
            )
        fields.append(Field(n, f.get("label", ""), bool(f.get("untrusted")), means))
    return Tool(
        name, raw["kind"], raw.get("scope", ""), " ".join(str(raw.get("description")).split()),
        raw.get("owner", ""), tuple(p for p in params if p), tuple(fields), bool(raw.get("many")),
        str(raw.get("lookup") or ""),
    )  # fmt: skip


def _identity(name: str, raw: Any, tools: list[Tool], problems: list[str]) -> Identity:
    where, raw = f"identities.{name}", raw or {}
    scopes, sees = set(raw.get("scopes") or ()), set(raw.get("sees") or ())
    if bad := scopes - {t.scope for t in tools}:
        problems.append(f"{where}: no tool has the scope {', '.join(sorted(bad))}")
    if bad := sees - {f.label for t in tools for f in t.returns if f.label}:
        problems.append(f"{where}: no field has the label {', '.join(sorted(bad))}")
    if not scopes:
        problems.append(f"{where}: has no scopes, so it can do nothing")
    rate = raw.get("requests_per_minute")
    if not isinstance(rate, int) or rate < 1:
        problems.append(f"{where}: needs requests_per_minute")
        rate = 1
    by_name = {t.name: t for t in tools}
    limits: dict[str, dict[str, float]] = {}
    for tool_name, caps in (raw.get("limits") or {}).items():
        tool = by_name.get(tool_name)
        if tool is None or tool.scope not in scopes:
            problems.append(f"{where}.limits: {tool_name} is not a tool this identity may use")
            continue
        for param, most in (caps or {}).items():
            p = next((p for p in tool.params if p.name == param), None)
            if p is None or p.type not in ("integer", "number", "date"):
                problems.append(f"{where}.limits.{tool_name}: {param} is not a number or date")
            elif not _is_number(most) or not (p.minimum or 0) <= most <= p.maximum:  # type: ignore[operator]
                problems.append(f"{where}.limits.{tool_name}.{param}: must lie within its range")
            else:
                limits.setdefault(tool_name, {})[param] = most
    bound, examples = (
        str(raw.get("bound_to") or ""),
        tuple(str(e) for e in raw.get("examples") or ()),
    )
    if bound:
        if len(set(examples)) < 2:
            problems.append(
                f"{where}: bound to {bound}, so it needs two examples of {bound} in the sample "
                "data: its own and someone else's, which the tests try to reach"
            )
        for t in tools:
            if t.scope not in scopes or bound in t.names:
                continue
            if t.kind == "read" and bound in {f.name for f in t.returns}:
                continue
            seen = by_name.get(t.lookup)
            if t.kind == "write" and seen and seen.kind == "read" and seen.names <= t.names:
                continue
            other = (
                "or a lookup: a read tool with no other parameters"
                if t.kind == "write"
                else (f"or return {bound}")
            )
            problems.append(
                f"tools.{t.name}: {name} is bound to {bound}, and nothing ties this tool to one: "
                f"give it a {bound} parameter, {other}"
            )
    return Identity(
        name, frozenset(scopes), frozenset(sees), rate, raw.get("description", ""), limits,
        bound, examples,
    )  # fmt: skip


def parse(text: str) -> Contract:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ContractError([f"not valid YAML: {e}"]) from e
    if not isinstance(raw, dict):
        raise ContractError(["the contract is empty"])
    needed = ("project", "title", "customer", "problem", "system", "agent", "tools", "identities")
    if missing := [f"{k} is missing" for k in needed if not raw.get(k)]:
        raise ContractError(missing)

    problems: list[str] = []
    if not SLUG.fullmatch(str(raw["project"])):
        problems.append("project: use 3 to 30 lower-case letters, digits and hyphens")
    parsed = {n: _tool(n, t, problems) for n, t in raw["tools"].items()}
    tools = {n: t for n, t in parsed.items() if t}
    identities = {
        n: _identity(n, i, list(tools.values()), problems) for n, i in raw["identities"].items()
    }
    for t in tools.values():
        if not any(t.scope in i.scopes for i in identities.values()):
            problems.append(f"tools.{t.name}: no identity has its scope {t.scope}")
    system, agent = raw["system"], raw["agent"]
    if not isinstance(system.get("max_concurrency"), int) or system["max_concurrency"] < 1:
        problems.append("system.max_concurrency: how many requests may it receive at once?")
    for key in ("requests_per_second", "requests_per_day"):
        if key in system and not (isinstance(system[key], int) and system[key] >= 1):
            problems.append(f"system.{key}: a whole number of requests, at least 1")
    most = system.get("requests_per_second")
    for i in identities.values():
        if isinstance(most, int) and i.requests_per_minute > most * 60:
            problems.append(
                f"identities.{i.name}: {i.requests_per_minute} calls a minute is more than the "
                f"system takes ({most} a second)"
            )
    if not agent.get("role"):
        problems.append("agent.role is missing")
    if problems:
        raise ContractError(problems)
    return Contract(
        raw["project"], raw["title"], raw["customer"], " ".join(raw["problem"].split()),
        " ".join(agent["role"].split()), tuple(agent.get("rules") or ()),
        System(system.get("name", raw["title"]), system["max_concurrency"],
               float(system.get("timeout_s", 10)), int(system.get("requests_per_second") or 0),
               int(system.get("requests_per_day") or 0)),
        tools, identities,
        hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()[:12],
    )  # fmt: skip


def days_ahead(example: int | str, today: date) -> date:
    """A date's example: a number of days from today, or the next such weekday after today."""
    if isinstance(example, str):
        wanted = WEEKDAYS.index(example.removeprefix("next-"))
        return today + timedelta(days=(wanted - today.weekday() - 1) % 7 + 1)
    return today + timedelta(days=int(example))


def load(path: Path) -> Contract:
    return parse(path.read_text("utf-8"))
