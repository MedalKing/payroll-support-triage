"""Fail if the repo contains any term from a private denylist.

The denylist never lives in the repo. It is read from, in order:

1. the ``FORBIDDEN_TERMS`` environment variable (one term per line), used in CI as a secret;
2. the file named by ``FORBIDDEN_TERMS_FILE``, or ``.forbidden-terms`` in the repo root
   (gitignored), one term per line, ``#`` starts a comment.

Matching is a case-insensitive substring match, so inflected forms are caught too.
Output names the file, line and column and the denylist entry number, never the term
or the matching line, so CI logs do not leak the denylist.

Usage: ``python -m payroll_triage.check_terms [--allow-missing] [--root PATH]``
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ENV_TERMS = "FORBIDDEN_TERMS"
ENV_FILE = "FORBIDDEN_TERMS_FILE"
DEFAULT_FILE = ".forbidden-terms"
MAX_BYTES = 5_000_000


@dataclass(frozen=True)
class Hit:
    """One match: where it is and which denylist entry (1-based) matched."""

    path: str
    line: int
    column: int
    entry: int

    def __str__(self) -> str:
        where = f"{self.path}:{self.line}:{self.column}"
        return f"{where}: forbidden term (denylist entry {self.entry})"


def parse_terms(text: str) -> list[str]:
    """Parse a denylist: one term per line, blank lines and ``#`` comments ignored."""
    terms = []
    for raw in text.splitlines():
        term = raw.split("#", 1)[0].strip()
        if term:
            terms.append(term)
    return terms


def load_terms(root: Path) -> list[str] | None:
    """Return the denylist, or ``None`` if none is configured."""
    env = os.environ.get(ENV_TERMS, "")
    if env.strip():
        return parse_terms(env)
    path = Path(os.environ.get(ENV_FILE) or root / DEFAULT_FILE)
    if path.is_file():
        return parse_terms(path.read_text(encoding="utf-8"))
    return None


def list_files(root: Path) -> list[str]:
    """Tracked files plus untracked files that are not ignored."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout
    return sorted({p for p in out.decode("utf-8").split("\0") if p})


def scan_text(path: str, text: str, terms: list[str]) -> list[Hit]:
    """Find every occurrence of every term in ``text``."""
    needles = [(i, t.casefold()) for i, t in enumerate(terms, start=1)]
    hits = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        folded = line.casefold()
        for entry, needle in needles:
            start = folded.find(needle)
            while start != -1:
                hits.append(Hit(path, lineno, start + 1, entry))
                start = folded.find(needle, start + 1)
    return hits


def scan(root: Path, terms: list[str]) -> list[Hit]:
    """Scan file paths and the contents of all text files under ``root``."""
    hits: list[Hit] = []
    for rel in list_files(root):
        hits.extend(Hit(rel, 0, h.column, h.entry) for h in scan_text(rel, rel, terms))
        file = root / rel
        if not file.is_file() or file.stat().st_size > MAX_BYTES:
            continue
        data = file.read_bytes()
        if b"\0" in data:
            continue  # binary
        hits.extend(scan_text(rel, data.decode("utf-8", errors="replace"), terms))
    return hits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--allow-missing",
        action="store_true",
        help="warn instead of failing when no denylist is configured",
    )
    args = parser.parse_args(argv)

    terms = load_terms(args.root)
    if not terms:
        msg = f"no denylist found: set {ENV_TERMS} or create {DEFAULT_FILE}"
        if args.allow_missing:
            print(f"::warning::check_terms skipped, {msg}")
            return 0
        print(f"check_terms: {msg}", file=sys.stderr)
        return 2

    hits = scan(args.root, terms)
    for hit in hits:
        print(hit)
    if hits:
        print(f"check_terms: {len(hits)} forbidden term(s) found", file=sys.stderr)
        return 1
    print(f"check_terms: clean ({len(terms)} terms checked)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
