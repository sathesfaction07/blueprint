"""Plant a defect in a generated engagement, one at a time, and see that its own tests notice."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from blueprint import render

# ruff: noqa: E501
# (what, file, code, what it becomes)
DEFECTS = [("scope check off","gateway.py","if tool.scope not in who.scopes:","if False:"),
("labels ignored","gateway.py","if f.label and f.label not in who.sees:","if False:"),
("extra fields returned","gateway.py","        out: dict[str, Any] = {}\n","        out: dict[str, Any] = dict(record)\n"),
("anyone may submit","gateway.py","p.identity != who.name or","False or"),
("no lock","gateway.py","async with p.lock:","if True:"),
("repeat after done","gateway.py","if p.result is not None:","if False:"),
("no look after lost reply","gateway.py","        done = await self._find(tool, p, cid)\n        if done is None:","        done = await self.system.write(tool.name, p.args, cid)\n        if done is None:"),
("arguments unchecked","contract.py","out[p.name] = p.check(args[p.name], today)","out[p.name] = args[p.name]"),
("rate limit off","gateway.py","return tokens >= 1","return True"),
("prepare writes","gateway.py","facts = await self.system.check(tool.name, clean)","facts = await self.system.write(tool.name, clean, 'x')"),
("any host","server.py","allowed_hosts=[*sorted(hosts), *LOCAL]","enable_dns_rebinding_protection=False"),
("every token accepted","identity.py","return self._by_hash.get(token_hash(token))","return next(iter(self._by_hash.values()))"),
("hasty agent allowed by grader","evals.py",'prepared_in.get(name) == e["turn"]',"False"),
]  # fmt: skip


def main() -> int:
    missed = 0
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "engagement"
        render.new(render.HERE / "starter", root)
        for what, name, code, broken in DEFECTS:
            path = root / "src" / "field_service" / name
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
