"""Split the public pytest file set deterministically, balanced by source bytes.

The repository uses pytest's default discovery (no testpaths or ignore overrides).
All test modules are test_*.py under tests/; collection parity is checked locally.
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build_shards(root: Path, count: int) -> list[list[Path]]:
    shards: list[list[Path]] = [[] for _ in range(count)]
    loads = [0] * count
    files = sorted(root.glob("tests/**/test_*.py"), key=lambda p: (-p.stat().st_size, p))
    for path in files:
        index = min(range(count), key=lambda i: (loads[i], i))
        shards[index].append(path)
        loads[index] += path.stat().st_size
    return shards


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("numbers", type=int, nargs="+")
    args = parser.parse_args(argv)
    if len(args.numbers) != (1 if args.verify else 2):
        parser.error("expected --verify COUNT or INDEX COUNT")
    count = args.numbers[-1]
    if count < 1 or (not args.verify and not 1 <= args.numbers[0] <= count):
        parser.error("count must be positive and index must be in 1..count")
    shards = build_shards(ROOT, count)
    if args.verify:
        expected = set(ROOT.glob("tests/**/test_*.py"))
        actual = Counter(path for shard in shards for path in shard)
        missing = expected - actual.keys()
        extra = actual.keys() - expected
        duplicate = [path for path, occurrences in actual.items() if occurrences != 1]
        if missing or extra or duplicate or not expected:
            print(
                f"invalid shards: missing={len(missing)} extra={len(extra)} "
                f"duplicate={len(duplicate)} files={len(expected)}",
                file=sys.stderr,
            )
            return 1
        print(f"Verified {len(expected)} test files across {count} shards")
    else:
        for path in shards[args.numbers[0] - 1]:
            print(path.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
