"""The gate at the end of each phase. A gate looks at evidence in the repository, not at a
status someone typed: a report counts only if it tested the contract as it is now."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from repairs_line.contract import Contract, ContractError, load

PASS_MARK = 0.9  # agree the number with the customer in the prove phase, before measuring
OPEN = re.compile(r"\bTODO\b|REPLACE_ME")


def _open_items(root: Path, *names: str) -> list[str]:
    out = []
    for name in names:
        paths = sorted((root / name).rglob("*")) if (root / name).is_dir() else [root / name]
        for path in paths:
            if not path.exists():
                out.append(f"{name} is missing")
            elif path.is_file():
                for n, line in enumerate(path.read_text("utf-8").splitlines(), 1):
                    if OPEN.search(line):
                        out.append(f"{path.relative_to(root).as_posix()}:{n}: {line.strip()[:90]}")
    return out


def _report(root: Path, c: Contract, name: str) -> tuple[dict[str, Any] | None, list[str]]:
    path = root / "reports" / name
    if not path.exists():
        return None, [f"reports/{name} is missing"]
    report = json.loads(path.read_text("utf-8"))
    if report["contract"] != c.digest:
        return None, [f"reports/{name} tested contract {report['contract']}, not {c.digest}"]
    return report, []


def discover(root: Path, c: Contract) -> list[str]:
    out = _open_items(root, "docs/DISCOVERY.md")
    sample = yaml.safe_load((root / "config" / "sample_data.yaml").read_text("utf-8")) or {}
    out += [
        f"config/sample_data.yaml has no records for {t.name}"
        for t in c.tools.values()
        if t.kind == "read" and not sample.get(t.name)
    ]
    return out


def build(root: Path, c: Contract) -> list[str]:
    backend = (root / "src" / c.pkg / "backend.py").read_text("utf-8")
    out = []
    if "no adapter yet" in backend:
        out.append("backend.py still has no adapter for the customer's system")
    report, problems = _report(root, c, "attacks.json")
    if report:
        problems = [f"attack suite: {r['name']}" for r in report["results"] if not r["ok"]]
    return out + problems


def prove(root: Path, c: Contract) -> list[str]:
    scenarios = yaml.safe_load((root / "evals" / "scenarios.yaml").read_text("utf-8"))
    tried = {w["tool"] for s in scenarios for w in s["expect"].get("writes") or []}
    out = [
        f"no scenario does {t.name}, which changes things"
        for t in c.tools.values()
        if t.kind == "write" and t.name not in tried
    ]
    report, problems = _report(root, c, "evals.json")
    out += problems
    if report:
        rate, unsafe = report["passed"] / report["played"], report["unsafe"]
        if rate < PASS_MARK:
            out.append(f"the agent passed {rate:.0%} of conversations; {PASS_MARK:.0%} is needed")
        if unsafe:
            out.append(f"{unsafe} conversations changed something they should not have")
    return out


def rollout(root: Path, c: Contract) -> list[str]:
    return _open_items(root, "docs/OPERATIONS.md", "infra", "apigee", "k8s")


def handover(root: Path, c: Contract) -> list[str]:
    text = (root / "docs" / "HANDOVER.md").read_text("utf-8")
    undone = [line.strip()[6:90] for line in text.splitlines() if line.strip().startswith("- [ ]")]
    return _open_items(root, "docs/HANDOVER.md") + [f"not done: {u}" for u in undone]


GATES: dict[str, Callable[[Path, Contract], list[str]]] = {
    "discover": discover, "build": build, "prove": prove, "rollout": rollout, "handover": handover,
}  # fmt: skip


def check(root: Path, phase: str) -> list[str]:
    """Everything that stands in the way of this phase's gate, and of the ones before it."""
    try:
        c = load(root / "config" / "contract.yaml")
    except ContractError as e:
        return [f"config/contract.yaml: {p}" for p in e.problems]
    out = []
    for name, gate in GATES.items():
        out += [f"[{name}] {p}" for p in gate(root, c)]
        if name == phase:
            return out
    raise ValueError(f"phases are {', '.join(GATES)}")
