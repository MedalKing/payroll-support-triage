"""``python -m sim``: simulator command line."""

from __future__ import annotations

import argparse
from pathlib import Path

from sim.world import build_world, write_world


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sim", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    world = sub.add_parser("world", help="write the synthetic world and its identifier list")
    world.add_argument("--seed", type=int, default=7)
    world.add_argument("--out", type=Path, default=Path("out/sim"))
    args = parser.parse_args(argv)

    if args.command == "world":
        for path in write_world(build_world(args.seed), args.out):
            print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
