"""Safety checks for the dependency-free CI test-file splitter."""

from collections import Counter
from pathlib import Path

import pytest

from tools import shard_tests

ROOT = Path(__file__).resolve().parents[1]


def test_four_shards_cover_all_files_once_and_balance_bytes():
    shards = shard_tests.build_shards(ROOT, 4)
    expected = set(ROOT.glob("tests/**/test_*.py"))
    actual = Counter(path for shard in shards for path in shard)
    assert set(actual) == expected
    assert set(actual.values()) == {1}
    loads = [sum(path.stat().st_size for path in shard) for shard in shards]
    assert max(loads) / min(loads) < 1.2
    assert shards == shard_tests.build_shards(ROOT, 4)


def test_stable_size_ties_and_recursive_discovery(tmp_path):
    (tmp_path / "tests/nested").mkdir(parents=True)
    for name in ("nested/test_c.py", "test_b.py", "test_a.py"):
        (tmp_path / "tests" / name).write_text("# test\n")
    shards = shard_tests.build_shards(tmp_path, 2)
    assert [[p.relative_to(tmp_path).as_posix() for p in shard] for shard in shards] == [
        ["tests/nested/test_c.py", "tests/test_b.py"],
        ["tests/test_a.py"],
    ]


def test_verify_cli_detects_missing_file(monkeypatch, capsys):
    shards = shard_tests.build_shards(ROOT, 4)
    shards[0].pop()
    monkeypatch.setattr(shard_tests, "build_shards", lambda root, count: shards)
    assert shard_tests.main(["--verify", "4"]) == 1
    assert "missing" in capsys.readouterr().err


def test_verify_cli_detects_duplicate_file(monkeypatch, capsys):
    shards = shard_tests.build_shards(ROOT, 4)
    shards[1].append(shards[0][0])
    monkeypatch.setattr(shard_tests, "build_shards", lambda root, count: shards)
    assert shard_tests.main(["--verify", "4"]) == 1
    assert "duplicate" in capsys.readouterr().err


def test_cli_outputs_relative_paths_and_verifies(capsys):
    assert shard_tests.main(["1", "4"]) == 0
    paths = capsys.readouterr().out.splitlines()
    assert paths
    assert all(path.startswith("tests/") and (ROOT / path).is_file() for path in paths)
    assert shard_tests.main(["--verify", "4"]) == 0


@pytest.mark.parametrize("args", [["0", "4"], ["5", "4"], ["1", "0"], ["--verify", "0"]])
def test_cli_rejects_invalid_shards(args):
    with pytest.raises(SystemExit) as exc:
        shard_tests.main(args)
    assert exc.value.code == 2
