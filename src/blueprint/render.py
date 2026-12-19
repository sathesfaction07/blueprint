"""Turn a contract into a repository.

The template is an ordinary project whose files hold [[names]]. Rendering is replacement and
nothing else: no conditions and no loops, so what the template shows is what comes out.
Whatever depends on the contract at run time is read from the contract, not generated.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

from blueprint import __version__

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template"
NAME = re.compile(r"\[\[([a-z_]+)\]\]")
# Stored without the dot, so that the kit's own git does not obey them.
DOTTED = {"gitignore": ".gitignore", "gitattributes": ".gitattributes"}
INPUTS = {
    "contract.yaml": "config/contract.yaml",
    "sample_data.yaml": "config/sample_data.yaml",
    "scenarios.yaml": "evals/scenarios.yaml",
}


def contract_module() -> ModuleType:
    """The template's own contract reader, so the kit and the engagement apply the same rules."""
    name = "blueprint._contract"
    if name not in sys.modules:
        path = TEMPLATE / "src" / "[[pkg]]" / "contract.py"
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


def values(c: Any) -> dict[str, str]:
    fastest = max(i.requests_per_minute for i in c.identities.values())
    # The edge lets through everything the gateway would accept, with some room, but never more
    # than the customer's system takes, when discovery found its limits.
    per_second = max(5, -(-fastest * 3 // 60))
    per_day = fastest * 60 * 12
    if c.system.requests_per_second:
        per_second = min(per_second, c.system.requests_per_second)
    if c.system.requests_per_day:
        per_day = min(per_day, c.system.requests_per_day)
    return {
        "project": c.project,
        "pkg": c.pkg,
        "short": c.project[:20].rstrip("-"),  # some Google Cloud names stop at 25 characters
        "title": c.title,
        "customer": c.customer,
        "customer_plain": c.customer.split(",")[0].rstrip("."),
        "problem": c.problem,
        "system_name": c.system.name,
        "max_concurrency": str(c.system.max_concurrency),
        "first_identity": next(iter(c.identities)),
        "kit_version": __version__,
        "edge_string_length": str(max(200, c.longest_string * 2)),
        "edge_per_second": str(per_second),
        "edge_per_day": str(per_day),
    }


def fill(text: str, names: dict[str, str], where: str) -> str:
    def value(m: re.Match[str]) -> str:
        if m[1] not in names:
            raise KeyError(f"{where}: no value for [[{m[1]}]]")
        return names[m[1]]

    return NAME.sub(value, text)


def new(source: Path, target: Path) -> list[Path]:
    """Create the engagement described by the files in `source`. Returns what was written."""
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"{target} is not empty")
    if missing := [n for n in INPUTS if not (source / n).exists()]:
        raise FileNotFoundError(f"{source} needs {', '.join(missing)}")
    names = values(contract_module().load(source / "contract.yaml"))
    out: dict[str, str] = {}
    for path in sorted(TEMPLATE.rglob("*")):
        if path.is_file() and path.suffix != ".pyc":
            relative = fill(path.relative_to(TEMPLATE).as_posix(), names, "a file name")
            place = DOTTED.get(relative, relative)
            out[place] = fill(path.read_text("utf-8"), names, relative)
    for name, place in INPUTS.items():
        out[place] = (source / name).read_text("utf-8")
    for place, text in out.items():  # only now: a mistake above leaves nothing half made
        (target / place).parent.mkdir(parents=True, exist_ok=True)
        (target / place).write_bytes(text.encode())
    # A project's name changes line lengths and the order of imports.
    for step in (["check", "--select", "I", "--fix"], ["format"]):
        command = [sys.executable, "-m", "ruff", *step, "--quiet", "--no-cache", "."]
        subprocess.run(command, cwd=target, check=True)
    return [target / place for place in out]
