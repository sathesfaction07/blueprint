"""blueprint start <folder> | check <folder> | new <folder> <target>"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from blueprint import render

STARTER = render.HERE / "starter"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="blueprint", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("start", help="copy a small working contract to edit")
    p.add_argument("folder", type=Path)
    p = sub.add_parser("check", help="say what is wrong with a contract")
    p.add_argument("folder", type=Path)
    p = sub.add_parser("new", help="create the engagement's repository")
    p.add_argument("folder", type=Path, help=f"holds {', '.join(render.INPUTS)}")
    p.add_argument("target", type=Path)
    args = ap.parse_args(argv)

    module = render.contract_module()
    try:
        if args.command == "start":
            if args.folder.exists() and any(args.folder.iterdir()):
                raise FileExistsError(f"{args.folder} is not empty")
            shutil.copytree(STARTER, args.folder, dirs_exist_ok=True)
            print(f"edit the three files in {args.folder}, then run: blueprint new")
        elif args.command == "check":
            c = module.load(args.folder / "contract.yaml")
            print(f"{c.project}: {len(c.tools)} tools, {len(c.identities)} identities, no problems")
        else:
            written = render.new(args.folder, args.target)
            print(f"{len(written)} files in {args.target}. Next: README.md, then docs/RUNBOOK.md")
    except (module.ContractError, OSError) as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
