"""Plant a defect in a generated engagement, one at a time, and see that its own tests notice."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from blueprint import render

KIT = Path(__file__).resolve().parents[1]
STARTER = render.HERE / "starter"
# Bound callers and per-identity limits appear only in contracts that use them.
REPAIRS = KIT / "engagements" / "repairs" / "input"
PARCELS = KIT / "engagements" / "parcels" / "input"

# ruff: noqa: E501
# (what, file, code, what it becomes[, the contract it is planted in])
DEFECTS = [("scope check off","gateway.py","if tool.scope not in who.scopes:","if False:"),
("labels ignored","gateway.py","if f.label and f.label not in who.sees:","if False:"),
("extra fields returned","gateway.py","        out: dict[str, Any] = {}\n","        out: dict[str, Any] = dict(record)\n"),
("anyone may submit","gateway.py","p.identity != who.key or","False or"),
("no lock","gateway.py","async with p.lock:","if True:"),
("repeat after done","gateway.py","if p.result is not None:","if False:"),
("no look after lost reply","gateway.py","        done = await self._find(tool, p, cid)\n        if done is None:","        done = await self.system.write(tool.name, p.args, cid)\n        if done is None:"),
("arguments unchecked","contract.py","out[p.name] = p.check(args[p.name], today)","out[p.name] = args[p.name]"),
("rate limit off","gateway.py","return tokens >= 1","return True"),
("prepare writes","gateway.py","facts = await self.system.check(tool.name, clean)","facts = await self.system.write(tool.name, clean, 'x')"),
("any host","server.py","allowed_hosts=[*sorted(hosts), *LOCAL]","enable_dns_rebinding_protection=False"),
("every token accepted","identity.py","return self._by_hash.get(token_hash(token))","return next(iter(self._by_hash.values()))"),
("hasty agent allowed by grader","evals.py",'prepared_in.get(name) == e["turn"]',"False"),
("others' records shown","gateway.py","return str(record[who.bound_to]) == who.binding","return True",REPAIRS),
("another home may be named","gateway.py","if str(args.setdefault(who.bound_to, who.binding)) != who.binding:","if False:",REPAIRS),
("write not looked up","gateway.py","if who.bound_to and who.bound_to not in tool.names:","if False:",REPAIRS),
("callers of one kind share confirmations","contract.py",'return f"{self.name}/{self.binding}" if self.bound_to else self.name',"return self.name",REPAIRS),
("token's binding ignored","identity.py","return who.as_caller(binding) if binding else who","return who.as_caller(who.examples[0]) if who.bound_to else who",REPAIRS),
("per-identity limits ignored","contract.py","if p.name in limits:","if False:",PARCELS),
("agent not told its limits","agent.py",'lines.append(f"For them, {tool} allows {param} up to {most:g}.")',"pass",PARCELS),
("agent not told what fields mean","server.py",'f"{t.description} {t.meanings}".rstrip()',"t.description",PARCELS),
("no reminder beside typed text","gateway.py",', "reminder": REMINDER}',"}"),
]  # fmt: skip


def main() -> int:
    missed = 0
    with tempfile.TemporaryDirectory() as folder:
        made: dict[Path, Path] = {}
        for what, name, code, broken, *where in DEFECTS:
            source = where[0] if where else STARTER
            if source not in made:
                made[source] = Path(folder) / f"engagement{len(made)}"
                render.new(source, made[source])
            root = made[source]
            pkg = render.contract_module().load(source / "contract.yaml").pkg
            path = root / "src" / pkg / name
            text = path.read_text("utf-8")
            if text.count(code) != 1:
                print(f"{what}: the code to break was found {text.count(code)} times")
                return 2
            path.write_text(text.replace(code, broken), "utf-8")
            p = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider"],
                cwd=root, capture_output=True, text=True,
            )  # fmt: skip
            path.write_text(text, "utf-8")
            missed += p.returncode != 1
            print(f"{'caught' if p.returncode == 1 else 'MISSED'}  {what}", flush=True)
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())
