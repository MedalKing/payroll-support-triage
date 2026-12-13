from __future__ import annotations

import hashlib
import shutil
from collections import Counter
from pathlib import Path

import pytest

from payroll_triage.catalogue import load_catalogue
from payroll_triage.eval_data import (
    DEFAULT_EVAL_DIR,
    EvalDataError,
    TestSplitAccessError,
    build_eval_split,
    load_eval_manifest,
    load_eval_split,
    main,
)
from payroll_triage.tickets import DEFAULT_CASES_DIR

# Pinned SHA-256 of the frozen held-out test split (eval-v1).
# Never change this without creating a new versioned eval set (e.g. eval-v2).
FROZEN_TEST_SHA256 = "aac53ca96cbf1e98323a3eccf9681a19a8ced0250a2a85721ccdfc81b110846b"


def test_frozen_test_split_hash_is_unchanged() -> None:
    manifest = load_eval_manifest()
    test_path = DEFAULT_EVAL_DIR / manifest.splits["test"].file
    actual_hash = hashlib.sha256(test_path.read_bytes()).hexdigest()
    assert actual_hash == manifest.splits["test"].sha256 == FROZEN_TEST_SHA256


def test_loading_test_without_final_raises() -> None:
    with pytest.raises(TestSplitAccessError, match="--final"):
        load_eval_split("test")
    assert main(["load", "--split", "test"]) == 2

    # Explicit final=True / --final succeeds
    test_items = load_eval_split("test", final=True)
    assert len(test_items) == 55
    assert main(["load", "--split", "test", "--final"]) == 0


def test_eval_v1_splits_are_disjoint_stratified_and_match_manifest() -> None:
    cat = load_catalogue()
    manifest = load_eval_manifest()
    dev = load_eval_split("dev")
    test = load_eval_split("test", final=True)

    assert manifest.version == "eval-v1"
    assert len(dev) == manifest.splits["dev"].count == 104
    assert len(test) == manifest.splits["test"].count == 55
    assert len(dev) + len(test) == manifest.total_count == 159

    # Zero ID overlap between dev and test
    dev_ids = {x.case.id for x in dev}
    test_ids = {x.case.id for x in test}
    assert len(dev_ids) == len(dev)
    assert len(test_ids) == len(test)
    assert dev_ids.isdisjoint(test_ids)

    # Every catalogued cause appears in both dev and test
    dev_causes = {cid for x in dev for cid in x.case.cause_ids}
    test_causes = {cid for x in test for cid in x.case.cause_ids}
    assert dev_causes == set(cat.causes)
    assert test_causes == set(cat.causes)

    # Independently verify manifest stats for both splits
    for name, items in (("dev", dev), ("test", test)):
        stats = manifest.splits[name]
        assert dict(Counter(x.case.language for x in items)) == stats.by_language
        assert dict(Counter(x.quality for x in items)) == stats.by_quality
        assert dict(Counter(x.source for x in items)) == stats.by_source
        unk_count = sum(1 for x in items if x.case.unknown)
        assert unk_count == stats.unknown_count
        assert 0.13 <= stats.unknown_share <= 0.17


def test_tampered_split_and_overwrite_guard(tmp_path: Path) -> None:
    out = tmp_path / "eval_copy"
    manifest = build_eval_split(seed=42, out_dir=out)
    assert manifest.splits["test"].sha256 == FROZEN_TEST_SHA256
    for filename in ("MANIFEST", "dev.jsonl", "test.jsonl"):
        assert (out / filename).read_bytes() == (DEFAULT_EVAL_DIR / filename).read_bytes()

    # Overwrite refused without --force
    with pytest.raises(EvalDataError, match="already exists"):
        build_eval_split(seed=42, out_dir=out)

    # Tampering with dev.jsonl is detected on load
    dev_path = out / "dev.jsonl"
    dev_path.write_text(dev_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(EvalDataError, match="hash mismatch"):
        load_eval_split("dev", eval_dir=out)


def test_final_requires_explicit_flag() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["load", "--split", "test", "--f"])
    assert exc.value.code == 2


def test_manifest_cannot_redirect_dev_to_test(tmp_path: Path) -> None:
    manifest = load_eval_manifest()
    manifest.splits["dev"] = manifest.splits["test"]
    (tmp_path / "MANIFEST").write_text(manifest.model_dump_json())
    with pytest.raises(EvalDataError, match="filename"):
        load_eval_split("dev", eval_dir=tmp_path)


def test_build_rejects_insufficient_unknown_pool(tmp_path: Path) -> None:
    for name in ("v1.jsonl", "hard.jsonl"):
        shutil.copyfile(DEFAULT_CASES_DIR / name, tmp_path / name)
    (tmp_path / "unknown.jsonl").write_text("")
    with pytest.raises(EvalDataError, match="unknown cases"):
        build_eval_split(cases_dir=tmp_path, out_dir=tmp_path)
    assert not (tmp_path / "MANIFEST").exists()
