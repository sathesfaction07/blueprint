"""The customer's system, behind one small interface.

THIS IS THE FILE TO WRITE. Subclass `Backend` with the customer's API and return it from
`from_env`. Until then `SampleBackend` serves config/sample_data.yaml, so the gateway, the
agent and the tests all run on the first day.

`Protected` wraps whichever one is used: it caps concurrency, applies the timeout, retries
reads only, and stops calling a system that is down.
"""

from __future__ import annotations

import asyncio
import os
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml

from [[pkg]].contract import NEXT_DAY, WEEKDAYS, Contract, days_ahead

Record = dict[str, Any]
TROUBLE = ("busy", "unavailable")


class BackendError(Exception):
    """A failure with a code the agent can act on.

    not_found and conflict are answers: the system is fine. busy and unavailable are trouble.
    Set `ambiguous` when a write may have happened although it failed, such as a connection
    lost after sending. The gateway then looks with `find`, and never repeats a write blindly.
    """

    def __init__(self, code: str, message: str, ambiguous: bool = False) -> None:
        super().__init__(message)
        self.code, self.message, self.ambiguous = code, message, ambiguous


class Backend(ABC):
    @abstractmethod
    async def read(self, tool: str, args: Record) -> Record | list[Record]:
        """One record, or a list for tools marked `many`. Extra fields are dropped later."""

    @abstractmethod
    async def check(self, tool: str, args: Record) -> Record:
        """Before a write: raise BackendError if it would be refused, or return facts the
        person should see before confirming, such as a name. Must change nothing."""

    @abstractmethod
    async def write(self, tool: str, args: Record, key: str) -> Record:
        """Do it, once. `key` is unique to this confirmation: pass it on if the system takes
        an idempotency key or has a reference field."""

    @abstractmethod
    async def find(self, tool: str, args: Record, key: str) -> Record | None:
        """The result of an earlier `write` with this key, or None if it did not happen."""


class SampleBackend(Backend):
    """Records from a YAML file. A read matches on the arguments a record has fields for.

    The file's `refuse` list holds the customer's own rules, so they can be tested before the
    adapter exists. Each rule names a write `tool` and a `says` message, and refuses when all
    its conditions hold:

    - `look_up: <read tool>` finds the record whose fields match the arguments; then
      `when: {field: value}` refuses if they all match, `unless: {field: value}` if any does not.
    - `weekday: {<date argument>: sunday}` refuses a date on that weekday.
    """

    def __init__(self, data: dict[str, Any]) -> None:
        self.refusals: list[Record] = data.pop("refuse", None) or []
        self.data: dict[str, list[Record]] = data
        self.written: list[Record] = []
        self.fail_next: list[BackendError] = []  # raised before the work is done, for tests
        self.lose_next_reply = False  # the write happens, but its reply never arrives
        self.delay_s = 0.0

    async def _arrive(self) -> None:
        await asyncio.sleep(self.delay_s)
        if self.fail_next:
            raise self.fail_next.pop(0)

    async def read(self, tool: str, args: Record) -> list[Record]:
        await self._arrive()
        return [
            r
            for r in self.data.get(tool, [])
            if all(str(r[k]) == str(v) for k, v in args.items() if k in r)
        ]

    async def check(self, tool: str, args: Record) -> Record:
        await self._arrive()
        for rule in self.refusals:
            if rule["tool"] == tool and self._applies(rule, args):
                raise BackendError("conflict", rule["says"])
        return {}

    def _applies(self, rule: Record, args: Record) -> bool:
        if rule.get("look_up"):
            record = next(
                (
                    r
                    for r in self.data.get(rule["look_up"], [])
                    if all(str(r[k]) == str(v) for k, v in args.items() if k in r)
                ),
                None,
            )
            if record is None:
                raise BackendError("not_found", "nothing matches")
            when, unless = rule.get("when") or {}, rule.get("unless") or {}
            if when and not all(str(record.get(k)) == str(v) for k, v in when.items()):
                return False
            if unless and all(str(record.get(k)) == str(v) for k, v in unless.items()):
                return False
        for name, day in (rule.get("weekday") or {}).items():
            if date.fromisoformat(str(args[name])).weekday() != WEEKDAYS.index(day):
                return False
        return True

    async def write(self, tool: str, args: Record, key: str) -> Record:
        await self._arrive()
        reference = f"{tool.upper().replace('_', '-')}-{len(self.written) + 1:04d}"
        row = {"tool": tool, "key": key, "reference": reference, "status": "done", **args}
        self.written.append(row)
        if self.lose_next_reply:
            self.lose_next_reply = False
            raise BackendError("unavailable", "connection lost", ambiguous=True)
        return row

    async def find(self, tool: str, args: Record, key: str) -> Record | None:
        await self._arrive()
        return next((w for w in self.written if w["key"] == key), None)


@dataclass
class Protected:
    """Every call to the customer's system goes through here."""

    backend: Backend
    max_concurrency: int
    timeout_s: float
    retries: int = 2
    open_after: int = 5  # failures in a row before it is left alone
    open_for_s: float = 30.0
    clock: Callable[[], float] = time.monotonic
    calls: int = 0
    in_flight: int = 0
    most_in_flight: int = 0
    _failures: int = 0
    _opened: float | None = None
    _slots: asyncio.Semaphore = field(init=False)

    def __post_init__(self) -> None:
        self._slots = asyncio.Semaphore(self.max_concurrency)

    async def _once(self, work: Callable[[], Awaitable[Any]], changes: bool) -> Any:
        async with self._slots:
            if self._opened is not None and self.clock() - self._opened < self.open_for_s:
                raise BackendError("unavailable", "the system is not responding; try later")
            self.calls += 1
            self.in_flight += 1
            self.most_in_flight = max(self.most_in_flight, self.in_flight)
            try:
                result = await asyncio.wait_for(work(), self.timeout_s)
            except TimeoutError:
                self._failed()
                raise BackendError("unavailable", "the system timed out", changes) from None
            except BackendError as e:
                if e.code in TROUBLE:
                    self._failed()
                else:
                    self._worked()
                raise
            except Exception as e:  # a bug in the adapter: say so, without its details
                self._failed()
                message = f"the adapter failed ({type(e).__name__})"
                raise BackendError("unavailable", message, changes) from e
            finally:
                self.in_flight -= 1
        self._worked()
        return result

    def _worked(self) -> None:
        self._failures, self._opened = 0, None

    def _failed(self) -> None:
        self._failures += 1
        if self._failures >= self.open_after:
            self._opened = self.clock()

    async def _reading(self, work: Callable[[], Awaitable[Any]]) -> Any:
        for attempt in range(self.retries + 1):
            try:
                return await self._once(work, changes=False)
            except BackendError as e:
                if e.code not in TROUBLE or attempt == self.retries:
                    raise
                await asyncio.sleep(0.05 * 2**attempt)
        raise AssertionError("unreachable")

    async def read(self, tool: str, args: Record) -> Any:
        return await self._reading(lambda: self.backend.read(tool, args))

    async def check(self, tool: str, args: Record) -> Record:
        return await self._reading(lambda: self.backend.check(tool, args))

    async def find(self, tool: str, args: Record, key: str) -> Record | None:
        return await self._reading(lambda: self.backend.find(tool, args, key))

    async def write(self, tool: str, args: Record, key: str) -> Record:
        return await self._once(lambda: self.backend.write(tool, args, key), changes=True)


def protect(backend: Backend, contract: Contract) -> Protected:
    return Protected(backend, contract.system.max_concurrency, contract.system.timeout_s)


def with_dates(text: str, today: date) -> str:
    """<today>, <today+3> and <today-30> become dates, so samples and scenarios stay current;
    <next-sunday> and the like become the next such day after today."""
    text = re.sub(
        f"<({NEXT_DAY.pattern})>", lambda m: days_ahead(m[1], today).isoformat(), text
    )
    return re.sub(
        r"<today([+-]\d+)?>",
        lambda m: (today + timedelta(days=int(m[1] or 0))).isoformat(),
        text,
    )


def sample(config: Path, today: date | None = None) -> SampleBackend:
    text = (config / "sample_data.yaml").read_text("utf-8")
    return SampleBackend(yaml.safe_load(with_dates(text, today or date.today())))


def from_env(config: Path) -> Backend:
    """Return the customer's adapter here. SAMPLE_BACKEND=1 asks for the sample one."""
    if os.environ.get("SAMPLE_BACKEND") == "1":
        return sample(config)
    raise RuntimeError("no adapter yet: write one in backend.py, or set SAMPLE_BACKEND=1")
