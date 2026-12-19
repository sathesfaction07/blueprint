"""What the gateway needs from any adapter. Runs against the sample system until `adapter`
returns yours; point it at the customer's TEST system, because it writes.

The attack suite makes each tool's example write many times. If the customer's system refuses
a repeat (one credit per order, say), give the test system enough records, or reset it between
runs."""

import asyncio
from datetime import date

import pytest

from repairs_line import backend


@pytest.fixture
def adapter(root) -> backend.Backend:
    return backend.sample(root / "config")


def tools(agreed, kind):
    return [t for t in agreed.tools.values() if t.kind == kind]


def test_reads_return_the_fields_in_the_contract(agreed, adapter):
    for t in tools(agreed, "read"):
        found = asyncio.run(adapter.read(t.name, t.example(date.today())))
        records = found if isinstance(found, list) else [found]
        assert records, f"{t.name} finds nothing for its own example"
        missing = {f.name for f in t.returns} - {k for r in records for k in r}
        assert not missing, f"{t.name} never returns {missing}"


def test_a_write_can_be_found_again_and_a_check_is_not_a_write(agreed, adapter):
    async def go(t):
        args = t.example(date.today())
        await adapter.check(t.name, args)
        assert await adapter.find(t.name, args, "never-used") is None
        done = await adapter.write(t.name, args, f"test-{t.name}")
        missing = {f.name for f in t.returns} - set(done)
        assert not missing, f"{t.name} does not return {missing}"
        assert await adapter.find(t.name, args, f"test-{t.name}") is not None

    for t in tools(agreed, "write"):
        asyncio.run(go(t))
