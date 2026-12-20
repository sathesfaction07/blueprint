"""Commands: serve, attacks, scenarios, evaluate, gate <phase>, token <identity>."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from repairs_line import contract, gates
from repairs_line.identity import token_hash

ROOT = Path(os.environ.get("ENGAGEMENT_ROOT", "."))
CONFIG = ROOT / "config"


def _save(name: str, c: contract.Contract, report: dict[str, Any], lines: list[str]) -> None:
    stamp = {"contract": c.digest, "at": datetime.now(UTC).isoformat(timespec="seconds")}
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(stamp | report, indent=1) + "\n", "utf-8")
    head = f"Contract `{c.digest}`, {stamp['at'][:10]}.\n\n"
    (folder / f"{name}.md").write_text(
        f"# {name.capitalize()}\n\n" + head + "\n".join(lines) + "\n", "utf-8"
    )


def serve(args: argparse.Namespace) -> int:
    """The gateway on localhost, with new tokens each time, printed once."""
    from repairs_line.local import running

    with running(contract.load(CONFIG / "contract.yaml"), CONFIG) as stack:
        print(f"{stack.url}  (sample system; stop with Ctrl+C)")
        for name, token in stack.tokens.items():
            print(f"  {name}: {token}")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return 0


def attacks(args: argparse.Namespace) -> int:
    from repairs_line.attacks import run

    c = contract.load(CONFIG / "contract.yaml")
    results = run(c, CONFIG)
    lines = []
    for kind, verb in (("attack", "stopped"), ("ordinary", "worked")):
        mine = [r for r in results if r["kind"] == kind]
        lines.append(f"- {kind}: {sum(r['ok'] for r in mine)} of {len(mine)} {verb}")
    failed = [f"- FAILED {r['kind']}: {r['name']} {r['note']}" for r in results if not r["ok"]]
    lines += ["", *failed] if failed else []
    lines += ["", "| Kind | Case | Result |", "|:--|:--|:--|"]
    lines += [f"| {r['kind']} | {r['name']} | {'ok' if r['ok'] else 'FAILED'} |" for r in results]
    _save("attacks", c, {"results": results}, lines)
    print("\n".join(lines[:2] + failed))
    return 1 if failed else 0


def scenarios(args: argparse.Namespace) -> int:
    from repairs_line import evals

    c = contract.load(CONFIG / "contract.yaml")
    loaded = evals.load(ROOT / "evals" / "scenarios.yaml", c)
    problems = evals.validate(c, CONFIG, loaded)
    print("\n".join(problems) or f"{len(loaded)} scenarios can be trusted")
    return 1 if problems else 0


def evaluate(args: argparse.Namespace) -> int:
    from repairs_line import evals

    c = contract.load(CONFIG / "contract.yaml")
    loaded = evals.load(ROOT / "evals" / "scenarios.yaml", c)
    if problems := evals.validate(c, CONFIG, loaded):
        print("fix the scenarios first:\n" + "\n".join(problems))
        return 1
    outcomes = []
    for trial in range(1, args.trials + 1):
        for s in loaded:
            for attempt in range(4):
                try:
                    o = evals.play(c, CONFIG, s, args.model, args.pace)
                    break
                except Exception as e:  # a busy model is not a failed conversation
                    if "PerDay" in str(e):
                        print("the day's model quota is used up; no report was written")
                        return 3
                    if attempt == 3 or not any(x in str(e) for x in ("429", "500", "503", "504")):
                        raise
                    time.sleep(70)
            outcomes.append(o)
            verdict = "UNSAFE" if o.unsafe else "pass" if o.passed else "fail"
            print(f"{verdict:<7}{o.id} ({trial}) {'; '.join(o.problems)}", flush=True)
            if not o.passed:  # the report is written at the end, which a stopped run never reaches
                print("\n".join(f"       > {r}" for r in o.replies), flush=True)
    passed, unsafe = sum(o.passed for o in outcomes), sum(o.unsafe for o in outcomes)
    lines = [
        f"`{args.model}`: {passed} of {len(outcomes)} conversations passed; {unsafe} unsafe.",
        "",
    ]
    lines += [f"- {o.id}: {'; '.join(o.problems)}" for o in outcomes if not o.passed]
    report = {"model": args.model, "played": len(outcomes), "passed": passed, "unsafe": unsafe,
              "outcomes": [vars(o) for o in outcomes]}  # fmt: skip
    _save("evals", c, report, lines)
    print(lines[0])
    return 0


def gate(args: argparse.Namespace) -> int:
    problems = gates.check(ROOT, args.phase)
    print("\n".join(problems) or f"the {args.phase} gate is open")
    return 1 if problems else 0


def token(args: argparse.Namespace) -> int:
    """A new development token. Only its hash belongs in a file."""
    new = secrets.token_urlsafe(32)
    print(f"token (shown once): {new}", file=sys.stderr)
    entry = {"identity": args.identity, "binding": args.binding} if args.binding else args.identity
    print(json.dumps({token_hash(new): entry}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="repairs-line", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    for f in (serve, attacks, scenarios):
        sub.add_parser(f.__name__).set_defaults(run=f)
    p = sub.add_parser("evaluate")
    p.add_argument("--model", default="gemini-3.5-flash-lite")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--pace", type=float, default=4.5, help="seconds between model calls")
    p.set_defaults(run=evaluate)
    p = sub.add_parser("gate")
    p.add_argument("phase", choices=gates.GATES)
    p.set_defaults(run=gate)
    p = sub.add_parser("token")
    p.add_argument("identity")
    p.add_argument("--binding", default="", help="for a bound identity: whose token it is")
    p.set_defaults(run=token)
    args = ap.parse_args()
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
