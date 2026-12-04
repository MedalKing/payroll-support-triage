"""``python -m sim``: simulator command line."""

from __future__ import annotations

import argparse
from pathlib import Path

from payroll_triage.catalogue import load_catalogue
from payroll_triage.schemas import Case
from sim.faults import generate_cases
from sim.world import build_world, write_world


def write_cases(cases: list[Case], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(c.model_dump_json() + "\n" for c in cases), encoding="utf-8")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sim", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    world = sub.add_parser("world", help="write the synthetic world and its identifier list")
    world.add_argument("--seed", type=int, default=7)
    world.add_argument("--out", type=Path, default=Path("out/sim"))
    gen = sub.add_parser("generate", help="write the world plus N cases with injected faults")
    gen.add_argument("--n", type=int, default=200, help="number of cases")
    gen.add_argument("--seed", type=int, default=7)
    gen.add_argument("--out", type=Path, default=Path("out/sim"))
    args = parser.parse_args(argv)

    if args.command == "world":
        for path in write_world(build_world(args.seed), args.out):
            print(path)
    elif args.command == "generate":
        world_data = build_world(args.seed)
        for path in write_world(world_data, args.out):
            print(path)
        cases = generate_cases(world_data, load_catalogue(), args.n, args.seed)
        print(write_cases(cases, args.out / "cases.jsonl"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
